# Hand-coded bots still set NetHack's benchmark

AutoAscend is a hand-coded Python bot that won the NeurIPS 2021 NetHack Challenge with a median score of about 5,300; it has never ascended, and its built-in plan stops at the Gnomish Mines. Five years on it is still the reference that neural agents imitate and fail to match: the best neural clone with a readable number scores about 10,600 on the easiest role, against 17,274 for the bot on the same role. LLM agents under benchmark conditions (one life, fixed harness, no spoilers) do worse on depth, with the deepest published runs around dungeon level 10 and a top leaderboard progression of 13.2%. The one claimed LLM ascension, GPT-6 Astra in September 2026, was a supervised, spoiler-assisted, multi-day campaign on its third attempt. Against that record, this project's best Opus game (about 339,000 points, bottom of Gehennom) is deeper than every published benchmark-style result and second only to the Astra campaign, though it is a best game, not a mean over seeds. The teacher and the skills harness are therefore at or beyond the published state of the art. The student is not yet shown to be: the closest precedent fine-tunes a 4B Qwen on teacher games, has it emit the action only, then adds reinforcement learning, and reports 5.25% progression. The highest-value changes are to measure the student in that paper's terms, put the action before the reasoning, restrict output to the offered actions, and have Opus label states the student itself reaches.

Most paper numbers below were extracted through a fetch-and-summarise tool, not read from the PDFs by eye. Individual table cells should be spot-checked before they carry a decision or appear in anything formal.

## AutoAscend won by farming the early game and never got past the Mines

