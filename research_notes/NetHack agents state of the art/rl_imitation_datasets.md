# RL and imitation-learning (non-LLM neural) agents for NetHack, and the datasets behind them (as of December 2026)

Reading notes on reliability:
- "Primary" = read from the paper's own abstract page or full text (arXiv / ar5iv HTML). Full-text values were extracted by an automated page reader, so table cells should be spot-checked before being quoted in anything formal.
- "Second-hand" = a number one paper reports about another work, or an aggregator.
- Several key papers (Motif, SOL, the NetHack Challenge report) give their headline scores only in figures; those numbers could not be read and are listed under Gaps rather than guessed.
- Scores are NOT comparable across rows unless the setting matches. Three settings recur: (a) `NetHackChallenge-v0`, random role, full keyboard; (b) `NetHackScore-v0`, fixed Human Monk, reduced action set; (c) NLD-AA "Human Monk" subset evaluation. Human Monk scores run roughly 2x higher than random-role scores for the same method.

## 1. Best published neural agents and their results

### Takeaway
By in-game score, the best published non-LLM neural result with a readable number is about 10.6K mean score on Human Monk: a 33M-parameter LSTM behaviour-cloned from AutoAscend (Tuyls et al.) and then fine-tuned with APPO plus a kickstarting distillation loss (Wołczyk et al., ICML 2024). SOL+Motif (Meta FAIR, ICML 2026) claims "a new state of the art on NetHackScore" among pure-RL methods after 30 billion steps, but its scores are only in figures and it does not compare against the imitation-based 10.6K, so which is higher is unverified. No neural agent has ascended or come near it; the hand-coded AutoAscend bot (mean about 8.5K-10K random role, about 17K Human Monk) remains the reference that neural agents imitate.

### Cited Findings

NLE baselines (Küttler et al., NeurIPS 2020), primary:
- IMPALA and IMPALA+RND, 1 billion environment steps, five runs. Mean score on the score task: Monk 748 / 780 (IMPALA / +RND), Valkyrie 573 / 647, Wizard 314 / 352, Tourist 11 / 219. — [NLE paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2006.13760)
- Average dungeon level reached on the score task: Monk 5.4 / 5.4, Valkyrie 4.8 / 5.0, Wizard 3.5 / 3.5, Tourist 1.1 / 2.6. Deepest single descents reported: level 11 (Monk, score 4,260) and level 12 (Valkyrie, score 2,176). — [NLE paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2006.13760)
- Oracle task: no agent found the Oracle except one lucky Valkyrie episode. Staircase success: Monk 77.26% / 90.84%, Valkyrie 74.62% / 90.96%. — [NLE paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2006.13760)

NeurIPS 2021 NetHack Challenge (Hambro et al., 2022), primary:
- 483 entrants, 631 submissions over 144 days; test phase 4,096 episodes per submission. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889)
- The winning agent's median score was about 5,300, described as "just above a Beginner score". All top-three overall entries were symbolic; AutoAscend was among them. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889)
- The best symbolic bot's median was nearly three times the best neural bot's. The winning "neural" entry, RAPH, was a hybrid that made heavy use of symbolic methods. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889); the later HiHack abstract instead says symbolic agents beat neural ones "by over four times in median game score" — [HiHack abstract](https://arxiv.org/abs/2305.19240). The two figures conflict; the 4x figure probably excludes the hybrid RAPH (my reading, not stated).
- Neural entries improved the median nearly fivefold over the NeurIPS 2020 IMPALA baseline. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889)
- About 1 in 20 of the winning agent's Valkyrie runs scored above 30,000 and reached dungeon level 10 and experience level 10. No agent came close to winning. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Sample Factory (APPO) open baseline: mean score about 700 versus about 400 for the TorchBeast (IMPALA) baseline. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889)

Dungeons and Data / NLD (Hambro et al., NeurIPS 2022), primary. Mean episode return over 10 seeds:

