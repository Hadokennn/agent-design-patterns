# Cluster B — Reasoning Papers Digest

Six foundational papers that define the agent loop, planning, tool use, and self-correction layers used by virtually every modern agent stack.

---

## R1: ReAct (Yao et al. 2022, arXiv 2210.03629, ICLR 2023)

**Backs patterns:** P5 Tool Use, P17 Reasoning Techniques, P6 Planning (lightweight). Also the canonical "agent loop" foundation.

### Core mechanism
ReAct augments the LLM action space to `A ∪ L`, where `L` is the free-form language space. At each turn the model emits either a "Thought" (a token sequence that does not affect the environment but is appended to context) or an "Action" (a tool call that is executed and produces an Observation, also appended to context). Reasoning, acting, and observation steps are interleaved in a single autoregressive trajectory, so reasoning can plan/track/adjust the next action and observation grounds the next reasoning step. The loop terminates when the model emits a terminal action such as `Finish[answer]`.

For knowledge-intensive tasks (HotpotQA, FEVER) prompts alternate dense Thought-Action-Observation; for long-horizon decision tasks (ALFWorld, WebShop) thoughts are sparse and the model decides when to think.

### Pseudocode

```python
context = task_prompt + few_shot_examples + question
while not done:
    completion = llm(context)              # "Thought i: ...\nAction i: tool[arg]"
    thought, action, arg = parse(completion)
    if action == "Finish":
        return arg
    obs = environment.step(action, arg)    # e.g. wikipedia.search("Colorado orogeny")
    context += completion + f"\nObservation {i}: {obs}\n"
    i += 1
```

Action space for HotpotQA/FEVER had three primitives: `search[entity]` (returns first 5 sentences from Wikipedia page or top-5 similar entities), `lookup[string]` (Ctrl+F over current page), `finish[answer]`.

### Concrete prompt template (HotpotQA, from Appendix C)

```
Question: What is the elevation range for the area that the eastern sector
of the Colorado orogeny extends into?
Thought 1: I need to search Colorado orogeny, find the area that the
eastern sector extends into, then find the elevation range of the area.
Action 1: Search[Colorado orogeny]
Observation 1: The Colorado orogeny was an episode of mountain building
(an orogeny) in Colorado and surrounding areas.
Thought 2: It does not mention the eastern sector. So I need to look up
eastern sector.
Action 2: Lookup[eastern sector]
Observation 2: (Result 1 / 1) The eastern sector extends into the High
Plains and is called the Central Plains orogeny.
Thought 3: The eastern sector of Colorado orogeny extends into the High
Plains. So I need to search High Plains and find its elevation range.
Action 3: Search[High Plains]
Observation 3: High Plains refers to one of two distinct land regions
Thought 4: I need to instead search High Plains (United States).
Action 4: Search[High Plains (United States)]
Observation 4: The High Plains are a subregion of the Great Plains. ...
elevation from around 1,800 to 7,000 ft (550 to 2,130 m).
Thought 5: High Plains rise in elevation from around 1,800 to 7,000 ft,
so the answer is 1,800 to 7,000 ft.
Action 5: Finish[1,800 to 7,000 ft]
```

Few-shot count: 6 examples for HotpotQA, 3 for FEVER, 2-3 trajectories per task type for ALFWorld.

### Key findings
- **ALFWorld:** ReAct 71% success (best-of-6) vs Act-only 45% vs BUTLER (imitation-learning baseline trained on 10^5 trajectories) 37%. Average relative gain 62% over Act-only across 6 trial permutations.
- **WebShop:** ReAct 40.0% success vs IL+RL 28.7% (+10pp absolute, +11pp over IL).
- **HotpotQA/FEVER:** Pure ReAct lags CoT slightly on HotpotQA (27.4 vs 29.4 EM) but exceeds it on FEVER (60.9 vs 56.3). Best combined `CoT-SC → ReAct` hits 35.1 / 64.6.
- **Hallucination collapse:** CoT failure mode is hallucination (56% of failures); ReAct hallucinations drop to 0% but trades for 23% "non-informative search" failures and 47% "reasoning errors" (often repetitive loops).
- **Finetuning:** Finetuned ReAct on 8B/62B PaLM outperforms 540B prompting baselines.

