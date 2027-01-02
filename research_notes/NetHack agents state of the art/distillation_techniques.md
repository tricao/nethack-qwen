# Distilling a strong teacher agent into a small language model for long-horizon decision tasks (state as of December 2026)

Reading notes for the report writer:

- "Primary" means I read the paper's own full text (arXiv HTML) through a fetch tool that summarises the page; numbers come from the paper's tables but passed through that summariser, so spot-check any number that will carry a decision. "Second-hand" means I only saw a search snippet or abstract.
- Several papers' HTML pages were longer than the fetch window; where an appendix was cut off I say so in Gaps.
- Project context used for the Inferences sections: a roughly 4B student, LoRA fine-tuned, imitating a large LLM teacher that picks one named action per step from an offered list; 91-93% teacher-forced action accuracy, about 58% when the student writes its own reasoning first; descends less than the teacher in free play.

## 1. DAgger and interactive imitation with LLM teachers

### Takeaway
The one direct study (Li et al., May 2026) reports that five rounds of turn-level teacher/student mixing with teacher relabelling lifted a 4B student from 22.9% (plain fine-tuning on teacher games) to 27.3% on SWE-bench Verified, with no error bars and no ablation of the mixing ratio or round count. A reasoning-distillation paper (Motab) and a NetHack paper (CodeHack) point the same way: training on states the student itself reaches is the best-supported fix for the gap between offline accuracy and free play.

### Cited Findings