| Method | NLD-AA, random role | NLD-AA, Human Monk | NLD-NAO |
|---|---|---|---|
| CQL (offline) | 33 ± 70 | 56 ± 89 | – |
| IQL (offline) | 160 ± 70 | 201 ± 84 | – |
| BC from observations | 554 ± 142 | 1058 ± 503 | 5.4 ± 2.7 |
| Kickstarting + BC(O) | 962 ± 158 | 2090 ± 388 | 245 ± 125 |
| APPO + BC(O) | 1282 ± 275 | 2809 ± 324 | 884 ± 117 |
| APPO (online only) | 868 ± 200 | 2046 ± 360 | – |
| Dataset average | 10,105 | 17,274 | 127,356 |

— [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)

NetHack is Hard to Hack / HiHack (Piterbarg, Pinto, Fergus, NeurIPS 2023), primary. `NetHackChallenge`-style random role:
- AutoAscend itself in their evaluation: mean score 8,556 ± 187, median 4,918, mean turns 19,586. — [HiHack paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2305.19240)
- Pure BC: flat LSTM mean 658 / median 403; hierarchical LSTM 931 / 614; flat Transformer-LSTM 1,318 / 914; hierarchical Transformer-LSTM 1,151 / 731. — [HiHack paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2305.19240)
- APPO + BC: flat LSTM 1,204 / 779; hierarchical LSTM 1,551 / 972 (best); flat Transformer-LSTM 1,326 / 887; hierarchical Transformer-LSTM 1,346 / 894. — [HiHack paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2305.19240)
- Abstract claim: surpasses previous fully neural policies by 127% offline and 25% online on median score; "mere scaling is insufficient" to close the gap to symbolic bots or top humans. — [HiHack abstract](https://arxiv.org/abs/2305.19240)
- Mean maximum dungeon level for the neural policies was 1.07-1.36. The same extracted table lists AutoAscend at 3.10 ± 0.04; I did not cross-check that cell and it looks low for AutoAscend, so treat it as unverified. — [HiHack paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2305.19240)

Scaling Laws for Imitation Learning in Single-Agent Games (Tuyls et al., TMLR 2024), primary:
- BC models from 200k to 200M parameters, trained on NLD-AA (about 3B samples) extended to about 55B samples (NLD-AA-L) with extra AutoAscend rollouts. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- Scaling law: BC loss and mean return follow power laws in compute (FLOPs), and loss and return are strongly correlated. Fitted NetHack exponents (optimal parameters ∝ FLOPs^α, optimal samples ∝ FLOPs^β): BC loss α = 0.61, β = 0.39; BC return α = 0.51, β = 0.49 (isoFLOP method). — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- Forecast-then-train: loss-optimal model at 40B samples was 138M parameters; return-optimal models were 32M parameters (40B samples) and 45M parameters (55B samples); training took about 5 and 6.5 days. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- Headline score: Scaled-BC reaches 7,784 on Human Monk, against 4,504 for diff History LM, 1,974 for BC (Transformer) and 1,058 for BC (CDGPT5); the paper claims at least 1.5x (abstract) / 1.7x (body) over prior neural agents in all settings. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423); [abstract](https://arxiv.org/abs/2307.09423)
- The authors state return "will plateau well before expert performance" in NetHack; the expert (AutoAscend Human Monk dataset average) is 17,274. Longer context (up to 4096) and inventory features improved loss, suggesting hidden expert state limits BC. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- RL extrapolation: reaching average human score (127k) with pure RL was forecast to need on the order of billions of parameters and about a trillion or more samples (4.4B / 13.2T isoFLOP; 67B / 0.93T parametric; column meaning inferred by the extractor). — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- Conflict: the diff-history paper cites the Tuyls XL-LSTM (115B actions) at 2,740 — [diff History, ar5iv](https://ar5iv.labs.arxiv.org/html/2312.07540); and the forgetting paper describes the same pretrained model as scoring "over 5K" — [Forgetting paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2402.02868). The spread (2,740 / ~5K / 7,784) most plausibly reflects different settings and paper versions (random role vs Human Monk; 30M vs later model), but I did not verify that.

diff History for Neural Language Agents (Piterbarg, Pinto, Fergus, ICML 2024), primary. Language-model policy, included because it is trained by imitation rather than prompted:
- GPT-2 small (about 127M parameters) fine-tuned on LangHack: mean 1,885 ± 213, median 1,081; on LangHack-2x: mean 2,766 ± 481, median 1,802. Without diff history (full-text) the same model scores 31-344. — [diff History, ar5iv](https://ar5iv.labs.arxiv.org/html/2312.07540)
- Claimed to match the prior neural state of the art while using about 1800x fewer labelled samples. — [diff History, ar5iv](https://ar5iv.labs.arxiv.org/html/2312.07540)
- Second-hand: Tuyls et al. list diff History LM at 4,504 on Human Monk. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)

Fine-tuning RL models is secretly a forgetting mitigation problem (Wołczyk et al., ICML 2024), primary:
- Fine-tuning the Tuyls et al. BC model with APPO plus knowledge retention raised the neural state of the art "from 5K to over 10K points in the Human Monk scenario". — [abstract](https://arxiv.org/abs/2402.02868)
- Second-hand exact value: Tuyls et al.'s comparison table lists "BC + Fine-tuning + KS" at 10,588. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)

Motif (Klissarov et al., ICLR 2024), primary:
- Intrinsic reward distilled from Llama 2 70B preferences over 5 × 10^5 pairs of game-message captions (drawn from about 10^7 observations collected from CDGPT5 agents); the policy itself is a standard RL network (CDGPT5 / Sample Factory), not an LLM. — [Motif, ar5iv](https://ar5iv.labs.arxiv.org/html/2310.00166)
- An agent trained only on Motif's intrinsic reward gets a higher game score than one trained on the score itself; combining both is better still. Oracle task: about 30% success with combined reward (but the intrinsic-only "success" came from hallucination misidentifying a monster as the Oracle). Staircase to levels 3-4: extrinsic-only and RND baselines have zero success. — [Motif, ar5iv](https://ar5iv.labs.arxiv.org/html/2310.00166)

MaestroMotif (Klissarov et al., ICLR 2025), primary. LLM writes skill rewards and code policies over skills; low-level skills are RL networks:
- Zero-shot success: Gnomish Mines 46% ± 1.7 (Motif 9%, score-RL 3.2%, LLM policy 0.1%); Delphi/Oracle 29% ± 1.2 (Motif 2%); Minetown 7.2% ± 0.5 (all baselines 0%). Uses Llama 3.1 70B for preferences and Llama 3.1 405B for code. — [MaestroMotif, arXiv HTML](https://arxiv.org/html/2412.08542v1)
- It is evaluated on milestone tasks, not on NetHackScore; no score is reported in the text read. — [MaestroMotif, arXiv HTML](https://arxiv.org/html/2412.08542v1)

SOL, Scalable Option Learning (Henaff, Fujimoto, Matthews, Rabbat; Meta FAIR; ICML 2026), primary:
- Hierarchical policy-gradient method with two options on NetHack (Score and Health), option lengths up to 128 steps; about 35x-580x faster than other hierarchical methods and 86% of flat-agent throughput. — [SOL, arXiv HTML v2](https://arxiv.org/html/2509.00338v2)
- Trained 30 billion steps (about 14 days on one V100 GPU and 48 CPUs), Monk, 5 seeds; performance "still appears to be increasing after 30 billion steps". Flat APPO and SOL-HiPPO plateau at similar, lower scores. — [SOL, arXiv HTML v2](https://arxiv.org/html/2509.00338v2)
- "SOL+Motif significantly improves on Motif and sets a new state of the art on NetHackScore"; the paper names Motif as the previous state of the art. Ranger and Archaeologist scores are "significantly lower than the Monk". — [SOL, arXiv HTML v2](https://arxiv.org/html/2509.00338v2)
- Code is public (SOL-specific parts CC-BY-NC, Sample Factory parts MIT); no trained checkpoints are mentioned. — [SOL GitHub](https://github.com/facebookresearch/sol)

2026 context:
- "Revisiting the NetHack Learning Environment" (ICLR 2026 blog track) says no approach — RL, large pretrained models, symbolic, imitation or hybrid — "has achieved significant progress towards completing the game"; its own PPO changes (menu/inventory observations, word-level tokenizer) give only a "modest improvement". — [ICLR blogposts 2026](https://iclr-blogposts.github.io/2026/blog/2026/revisiting-the-nle/)
- NetHack+ (Liu, Zhang, Karten; arXiv 3 Dec 2026) states LLM-agent methods "remain weaker in benchmark play than" AutoAscend, and notes the limited quality of AutoAscend-generated data. — [NetHack+, arXiv HTML](https://arxiv.org/html/2612.06161v1)
- Second-hand and outside this note's non-LLM scope, but relevant to "what is SOTA": NetHack+ cites a blog post (kenforthewin.github.io, 21 Sep 2026) claiming GPT-6 Astra ascended one supervised game using an agent-built harness. I did not read the blog itself. — [NetHack+, arXiv HTML](https://arxiv.org/html/2612.06161v1)

### Inferences
- Ranking by Human Monk score, with readable numbers only: BC + fine-tune + kickstarting 10,588 > Scaled-BC 7,784 > diff History LM 4,504 > APPO+BC (NLD) 2,809 > APPO 2,046 > IMPALA 748. All remain below the AutoAscend Human Monk average of 17,274.
- Score and progress diverge. HiHack's neural policies averaged a maximum dungeon level of about 1.1-1.4 despite scores above 1,000, and Motif's paper shows score-trained agents descend greedily while Motif agents stay shallow and fight. A project judged on milestones (Mines, Oracle, Sokoban, depth) should look to MaestroMotif-style results, where the best published rate is 29% for reaching the Oracle; a project judged on score should look at the BC+fine-tune line.
- Every strong imitation result is cloned from AutoAscend, so AutoAscend's own level (median about 5K, no ascensions) is the effective ceiling of that line unless RL fine-tuning or better demonstrations lift it.
- No non-LLM neural paper found in 2025-2026 reports a score above the 2024 figure of about 10.6K in readable text; SOL+Motif might, but that is unverified.

### Gaps
- Numeric final scores for Motif, SOL and SOL+Motif: only in figures; not readable by my tools. The papers' PDFs would need to be read by eye.
- NetHack Challenge leaderboard table (per-team median scores, including RAPH's and Kakao Brain's): figure only.
- MaestroMotif composite-task table and training-step budget: in the unread tail of the page.
- I found no "sequential Monte Carlo" NetHack paper and did not search for it specifically; absence is not established.
- Median score and depth for the 10.6K fine-tuned agent, and for Scaled-BC, were not found in text (the forgetting paper says depth and gold improve but gives the values in an appendix figure).

## 2. Does RL fine-tuning after imitation help, and what stops forgetting?

### Takeaway
Yes, but only if forgetting is controlled: naive APPO fine-tuning of a behaviour-cloned NetHack policy degrades it, while adding a distillation loss toward the pretrained policy (kickstarting) roughly doubled the score from about 5K to over 10K on Human Monk. Kickstarting worked best, a behavioural-cloning auxiliary loss on expert data second, and EWC failed.

### Cited Findings
- Abstract: fine-tuning fails because the agent forgets pretrained capabilities in states the early fine-tuning phase does not visit; "standard knowledge retention techniques mitigate the problem"; NetHack Human Monk improves "from 5K to over 10K points". — [Forgetting paper abstract](https://arxiv.org/abs/2402.02868)
- Pretrained model: the Tuyls et al. LSTM scaled from 6M to 33M parameters, BC-trained on over 115B AutoAscend transitions. — [Forgetting paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2402.02868)
- Ranking of methods: kickstarting (KS) best, BC auxiliary loss second, both above the previous state of the art; EWC performed poorly and deteriorated; vanilla fine-tuning also deteriorated. — [Forgetting paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2402.02868)
- Recipe details: APPO; critic head pre-trained for 500M steps with the rest frozen; encoders frozen; entropy bonus off when using retention; KS loss weight 0.5 with decay 0.99998 per train step, computed on the online policy's own states; BC loss weight 2.0 with no decay on AutoAscend trajectories; EWC coefficient 2·10^6. About 500M environment steps per 24 hours on an A100. — [Forgetting paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2402.02868)
- Why KS wins on NetHack: the authors attribute it to the "imperfect cloning gap" — preventing forgetting on the states the online policy actually visits is sufficient. The pretrained policy rarely leaves dungeon level 1, whereas the fine-tuned KS agent's level visitation is closer to AutoAscend's. — [Forgetting paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2402.02868)
- Earlier evidence in the same direction: APPO + BC(O) beat both pure APPO and pure BC on NLD-AA (1,282 vs 868 vs 554 random role; 2,809 vs 2,046 vs 1,058 Human Monk). — [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)
- HiHack: adding APPO to BC raised the hierarchical LSTM from mean 931 to 1,551, but gave almost no gain to the larger Transformer-LSTM (1,318 to 1,326 flat). — [HiHack paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2305.19240)

### Inferences
- The gain from RL fine-tuning is real but method-dependent: about 1.4x-2.7x in the NLD and HiHack LSTM settings and about 2x in the forgetting paper, with near-zero gain for one transformer variant.
- The working recipe is a regulariser toward the pretrained policy evaluated on the learner's own states, with a warmed-up critic. This transfers conceptually to fine-tuning any pretrained policy (including a language model) with RL, though that transfer is my extrapolation, not something these papers tested.

### Gaps
- Exact scores for vanilla fine-tuning and EWC in the forgetting paper are in a figure only.
- Total fine-tuning step count behind the 10K result was not stated in the text read.
- No 2025-2026 follow-up on forgetting in NetHack was found.

## 3. Datasets

### Takeaway
There is one large human dataset, NLD-NAO (about 1.5M games, about 10B frames from nethack.alt.org, 2009-2020), and it contains screen states only: no keypresses and no rewards. Every public dataset with actions is generated by the AutoAscend bot (NLD-AA, HiHack, LangHack, Katakomba). I found no public dataset of human games with keypresses and no public dataset of LLM-played NetHack games with reasoning text.

### Cited Findings

| Dataset | Source of play | Size | Actions? | Format | Licence | Where |
|---|---|---|---|---|---|---|
| NLD-NAO | Humans on nethack.alt.org, 2009-2020 | 1,511,228 games; 9,858,127,896 transitions; 48,454 players; 229 GB compressed (38 TB uncompressed) | No — state only, no keypresses, no scores per step | ttyrec.bz2 plus xlogfile metadata (26 fields: role, race, score, death cause, max depth…) | NetHack General Public License | `dl.fbaipublicfiles.com/nld/nld-nao/…zip`; loader in NLE |
| NLD-AA | AutoAscend bot on NetHackChallenge-v0 | 109,545 games; 3,481,605,009 transitions; 96.7 GB compressed (13.4 TB) | Yes — state, action, score | ttyrec3.bz2 | NetHack GPL | `dl.fbaipublicfiles.com/nld/nld-aa/…zip` |
| NLD-AA-L | AutoAscend, extended by Tuyls et al. | about 55B samples | Yes | as NLD-AA | not found | release status not confirmed |
| HiHack | AutoAscend, NLE v0.9.0 | 109,907 games; 3,244,729,367 transitions | Yes, plus 13 hierarchical strategy labels per step | extended ttyrec | not found | via paper's project/code |
| LangHack / LangHack-2x | AutoAscend over 10,000 seeds | 500,000 / 1M chunks of 64 steps (32M / 64M actions); about 4.23B / 8.46B tokens in diff-history text | Yes | full symbolic state rendered as text | not stated | diffhistory.github.io |
| Katakomba | Repacked AutoAscend data | 38 datasets by role/race/alignment; 13.4M-33.7M transitions each; 0.8-2.5 GB compressed each (51.5-129.9 GB uncompressed) | Yes, plus rewards and dones | HDF5 (tty_chars, tty_colors, tty_cursor) | NetHack GPL (per NeurIPS supplement) | Hugging Face `Howuhh/katakomba`, auto-download |

Sources per row:
- NLD-NAO and NLD-AA figures, format, licence, hosting. — [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)
- "Our human dataset NLD-NAO doesn't contain any actions or rewards, so it cannot directly be used for imitation learning or offline RL" (Appendix K). Usernames are pseudonymised/de-identified. — [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)
- Keypresses and score are available only in ttyrec3 files, i.e. NLD-AA (second-hand via search summary of the paper). — [Dungeons and Data, NeurIPS PDF](https://proceedings.neurips.cc/paper_files/paper/2022/file/9d9258fd703057246cb341e615426e2d-Paper-Datasets_and_Benchmarks.pdf)
- Learning from NLD-NAO without actions is weak: BC-from-observations scores 5.4; APPO + BC(O) reaches 884, below the 1,282 obtained with NLD-AA. — [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)
- NLD-AA-L size. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- HiHack figures and comparison with NLD-AA (HiHack mean score 8,166, median 5,147; NLD-AA mean 10,105, median 5,422; median game about 20,000 turns). — [HiHack paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2305.19240)
- LangHack figures and release site. — [diff History, ar5iv](https://ar5iv.labs.arxiv.org/html/2312.07540)
- Katakomba dataset counts, sizes, format, hosting. — [Katakomba GitHub](https://github.com/corl-team/katakomba); licence statement from the NeurIPS 2023 supplement (via search summary). — [Katakomba NeurIPS page](https://proceedings.neurips.cc/paper_files/paper/2023/hash/a5f596699d8d4637532f955c7f2860f4-Abstract.html)
- Motif's annotation data: 5 × 10^5 LLM-labelled caption pairs from about 10^7 observations of CDGPT5 agent play. These are message captions with preference labels, not trajectories with reasoning. — [Motif, ar5iv](https://ar5iv.labs.arxiv.org/html/2310.00166)
- NetHack+ (Dec 2026) releases an engine and harness code (`github.com/liujonathan24/NetHack-hub`) but describes no trajectory dataset; it says its search agent "could" later generate data for imitation learning (future work). It adds save/restore of game state, 17 difficulty settings, and 2.1x NLE throughput at 64 games per thread. — [NetHack+, arXiv abstract](https://arxiv.org/abs/2612.06161); [NetHack+, arXiv HTML](https://arxiv.org/html/2612.06161v1)
- A community loader over NLD-NAO for continual-learning prediction exists (`ejmejm/nethack-prediction-benchmark`); it adds no actions. — [GitHub](https://github.com/ejmejm/nethack-prediction-benchmark)

### Inferences
- For "human play at turn level": NLD-NAO gives every rendered frame of 1.5M human games but not what key was pressed. Actions would have to be inferred (an inverse-dynamics model trained on NLD-AA, where both frames and keys exist). I found no released NLD-NAO action labels of that kind.
- Raw ttyrec files on nethack.alt.org are output-only terminal recordings, which is why NLD-NAO lacks keys; a human-with-keypresses dataset would need new recording (for example NLE's ttyrec3 format, which stores inputs). This is an inference from the format description, not a statement in a source.
- All action-labelled data shares one teacher (AutoAscend), so it carries that bot's limits: median score about 5K, no ascensions.

### Gaps
- No dataset of human games with keypresses was found. I searched generally and did not exhaust Hugging Face or other servers (e.g. Hardfought), so absence is likely but not proven.
- No dataset of LLM-played NetHack games with reasoning text was found (BALROG and NetHack+ publish code and leaderboards; no released trajectories surfaced). Not exhaustively checked on Hugging Face.
- "CodeHack": nothing found under that name; NetHack+ does not mention it.
- Licences for HiHack and LangHack, HiHack's exact download URL and on-disk size, and whether NLD-AA-L was released: not found.
- Katakomba's GitHub LICENSE type was not readable; the NetHack GPL statement is from the supplement via a search summary.

## 4. Human baselines

### Takeaway
Typical human play on the public server is short and shallow — median score 836 and median 3,766 turns in NLD-NAO — while the mean (127K) is dominated by a small share of winning games worth millions of points. Reported ascension rates are about 1.5-1.8% of games in the NLD-NAO data; AutoAscend's median of about 5K beats the median human game but is orders of magnitude below a typical ascension.

### Cited Findings
- NLD-NAO: mean episode score 127,218; median episode score 836; median game length 3,766 turns (1,724 recorded transitions). — [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)
- Ascension rate 1.46% (NLD Table 5, as extracted), with about 22,000 ascensions cited in the text. — [Dungeons and Data, ar5iv](https://ar5iv.labs.arxiv.org/html/2211.00539)
- NetHack+ reports that across 46,796 NAO games from NLD, "only 1.8% end in an ascension"; median human BAL_min is 2.12% and mean 5.41 ± 0.06. BAL_min is the smaller of two human-derived ascension-probability estimates, one from maximum dungeon level and one from experience level. — [NetHack+, arXiv HTML](https://arxiv.org/html/2612.06161v1)
- Conflicting, unverified: a search snippet of nethackscoreboard.org gives about 9.15M vanilla attempts and about 40,900 ascensions, roughly 0.44%, across multiple servers. I did not open the page. — [nethackscoreboard.org](https://nethackscoreboard.org/combodifficulty.all.html)
- Score landmarks used in papers: "Beginner" is under 2,000 points (NetHack Wiki, as cited); the minimum score needed to ascend is 12,200; the average of 20,000 sampled ascending human runs is about 6.98 million. — [Challenge report, ar5iv](https://ar5iv.labs.arxiv.org/html/2203.11889)
- "Average human performance" of about 127k is the comparison figure used by Tuyls et al.; AutoAscend is described there as scoring about 10k. — [Scaling laws, ar5iv](https://ar5iv.labs.arxiv.org/html/2307.09423)
- Expert streaks: the longest human ascension streak on NAO for NetHack 3.6.x was 61 as of October 2020; NAO hosts over five million human games. — [NLE paper, ar5iv](https://ar5iv.labs.arxiv.org/html/2006.13760)
- LLM reference points on the human-derived progression scale (out of scope for neural agents, useful for calibration): best single-life BALROG entry BAL_min 4.03% / BAL_max 13.24% under fog-of-war; checkpoint-search agent 6.0% / 30.9%, described as the first to exceed mean and median human BAL_min. — [NetHack+, arXiv HTML](https://arxiv.org/html/2612.06161v1); [NeurIPS 2026 page](https://neurips.cc/virtual/2026/161943)

### Inferences
- The three ascension rates (1.46%, 1.8%, 0.44%) differ because of different game populations and filters (all NLD-NAO games; a 46.8k-game subset; all servers and years). A defensible statement is "roughly 0.5-2% of human public-server games end in ascension".
- Mean human score is a poor target for agents: the 127K mean versus the 836 median shows it is driven by rare wins. Median score, depth and milestone rates are more informative.

### Gaps
- Median maximum dungeon depth and experience level for human games: not found in the text read (NLD Table 5 could not be extracted in full).
- No paper found reports an AutoAscend or neural-agent score on the BAL progression scale, so neural agents and LLM agents cannot be compared on one metric from published numbers.