### Limitations / failure modes
- Sensitive to demonstration quality; designing dense thoughts requires manual annotation.
- Repetitive-loop failure mode: model regenerates same Thought-Action pair, never recovers (attributed partly to greedy decoding).
- Trajectory length is capped by context window; complex tasks with large action spaces "easily go beyond the input length limit of in-context learning."
- When the search tool returns nothing useful, ReAct often derails — flexibility/factuality tradeoff vs CoT.

---

## R2: Reflexion (Shinn et al. 2023, arXiv 2303.11366)

**Backs patterns:** P4 Reflection, P8 Memory Management (episodic), P9 Learning (verbal RL).

### Core mechanism
Reflexion is "verbal reinforcement learning": instead of updating weights, the agent updates a textual episodic memory between trials. Three LMs cooperate: an **Actor** (e.g. ReAct or CoT) generates a trajectory τ_t; an **Evaluator** scores it (exact match for QA, heuristic or LLM judge for decision tasks, self-generated unit tests for code); a **Self-Reflection** model converts {τ_t, r_t} into a natural-language critique sr_t identifying what went wrong and what to try next. sr_t is appended to a sliding-window memory (typically Ω = 1–3 entries) that is prepended to the prompt for the next trial. Repeat until pass or max trials.

### Pseudocode

```python
memory = []   # long-term: list of verbal reflections, capped at Ω (≈1–3)
for trial in range(max_trials):
    trajectory = actor.run(task, memory=memory)           # ReAct / CoT
    reward = evaluator.score(trajectory)                  # binary/scalar
    if reward == PASS:
        return trajectory
    reflection = self_reflection_lm(task, trajectory, reward)
    memory.append(reflection)
    if len(memory) > OMEGA:
        memory.pop(0)
environment.reset()
```

### Concrete prompt template (programming Actor instruction)

```
You are a Python writing assistant. You will be given your previous
implementation of a function, a series of unit test results, and your
self-reflection on your previous implementation. Apply the necessary
changes below by responding only with the improved body of the function.
Do not include the signature in your response. The first line of your
response should have 4 spaces of indentation so that it fits syntactically
with the user provided signature.

(few-shot examples follow, each shaped as:)
  (Function implementation)
  (Unit test feedback)
  (Self-reflection)
  (Instruction for next function implementation)
```

Reflection example (ALFWorld): *"In this environment, my plan was to find a mug then find and use a desklamp. However, the task says to examine the mug with the desklamp. I should have looked for the desklamp first, then looked for the mug... In the next trial, I will go to desk 1, find the lamp, then look for the mug."*

### Key findings
- **HumanEval Python pass@1: 91.0%** (Reflexion + GPT-4) vs 80.1% GPT-4 baseline vs 65.8% prior SOTA (CodeT + GPT-3.5). +11pp.
- **ALFWorld:** 130/134 tasks solved in 12 trials; ReAct baseline plateaus at ~75% after trial 6.
- **HotpotQA:** +20pp absolute over CoT/ReAct baselines (which show ~0 improvement across retries).
- **Leetcode Hard:** 15.0% (Reflexion) vs 7.5% (GPT-4 baseline).
- **Ablation:** Removing the verbal self-reflection step but keeping retry → baseline performance (60% vs 68%), proving the critique itself is what helps, not just iteration.
- **Episodic memory ablation:** Adding just-most-recent-trajectory gives some boost; adding verbal reflection on top adds another +8pp absolute.

### Limitations / failure modes
- Quality bound by LLM's self-evaluation ability — flaky self-generated unit tests cause false positives (MBPP Python: 16% false-positive rate, hurts overall pass@1).
- Sliding-window memory loses old lessons; paper suggests vector DB / SQL extensions for future work.
- **WebShop failure:** stuck in local minima requiring "creative behavior to escape"; ReAct + Reflexion does not significantly outperform ReAct alone after 4 trials. Diverse exploration is not what verbal reflection delivers.
- No formal convergence guarantee; can entrench wrong critiques.

---

## R3: Plan-and-Solve / PS+ (Wang et al. 2023, arXiv 2305.04091, ACL 2023)

**Backs patterns:** P6 Planning, P17 Reasoning Techniques.

### Core mechanism
A pure zero-shot prompting strategy. Replace Zero-shot-CoT's "Let's think step by step" trigger with a two-phase trigger: (1) **devise a plan** that decomposes the task into subtasks, (2) **carry out the plan** step-by-step. The extended variant PS+ further injects "extract relevant variables and numerals" and "calculate intermediate results (pay attention to calculation and commonsense)" to combat the three CoT error modes identified in the paper: calculation errors (7%), missing-step errors (12%), and semantic misunderstanding (27%).