AutoAscend is roughly **12,000 lines of pure Python** by Maciej and Michał Sypetkowski, MIT-licensed, last committed in March 2022, and pinned to NLE v0.7.3 on NetHack 3.6.6 ([AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)). It took first place in the overall, symbolic and independent tracks of the 2021 challenge ([challenge site report](https://nethackchallenge.com/report.html)). The design is a priority-ordered tree of interruptible "strategies" (emergency healing, combat, eating, exploration, Sokoban and so on) running over a parsed model of the game state that includes other levels, inventory and bag contents ([challenge report](https://ar5iv.labs.arxiv.org/html/2203.11889)). Combat is a hand-written scoring function over 34 simplified actions.

Its long-term plan is short. The milestone list in the code runs: stay on dungeon level 1 until experience level 8, find the Gnomish Mines, find Minetown, find and solve Sokoban, find Mines' End, then "go down". That last step is marked TODO with a condition that never fires ([global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)). The file has **no logic for the Quest, Medusa, the Castle, Gehennom or the Amulet**. Because the challenge dealt a random role each game, role-specific logic is thin. This is an early-game specialist tuned to the challenge's ranking rule (ascensions, then median score), not an attempt to win the game.

The results match the design. The winning median was about 5,300 over 4,096 test episodes, which the organisers call only just above a "Beginner" score, and **no agent ascended in over half a million evaluation games** ([challenge report](https://ar5iv.labs.arxiv.org/html/2203.11889); [challenge site report](https://nethackchallenge.com/report.html)). Later reruns agree:

| Rerun | Games | Mean score | Median score | Depth |
|---|---|---|---|---|
| NLD-AA, random role | 109,545 | 10,105 | 5,422 | not reported here |
| HiHack evaluation, random role | not stated | 8,556 ± 187 | 4,918 | mean 3.10 |
| NetPlay, Valkyrie only | 100 | 11,342 | not reported | mean 4.01 |

Sources: [Dungeons and Data](https://arxiv.org/html/2211.00539v3), [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240), [NetPlay](https://ar5iv.labs.arxiv.org/html/2403.00690). The researchers flagged the HiHack depth cell as unverified, and the NetPlay table's experience-level figure as odd.

In the 109,545 NLD-AA games the bot finished Sokoban in 0.17% of episodes and recorded no Medusa, Gehennom or Amulet achievements at all ([Dungeons and Data](https://arxiv.org/html/2211.00539v3)). About one in twenty of its Valkyrie games in the challenge scored above 30,000 or reached dungeon level 10 or experience level 10 ([challenge report](https://ar5iv.labs.arxiv.org/html/2203.11889)). No source reports AutoAscend's BALROG progression, so symbolic bots and LLM agents cannot be compared on one metric from published numbers.

The challenge as a whole went to symbolic bots. They took the top three overall places, and the best beat the best neural entry by almost 3x on median score ([challenge report](https://ar5iv.labs.arxiv.org/html/2203.11889)). A later abstract says "over four times" ([HiHack abstract](https://arxiv.org/abs/2305.19240)); the two figures conflict and the reason was not verified. Even the neural-track winner, RAPH, was a hybrid with hard-coded skills.

The only hand-coded bot documented as ascending is BotHack, a Clojure bot that won on a public server on 25 January 2015 and again as Samurai and Knight that June ([BotHack repo](https://github.com/krajj7/BotHack); [NetHack wiki](https://nethackwiki.com/wiki/Bot)). It played 2015-era servers, which the researchers infer were NetHack 3.4.3, and second-hand accounts say it leaned on pudding farming. It is GPL-2.0, archived, and drives the game through a terminal, so it is a design reference, not a library for an NLE project. Earlier bots reached the late game without winning: Saiph's high score was 645,039 with Medusa killed, and TAEB's was 417,613 ([TAEB bot list](https://taeb.github.io/bots.html)). The challenge organisers state that, to their knowledge, no bot had ascended on 3.6.6 ([challenge report](https://ar5iv.labs.arxiv.org/html/2203.11889)).

## Neural clones plateau below the bot, and every action dataset has one teacher

AutoAscend's main afterlife is as a data generator, and imitation of it stalls well short of it. Plain behaviour cloning on 3.5 billion transitions reaches a mean return of 554 against the bot's 10,105; adding online RL lifts that to 1,282 ([Dungeons and Data](https://ar5iv.labs.arxiv.org/html/2211.00539)). HiHack's best model reaches a mean of 1,551 and concludes that scaling data and model size alone will not close the gap ([NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)). Tuyls et al. scale cloning to 55 billion samples and reach **7,784 on Human Monk**, while stating that return "will plateau well before expert performance" ([Scaling laws](https://ar5iv.labs.arxiv.org/html/2307.09423)).

The best readable neural number comes from RL on top of that clone. Wołczyk et al. fine-tune it with APPO plus a "kickstarting" loss, which penalises drift from the pretrained policy on the states the learner visits. They report a move "from 5K to over 10K" on Human Monk ([Forgetting paper](https://arxiv.org/abs/2402.02868)); a later table gives the value as **10,588**, second-hand ([Scaling laws](https://ar5iv.labs.arxiv.org/html/2307.09423)). Naive fine-tuning degraded the policy, and elastic weight consolidation, a standard anti-forgetting penalty, failed. Meta's SOL+Motif claims a new state of the art on NetHackScore among pure-RL methods after 30 billion steps, but its scores are only in figures, so whether it exceeds 10,588 is unverified ([SOL](https://arxiv.org/html/2509.00338v2)).

Score and progress diverge in this line of work. HiHack's neural policies averaged a maximum dungeon level of 1.07 to 1.36 despite four-figure scores. On milestones, the best published neural rates are MaestroMotif's 46% for reaching the Gnomish Mines, 29% for the Oracle and 7.2% for Minetown ([MaestroMotif](https://arxiv.org/html/2412.08542v1)).

### Human games exist at frame level, but without keypresses

One large human dataset exists. NLD-NAO holds **1,511,228 games and about 9.9 billion frames** from nethack.alt.org between 2009 and 2020 ([Dungeons and Data](https://ar5iv.labs.arxiv.org/html/2211.00539)). It records every rendered screen, so it is turn-level in observations, but it contains no keypresses and no per-step rewards. Its authors state it "cannot directly be used for imitation learning or offline RL". Learning from it without actions is weak: a mean return of 5.4 for cloning from observations alone.

Every public dataset with actions was generated by AutoAscend:

| Dataset | Play | Size | Actions |
|---|---|---|---|
| NLD-NAO | Humans, 2009 to 2020 | 1.5M games, 229 GB compressed | No |
| NLD-AA | AutoAscend | 109,545 games, 96.7 GB compressed | Yes, keypresses |
| HiHack | AutoAscend | 109,907 games | Yes, plus a strategy label per step |
| LangHack | AutoAscend, rendered as text | 32M or 64M actions | Yes |
| Katakomba | AutoAscend, repacked by role | 38 datasets on Hugging Face | Yes |

Sources: [Dungeons and Data](https://ar5iv.labs.arxiv.org/html/2211.00539), [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240), [diff History](https://ar5iv.labs.arxiv.org/html/2312.07540), [Katakomba](https://github.com/corl-team/katakomba).

The researchers found no public dataset of human games with keypresses and no public dataset of LLM-played games with reasoning text. The search was not exhaustive (Hugging Face and the Hardfought server were not combed), so absence is likely but not proven.

Human baselines give the scale. The median NLD-NAO game scores 836 and the mean is 127,218, pulled up by rare wins worth millions ([Dungeons and Data](https://ar5iv.labs.arxiv.org/html/2211.00539)). Reported ascension rates range from about 0.44% (an unopened scoreboard snippet) to 1.8% depending on the population, so "roughly 0.5 to 2% of public-server games" is the defensible statement.

## LLM agents stall near dungeon level 10 under benchmark rules

The standard metric is BALROG progression. It is a lookup table built from human games: for each dungeon level and each experience level, the probability that a human who got that far went on to ascend. The agent's score is the larger of the two values ([BALROG paper](https://arxiv.org/html/2411.13543v1)). The exact table is in the BALROG repo ([achievements.json](https://raw.githubusercontent.com/balrog-ai/BALROG/main/balrog/environments/nle/achievements.json)). Dungeon level 5 is worth 2.65%, level 10 is 12.56%, level 30 is 69.1% and level 50 is 80.7%, so the scale is flat past the Castle. NetHack+ renames this BAL_max and adds BAL_min, the smaller of the two values, because BAL_max rewards diving without levelling ([NetHack+](https://arxiv.org/html/2612.06161v1)). Humans average 8.05% BAL_max and 5.41% BAL_min across 46,796 games.

The leaderboard top entry as of 24 December 2026 is **GPT-6-Astra-Max at 13.2 ± 2.7%**, with Claude-Opus-5-Max second at 7.3 ± 1.6% ([balrogai.com](https://balrogai.com)). Neither September 2026 entry carries the "Checked" tag that marks reproduction by the BALROG team. BALROG's harness is deliberately thin: primitive commands, a 16-observation history, no skills and no notes. Later work treats that as the main reason scores are low.

Skills are the best-measured lever. CodeHack is the name these notes use for the September 2026 paper "Up and Down the Abstraction Ladder" (one research pass could not find anything under the name "CodeHack"). It gives models 78 hand-written code skills and finds that, across 14 models, skills versus raw keys nearly triples progression (**0.69% to 1.98%**) and cuts cost per episode by 86% ([CodeHack](https://arxiv.org/html/2609.31076v1)). Its setting matches this project's character exactly: human lawful female Valkyrie on NLE, 5,000-step episodes, 64 episodes per condition. Its best model, GPT-5, reaches 4.64% progression and a mean dungeon level of 5.73. NetHack+ confirms the direction with eight skills and full history, raising median BAL_max 2.3x to 5.2x over the BALROG harness, but BAL_min by only 1.1x to 1.4x ([NetHack+](https://arxiv.org/html/2612.06161v1)).

Other harness changes move little at this depth. Sending the map every turn, structured maps, learned memory and a wiki each shift single-life scores slightly, mostly towards caution. What moves them a lot is search over saved checkpoints. NetHack+'s checkpoint-search agent reaches dungeon level 26 at most with 100 restores, which is save-scumming by NetHack convention ([NetHack+](https://arxiv.org/html/2612.06161v1)). Without restores, the deepest single-life runs are dungeon level 10 for GPT-5.2 in the glyphbox harness ([glyphbox post](https://kenforthewin.github.io/blog/posts/nethack-agent)) and a mean of about 8 for NetHack+.

The one ascension sits outside these rules. A GPT-6 Astra coding-agent session ascended a dwarven Valkyrie on the public Hardfought server on 21 September 2026 with 1,766,446 points, on its third run ([Astra post](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)). It played NetHack 3.6.7 through a terminal, wrote its own harness, had spoilers and web access, and a human started, stopped and resumed sessions over twelve days. The author states it is one win, not a benchmark result, and that the contributions of model, tools and reference access cannot be separated. No independent audit of the recordings was found. Its first run died deep in Gehennom at turn 33,302, the closest published analogue to this project's best game.

## The distillation literature explains the 58% gap

The project's symptom is 91 to 93% action accuracy when the teacher's reasoning is supplied, falling to about 58% when the student writes its own reasoning first. That matches two published effects, though neither was measured on a game agent.

The first is order sensitivity. Wadhwa et al. trained students under 2B parameters on question answering and found that placing the rationale after the answer beat placing it before by 1 to 9 points. When they shuffled the rationale tokens, reason-first students collapsed (Gemma-2B fell to 25.8% on one task) while answer-first students barely moved ([Wadhwa et al.](https://arxiv.org/html/2406.14511v2)). A reason-first student's answer leans heavily on text it has just written. The second is exposure bias: a student trained only on teacher text degrades on its own prefixes ([Motab](https://arxiv.org/html/2605.19433)).

The only study that fine-tunes a 4B model on NetHack sidesteps the issue. CodeHack's students emit the action only, capped at 32 tokens, and it never tests the alternative ([CodeHack](https://arxiv.org/html/2609.31076)). Its results are the nearest benchmark for this project's student:

| Regime (skills interface) | Qwen-3.5-4B score | Progression | Mean dungeon level |
|---|---|---|---|
| Zero-shot | 215.9 | 1.49% | 2.45 |
| Fine-tuned on 1,024 teacher episodes | 625.8 | 3.41% | 4.70 |
| RL from the base model | 674.5 | 4.36% | 5.51 |
| RL from the fine-tuned model | 1,015.7 | 5.25% | 5.86 |

The teacher there was Gemma-4-31B at 3.21% progression, so the student matched its teacher after one epoch with LoRA rank 128. The same paper's 14-model table lists Qwen-3.5-4B zero-shot at 1.80%, not 1.49%; the discrepancy was not resolved.

On-policy correction has one direct LLM-agent study. Li et al. ran DAgger on a Qwen3-4B coding agent for five rounds of about 512 tasks. Each turn a coin flip chose whether teacher or student acted (teacher share 100%, then 80%, then 60%), the teacher labelled every visited state, and the student trained on those labels. SWE-bench Verified rose from **22.9% with plain fine-tuning to 27.3%** ([Li et al.](https://arxiv.org/html/2605.12913v1)). The paper reports no seeds or error bars and no ablation of the schedule, so the gain is plausible, not established. It also saw plain fine-tuning peak and then dip as off-policy data grew. Motab adds a warning: teachers label poorly on states they would never have reached. No DAgger study on NetHack or any game with an LLM student was found.

Three further findings bear on the project's design:

- **Restricting output to the offered actions.** TWOSOME scores each valid action by its token likelihood and takes a softmax over the valid set. Without length normalisation success was 0.36, 0, 1.0 and 0.67 on four tasks; with it, 1.0 on all four ([TWOSOME](https://arxiv.org/html/2401.14151v2)). Grammar-constrained decoding has reported gains for small models in adjacent domains, but all of that evidence is second-hand, and nothing measures either technique on a fine-tuned text-game agent.
- **History format.** A GPT-2 trained on AutoAscend games scored a mean of 1,885 when past observations were shown as diffs, and 31 with full-text history on the same data ([diff History](https://arxiv.org/html/2312.07540v3)). Published prompts carry 5 to 16 past turns.
- **RL after imitation.** PPO with a learned critic, started from the fine-tuned model, works in CodeHack and in the Odysseus Super Mario study. Critic-free outcome-only methods (GRPO) were weak or unstable in two independent papers ([Odysseus](https://arxiv.org/html/2605.00347); [Li et al.](https://arxiv.org/html/2605.12913v1)). CodeHack's runs took under a day on 8 H100 GPUs each.

Evaluation practice is uneven. BALROG uses 5 seeds, where standard errors equal the means for half the models ([BALROG](https://arxiv.org/html/2411.13543v2)). CodeHack uses 64 episodes per condition and three training seeds. The imitation papers use 500 to 1,024 or more games. Outcomes are skewed, with means about twice medians, so careful papers report both.

## Where the project already leads, and what it should adopt

The project is at or beyond the published state of the art in four places:

- **Teacher depth.** A 339,000-point game reaching the bottom of Gehennom and the Quest nemesis is deeper than every published single-life LLM result and deeper than checkpoint search with 100 restores. Only the Astra campaign went further. It also exceeds anything AutoAscend has recorded. Scored by depth on the BALROG table, that game maps to roughly 79 to 81%. That figure is the researchers' inference for one best game under a rich harness; it is not comparable to leaderboard means until the teacher is run over a fixed seed set.
- **Teacher quality as training data.** Every public action dataset comes from a bot with a median near 5,000 that camps on level 1. The published LLM-to-LLM precedent used a teacher that reaches dungeon level 4. No published work distils a frontier model's deep play into a small model, so this is unexplored ground.
- **Harness design.** Named skills with interrupts, auto-explore and pathing, a primitive fallback and persistent notes are the levers the ablations support. No published harness combines all of them with a frontier model on long games.
- **Scope.** Fixing lawful human Valkyrie matches CodeHack's evaluation character, which makes student numbers directly comparable.

The project is not yet shown to be at the state of the art on the student. Teacher-forced accuracy is not a published metric, and the papers warn that offline accuracy does not predict free play. The number to beat is 5.25% progression and a mean dungeon level of 5.86 for a 4B Qwen, measured under a different harness.

Prioritised recommendations:

| Priority | Adopt | Why | Strength of evidence |
|---|---|---|---|
| 1 | CodeHack-style evaluation of every student checkpoint | Nothing else can be judged without it | Standard practice |
| 2 | Action first, reasoning after or omitted | Removes the 58% failure path directly | Project's own measurement, plus QA studies |
| 3 | Score or constrain over the offered actions | Eliminates invalid output; gives a confidence signal | Strong in RL settings, untested for this case |
| 4 | Opus labels on states the student reaches | Best-supported fix for the free-play gap | One unreplicated LLM study |
| 5 | Diff-style history of 5 to 16 turns | Large effect for small models; shorter prompts | One strong NetHack study, different model |
| 6 | PPO from the fine-tuned model | Only method shown to beat the teacher's level | Direct 4B NetHack precedent; expensive |
| 7 | Selective reuse of AutoAscend; skip NLD as training data | Low cost, low ceiling | Researchers' code reading |

**1. Evaluation.** Run each checkpoint on a fixed seed list of at least 64 games, single life, and report mean with standard error and median for dungeon level, BAL_max, BAL_min and score, plus the share of games reaching set depths. Use depth or progression as the headline, not score. Compare checkpoints on the same seeds and look at per-seed differences; no cited paper does this, so it is a recommendation, not established practice. No paper publishes per-episode variance, so measure it on the first 64 games and size later runs from that. Run the Opus teacher on the same seeds, since its mean is currently unknown.

**2. Output order.** Train the student to emit the action first, with the reasoning after it as an optional training signal that can be skipped at inference. Test action-only alongside it in free play. Whether rationale supervision helps the action itself in a game is unproven, so the free-play comparison decides, not teacher-forced accuracy.

**3. Candidate scoring.** Score each offered action and normalise over the offered set, dividing by token count if names differ in length. This turns inference into the classification that teacher-forced accuracy already measures. It does not fix the free-play gap by itself.

**4. DAgger-style correction.** This is the pending "Opus labels on Qwen states" idea, and it is the published remedy. Start from the Li et al. schedule: about five rounds, with the teacher acting most turns early on. One label per state is cheaper here than in the coding setting, because the teacher picks one named action and need not finish the episode. Cut episodes once the student is clearly lost or looping, since teacher labels degrade on states it would never reach. Using the confidence from step 3 to choose which states to send to Opus would reduce cost, but that is untested.

**5. History.** Show past turns as changes, not repeated full observations. Also check how often the student repeats its previous action compared with the teacher on the same states; small models copy frequent context actions, and the student descends less than the teacher.

**6. RL after imitation.** Defer this until steps 1 to 4 are measured. When adopted, use PPO with a learned critic on LoRA adapters from the fine-tuned model, add a kickstarting-style penalty towards that model, and avoid GRPO. Transfer of the kickstarting recipe to an LLM policy is an extrapolation. No source tested a descent-based reward.

**7. Reuse.** Do not adopt AutoAscend's top-level policy; it would cap the project at early-game behaviour. Its data tables, pathfinding utilities, hard-coded Sokoban solutions and emergency thresholds are liftable under MIT. Its exploration and item logic need an adapter around its own agent object, and compatibility beyond NLE v0.9.0 is unverified. CodeHack's skills are the more relevant comparison, but its repo, licence and NLE version were not established, so evaluate it before committing. The NLD-AA family encodes keypresses from a weaker teacher, not the project's skill actions. Its best use is as a measured baseline: run AutoAscend on the project's seeds to get the BALROG figure nobody has published. NLD-NAO has no actions and is already built into the progression metric.

Adding more teacher games comes last. The project's 81 games are few by count against 684 to 2,000 trajectories in the published recipes, though far longer per game. Every NetHack cloning study shows free-play return flattening short of the teacher as off-policy data grows.

## Conclusion

The published field has two separate frontiers that this project joins. One is how deep a strong model gets with a good harness, where the evidence is a single supervised ascension and a set of benchmarks stuck near dungeon level 10. The other is how much of a teacher a 4B model can absorb, where the evidence stops at a teacher that reaches level 4. No one has published a result that connects them. The project's teacher is already past the first frontier, so the open scientific question it is positioned to answer is the second: whether late-game play survives distillation at all.

That reframes what "built on SOTA" means here. The student-side methods (action-only output, candidate scoring, on-policy relabelling, PPO from an imitation start) are known and cheap to borrow, but all were validated at shallow depth. Past dungeon level 6 there is no published guidance, and the student will rarely reach late-game states in its own rollouts. A comparable, seed-controlled evaluation is therefore the first deliverable, because the project's results beyond that depth would be the first of their kind.
