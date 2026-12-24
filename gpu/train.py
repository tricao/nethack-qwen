#!/usr/bin/env python3
"""LoRA fine-tune of Qwen3-4B-Instruct-2507 on the Claude NetHack games (datasets/sft/<version>/).

Each example is the exact text the agent sends at inference: the chat prompt (system + user, then
the generation prompt "<|im_start|>assistant\\n") followed by the Claude player's JSON answer and
<|im_end|>. The loss covers only the answer. The prompt is NOT rendered through the chat template
together with the answer: for a final assistant turn Qwen's template inserts an empty
<think></think> block that inference never sees.

Only the answer positions go through the output layer (about 30 of ~1,800 tokens per example),
which saves most of its compute and memory.

    python gpu/train.py --data datasets/sft/1.0.0 --out models/nethack-qwen/1.0.0
    python gpu/train.py ... --resume                  # continue from <out>/checkpoint
    python gpu/train.py ... --max-steps 20 --no-save  # timing run

Writes <out>/adapter (final), <out>/adapter-best (lowest validation loss), <out>/metrics.jsonl,
<out>/train_config.json, and <out>/checkpoint (for --resume; removed at the end).
"""
import argparse
import gzip
import json
import math
import os
import random
import re
import shutil
import time

import torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

BASE = "Qwen/Qwen3-4B-Instruct-2507"
BASE_REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"
# use_kernels=False everywhere: transformers 5 otherwise downloads and swaps in "hub kernels" (liger, rotary,
# activation) at load time: unpinned code, and the step-0 eval hung inside them on the A100.
LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]  # not lm_head: it is tied to the embedding


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ----------------------------------------------------------------------------- data

def load_examples(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def chatml_prompt(system, user):
    return (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n"
            "<|im_start|>assistant\n")


def encode(tok, examples, check_template=True):
    """-> list of dicts: ids (prompt + answer + <|im_end|>), n_prompt, action_span (answer token range of the action value)."""
    im_end = tok.convert_tokens_to_ids("<|im_end|>")
    if check_template:  # what Ollama sends must be what we train on
        m = examples[0]["messages"]
        rendered = tok.apply_chat_template(m[:2], tokenize=False, add_generation_prompt=True)
        assert rendered == chatml_prompt(m[0]["content"], m[1]["content"]), "chat template differs from ChatML prompt"
    prompts = [chatml_prompt(e["messages"][0]["content"], e["messages"][1]["content"]) for e in examples]
    answers = [e["messages"][2]["content"] for e in examples]
    p_ids = tok(prompts, add_special_tokens=False)["input_ids"]
    a_enc = tok(answers, add_special_tokens=False, return_offsets_mapping=True)
    out = []
    for e, p, a, offs, text in zip(examples, p_ids, a_enc["input_ids"], a_enc["offset_mapping"], answers):
        action = json.loads(text)["action"]
        key = text.find('"action": ')
        start = text.find(f'"{action}"', key) + 1  # the value, without quotes
        end = start + len(action)
        span = [i for i, (s, t) in enumerate(offs) if s < end and t > start]
        out.append({"ids": p + a + [im_end], "n_prompt": len(p),
                    "action_span": (span[0], span[-1] + 1) if span and key >= 0 else None,
                    "game": e["meta"]["game"], "action": action})
    return out


def micro_batches(n_items, lengths, micro, seed, group=64):
    """Shuffled micro-batches of similar length (less padding): shuffle, then sort within groups of group*micro."""
    rng = random.Random(seed)
    idx = list(range(n_items))
    rng.shuffle(idx)
    batches = []
    for i in range(0, len(idx), group * micro):
        chunk = sorted(idx[i:i + group * micro], key=lambda j: lengths[j], reverse=True)
        batches += [chunk[k:k + micro] for k in range(0, len(chunk), micro)]
    rng.shuffle(batches)
    return batches


def collate(items, pad_id, device):
    width = max(len(it["ids"]) for it in items)
    ids = torch.full((len(items), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(items), width), dtype=torch.long)
    target = torch.zeros((len(items), width), dtype=torch.bool)  # position p predicts token p+1
    for r, it in enumerate(items):
        n = len(it["ids"])
        ids[r, :n] = torch.tensor(it["ids"])
        mask[r, :n] = 1
        target[r, it["n_prompt"] - 1:n - 1] = True
    return ids.to(device), mask.to(device), target.to(device)


# ----------------------------------------------------------------------------- model

def answer_logits(model, ids, mask, target):
    """Logits only at the positions that predict answer tokens (flattened), and their targets.

    No attention mask: padding is only ever on the right, and causal attention never lets a real token
    see a later position, so real positions come out exactly the same without it (tested). Passing the
    mask makes PyTorch's SDPA fall back to its slow path that materializes every attention matrix."""
    base = model.get_base_model()
    hidden = base.model(input_ids=ids).last_hidden_state
    logits = base.lm_head(hidden[target]).float()
    labels = ids[:, 1:][target[:, :-1]]
    return logits, labels


@torch.no_grad()
def evaluate(model, data, micro, pad_id, device):
    model.eval()
    loss_sum, n_tok, act_ok, act_n = 0.0, 0, 0, 0
    for k in range(0, len(data), micro):
        items = data[k:k + micro]
        ids, mask, target = collate(items, pad_id, device)
        logits, labels = answer_logits(model, ids, mask, target)
        loss_sum += F.cross_entropy(logits, labels, reduction="sum").item()
        n_tok += labels.numel()
        pred_ok = (logits.argmax(-1) == labels).cpu()
        o = 0
        for it in items:  # answer tokens are laid out item by item, in order
            n_ans = len(it["ids"]) - it["n_prompt"]
            if it["action_span"]:
                a, b = it["action_span"]
                act_ok += bool(pred_ok[o + a:o + b].all())
                act_n += 1
            o += n_ans
    model.train()
    return {"val_loss": loss_sum / max(1, n_tok), "val_action_acc": act_ok / max(1, act_n), "val_examples": len(data)}


def token_weights(items, action_weight, device):
    """One weight per answer token, in the order answer_logits lays them out: action_weight on the action value's tokens, else 1."""
    w = []
    for it in items:
        row = [1.0] * (len(it["ids"]) - it["n_prompt"])
        if it["action_span"]:
            a, b = it["action_span"]
            row[a:b] = [action_weight] * (b - a)
        w += row
    return torch.tensor(w, device=device)


@torch.no_grad()
def free_action_acc(model, tok, data, pad_id, device, max_new=128):
    """Share of examples where the model, writing its whole answer itself (greedy, as in play: reason first),
    names the same action as the Claude player. evaluate()'s figure has the player's own reason in front."""
    model.eval()
    im_end = tok.convert_tokens_to_ids("<|im_end|>")
    ok = bad_json = 0
    for it in data:
        ids = torch.tensor([it["ids"][:it["n_prompt"]]], device=device)
        out = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=max_new, do_sample=False,
                             use_cache=True, eos_token_id=im_end, pad_token_id=pad_id)
        text = tok.decode(out[0, ids.shape[1]:], skip_special_tokens=True)
        try:
            act = json.loads(text).get("action")
        except Exception:
            m = re.search(r'"action"\s*:\s*"([^"]*)"', text)
            act = m.group(1) if m else None
            bad_json += 1
        ok += act == it["action"]
    model.train()
    return {"free_action_acc": ok / max(1, len(data)), "free_bad_json": bad_json, "free_examples": len(data)}