### Pseudocode

```python
def plan_and_solve(question):
    # Step 1: reasoning generation
    prompt = f"Q: {question}\nA: {PS_PLUS_TRIGGER}"
    reasoning = llm(prompt, temperature=0)

    # Step 2: answer extraction
    extract_prompt = prompt + reasoning + "\nTherefore, the answer (arabic numerals) is"
    answer = llm(extract_prompt, temperature=0)
    return answer
```

### Concrete prompt template (PS+ winner trigger, GSM8K 59.3%)

```
Q: {question}
A: Let's first understand the problem, extract relevant variables and
their corresponding numerals, and make a plan. Then, let's carry out the
plan, calculate intermediate variables (pay attention to correct numerical
calculation and commonsense), solve the problem step by step, and show
the answer.
```

Vanilla PS trigger (no variable extraction): *"Let's first understand the problem and devise a plan to solve the problem. Then, let's carry out the plan and solve the problem step by step."*

### Key findings (text-davinci-003, GPT-3 175B)
- **Arithmetic average:** PS+ 76.7% vs Zero-shot-CoT 70.4% vs Manual-CoT (8-shot) 77.6%. PS+ within 1pp of few-shot CoT with zero demonstrations.
- **GSM8K:** 59.3% (PS+) vs 56.4% (Zero-shot-CoT); with self-consistency, 73.7% vs 70.7%.
- **SVAMP:** 75.7% (PS+) vs 69.9% (Zero-shot-CoT), +5.8pp.
- **Last Letter Concat:** 75.2% (PS+) vs 70.6% (Manual-CoT) vs 64.8% (Zero-shot-CoT).
- **Error reduction:** calculation errors 7% → 5%, missing-step 12% → 7%.
- **Plan emergence:** in 90/100 sampled outputs the model did generate an explicit plan — indicating planning ability is latent in GPT-3.5/4 and only needs to be triggered.

### Limitations / failure modes
- Only marginally helps semantic misunderstanding errors (27% → 27%); those are model-capability issues, not promptable.
- Improvement on harder GSM8K (only +2.9pp) is smaller than on toy benchmarks — suggests planning trigger alone doesn't unlock complex multi-hop math.
- Performance on commonsense reasoning still trails Manual-CoT (e.g. CSQA: 71.9 vs 78.3).
- No actual structured plan representation — plan is free-form text mixed with execution, so downstream re-use is hard.

---

## R4: Tree of Thoughts (Yao et al. 2023, arXiv 2305.10601, NeurIPS 2023)

**Backs patterns:** P17 Reasoning Techniques, P21 Exploration / Search, P4 Reflection (state evaluation).

### Core mechanism
ToT generalizes CoT from a left-to-right chain to an explicit tree search over "thoughts" (coherent semantic units, e.g. one intermediate equation, one writing plan, one crossword word). Four design choices instantiate ToT for a problem: (1) **thought decomposition** — granularity of each node; (2) **thought generator** G(p_θ, s, k) — either i.i.d. sampling from a CoT prompt (works when thought space is rich) or sequential proposing via a "propose prompt" (works when thought space is constrained); (3) **state evaluator** V(p_θ, S) — either independent valuation (`sure/maybe/impossible` with few lookahead simulations, or scalar 1-10) or comparative voting across states; (4) **search algorithm** — BFS with beam width b (used for Game of 24, Creative Writing), or DFS with a value threshold for pruning + backtracking (used for Crosswords).

### Pseudocode (BFS variant)

```python
def tot_bfs(x, llm, T, b, k):
    S = {x}                                  # set of states
    for t in range(T):
        # 1. Expand each state into k candidate thoughts
        S_prime = {(s + [z]) for s in S for z in generator(llm, s, k)}
        # 2. Evaluate every candidate state
        V = {s: evaluator(llm, s) for s in S_prime}
        # 3. Keep top-b by value
        S = top_b_by_value(S_prime, V, b)
    best = max(S, key=lambda s: V[s])
    return generator(llm, best, 1)           # final output
```

### Concrete prompt templates (Game of 24)

**Propose prompt** (one example only):
```
Input: 2 8 8 14
Possible next steps:
2 + 8 = 10 (left: 8 10 14)
8 / 2 = 4 (left: 4 8 14)
14 + 2 = 16 (left: 8 8 16)
...
Input: 4 9 10 13
Possible next steps:
```