**"Revisiting DAgger in the Era of LLM-Agents" (arXiv 2605.12913, Li et al., Georgia Tech / ETH, 13 May 2026) — primary**
- Setup: teacher Qwen3-Coder-30B-A3B-Instruct (fixed); students Qwen3-4B-Instruct-2507 and Qwen3-8B; software-engineering tasks under OpenHands. The paper does not say whether LoRA or full fine-tuning was used. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Recipe: at every turn a coin flip with probability beta picks who acts (teacher if 1, student if 0). Schedule beta = max(0.6, 1.0 - 0.2(i-1)), giving 1.0, 0.8, 0.6, 0.6, 0.6 over 5 rollout-then-update rounds. The student therefore never acts for more than 40% of turns; the main text says beta decays "toward 0" but the experiments stop at 0.6. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Data per round: 512 task instances; trajectories with no valid final submission are dropped. The teacher is queried at every visited state regardless of who acted, and the student is trained with cross-entropy on the teacher's output (which is defined as reasoning plus a tool call). Training: batch 16, 3 epochs per round's batch, constant learning rate 3e-6. Rollouts sampled at temperature 0.7, top-p 0.9; evaluation greedy. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Whether data accumulates across rounds is unclear: the method section defines an aggregated dataset, the experiments describe a fresh batch per round. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Results, SWE-Gym holdout (100 tasks) / SWE-bench Verified (466 tasks), 4B student: base 5.0 / 11.2; GRPO (RL from outcome reward) 8.0 / 11.6; SFT on 684 successful teacher trajectories 15.0 / 22.9; on-policy distillation (OPD) 16.0 / 23.4; DAgger-style 17.0 / 27.3; AggreVaTe-style 16.0 / 24.5. 8B student: base 2.0 / 7.7; GRPO 4.0 / 8.2; SFT 12.0 / 23.4; OPD 16.0 / 26.2; DAgger 19.0 / 29.8; AggreVaTe 17.0 / 27.3. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- So DAgger over plain SFT is +4.4 points (4B) and +6.4 points (8B) on Verified; over the strongest baseline (OPD) +3.9 and +3.6. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Data scaling (4B, from text describing Figure 1): at about 3K effective samples DAgger reaches 12% holdout / 20% on a 100-task Verified subset versus 9% / 13% for OPD; at larger budgets DAgger reaches 17% / 26% while SFT peaks at 20% then drops to 19% on the Verified subset. SFT's divergence from the teacher on student-visited states fell then rebounded with more data; DAgger's stayed about 20% lower at the largest budget. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Statistics: no seeds, standard deviations or standard errors are reported; each number appears to be a single run. On the 100-task holdout one task is 1 point, so the holdout differences (15 vs 16 vs 17) are 1-2 tasks. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- No ablation tables for beta, number of rounds or data size. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Cost: all 4B and 8B experiments ran on 4 A100 GPUs; no GPU-hours, dollar cost or teacher inference cost is reported. The authors list dependence on teacher quality, availability and inference cost as a limitation, and note that remaining failures are increasingly context-length overflow (57.5% of DAgger's no-submission failures). — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)

**Motab, "Backtracking When It Strays: Mitigating Dual Exposure Biases in LLM Reasoning Distillation" (arXiv 2605.19433) — primary; reasoning tasks (maths), not agents**
- Names two failure modes: (a) exposure bias — the student trained only on teacher text falls apart on its own prefixes; (b) "reversed exposure bias" — when the teacher is asked to label a prefix it would never have produced, its guidance becomes low-confidence and near-uniform. — [arXiv 2605.19433 HTML](https://arxiv.org/html/2605.19433)
- Method: let the student generate; monitor the teacher's likelihood of the student's text; when it falls below an adaptive threshold, rewind to the last safe point and have the teacher write a corrective continuation; train on student prefix + a revision word + teacher suffix. — [arXiv 2605.19433 HTML](https://arxiv.org/html/2605.19433)
- Result with a Qwen3-4B-Instruct student and Qwen3-32B teacher (average over maths benchmarks): SFT 52.77, SKD (a mixed-control baseline, beta = 0.8) 59.37, Motab 66.64. AIME24 pass@1: Motab 34.17 vs 25.00-27.50 for SKD; removing backtracking drops it to 30.83. — [arXiv 2605.19433 HTML](https://arxiv.org/html/2605.19433)

**CodeHack, "Up and Down the Abstraction Ladder" (arXiv 2609.31076, Cupiał, Tuyls, Wołczyk, Paglieri, Klissarov et al.) — primary; NetHack, 4B and 8B students**
- No DAgger, but it does the closest NetHack experiment: SFT on 1,024 zero-shot episodes from a Gemma-4-31B teacher, one epoch, LoRA rank 128 / alpha 64, learning rate 5e-5, act-only output capped at 32 tokens. Qwen-3.5-4B went from dungeon level 2.45 (zero-shot, skills interface) to 4.70 after SFT; Llama-3.1-8B from 2.48 to 4.58. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- On-policy RL after that SFT took the 4B model to dungeon level 5.86 and the 8B to 5.52 (details in section 5). — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)

**Older supporting evidence**
- Behaviour cloning is formally teacher forcing, and models trained this way accumulate errors that perplexity does not capture. — [arXiv 2204.01171](https://arxiv.org/pdf/2204.01171) (second-hand, search snippet)

### Inferences
- The project's gap (high teacher-forced accuracy, weaker free play) is the pattern DAgger targets. The only LLM-agent recipe with numbers is: 5 rounds, about 500 episodes per round, teacher acting 100% → 80% → 60% of turns, teacher relabels every state, low learning rate (3e-6), 3 epochs per round. It was not tuned in the paper, so it is a starting point, not an optimum.
- In the project's setting the teacher labels one named action per step, which makes relabelling student-visited states cheaper than in the coding setting (one teacher call per state, no need to finish the episode). Mixed control is only needed to keep episodes from collapsing; whether pure student rollouts with teacher relabelling work as well is untested in these sources.
- Motab's "reversed exposure bias" is a warning for relabelling: on states the teacher would never reach (for example deep in a loop), teacher labels may be poor. This is a reason to cap student control or to cut episodes once the student is clearly lost. This is my extrapolation from a maths-reasoning paper to game play.
- The DAgger paper's gains are single-run numbers a few points wide; treat "+4 points" as plausible, not established.

### Gaps
- No DAgger study on NetHack or any other game with an LLM student was found.
- No ablation anywhere of beta, number of rounds, or labels-per-round; no cost accounting.
- The DAgger paper does not state LoRA vs full fine-tuning, nor clearly whether data is aggregated across rounds.
- The last 5.8K characters of the DAgger paper's HTML (appendix G, tool specifications) were not read.

## 2. Reason-then-act versus action-only versus reason-after-action for small students

### Takeaway
Evidence is mixed and none of it is from NetHack-scale games with a 4B student. For small students on question answering, putting the rationale after the answer beat putting it before by 1-9 points and removed the need to generate it at inference; in agent distillation, supervising both reasoning and action spans beat either alone by 3-7 points on small text tasks; and the one 4B NetHack fine-tuning study simply used act-only output without testing the alternative.

### Cited Findings

**Rationale after the label beats rationale before (small students, QA) — primary**
- Wadhwa, Amir & Wallace, "Investigating Mysteries of CoT-Augmented Distillation" (arXiv 2406.14511). Teacher Mistral-7B-Instruct; students GPT-2, Phi-1.5, Gemma-2B (all under 2B). Accuracy on CSQA / OBQA / QuaRel:
  - GPT-2: no rationale 63.11 / 60.20 / 59.05; rationale before label 67.20 / 69.71 / 66.27; rationale after label 70.92 / 70.26 / 71.04.
  - Phi-1.5: 67.77 / 56.81 / 76.82; before 70.83 / 63.49 / 79.99; after 72.56 / 72.49 / 81.36.
  - Gemma-2B: 68.53 / 58.15 / 73.39; before 70.61 / 65.85 / 74.90; after 72.64 / 68.93 / 78.16.
  — [arXiv 2406.14511 HTML](https://arxiv.org/html/2406.14511v2)
- With the rationale after the label, the student does not need to generate it at inference. — [arXiv 2406.14511 HTML](https://arxiv.org/html/2406.14511v2)
- When rationale tokens are shuffled, the before-label students collapse (Gemma-2B 25.80 / 35.17 / 20.52) while after-label students barely change (71.13 / 67.28 / 76.50). This shows before-label students lean heavily on the text they have just written. About 15 key tokens after the label gave gains comparable to full rationales. — [arXiv 2406.14511 HTML](https://arxiv.org/html/2406.14511v2)
- Limits: three multiple-choice QA datasets, single-step, modest teacher. — [arXiv 2406.14511 HTML](https://arxiv.org/html/2406.14511v2)
- A separate "Post-Thinking" paper argues the same order (answer first) on the grounds that a rationale-first answer is sensitive to hallucination in the rationale. — [arXiv 2404.09170](https://www.arxiv.org/pdf/2404.09170v1) (second-hand, search snippet)

**Supervising reasoning and action spans together (agent distillation) — primary, but with an internal inconsistency**
- "Structured Agent Distillation" (arXiv 2505.13820): splits ReAct trajectories into reasoning and action spans with separate losses. ALFWorld, 340M student: full method 56.3% success; token-level baseline 52.1%; "no action loss" 52.7%; "no reasoning loss" 49.5%; no span segmentation 48.2%. Weight sweep (reasoning:action): 1:0 → 53.4; 0:1 → 52.7; 0.5:1 → 55.8; 1:1 → 56.3; 2:1 → 56.1. Results averaged over 5 runs. — [arXiv 2505.13820 HTML](https://arxiv.org/html/2505.13820v3)
- The two ablation tables disagree on which variant scored 52.7 (labelled reasoning-only in one, action-only in the other). Teachers and students are old and small (GPT-2-1.5B teacher; 120M-760M students; also 7B students from 13B teachers with gains of about 4 points). Code not released at time of reading. Treat as weak evidence. — [arXiv 2505.13820 HTML](https://arxiv.org/html/2505.13820v3)

**Distilling reason-act-observe trajectories into 0.5B-7B students — primary**
- "Distilling LLM Agent into Small Models" (arXiv 2505.17612, Kang et al.): teacher Qwen2.5-32B; students Qwen2.5 0.5B / 1.5B / 3B / 7B; about 2,000 teacher trajectories, wrong ones filtered out; LoRA rank 64, 2 epochs, learning rate 2e-4. Average over 8 tasks, chain-of-thought distillation vs agent (reason+act) distillation: 0.5B 13.64 → 19.24; 1.5B 21.28 → 28.06; 3B 27.72 → 33.60; 7B 33.54 → 39.85. — [arXiv 2505.17612 HTML](https://arxiv.org/html/2505.17612v2)
- Inference-time "self-consistent action generation": sample 8 thought-action candidates at temperature 0.4, drop ones that fail to parse or execute, majority vote. Gain +0.77 (0.5B), +2.23 (1.5B), -0.10 (3B), +2.01 (7B). — [arXiv 2505.17612 HTML](https://arxiv.org/html/2505.17612v2)
- Tasks are 5-step question answering and maths with tools, not long-horizon games; no action-only arm. — [arXiv 2505.17612 HTML](https://arxiv.org/html/2505.17612v2)

**Small models: saying the right thing and doing another — primary**
- "LLMs are Greedy Agents" (arXiv 2504.16078, Gemma2 2B / 9B / 27B on bandits and tic-tac-toe): for the 27B model, 87% of rationales were correct, yet among correct rationales 58% of actions were greedy and only 21% optimal. The 2B model picked the most frequent action in its context 96% of the time under high repetition (27B: 14%). — [arXiv 2504.16078 HTML](https://arxiv.org/html/2504.16078v1)
- In the same paper, supervised cloning of an expert with actions only ("behaviour cloning") and with actions plus rationale ("thought cloning"), 32K rollouts each, both matched the expert's regret — no measured difference between the two on that simple task. — [arXiv 2504.16078 HTML](https://arxiv.org/html/2504.16078v1)
- For RL fine-tuning the picture differed: without chain-of-thought, RL fine-tuning of the 2B model "barely" reached the level of prompting with chain-of-thought (no exact figure given), and raising the thinking budget to 512 tokens brought 2B up to 9B. — [arXiv 2504.16078 HTML](https://arxiv.org/html/2504.16078v1)

**What game-agent papers actually chose**
- CodeHack fine-tuned and RL-trained Qwen-3.5-4B and Llama-3.1-8B in act-only mode (reasoning was only used for larger zero-shot models). No ablation of reasoning for the small models. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- Odysseus (Qwen3-VL-8B, Super Mario Land) kept structured perception / reasoning / answer fields through SFT and RL; SFT on about 5,000 reasoning-labelled frames gave no gain by itself (261.77 vs base 270.23) and helped only as initialisation for RL. — [arXiv 2605.00347 HTML](https://arxiv.org/html/2605.00347)
- BALROG's baselines are zero-shot without chain-of-thought and report a "knowing-doing gap" (models state that an action is dangerous and take it anyway). — [arXiv 2411.13543 HTML](https://arxiv.org/html/2411.13543v2)
- An OpenReview agent paper reports that a fine-tuned agent's ability to predict expert trajectories "does not consistently lead to improved downstream task performance", attributing it to off-policy bias and loss of reasoning ability, and finds that including chain-of-thought in training data matters. — second-hand, search snippet only; [OpenReview PDF](https://openreview.net/pdf/e10ab9be5bb663953380c89313481a1b697c4e2f.pdf)

### Inferences
- The project's 91-93% → 58% drop when the student writes its own reasoning first is consistent with Wadhwa et al.'s shuffling result (a reason-first student's answer is highly sensitive to the text it just produced) and with Motab's exposure-bias account. Neither paper measured this on an agent; the link is my reading.
- Three options are supported by some evidence, none decisive for this setting: (a) action-only output (what the only 4B NetHack fine-tuning paper did); (b) action first, reason after — keeps any training benefit of rationales (QA evidence: +1 to +9 points over reason-first) while the action no longer depends on self-written text, and the reason can be skipped at inference; (c) keep reason-first but train on the student's own reasoning states (DAgger / Motab style).
- Whether rationale supervision helps the action itself in a game is unproven: bandit cloning showed no difference; the ALFWorld result showing a benefit has inconsistent tables.
- Sampling several candidates and voting (self-consistent action generation) is a cheap inference-time patch worth 0-2 points in the one study; untested on games.

### Gaps
- No controlled comparison of reason-then-act vs act-only vs act-then-reason for a fine-tuned small LLM in NetHack, MiniHack, Crafter or any long-horizon game was found.
- "Distilling step-by-step" (Hsieh et al., 2023) was not retrieved in this pass; I have no sourced numbers from it here.
- The OpenReview finding above was not read in full.

## 3. Loss design and restricting outputs to the offered actions

### Takeaway
Scoring each offered action by its likelihood and normalising over the offered set is the established way to make an LLM a policy over a fixed list, and length normalisation mattered a great deal in the one careful study; grammar-constrained decoding has measured gains for small models in adjacent domains (robot actions, shell commands) but I found no measurement for a fine-tuned text-game agent. Evidence on reweighting action tokens versus reasoning tokens is limited to one weak paper.

### Cited Findings
- TWOSOME (arXiv 2401.14151): each valid action is a text string; the policy is a softmax over the valid actions' summed token log-probabilities. Raw sums favour short actions; dividing by token count or by word count fixes this. LLaMA-7B frozen with a LoRA actor (about 4.2M parameters) and a small MLP critic, trained with PPO on one A100 40GB. Success after training on four tasks (Overcooked ×2, VirtualHome ×2): no normalisation 0.36 / 0 / 1.0 / 0.67; token normalisation 1.0 on all (slower to converge); word normalisation 1.0 on all. — [arXiv 2401.14151 HTML](https://arxiv.org/html/2401.14151v2) (primary)
- TWOSOME's stated costs: every step requires scoring all valid actions, which multiplies compute; the authors say training a conventional PPO agent from scratch is "far faster and cheaper". Their own table and text disagree on the PPO baseline's Overcooked score. — [arXiv 2401.14151 HTML](https://arxiv.org/html/2401.14151v2) (primary)
- GLAM (arXiv 2302.02662): same idea earlier — action probability from the conditional probability of each action's tokens, softmax over actions, trained with PPO on BabyAI-Text. — [arXiv 2302.02662](https://arxiv.org/html/2302.02662) (second-hand, search snippet)
- Grammar-constrained decoding, adjacent domains (all second-hand, search snippets): removing it from a Qwen3.5-0.8B action model lowered average success from about 83% to 72.6% ([arXiv 2610.12832](https://arxiv.org/pdf/2610.12832)); an NVIDIA report on shell-command generation found average pass rate rising from 62.5% to 75.2% across 13 small models, with Qwen3-0.6B going from 16.7% to 59.2% ([NVIDIA blog](https://developer.nvidia.com/blog/improving-bash-generation-in-small-language-models-with-grammar-constrained-decoding/)); a Minigrid study across 10 open models found it improved plan accuracy on average ([Karazin journal](https://periodicals.karazin.ua/mia/article/view/28390)).
- Caveat: constrained decoding can distort the model's distribution, giving outputs that are valid but not in proportion to the model's own probabilities. — [Grammar-Aligned Decoding, arXiv 2405.21047](https://arxiv.org/html/2405.21047v2) (second-hand, search snippet)
- Handling invalid output without constraints: CodeHack substitutes a default action and tells the model its last action was invalid; the Gemma RL paper penalises invalid actions with -5 reward and replaces them with random actions. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076); [arXiv 2504.16078 HTML](https://arxiv.org/html/2504.16078v1) (primary)
- Span weighting: in Structured Agent Distillation, equal weights on reasoning and action spans (56.3) beat either span alone (53.4 / 52.7) and 2:1 reasoning-heavy (56.1), versus 52.1 for an unsegmented token-level loss; see the consistency caveat in section 2. Observation tokens were excluded from the loss. — [arXiv 2505.13820 HTML](https://arxiv.org/html/2505.13820v3) (primary)
- A 2026 paper titled "Supervised Fine-Tuning Needs to Unlock the Potential of Token Priority" appeared in search results on token weighting; not read. — [arXiv 2602.01227](https://arxiv.org/pdf/2602.01227) (title only)

### Inferences
- With a short offered list of named actions, scoring each candidate (one forward pass with the candidates batched, or first-token logits if action names are made to start with distinct tokens) gives a proper distribution over the offered actions, removes invalid outputs entirely, and gives a usable confidence signal (for example to decide when to ask the teacher in DAgger). If action names differ in length, normalise (TWOSOME).
- This also makes the training loss a plain classification over candidates, which is the same thing teacher-forced accuracy already measures. It does not by itself fix the reasoning-first drop or the free-play gap.
- No source measured a ranking or contrastive loss over candidate actions against plain cross-entropy for LLM agents.

### Gaps
- No measurement of constrained decoding or candidate scoring for a fine-tuned LLM on NetHack or text games.
- No evidence found on upweighting action tokens relative to reasoning tokens beyond the one ALFWorld sweep.
- No evidence found for classification heads on top of an LLM versus generating the action name, in game agents.

## 4. Data: scaling, filtering, rare decisions, covariate shift and loops, history in context

### Takeaway
In NetHack, imitation loss and return both follow smooth power laws in model size and data, but returns plateau well short of the expert (best scaled clone about 7.8K score against a 17K expert average), so more teacher games alone will not close the gap. History format matters enormously for language agents (diff-style history: 1,885 mean score vs 31 for raw full-text history on the same data), and every recent LLM-agent distillation paper filters to successful teacher trajectories, though none ablates that filter.

### Cited Findings

**Scaling laws (non-LLM clones of the AutoAscend bot) — primary**
- "Scaling Laws for Imitation Learning in Single-Agent Games" (arXiv 2307.09423v3, TMLR 2024): models from 200K to 200M parameters; data up to 55B samples. Under a fixed compute budget, optimal model size and data size both scale as power laws: for cloning loss, model exponent 0.61 (95% CI 0.52-0.71) and data exponent 0.39 (0.29-0.48); for return, 0.51 and 0.49. — [arXiv 2307.09423v3 HTML](https://arxiv.org/html/2307.09423v3)
- Loss and return are tightly related by a fitted curve (strong correlation reported, no coefficients in the text). — [arXiv 2307.09423v3 HTML](https://arxiv.org/html/2307.09423v3)
- Best clone scores 7,784 (Human Monk) vs 4,504 for the next-best offline method, about 1.7x; the expert's dataset average is 17,274; average human about 127K. Return plateaus before expert level; the authors suggest partial observability. Longer context (up to 4096) and inventory features improved loss. — [arXiv 2307.09423v3 HTML](https://arxiv.org/html/2307.09423v3)
- The claimed margin over prior work changed across versions of the paper (2x → 1.5x → 1.7x). — [arXiv 2307.09423](https://arxiv.org/abs/2307.09423) (second-hand, search summary)
- "NetHack is Hard to Hack" (arXiv 2305.19240): 109,907 bot games (3.2B transitions). Scaling curves were sub-log-linear and flattened near a mean score of about 1,000 across up to 100K games; a 98.9M-parameter model scored worse than a 50.8M one (overfitting). Conclusion: scaling data and model size alone cannot close the gap to the bot (about 8,556 mean). — [arXiv 2305.19240 (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.19240)
- The two papers disagree in emphasis: Tuyls et al. find clean power laws and large gains from scale; Piterbarg et al. find diminishing returns. They agree that clones stay well below the expert. — [arXiv 2307.09423v3 HTML](https://arxiv.org/html/2307.09423v3); [arXiv 2305.19240 (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.19240)

**LLM students: how much teacher data has been used — primary**
- CodeHack: 1,024 teacher episodes, 1 epoch, took a 4B model from dungeon level 2.45 to 4.70. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- DAgger paper: 684 successful teacher trajectories for SFT; 5 × 512 for DAgger. SFT's benchmark score peaked then dipped as its data grew. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1)
- Agent Distillation: about 2,000 filtered trajectories. — [arXiv 2505.17612 HTML](https://arxiv.org/html/2505.17612v2)
- diff history (GPT-2, 127M): doubling data from 32M to 64M expert actions raised mean NetHack score from 1,885 ± 213 to 2,766 ± 481 (the paper says 47% in one place and 46% in another). Removing language pretraining cut mean score by 36% (1,885 → 1,203). — [arXiv 2312.07540v3 HTML](https://arxiv.org/html/2312.07540v3)

**History and memory in the context — primary**
- diff history (arXiv 2312.07540, ICML 2024): present past observations as text diffs between consecutive observations. On the same 32M-action dataset: full-text history 31 ± 5 mean score; diff history 1,885 ± 213 (median 1,081). Best history horizon: 15 past steps for diff history vs 8 for full-text (4096-token context). Diffs cut tokens per timestep several-fold in NetHack. On BabyAI-Text, full-text needed about 33% more updates to match. — [arXiv 2312.07540v3 HTML](https://arxiv.org/html/2312.07540v3)
- Adding an auxiliary "predict the next observation" objective helped the full-text agent about 10-fold (31 → 344) but hurt the diff agent (1,885 → 1,094). — [arXiv 2312.07540v3 HTML](https://arxiv.org/html/2312.07540v3)
- CodeHack prompt: 5 turns of interaction history, the 2 most recent full observations, plus inventory and a summary of the remembered map. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- BALROG: 16 past observations in history for all experiments. — [arXiv 2411.13543 HTML](https://arxiv.org/html/2411.13543v2)
- Scaling-laws paper: context lengths up to 4096 and inventory features improved cloning loss. — [arXiv 2307.09423v3 HTML](https://arxiv.org/html/2307.09423v3)

**Filtering by trajectory quality**
- All three recent distillation recipes keep only successful teacher trajectories (DAgger paper: rejection-sampled successes and drop of no-submission rollouts; Agent Distillation: wrong trajectories filtered). None reports an unfiltered arm. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1); [arXiv 2505.17612 HTML](https://arxiv.org/html/2505.17612v2) (primary)
- CodeHack's 1,024 teacher episodes are described as zero-shot teacher episodes with no filter mentioned. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076) (primary)

**Level of the action space (how much each decision covers) — primary**
- CodeHack: giving the model code-based skills instead of primitive keys nearly tripled zero-shot progression averaged over 14 models (0.69% → 1.98%), raised dungeon level 1.19 → 2.88, and cut cost per episode by 86%; under the same RL budget, skill agents gained 7.2x more dungeon levels than primitive agents. RL with primitives reached score 334.9 for Qwen-3.5-4B vs 674.5 with skills. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)

**Loops, repeated actions, copying the previous action**
- Classical finding: a clone given history can learn to repeat the expert's previous action, which looks fine offline and fails when deployed ("copycat problem"); fixes include adversarially removing previous-action information, or interactive methods like DAgger. Shown in driving and robot control, not language agents. — [Wen et al., NeurIPS 2020](https://arxiv.org/pdf/2010.14876) (second-hand, search snippet)
- Small LLMs specifically: Gemma2-2B chose the most frequent action in its context 96% of the time under high repetition; RL fine-tuning cut the frequent-action share from 70% to 35% in the low-repetition regime. — [arXiv 2504.16078 HTML](https://arxiv.org/html/2504.16078v1) (primary)
- CodeHack ends an episode after 150 steps without progress. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076) (primary)

### Inferences
- Expect diminishing returns from simply adding teacher games: cloning loss falls smoothly with data, but free-play return in NetHack has plateaued short of the expert in every study. The DAgger paper saw SFT peak then dip with more off-policy data. Data from the student's own states is the better-supported next step.
- History that repeats long stretches of near-identical text, or that shows the student its own recent actions many times, plausibly feeds the frequency-copying habit measured in 2B models. Compact, change-focused history (diffs) both shortens the prompt and was worth roughly 60x in score for a small model. The step count used in practice is 5-16 past turns.
- Since the project's student descends less than the teacher, the copycat literature suggests checking how often the student's action equals its previous action relative to the teacher's rate on the same states; that diagnostic is my suggestion, not something measured in these sources.
- Coarser actions (skills) made both imitation and RL far more efficient for a 4B model in NetHack; an offered list of named actions is already partway there.

### Gaps
- No scaling law for LLM students in NetHack (score or depth versus number of teacher games) exists in what I found; CodeHack reports one data size.
- No study of return-conditioned training or quality-filtered cloning for LLM policies in NetHack; no ablation of filtering in any of the LLM-agent distillation papers.
- No evidence found on upweighting rare, critical decisions (for example descending stairs, praying, fleeing) in LLM imitation.
- No history-length ablation with scores for LLM agents in NetHack (the diff-history paper reports only the best horizon per agent).
- The copycat problem has not been studied for fine-tuned LLM agents as far as I could find.

## 5. RL or self-improvement after imitation for LLM policies

### Takeaway
It has now worked for a 4B LLM in NetHack: PPO on LoRA adapters starting from an imitation-trained model raised Qwen-3.5-4B's mean dungeon level from 4.70 to 5.86 and score from 626 to 1,016, at a cost of under a day on 8 H100 GPUs per run. Across papers, critic-based PPO from an imitation start is what succeeds on long horizons; outcome-only methods (GRPO) were weak or unstable.

### Cited Findings

**NetHack, 4B and 8B LLMs — primary (CodeHack, arXiv 2609.31076)**
- Results at the common checkpoint (264 gradient updates), skills interface, score / BALROG progression % / dungeon level:
  - Qwen-3.5-4B: zero-shot 215.9 / 1.49 / 2.45; SFT 625.8 / 3.41 / 4.70; RL from base 674.5 / 4.36 / 5.51; RL from SFT 1,015.7 / 5.25 / 5.86.
  - Llama-3.1-8B: zero-shot 178.4 / 1.59 / 2.48; SFT 542.4 / 3.49 / 4.58; RL from base 549.5 / 3.45 / 4.85; RL from SFT 831.0 / 4.46 / 5.52.
  — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- Starting RL from the SFT model raised final progression by about 29% (Llama) and 20% (Qwen) and mean score by about 51% for both, relative to RL from the base model. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- Recipe: PPO; reward = change in in-game score summed over the primitive steps each skill executes; LoRA rank 128 / alpha 64 on both policy and value models; learning rate 2e-6; clip 0.2; GAE lambda 0.95; KL and entropy coefficients 0; 32 rollouts per trainer GPU with 16 decisions each; minibatch 256; act-only outputs; importance ratio uses sequence log-probabilities recorded at collection time. Each RL or SFT run took under one day on 8 H100s. RL results use 3 seeds (2 for one configuration), each evaluated on 64 episodes. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)
- Limits stated: one fixed RL budget; agents remain far from solving NetHack. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076)

**Other games and long-horizon tasks**
- Odysseus (arXiv 2605.00347; Qwen3-VL-8B, Super Mario Land, 100+ turn episodes): PPO with a small CNN turn-level critic and dropping of negative-advantage samples. Average progress: base 270.23 ± 5.22; RL without SFT 1,354.93 ± 13.68; SFT then RL 1,511.90 ± 8.95; SFT alone 261.77. Critic-free methods (GRPO with outcome or process rewards, Reinforce++) were unstable with limited gains. Training used "tens of millions" of interaction samples; compute cost not reported. — [arXiv 2605.00347 HTML](https://arxiv.org/html/2605.00347) (primary)
- DAgger paper's RL baseline: GRPO on the 4B student gave 11.6% vs 11.2% base on SWE-bench Verified, far below SFT (22.9%) and DAgger (27.3%). — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1) (primary)
- "NetHack is Hard to Hack" (non-LLM): PPO-style RL with an added cloning loss after imitation raised the LSTM clone's mean score from 658 to 1,204 ± 138 and the hierarchical LSTM from 931 to 1,551 ± 73; little or no significant gain for the larger transformer-LSTM clone. RL helped the lighter, underfitting models most. — [arXiv 2305.19240 (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.19240) (primary)
- Gemma2 2B/9B RL fine-tuning on self-generated reasoning (PPO-style clipped objective with KL penalty to the starting policy, 30K updates): tic-tac-toe return vs random opponent 0.15 → 0.75; vs MCTS -0.95 → 0.0. Toy-scale environments. — [arXiv 2504.16078 HTML](https://arxiv.org/html/2504.16078v1) (primary)
- TWOSOME: PPO on a LoRA adapter over LLaMA-7B reached 100% on four small household/cooking tasks. — [arXiv 2401.14151 HTML](https://arxiv.org/html/2401.14151v2) (primary)
- ZeroHero (arXiv 2611.34635, Nov 2026): sub-50M-parameter language agents pretrained on an LLM expert's successful trajectories, then PPO with a term supervising generated reasoning; claims to exceed the expert on Crafter training rollouts. — [arXiv 2611.34635](https://arxiv.org/abs/2611.34635) (abstract only; a search snippet says PPO passed 12 achievements per episode between 4M and 6M steps)
- "Learning When to Plan" (arXiv 2509.03581): SFT priming then RL on Crafter, reported as more sample-efficient than baselines. — [arXiv 2509.03581](https://arxiv.org/html/2509.03581v2) (second-hand, search snippet)
- MS-GRPO (arXiv 2508.10839): a 3B model beat a 72B baseline on FrozenLake; authors note high training variance and mixed generalisation. — [arXiv 2508.10839](https://arxiv.org/html/2508.10839v1) (second-hand, search snippet)

**Learning from the student's own best episodes (no reward model, no critic)**
- A3T / ActRe (7B Mistral, QLoRA): closed-loop self-training on successful trajectories reached 96% one-shot success on ALFWorld and 100% after 4 rounds. — [arXiv 2403.14589](https://arxiv.org/html/2403.14589v3) (second-hand, search snippet)
- ETO: learning from failures alone did not help without a cloning stage; rejection-sampling fine-tuning on own successes did help without expert trajectories. — [arXiv 2403.02502](https://arxiv.org/pdf/2403.02502) (second-hand, search snippet)
- SPEAR (Sept 2025) reuses filtered good trajectories from a replay buffer as self-imitation with gains on ALFWorld and WebShop; Agent-R (Jan 2025) reports that revised trajectories beat pure expert cloning. — [arXiv 2509.22601](https://arxiv.org/html/2509.22601v2); [arXiv 2501.11425](https://arxiv.org/html/2501.11425v2) (second-hand, search snippets)

### Inferences
- The strongest precedent for this project is CodeHack: same model size, same game, LoRA, imitation then PPO, measured in dungeon level. Imitation-then-RL beat either alone. The gain from RL on top of SFT for the 4B model was about 1.2 dungeon levels and +62% score.
- The compute is substantial (8 H100s for up to a day per run, 3 seeds). Fine-tuning on the student's own deepest games is a cheaper relative with positive results on short household tasks only; nothing shows it working in NetHack, where a single episode's outcome is very noisy (see section 6), so the filter would mostly select luck unless many episodes are used.
- Reward choice matters for the project's specific symptom: CodeHack rewarded score change, and depth still rose. No source tested a descent-based reward for LLM policies.
- Avoid critic-free outcome-only RL (GRPO) for long episodes: two independent papers found it weak or unstable there.

### Gaps
- No advantage-weighted regression or other offline RL result for LLM policies in games was found.
- CodeHack does not state whether action probabilities were restricted to valid actions, describe the value model, or report longer RL budgets.
- No evidence on RL after imitation with reason-then-act outputs for a 4B model in NetHack (CodeHack's small models were act-only).
- ZeroHero's numbers were not read in full.

## 6. Evaluation practice and how many episodes are needed

### Takeaway
Practice ranges from 5 episodes (BALROG NetHack, where standard errors are as large as the means) through 64 episodes per condition (CodeHack) to 500-1,024+ games (the imitation-learning papers); the low end cannot separate models. NetHack outcomes are heavily skewed — means are about twice medians — so papers that care report mean with standard error and median, over several training seeds.

### Cited Findings
- BALROG (arXiv 2411.13543): NetHack standard errors are computed from 5 seeds. Reported LLM-mode progression: o1-preview 1.57 ± 0.40; claude-3.5-haiku 1.16 ± 0.42; claude-3.5-sonnet 0.58 ± 0.52; gpt-4o 0.37 ± 0.37; llama-3.1-70b 0.35 ± 0.35; several models 0.00 ± 0.00. — [arXiv 2411.13543 HTML](https://arxiv.org/html/2411.13543v2) (primary)
- BALROG's progression metric: built from human games as the probability of eventually winning given the dungeon level or experience level reached; level 1 = 0%, ascension = 100%; the agent's progress is the higher of the two. Game score was rejected as not reflecting progression. — [arXiv 2411.13543 HTML](https://arxiv.org/html/2411.13543v2) (primary)
- Other BALROG environments use 10-25 seeds per task; Epoch AI's description says 5 to 25 runs per environment. — [arXiv 2411.13543 HTML](https://arxiv.org/html/2411.13543v2) (primary); [Epoch AI](https://epoch.ai/benchmarks/balrog) (second-hand)
- CodeHack: 64 evaluation episodes per setting (32 for GPT-5 because of cost); standard error across episodes; RL results as standard error over 3 training seeds each averaging 64 episodes. Fixed character (Valkyrie, human, lawful, female), 5,000-step limit, 150-step no-progress cut-off. Reports score, BALROG progression and dungeon level together. — [arXiv 2609.31076 HTML](https://arxiv.org/html/2609.31076) (primary)
- "NetHack is Hard to Hack": 1,024 withheld games per policy; 3,402 seeded games for in-depth evaluation of the top seed; 6 training seeds; mean ± standard error plus median; two-sample t-tests at alpha = 0.05. — [arXiv 2305.19240 (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.19240) (primary)
- Scaling laws paper: return averaged over at least 500 rollouts. — [arXiv 2307.09423v3 HTML](https://arxiv.org/html/2307.09423v3) (primary)
- Skew: clone mean 658 vs median 403; hierarchical 931 vs 614; AutoAscend 8,556 vs 4,918; diff-history agent 1,885 ± 213 vs median 1,081. — [arXiv 2305.19240 (ar5iv)](https://ar5iv.labs.arxiv.org/html/2305.19240); [arXiv 2312.07540v3 HTML](https://arxiv.org/html/2312.07540v3) (primary)
- The DAgger paper reports no seeds or error bars at all. — [arXiv 2605.12913 HTML](https://arxiv.org/html/2605.12913v1) (primary)
- A NeurIPS 2026 benchmark paper (Liu, Mueller, Zhang, Karten) proposes BAL_min — the smaller of a run's dungeon-depth and experience-level percentiles among human players — alongside BAL_max, and reports prior LLM results at 6.77% BAL_max / 1.84% BAL_min; the listing gives no episode counts or variance. — [NeurIPS 2026 listing](https://neurips.cc/virtual/2026/161943) (abstract only)

### Inferences
- BALROG's own table shows 5 episodes is not enough: standard errors equal the means for half the models. Sixty-four episodes is the current LLM-on-NetHack convention; the classical imitation papers used roughly 10-50x more.
- Because standard error shrinks with the square root of the episode count, halving the error bar costs four times the episodes. For comparing two student checkpoints, playing both on the same list of game seeds and comparing per-seed differences is the standard way to get more out of a fixed episode budget; none of the cited papers reports doing this, so it is my recommendation, not established practice.
- Report mean dungeon level with standard error and the median, plus the share of episodes reaching set depths (CodeHack reports, for example, the share reaching dungeon level 4), since means are dominated by a few long runs.
- Use depth or progression, not score, as the headline: BALROG and the scaling-laws paper both warn that score does not track progress.

### Gaps
- No paper found gives the per-episode standard deviation of dungeon level or progression for LLM agents, so I cannot compute a required episode count for a given effect size from published numbers.
- No power analysis for NetHack evaluation was found.
- Number of evaluation games in the diff-history paper not found (appendix cut off).
- BALROG's maximum steps per NetHack episode was not in the text I could read.