def lr_at(step, total, warmup, peak):
    if step < warmup:
        return peak * (step + 1) / warmup
    progress = (step - warmup) / max(1, total - warmup)
    return peak * (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1.0, progress))))  # cosine down to 10%


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--revision", default=BASE_REVISION)
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--batch", type=int, default=32, help="examples per optimizer step")
    ap.add_argument("--micro", type=int, default=8, help="examples per forward pass")
    ap.add_argument("--lora-r", type=int, default=32)
    ap.add_argument("--lora-alpha", type=int, default=64)
    ap.add_argument("--lora-dropout", type=float, default=0.0, help="0 skips peft's dropout copy of every LoRA input (faster)")
    ap.add_argument("--warmup", type=float, default=0.03, help="fraction of steps")
    ap.add_argument("--eval-every", type=int, default=250, help="optimizer steps (0 = only at the end)")
    ap.add_argument("--eval-examples", type=int, default=1000, help="validation subset for periodic evals (all at the end)")
    ap.add_argument("--max-steps", type=int, default=0, help="stop after this many steps (timing runs)")
    ap.add_argument("--limit", type=int, default=0, help="use only this many training examples (tests)")
    ap.add_argument("--dtype", default="bfloat16", choices=["bfloat16", "float32"])
    ap.add_argument("--no-grad-ckpt", action="store_true")
    ap.add_argument("--no-save", action="store_true", help="timing run: write metrics only")
    ap.add_argument("--bench", type=int, default=0, help="speed test: N steps, no evals or saving, one BENCH line")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--longest-first", action="store_true", help="memory test: start with the longest examples")
    ap.add_argument("--action-weight", type=float, default=1.0,
                    help="loss weight of the action value's tokens (other answer tokens 1); the step loss is the weighted mean")
    ap.add_argument("--free-examples", type=int, default=0,
                    help="at each eval also let the model write its whole answer for this many validation examples "
                         "and report how often its action matches (0 = off)")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    assert args.batch % args.micro == 0, "--batch must be a multiple of --micro"
    if args.bench:
        args.max_steps, args.eval_every, args.no_save = args.bench, 0, True
    accum = args.batch // args.micro
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = getattr(torch, args.dtype)
    os.makedirs(args.out, exist_ok=True)
    ckpt = os.path.join(args.out, "checkpoint")
    torch.manual_seed(args.seed)

    tok = AutoTokenizer.from_pretrained(args.base, revision=args.revision)
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.convert_tokens_to_ids("<|endoftext|>")
    t0 = time.time()
    train_raw = load_examples(os.path.join(args.data, "train.jsonl.gz"))
    val_raw = load_examples(os.path.join(args.data, "val.jsonl.gz"))
    if args.limit:
        train_raw = random.Random(args.seed).sample(train_raw, min(args.limit, len(train_raw)))
        val_raw = random.Random(args.seed).sample(val_raw, min(max(args.limit // 8, args.micro), len(val_raw)))
    train, val = encode(tok, train_raw), encode(tok, val_raw)
    del train_raw, val_raw
    val_sub = random.Random(args.seed).sample(val, min(args.eval_examples, len(val)))
    lengths = [len(it["ids"]) for it in train]
    log(f"data: {len(train)} train / {len(val)} val examples, mean {sum(lengths) / len(lengths):.0f} tokens, "
        f"max {max(lengths)}, tokenized in {time.time() - t0:.0f}s")

    # length grouping leaves a partial micro-batch per group, so count the real number per epoch (the same every epoch)
    steps_per_epoch = math.ceil(len(micro_batches(len(train), lengths, args.micro, seed=0)) / accum)
    total = math.ceil(steps_per_epoch * args.epochs)
    if args.max_steps:
        total = min(total, args.max_steps)
    warmup = max(1, int(total * args.warmup))

    model = AutoModelForCausalLM.from_pretrained(args.base, revision=args.revision, dtype=dtype, use_kernels=False).to(device)
    model.config.use_cache = False
    if not args.no_grad_ckpt:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model = get_peft_model(model, LoraConfig(r=args.lora_r, lora_alpha=args.lora_alpha, lora_dropout=args.lora_dropout,
                                             target_modules=LORA_TARGETS, bias="none", task_type="CAUSAL_LM"))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    log(f"model: {args.base}@{args.revision[:12]} on {device} ({args.dtype}), LoRA r={args.lora_r}: "
        f"{trainable / 1e6:.1f}M trainable params; {total} steps of {args.batch} ({steps_per_epoch}/epoch)")
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)

    step, best = 0, float("inf")
    if args.resume and os.path.exists(os.path.join(ckpt, "state.pt")):
        state = torch.load(os.path.join(ckpt, "state.pt"), map_location="cpu", weights_only=False)
        from peft import set_peft_model_state_dict
        from safetensors.torch import load_file
        set_peft_model_state_dict(model, load_file(os.path.join(ckpt, "adapter", "adapter_model.safetensors")))
        opt.load_state_dict(state["opt"])
        step, best = state["step"], state["best"]
        torch.set_rng_state(state["rng"])
        log(f"resumed at step {step} (best val loss {best:.4f})")
    elif args.resume:
        log("--resume: no checkpoint yet, starting fresh")

    with open(os.path.join(args.out, "train_config.json"), "w") as f:
        json.dump({**vars(args), "lora_targets": LORA_TARGETS, "train_examples": len(train), "val_examples": len(val),
                   "steps": total, "torch": torch.__version__, "device_name": torch.cuda.get_device_name() if device == "cuda" else "cpu"},
                  f, indent=1)
    metrics = open(os.path.join(args.out, "metrics.jsonl"), "a")

    def record(d):
        metrics.write(json.dumps(d) + "\n")
        metrics.flush()

    def save_checkpoint():
        tmp = ckpt + ".tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        model.save_pretrained(os.path.join(tmp, "adapter"))
        torch.save({"opt": opt.state_dict(), "step": step, "best": best, "rng": torch.get_rng_state()}, os.path.join(tmp, "state.pt"))
        shutil.rmtree(ckpt, ignore_errors=True)
        os.replace(tmp, ckpt)

    free_off = []

    def run_eval(data, final=False):
        nonlocal best
        t = time.time()
        r = evaluate(model, data, args.micro, pad_id, device)
        free = ""
        if args.free_examples and not free_off:
            try:
                fr = free_action_acc(model, tok, val_sub[:args.free_examples * (3 if final else 1)], pad_id, device)
                r.update(fr)
                free = f", free action acc {fr['free_action_acc']:.3f} ({fr['free_examples']} examples, {fr['free_bad_json']} bad JSON)"
            except Exception as e:  # a measurement only: never stop the training for it
                free_off.append(repr(e))
                log(f"free-running eval failed and is now off: {e!r}")
                model.train()
        r.update(step=step, final=final, eval_seconds=round(time.time() - t, 1))
        log(f"eval step {step}: val loss {r['val_loss']:.4f}, action acc {r['val_action_acc']:.3f}{free} "
            f"({r['val_examples']} examples, {r['eval_seconds']}s)")
        record(r)
        if not args.no_save and r["val_loss"] < best and not final:
            best = r["val_loss"]
            model.save_pretrained(os.path.join(args.out, "adapter-best"))
        return r

    if step == 0 and not args.bench:
        run_eval(val_sub)
    model.train()
    tokens_seen, t_start, done = 0, time.time(), step
    while step < total:
        epoch = step // steps_per_epoch
        batches = micro_batches(len(train), lengths, args.micro, seed=args.seed + epoch)
        if args.longest_first:  # the worst case for memory comes in the first step
            batches.sort(key=lambda mb: -max(lengths[j] for j in mb))
        first = (step % steps_per_epoch) * accum  # resume mid-epoch: skip the micro-batches already used
        for k in range(first, len(batches), accum):
            chunks = [[train[j] for j in b] for b in batches[k:k + accum]]
            n_ans = sum(len(it["ids"]) - it["n_prompt"] for c in chunks for it in c)
            weighted = args.action_weight != 1.0
            w_sum = sum(float(token_weights(c, args.action_weight, "cpu").sum()) for c in chunks) if weighted else n_ans
            step_loss = plain_loss = 0.0
            for chunk in chunks:
                ids, mask, target = collate(chunk, pad_id, device)
                logits, labels = answer_logits(model, ids, mask, target)
                if weighted:  # weighted mean over every answer token of the step
                    ce = F.cross_entropy(logits, labels, reduction="none")
                    loss = (ce * token_weights(chunk, args.action_weight, device)).sum() / w_sum
                    plain_loss += ce.detach().sum().item() / n_ans
                else:
                    loss = F.cross_entropy(logits, labels, reduction="sum") / n_ans  # mean over every answer token of the step
                loss.backward()
                step_loss += loss.item()
                tokens_seen += int(mask.sum())
            gnorm = torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
            lr = lr_at(step, total, warmup, args.lr)
            for pg in opt.param_groups:
                pg["lr"] = lr
            opt.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if args.bench and step == 2:  # time from here: the first steps include warm-up
                torch.cuda.synchronize() if device == "cuda" else None
                t_bench, tok_bench = time.time(), tokens_seen
            if step % 10 == 0 or step == total:
                el = time.time() - t_start
                sps = el / (step - done)
                peak = torch.cuda.max_memory_allocated() / 2**30 if device == "cuda" else 0
                plain = f" (unweighted {plain_loss:.4f})" if weighted else ""
                log(f"step {step}/{total} loss {step_loss:.4f}{plain} lr {lr:.2e} gnorm {float(gnorm):.2f} | {sps:.2f}s/step "
                    f"{tokens_seen / el:,.0f} tok/s | epoch {step / steps_per_epoch:.2f} | "
                    f"ETA {(total - step) * sps / 3600:.2f}h | peak {peak:.1f}GiB")
                record({"step": step, "loss": step_loss, **({"loss_unweighted": plain_loss} if weighted else {}), "lr": lr, "grad_norm": float(gnorm), "s_per_step": round(sps, 3),
                        "tok_per_s": round(tokens_seen / el), "peak_gib": round(peak, 2),
                        "epoch_hours_est": round(steps_per_epoch * sps / 3600, 2)})
            if args.eval_every and step % args.eval_every == 0 and step < total:
                run_eval(val_sub)
                if not args.no_save:
                    save_checkpoint()
            if step >= total:
                break

    if args.bench:
        torch.cuda.synchronize() if device == "cuda" else None
        el = time.time() - t_bench
        peak = torch.cuda.max_memory_allocated() / 2**30 if device == "cuda" else 0
        r = {"micro": args.micro, "grad_ckpt": not args.no_grad_ckpt, "lora_dropout": args.lora_dropout,
             "s_per_step": round(el / (step - 2), 2), "tok_per_s": round((tokens_seen - tok_bench) / el),
             "epoch_hours": round(steps_per_epoch * el / (step - 2) / 3600, 2), "peak_gib": round(peak, 1)}
        log("BENCH " + json.dumps(r))
        return
    final = run_eval(val, final=True)
    if not args.no_save:
        model.save_pretrained(os.path.join(args.out, "adapter"))
        if not os.path.exists(os.path.join(args.out, "adapter-best")):
            model.save_pretrained(os.path.join(args.out, "adapter-best"))
        shutil.rmtree(ckpt, ignore_errors=True)
    log(f"done: {step} steps, final val loss {final['val_loss']:.4f}, action acc {final['val_action_acc']:.3f}")


if __name__ == "__main__":
    main()