**Value prompt** (judge whether remaining numbers can reach 24):
```
Evaluate if given numbers can reach 24 (sure/likely/impossible)
10 14: 10 + 14 = 24. sure
4 4 10: 4 + 4 + 10 = 18; 4 * 10 - 4 = 36; impossible
...
4 9 10 13: (one of the candidates to evaluate)
```

Sample 3 votes per candidate, aggregate. Game of 24 uses 3 thought steps with b=5.

### Key findings
- **Game of 24:** ToT (b=5) **74%** vs CoT 4.0% vs IO 7.3% vs CoT-SC (k=100) 9.0% vs IO+Refine 27% — roughly 18× over CoT. Even b=1 already hits 45%.
- **Creative Writing:** ToT GPT-4 coherency 7.56 vs CoT 6.93 vs IO 6.19; humans prefer ToT in 41/100 pairs vs CoT in 21.
- **5×5 Mini Crosswords:** ToT word-level 60% / game-level 20% vs CoT 15.6% / 1%. With pruning ablated, performance drops; with backtracking removed (b=1 greedy), drops to 20%.
- **Error analysis:** ~60% of CoT failures happen at the first step ("first 3 words"), proving that lookahead/backtracking is doing the work, not just more compute.

### Limitations / failure modes
- Token cost: a 74%-success ToT run on Game of 24 visits dozens to ~100 nodes per task — orders of magnitude more API calls than CoT.
- State evaluation is itself an LLM call and is imperfect (Crosswords ablation: oracle best-state pulls 7/20 vs heuristic 4/20; pruning sometimes kills correct solutions).
- Search algorithm zoo limited to BFS/DFS; A*/MCTS left to future work (RAP is concurrent MCTS variant).
- Most useful only on tasks with clear decomposable thought units and a checkable evaluator — fuzzy open-ended tasks see smaller gains.
- Requires hand-designed thought granularity per task — not zero-effort.

---

## R5: Toolformer (Schick et al. 2023, arXiv 2302.04761)

**Backs patterns:** P5 Tool Use, P9 Learning (self-supervised tool acquisition).

### Core mechanism
Toolformer teaches a frozen LM to insert API calls into its own generations by self-supervised finetuning. Pipeline: (1) **Sample**: for each plain-text training document x, prompt the LM (with a handful of human-written tool-call examples per API) to propose up to k positions and m candidate API calls per position, using special tokens `<API>name(args)→result</API>`. (2) **Execute**: actually call each API to fill in the result r. (3) **Filter**: keep only API calls that reduce future-token cross-entropy loss by at least τ_f relative to "no call" or "call but no result" — i.e. the call must be useful for predicting the next tokens, not just well-formed. (4) **Finetune**: train M on the augmented dataset C* using standard LM objective. At inference, when M emits `→`, decoding pauses, the real API is called, and the response is spliced back in.

### Pseudocode

```python
# OFFLINE: build augmented dataset
C_star = []
for x in corpus:
    for i, pos in enumerate(sample_positions(M, x, k=5, tau_s=0.05)):
        for c in sample_api_calls(M, x[:pos], prompt_examples, m=5):
            r = execute_api(c)
            L_plus  = loss(M, x[pos:], prefix=f"<API>{c}→{r}</API>")
            L_minus = min(loss(M, x[pos:]),
                          loss(M, x[pos:], prefix=f"<API>{c}</API>"))
            if L_minus - L_plus >= tau_f:                  # call is helpful
                C_star.append(splice(x, pos, c, r))

finetune(M, C_star)                                        # standard LM loss

# INFERENCE
while not done:
    tok = M.next_token(context)
    if tok == "→":
        api_name, args = parse(context)
        result = execute_api(api_name, args)
        context += result + "</API>"
    else:
        context += tok
```

### Concrete prompt template (QA tool sampling prompt)

```
Your task is to add calls to a Question Answering API to a piece of text.
The questions should help you get information required to complete the
text. You can call the API by writing "[QA(question)]" where "question"
is the question you want to ask. Here are some examples of API calls:

Input: Joe Biden was born in Scranton, Pennsylvania.
Output: Joe Biden was born in [QA("Where was Joe Biden born?")] Scranton,
[QA("In which state is Scranton?")] Pennsylvania.

Input: Coca-Cola, or Coke, is a carbonated soft drink manufactured by the
Coca-Cola Company.
Output: Coca-Cola, or [QA("What other name is Coca-Cola known by?")]
Coke, is a carbonated soft drink manufactured by
[QA("Who manufactures Coca-Cola?")] the Coca-Cola Company.

Input: x
Output:
```

Linearized API call format (using `[`/`]`/`->` as proxies for `<API>`/`</API>`/`→` so no vocab change is needed):
```
e(c, r) = <API> name(args) → result </API>
```

Five tools shipped: QA (Atlas retrieval LM), Wikipedia BM25 search, calculator (4 ops, 2 decimals), calendar (returns today's date), NLLB-600M translator.

### Key findings (Toolformer = GPT-J 6.7B finetuned on C*)
- **LAMA (SQuAD subset):** 33.8 vs GPT-J 17.8 vs GPT-3 175B 26.8. Toolformer 6.7B beats GPT-3 25× its size.
- **Math (ASDiv/SVAMP/MAWPS):** average roughly 38 vs GPT-J 8 vs GPT-3 175B ~15. Calculator is called in 97.9% of math examples.
- **Question answering (WebQS/NQ/TriviaQA):** small but consistent gains over GPT-J baseline.
- **Filtering threshold matters:** with τ_f = 2.0 only ~138 calculator examples survive; with τ_f = 0.5, 3,680. Higher threshold = fewer but higher-quality training examples.
- Language modeling perplexity on held-out CCNet **does not degrade** — tool training doesn't hurt core LM ability.

### Limitations / failure modes
- No compositional / chained tool use — each input gets at most one API call in this paper.
- Cannot use the response of one call to drive arguments of another (no interactive tool loop).
- Calculator only supports 4 basic arithmetic ops at 2-decimal precision.
- API call filtering is expensive: must run M on every candidate position × every candidate call to compute loss deltas.
- Not zero-shot for new tools — each tool needs handcrafted prompt examples and a heuristic data subset.
- Smaller LMs (GPT-J vs GPT-2 sizes) needed to learn tool use as an emergent ability — paper notes "the ability to leverage tools emerges around 775M parameters."

---

## R6: Self-Refine (Madaan et al. 2023, arXiv 2303.17651, NeurIPS 2023)

**Backs patterns:** P4 Reflection (single-agent feedback loop).

### Core mechanism
A single frozen LLM plays three roles via three few-shot prompts: **generator** (p_gen produces initial draft y_0), **feedback provider** (p_fb critiques y_t to produce specific, actionable fb_t), **refiner** (p_refine consumes the full history x ∥ y_0 ∥ fb_0 ∥ … ∥ y_t ∥ fb_t and writes y_{t+1}). Iterate FEEDBACK ↔ REFINE until a stop condition (max iterations, typically 4, or a stop indicator extracted from the feedback). No training, no separate models, no RL. Critically, the feedback prompt is engineered to demand **specific** ("for-loop on line X") and **actionable** ("use formula n(n+1)/2") critiques rather than generic ones.

### Pseudocode

```python
def self_refine(x, max_iter=4):
    y = llm(p_gen + x)                                # initial draft
    history = [(y, None)]
    for t in range(max_iter):
        fb = llm(p_fb + x + y)                        # critique
        if stop_signal(fb): break
        prefix = "".join(f"{yi}\n{fbi}\n" for yi, fbi in history)
        y = llm(p_refine + x + prefix + fb)           # refined draft
        history.append((y, fb))
    return y
```

### Concrete prompt template (code optimization, illustrative)

```
# p_fb few-shot block (each example: x, y, fb)
Input code:
def sum(n):
    res = 0
    for i in range(n+1):
        res += i
    return res
Feedback:
This code is slow as it uses a for loop which is brute force. A better
approach is to use the formula sum = n*(n+1)/2 which runs in O(1).

# p_refine few-shot block (each example: x, y, fb, y')
Refined code:
def sum_faster(n):
    return (n*(n+1)) // 2
```

### Key findings (averaged over GPT-3.5 / ChatGPT / GPT-4)
- **Average improvement: ~20pp absolute** across 7 tasks (Dialogue Response, Code Optimization, Code Readability, Math Reasoning, Sentiment Reversal, Acronym Generation, Constrained Generation).
- **GPT-4 Dialogue Response:** 25.4% → **74.6%** preference (+49.2pp).
- **GPT-4 Sentiment Reversal:** 3.8% → 36.2% (+32.4pp).
- **GPT-4 Code Optimization:** 27.3% → 36.0% (+8.7pp).
- **Constrained Generation (30 concept keywords):** GPT-4 15% → 45%.
- **Math (GSM8K):** marginal (+0.2pp on GPT-4) — model can't reliably detect its own math errors (94% of ChatGPT feedbacks on math = "everything looks good"). With external correctness signal, gains jump 5%+.
- **Ablation:** generic feedback → loses most of the gain; *no* feedback → loses all (Sentiment Reversal 43.2 → 31.2 → 0). Specific actionable feedback is the load-bearing component.
- **Iterations:** monotonic gains, diminishing returns; e.g. Constrained Generation y_0=29.0 → y_3=49.7, with biggest jump (+11.3) between y_0 and y_1.
- **1 vs k baseline:** Self-Refine beats *all* of k=4 independently sampled drafts in human preference, ruling out "just sample more."

### Limitations / failure modes
- Requires strong base LLM with few-shot following — Vicuna-13B fails to produce parseable feedback or to follow refinement prompts, often hallucinating a conversation instead.
- Self-evaluation blind spots: in math reasoning, the model rubber-stamps wrong CoTs ("everything looks good"). When the model cannot detect its own error, refinement is a no-op or makes it worse.
- Failure-mode breakdown of unsuccessful cases: 33% wrong error localization, 61% inappropriate suggested fix, only 6% bad refiner execution → the feedback step is the bottleneck, not the refiner.
- Token cost: each iteration concatenates entire history (x ∥ y_0 ∥ fb_0 ∥ … ∥ y_t ∥ fb_t) — context grows linearly with t.
- All experiments in English with closed GPT-3.5/4/Codex models — generality unverified.

---

## Cross-paper synthesis (for chapter writing)

**The agent loop ladder:**
- R1 ReAct defines the canonical Thought → Action → Observation loop that every "agent" since (LangGraph, OpenAI Assistants, Claude tool-use) implements.
- R5 Toolformer is the orthogonal answer: instead of in-context tool use, *train* tool use into the weights. Modern stacks (Claude, GPT-4) absorb both — function-calling fine-tuning (Toolformer-flavored) wrapped in a ReAct-style scaffold.
- R2 Reflexion = R1 ReAct + episodic verbal memory. Memory entries are first-person critiques, not raw transcripts.
- R6 Self-Refine = R2 Reflexion stripped of the actor/evaluator separation: same LLM does all three roles, single-turn task instead of multi-trial RL.

**Planning vs search vs reflection:**
- R3 Plan-and-Solve: zero-shot triggered linear plan (cheap, weak).
- R4 ToT: explicit tree search with LM-evaluated states (expensive, strong on combinatorial problems).
- R6 Self-Refine: post-hoc revision loop (cheap, strong on open-ended generation, weak on closed-form math).

**Pattern mapping cheat sheet (Gulli book):**
| Paper | Primary pattern(s) | Secondary |
|-------|-------------------|-----------|
| R1 ReAct | P5 Tool Use, P17 Reasoning | P6 Planning (light) |
| R2 Reflexion | P4 Reflection, P8 Memory | P9 Learning |
| R3 Plan-and-Solve | P6 Planning | P17 Reasoning |
| R4 ToT | P17 Reasoning, P21 Exploration | P4 Reflection (state eval) |
| R5 Toolformer | P5 Tool Use, P9 Learning | — |
| R6 Self-Refine | P4 Reflection | — |

**Recurring failure modes (useful for chapter "limits" sections):**
1. Self-evaluation blindness — Self-Refine on math, Reflexion with flaky tests, ToT pruning correct solutions. When the model can't tell good from bad, every reflection/search/planning loop becomes a no-op or harmful.
2. Repetitive loops — ReAct keeps regenerating the same Thought-Action; Reflexion on WebShop can't escape local minima. Greedy decoding amplifies this.
3. Cost explosion — ToT visits 100× nodes vs CoT; Self-Refine history grows linearly with iterations; Toolformer filtering needs O(positions × candidates) LM passes.
4. Brittle scaffolding — small/weaker models (Vicuna-13B for Self-Refine, sub-775M for Toolformer) simply can't execute these patterns, so the gains are largely a GPT-4-class phenomenon.
