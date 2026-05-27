# Cluster C — Systems Digest (Multi-Agent, Memory, Learning, Skills, MCP)

Sources covered:

- **R7** AutoGen (Wu et al. 2023, Microsoft) — conversable multi-agent framework
- **R8** MetaGPT (Hong et al. ICLR 2024) — SOP-encoded role-based collaboration
- **R9** Generative Agents (Park et al. UIST 2023, Stanford) — memory stream + reflection + planning
- **R10** Voyager (Wang et al. NVIDIA/Caltech 2023) — lifelong learning, skill library, Minecraft
- **A4** Anthropic — Code execution with MCP
- **A5** Anthropic — Agent Skills

Pattern coverage:

| Source | Patterns backed |
|---|---|
| R7 AutoGen | P7 Multi-Agent, P15 A2A |
| R8 MetaGPT | P7 Multi-Agent (SOP), P11 Goal Setting |
| R9 Generative Agents | P8 Memory Management, P4 Reflection, P9 Learning |
| R10 Voyager | P9 Learning, P21 Exploration, P5 Tool Use (skill library) |
| A4 MCP | P10 MCP, P5 Tool Use (code-first) |
| A5 Skills | P9 Learning, P16 Resource-Aware Optimization |

---

## R7 — AutoGen: Multi-Agent Conversation Framework

**Citation:** Wu et al., 2023. "AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation." arXiv:2308.08155. Microsoft Research + collaborators.

### Core mechanism (3-5 sentences)

AutoGen reframes complex LLM applications as **multi-agent conversations** between **conversable agents** — entities that send/receive messages and generate replies. Every agent is built from a mix of three backends (LLM, human, tool/code-executor) and exposes a uniform conversation interface (`send`, `receive`, `generate_reply`). Control flow is **conversation-driven**: once `register_reply` callbacks are wired and `initiate_chat` fires, the agents auto-reply to each other until a termination condition is met, with no separate orchestrator needed. The framework explicitly fuses natural language control (system messages instructing the LLM what to do next) with programmatic control (Python callbacks, function calls, max-turn limits). This lets a developer prototype a research assistant, a code-writing pair, a debate panel, or a chess game using the same primitives.

### Architecture sketch

```
┌─────────────────────────────────────────────────────────────────┐
│                       ConversableAgent                          │
│  capabilities = { LLM, Human input, Tool/Code execution }       │
│  interface    = { send, receive, generate_reply }               │
│  state        = message history per peer                        │
└─────────────────────────────────────────────────────────────────┘
            ▲                          ▲
            │ subclass                 │ subclass
  ┌─────────┴────────┐       ┌─────────┴──────────┐
  │ AssistantAgent   │       │ UserProxyAgent     │
  │ default backend: │       │ default backend:   │
  │   LLM (GPT-4)    │       │   human + executor │
  │ system msg:      │       │ human_input_mode = │
  │   "code, then    │       │   ALWAYS / NEVER / │
  │    TERMINATE"    │       │   TERMINATE        │
  └──────────────────┘       └────────────────────┘

  GroupChatManager  (composite agent)
    role: pick next speaker via role-play prompt
          → broadcast reply to all members
          → repeat
```

A two-agent loop (the most common topology):

```
UserProxy ──init_chat("Plot META and TSLA YTD")──► Assistant
                                                       │
                  ◄──── code (matplotlib + yfinance) ──┘
UserProxy
  ├─ execute code in subprocess
  └─ ERROR: yfinance not installed ───────────────────►Assistant
                                                       │
                          ◄── "Run `pip install ...`" ─┘
... (loops until Assistant says "TERMINATE")
```

### Key data structures / pseudocode

```python
class ConversableAgent:
    def __init__(self, name, llm_config=None, code_execution_config=None,
                 human_input_mode="TERMINATE", system_message=""):
        self.name = name
        self.history = defaultdict(list)        # peer_name -> [msg, ...]
        self.reply_funcs = []                   # registered callbacks

    def send(self, message, recipient):
        recipient.receive(message, sender=self)

    def receive(self, message, sender):
        self.history[sender.name].append(message)
        reply = self.generate_reply(messages=self.history[sender.name],
                                    sender=sender)
        if reply is not None and not self._terminate(reply):
            self.send(reply, recipient=sender)

    def generate_reply(self, messages, sender):
        # Try each registered reply_func in order; default chain is
        # [check_termination, human_input, code_execution, llm_call]
        for f in self.reply_funcs + DEFAULT_REPLY_FUNCS:
            done, reply = f(self, messages, sender)
            if done: return reply

    def register_reply(self, trigger, reply_func):
        self.reply_funcs.append((trigger, reply_func))
```

`GroupChatManager` adds a speaker-selection step:

```python
class GroupChatManager(ConversableAgent):
    def generate_reply(self, messages, sender):
        next_speaker = self._select_speaker(messages)   # role-play LLM call
        reply = next_speaker.generate_reply(messages, self)
        self._broadcast(reply)                          # to all members
        return reply
```

### Concrete examples / prompt templates

**Default `AssistantAgent` system message** (excerpted, Appendix C, Figure 5) — color-coded by AutoGen as Role Play / Control Flow / Output Confine / Facilitate Automation / Grounding:

> You are a helpful AI assistant. Solve tasks using your coding and language skills. In the following cases, suggest python code (in a python coding block) or shell script (in a sh coding block) for the user to execute. (1) When you need to collect info … (2) When you need to perform some task with code …
> Solve the task step by step if you need to. If a plan is not provided, explain your plan first. Be clear which step uses code, and which step uses your language skill.
> … If the result indicates there is an error, fix the error and output the code again. Suggest the full code instead of partial code or code changes. …
> **Reply "TERMINATE" in the end when everything is done.**

The `"TERMINATE"` sentinel is what hands control back to the loop — pure natural-language control-flow.

**Human-in-the-loop hooks:** `UserProxyAgent(human_input_mode=...)`

- `ALWAYS` — solicit a typed human reply at every turn (used in math-tutor scenario).
- `NEVER` — fully autonomous; the proxy executes code or auto-replies.
- `TERMINATE` — only ask the human when the assistant signals completion (allows override).

**Six showcase applications (Figure 3):**

| App | Topology |
|---|---|
| A1 Math problem solving | 2-agent (Assistant + UserProxy executor) |
| A2 Retrieval-augmented chat | 2-agent with vector DB inside UserProxy; novel `UPDATE CONTEXT` sentinel to trigger re-retrieval |
| A3 ALFWorld decision-making | 3-agent: Assistant + Executor + **Grounding agent** that injects commonsense when loops detected |
| A4 OptiGuide multi-agent coding | 3-agent: Commander, Writer, **Safeguard** (security-check) |
| A5 Dynamic group chat | N-agent via `GroupChatManager` with role-play speaker selection |
| A6 Conversational Chess | Player A, Player B, **Board agent** validates legal moves |

### Key findings / numbers

- **A1 MATH (GPT-4):** AutoGen **69.48%** on the full test set vs GPT-4 **55.18%** vs ChatGPT+CodeInterpreter **48.33%** vs LangChain ReAct **23.33%**. On 120 level-5 problems: AutoGen 52.5% beats every alternative.
- **A2 NQ Q&A:** F1 25.88% vs DPR 22.79%, Recall 66.65% vs 62.59%. The interactive-retrieval `UPDATE CONTEXT` loop adds **~10 points of F1** over a non-interactive variant.
- **A3 ALFWorld:** adding the grounding agent gives **+15% average success** (54%→69%).
- **A4 OptiGuide:** multi-agent (Writer + Safeguard) beats single-agent by **+8% F1 with GPT-4** and **+35% F1 with GPT-3.5**. Code reduced from **430 → 100 lines**, saving ~3× user time and 3-5× fewer interactions.
- **A5 Group chat:** role-play selector prompt beats task-only prompt in both success rate and LLM-call count.
- **A6 Chess:** ablating the Board agent (and replacing it with a prompt) makes illegal moves frequent → game disrupts.

### Comparison table with other multi-agent systems (Appendix A, Table 1)

| Aspect | AutoGen | Multi-Agent Debate | CAMEL | BabyAGI | MetaGPT |
|---|---|---|---|---|---|
| Generic infrastructure | ✓ | ✗ | ✓ | ✗ | ✗ |
| Conversation pattern | **flexible (static+dynamic)** | static | static | static | static |
| Execution-capable (runs code) | ✓ | ✗ | ✗ | ✗ | ✓ |
| Human involvement | chat / skip | ✗ | ✗ | ✗ | ✗ |

This table is the load-bearing claim that AutoGen sits at a different level of abstraction than MetaGPT — it is the *framework*; MetaGPT is a *specialized vertical app* built on similar ideas.

### Limitations

- No central control plane → debugging cascading replies is hard at scale.
- Termination detection is brittle: relies on the LLM emitting `TERMINATE` or on max-turn caps.
- Code execution requires sandboxing; risk of `pip install` side effects in autonomous mode (explicit ethics-statement caveat).
- The framework provides no built-in optimization for which topology / how many agents to use — left to developer trial-and-error.

---

## R8 — MetaGPT: SOP-Encoded Multi-Agent Framework

**Citation:** Hong et al., ICLR 2024. "MetaGPT: Meta Programming for a Multi-Agent Collaborative Framework." arXiv:2308.00352.

### Core mechanism (3-5 sentences)

MetaGPT encodes **Standardized Operating Procedures (SOPs)** from real software companies into prompt sequences, modeling a simulated company with Product Manager, Architect, Project Manager, Engineer, and QA Engineer agents. Each role consumes and produces **structured artifacts** (PRD → System Design → Task List → Code → Tests) rather than free-form chat, which sidesteps the cascading hallucinations of "Hi, how are you?" dialogue loops. Agents communicate via a **shared message pool** with a **publish-subscribe** mechanism keyed on role profiles, so an Architect only consumes PRDs from the PM and not chatter from the QA. An **executable feedback** loop closes the gap: the Engineer runs the code, captures errors, and self-debugs for up to 3 retries before passing control onward. The result is meta-programming — "programming to program" via a structured agent assembly line.

### Architecture sketch — the SOP assembly line

```
User Requirements
       │
       ▼
┌──────────────┐   PRD (User Stories, Requirement Pool)
│ Product Mgr  │ ──────────────────────────────────────┐
└──────────────┘                                       │
                                                       ▼
                                                ┌─────────────┐
                                                │  Architect  │
                                                └─────────────┘
                            System Design (File List, Data Structures,
                              Interface Defs, Sequence Flow Diagram)
                                                       │
                                                       ▼
                                                ┌──────────────┐
                                                │ Project Mgr  │
                                                └──────────────┘
                            Task List (per-class / per-function assignments)
                                                       │
                                                       ▼
                                                ┌──────────────┐
   ┌──── runtime feedback loop ─────────────►   │   Engineer   │
   │                                            └──────────────┘
   │     Code   │
   │            ▼
   │      ┌───────────┐
   │      │  Execute  │
   │      │  + tests  │
   │      └───────────┘
   │            │
   │   pass?    │
   └─ no ───────┤
               yes
                │
                ▼
         ┌──────────────┐
         │ QA Engineer  │  (test cases, quality enforcement)
         └──────────────┘
                │
                ▼
            Software
```

All artifacts flow through a **global message pool** (Figure 2 left). Each role declares subscriptions in its profile:

```
PoolEntry{ from_role, to_roles, type, payload }
  Architect.subscribes = {PRD}
  ProjectMgr.subscribes = {SystemDesign}
  Engineer.subscribes = {TaskList, SystemDesign, PRD, ExecutionFeedback}
  QA.subscribes = {Code}
```

### Key data structures / pseudocode

A role specification:

```python
@dataclass
class Role:
    name: str                # "Alice"
    profile: str             # "Product Manager"
    goal: str                # "Translate user need into a PRD..."
    constraints: str         # "Be concise; output must follow PRD schema"
    context: str             # initial context
    skills: list[Tool]       # e.g., WebSearch for PM; CodeExecutor for Engineer
    subscriptions: list[ArtifactType]
```

Each Role runs a ReAct-style loop on its subscribed messages:

```python
def role_step(role):
    msgs = message_pool.fetch(role.subscriptions)
    if not all_prerequisites_present(msgs, role):
        return                                # wait
    artifact = role.act(msgs)                 # LLM call with structured-output prompt
    message_pool.publish(Message(from=role, type=artifact.type, body=artifact))
```

**Executable feedback** (the core innovation versus pure role-play frameworks):

```python
def engineer_loop(task, max_retries=3):
    code = engineer.generate(task, prd, system_design)
    for attempt in range(max_retries):
        result = run_unit_tests(code)
        if result.passed:
            return code
        # Re-prompt with the original PRD/design + last code + error trace
        code = engineer.debug(task, code, result.error_trace,
                              prd, system_design, history=memory)
    return code   # give up, hand off to QA anyway
```

### Concrete examples / prompt templates

- **PRD schema** the PM must fill: title, project objectives, user stories, competitive analysis, requirement pool (functional + non-functional), UI design notes.
- **System Design schema** the Architect must fill: file list (e.g., `main.py`, `game.py`, `snake.py`), data structures (class diagrams), program call flow (sequence diagram in Mermaid), shared knowledge / API contracts.
- **Communication is documents and diagrams, not dialogue.** Quote: "agents in MetaGPT communicate through documents and diagrams (structured outputs) rather than dialogue. These documents contain all necessary information, preventing irrelevant or missing content."

### Key findings / numbers

- **HumanEval Pass@1:** MetaGPT **85.9%** (GPT-4 baseline 67.0%, Codex+CodeT 65.8%).
- **MBPP Pass@1:** MetaGPT **87.7%** (GPT-4 baseline ~67%).
- **Executable feedback ablation:** removing it costs **−4.2% on HumanEval** and **−5.4% on MBPP**; cuts human-revision count from 2.25 → 0.83.
- **SoftwareDev benchmark (Table 1, vs ChatDev):**

  | Metric | ChatDev | MetaGPT |
  |---|---|---|
  | Executability (1-4) | 2.25 | **3.75** |
  | Running time (s) | 762 | **541** |
  | Token usage | 19,292 | 31,255 |
  | Code files | 1.9 | **5.1** |
  | Total code lines | 77.5 | **251.4** |
  | Productivity (tokens/LOC) | 248.9 | **124.3** |
  | Human revisions needed | 2.5 | **0.83** |

  MetaGPT uses more total tokens but produces substantially more code per token (2× productivity) and far fewer required human fixes.

- **Role-ablation (Table 3):** going from Engineer-only (1 agent, executability 1.0) → Engineer+PM+Architect+ProjectMgr (4 agents, executability **4.0**, revisions 2.5). Each added role monotonically improves executability — strong evidence that role specialization is doing real work, not just costing tokens.

- **Capability comparison (Table 2):** MetaGPT is the only framework in its peer set with PRD generation, technical design generation, API interface generation, and precompilation execution. AutoGPT/LangChain/AgentVerse/ChatDev cover only subsets.

### Limitations

- The SOP is hardcoded to the software-development domain — porting to a new domain requires re-encoding a new SOP.
- Sequential pipeline is rigid: a late-discovered requirement still has to wait for the next full pass through the pipeline.
- Token cost is high: 31k tokens per project on average.
- Structured-output schemas require the LLM to consistently emit valid JSON/Markdown — failures cause silent skips.
- Same risk as AutoGen of arbitrary code execution.

---

## R9 — Generative Agents: Memory Stream + Reflection + Planning

**Citation:** Park, O'Brien, Cai, Morris, Liang, Bernstein, UIST 2023. "Generative Agents: Interactive Simulacra of Human Behavior." arXiv:2304.03442. Stanford + Google.

### Core mechanism (3-5 sentences)

Generative Agents extend an LLM (GPT-3.5-turbo in the paper) with three coupled modules — **memory stream**, **reflection**, **planning** — to sustain coherent multi-day behavior for 25 simulated villagers in a Sims-like sandbox called Smallville. The **memory stream** is an append-only list of natural-language observations, each retrieved at action time via a weighted score combining **recency**, **importance**, and **relevance** (the relevance signal is cosine similarity over text-embedding vectors). **Reflection** periodically condenses raw observations into higher-level inferences ("Klaus is dedicated to research") that themselves become memories and feed forward into future retrievals — yielding a tree of progressively abstract thoughts. **Planning** decomposes a daily agenda top-down (broad strokes → hour chunks → 5-15 min chunks) and is interrupted/regenerated when observations contradict the current plan. The combined architecture demonstrably enables emergent social behavior (information diffusion, relationship formation, party coordination from a single seed intent).

### Architecture sketch

```
                ┌───────────────────────────────────────────┐
                │           Perceive environment            │
                └────────────────┬──────────────────────────┘
                                 │
                                 ▼
                ┌──────────────────────────────────────────┐
                │           Memory Stream (append)         │
                │  [t, "Isabella set out pastries", imp=2] │
                │  [t, "Maria studying for chem test"     │
                │  [t, "fridge is empty",          imp=3] │
                │  [t, REFLECTION "Isabella organizes    │
                │       Valentine party",          imp=8] │
                │  [t, PLAN "9am desk, draft paper"]      │
                └──────────────────┬──────────────────────┘
                                   │
                                   ▼
                ┌────────────────────────────────────┐
       ┌──────► │  Retrieval(query) =                │
       │        │   α_rec·recency + α_imp·importance │
       │        │   + α_rel·relevance                │
       │        │   → top-K memories that fit window │
       │        └──────────────┬─────────────────────┘
       │                       │
       │                       ▼
       │        ┌───────────────────────────────────┐
       │        │      Reasoning (LLM call)         │
       │        │  ┌──────────────┐ ┌─────────────┐ │
       │        │  │  React/Act   │ │   Reflect   │ │
       │        │  └──────┬───────┘ └──────┬──────┘ │
       │        │         │                │        │
       │        │         ▼                ▼        │
       │        │  ┌──────────────┐ ┌─────────────┐ │
       │        │  │   Plan       │ │ Higher-level│ │
       │        │  │ (top-down    │ │  insights   │ │
       │        │  │ decomp)      │ │             │ │
       │        │  └──────┬───────┘ └──────┬──────┘ │
       │        └─────────┼────────────────┼────────┘
       └─────── append ───┴────────────────┘
```

### Key data structures / pseudocode

```python
@dataclass
class MemoryRecord:
    text: str                  # natural language
    created_at: GameTime
    last_accessed_at: GameTime
    importance: int            # 1..10 from LLM
    embedding: list[float]     # for relevance
    kind: Literal["observation", "reflection", "plan"]
    citations: list[int] = []  # ids of supporting memories (for reflections)

memory_stream: list[MemoryRecord]

def retrieve(query: str, now: GameTime, k=10) -> list[MemoryRecord]:
    q_emb = embed(query)
    scored = []
    for m in memory_stream:
        recency    = 0.995 ** hours_since(m.last_accessed_at, now)
        importance = m.importance / 10.0
        relevance  = cosine(q_emb, m.embedding)
        # min-max normalize each across the candidate set, then sum with α=1
        scored.append((recency + importance + relevance, m))
    scored.sort(key=lambda x: -x[0])
    chosen = take_until_context_fits(scored, k)
    for m in chosen:
        m.last_accessed_at = now
    return chosen
```

### THREE memory operations — the heart of the paper

**(1) Retrieval scoring** (Section 4.1):

```
score(m, q) = α_rec · recency(m)      where recency uses decay factor 0.995^Δhours
            + α_imp · importance(m)    where importance ∈ [1,10] from LLM call
            + α_rel · relevance(m, q)  where relevance = cos(embed(m), embed(q))
            with α_rec = α_imp = α_rel = 1 in the paper
            and each component min-max scaled to [0,1] across candidates
```

The importance prompt is hardcoded and worth quoting verbatim:

> On the scale of 1 to 10, where 1 is purely mundane (e.g., brushing teeth, making bed) and 10 is extremely poignant (e.g., a break up, college acceptance), rate the likely poignancy of the following piece of memory.
> Memory: buying groceries at The Willows Market and Pharmacy
> Rating: <fill in>

Returns 2 for "cleaning the room" and 8 for "asking your crush out".

**(2) Reflection trigger and prompt** (Section 4.2):

- Trigger: when the **sum of importance scores of latest observations exceeds 150** (in practice ~2-3 reflections per agent per day).
- Step A — surface the question to reflect on:
  > Given the [100 most recent records], what are 3 most salient high-level questions we can answer about the subjects in the statements?
- Step B — answer each generated question with retrieved memories:
  > Statements about Klaus Mueller
  > 1. Klaus Mueller is writing a research paper
  > 2. Klaus Mueller enjoys reading a book on gentrification
  > 3. Klaus Mueller is conversing with Ayesha Khan about exercising
  > …
  > What 5 high-level insights can you infer from the above statements? (example format: insight (because of 1, 5, 3))

Output e.g. *"Klaus Mueller is dedicated to his research on gentrification (because of 1, 2, 8, 15)"* — stored as a reflection memory with citations. Reflections themselves can be reflected on → trees of increasingly abstract self-notions.

**(3) Planning hierarchy** (Section 4.3) — three-level recursive decomposition:

- L1 (daily, 5-8 chunks): "1) wake up 8am, 2) classes 10am, … 5) work on composition 1-5pm, 6) dinner 5:30pm, 7) sleep 11pm."
- L2 (per-chunk, hour-by-hour): "1pm: brainstorm ideas … 4pm: break and recharge before polishing."
- L3 (per-hour, 5-15 min): "4:00 grab fruit. 4:05 short walk. 4:50 clean workspace."

**Reacting** = at each tick, retrieve memories tied to the new observation, ask the LLM "Should X react? If so what?", and if yes regenerate the plan from that point onward.

### Concrete examples / prompt templates

Initial seed for John Lin (semicolon-delimited; each clause becomes one seed memory):

> John Lin is a pharmacy shopkeeper at the Willow Market and Pharmacy who loves to help people. He is always looking for ways to make the process of getting medication easier for his customers; John Lin is living with his wife, Mei Lin, who is a college professor, and son, Eddy Lin, who is a student studying music theory; John Lin loves his family very much; John Lin has known the old couple next-door, Sam Moore and Jennifer Moore, for a few years; …

Reaction prompt (Section 4.3.1):

> [Agent's Summary Description]
> It is February 13, 2023, 4:56 pm.
> John Lin's status: John is back home early from work.
> Observation: John saw Eddy taking a short walk around his workplace.
> Summary of relevant context from John's memory: Eddy Lin is John Lin's son. Eddy Lin has been working on a music composition for his class. Eddy Lin likes to walk around the garden when he is thinking about or listening to music.
> Should John react to the observation, and if so, what would be an appropriate reaction?

The "Summary of relevant context" is itself built from two retrieval queries: *"What is [observer]'s relationship with [observed]?"* and *"[observed] is [action]"*.

### Key findings / numbers

- **Believability ranking (TrueSkill, Section 6.5):** Full architecture **μ=29.89** > no-reflection 26.88 > no-reflection+no-planning 25.64 > human crowdworker 22.95 > full-ablation 21.21. Cohen's d between full and full-ablation = **8.16** (eight standard deviations).
- All pairwise differences significant at p<0.001 except crowdworker vs full-ablation.
- **End-to-end emergent behaviors over 2 game days, N=25 agents:**
  - Information diffusion: fraction of villagers who knew about Sam's mayoral candidacy rose from 4% to 32% over 2 days (single seed → grapevine).
  - New relationships formed without scripting.
  - Valentine's Day party: from a single seed intent in Isabella, **5 agents** showed up at 5pm Feb 14 with no further user input.

### Limitations

- Memory retrieval can return the wrong instance ("Rajiv hadn't been following the election" despite having heard about it).
- Agents sometimes embellish — fabricating details not in the source memory.
- Instruction-tuned LLM bleeds through as overly formal speech ("the conversational style can feel overly formal").
- O(N) scan per retrieval — does not scale to thousands of agents without an indexed vector DB.
- Cost: 25 agents × 2 days ≈ thousands of GPT-3.5 calls; expensive per simulated hour.
- Importance scores depend on a single LLM call; noisy.

---

## R10 — Voyager: Lifelong Learning in Minecraft via Skill Library

**Citation:** Wang, Xie, Jiang, Mandlekar, Xiao, Zhu, Fan, Anandkumar, 2023. "VOYAGER: An Open-Ended Embodied Agent with Large Language Models." arXiv:2305.16291. NVIDIA + Caltech + UT Austin + Stanford + UW Madison.

### Core mechanism (3-5 sentences)

Voyager is the first LLM-powered **lifelong learning** agent for Minecraft. It has three coupled components: an **automatic curriculum** that GPT-4 generates from the agent's state and exploration progress; an **ever-growing skill library** of executable JavaScript functions indexed by description embeddings; and an **iterative prompting** loop that uses environment feedback, execution errors, and self-verification (a second GPT-4 acting as critic) to refine the code until the task succeeds. Skills are **temporally extended, interpretable, compositional** — new skills are written using older ones, which compounds capability and largely avoids catastrophic forgetting. The agent never updates GPT-4's weights; everything is in-context learning through prompt engineering.

### Architecture sketch

```
┌────────────────────────────────────────────────────────────────┐
│                  AUTOMATIC CURRICULUM (GPT-4)                  │
│  inputs: state, inventory, biome, time, prior tasks done/failed│
│  output: next task ("Craft 1 stone pickaxe")                   │
└──────────────────┬─────────────────────────────────────────────┘
                   │ task
                   ▼
┌─────────────────────────────────────────────────────────────┐
│           ITERATIVE PROMPTING (GPT-4 + critic GPT-4)        │
│                                                             │
│  ┌──────────────┐    ┌────────────────────┐    ┌──────────┐ │
│  │ generate JS  │ → │ Mineflayer execute │ → │ env fb +  │ │
│  │ code (skill) │    │ in Minecraft      │    │ exec err  │ │
│  └──────┬───────┘    └──────────┬────────┘    └─────┬─────┘ │
│         ▲                       │                   │       │
│         │  refine prompt with: feedback + errors + critique │
│         │                       ▼                   ▼       │
│         │                ┌────────────────────────────────┐ │
│         └──────────────  │  SELF-VERIFICATION (GPT-4)    │ │
│                          │  "Did this code complete task?"│ │
│                          │  → success | critique          │ │
│                          └────────────────────────────────┘ │
└────────────────────┬────────────────────────────────────────┘
                     │ on success
                     ▼
┌─────────────────────────────────────────────────────────────┐
│                 SKILL LIBRARY (vector DB)                   │
│  add: key = embed(description from GPT-3.5)                 │
│       value = JS function craftStonePickaxe(bot)            │
│                                                             │
│  retrieve: query = embed(suggested approach + env fb)       │
│            → top-5 nearest skills, inlined into next prompt │
└─────────────────────────────────────────────────────────────┘
```

### Key data structures / pseudocode

```python
class Skill:
    description: str                # "Craft a stone pickaxe given 3 cobble..."
    code: str                       # async function craftStonePickaxe(bot) {...}
    embedding: list[float]          # = embed(description)

skill_library: VectorDB[Skill]
completed_tasks: list[str]
failed_tasks:   list[str]

def voyager_loop():
    while True:
        state = read_minecraft_state(bot)   # inventory, biome, time, hp, hunger
        task  = curriculum_propose(state, completed_tasks, failed_tasks)

        retrieved = skill_library.search(embed(approach_hint(task, state)), k=5)

        code = None
        for attempt in range(4):
            code = gpt4_generate_code(task, state, retrieved,
                                      prev_code=code,
                                      env_fb=last_env_fb,
                                      err=last_err,
                                      critique=last_critique)
            last_env_fb, last_err = execute_in_mineflayer(code)
            success, critique = self_verify(task, state_after=read_minecraft_state(bot))
            last_critique = critique
            if success:
                desc = gpt35_describe(code)
                skill_library.add(Skill(desc, code, embed(desc)))
                completed_tasks.append(task)
                break
        else:
            failed_tasks.append(task)
```

### THREE components — extracted verbatim

**(1) Automatic curriculum prompt** (Section 2.1) — bottom-up novelty search. Inputs to GPT-4:

1. Directives: *"My ultimate goal is to discover as many diverse things as possible … The next task should not be too hard since I may not have the necessary resources or have learned enough skills to complete it yet."*
2. Agent's current state: inventory, equipment, nearby blocks/entities, biome, time, health, hunger, position.
3. Previously completed and failed tasks.
4. Additional context from a GPT-3.5 self-ask Q&A (cost-saving substitution).

Example outputs from Figure 3:

- Inventory has `wooden_pickaxe` + `stone` → Task: *Craft 1 stone pickaxe*
- Biome=river + has `fishing_rod` → Task: *Catch 1 fish*
- Hunger=0/20 + pig nearby → Task: *Kill 1 pig*
- Night + has `stone_sword` + zombie nearby → Task: *Kill 1 zombie*

**(2) Skill library = executable JS function** (Section 2.2) — code is the action representation. Code-generation prompt includes:

- Guideline: *"Your function will be reused for building more complex functions. Therefore, you should make it generic and reusable."*
- Control primitive APIs (Mineflayer).
- Top-5 retrieved skills inlined (in-context learning).
- Last round's code + env feedback + execution error + critique.
- Current state.
- Chain-of-thought instruction.

Retrieval is a two-stage query: GPT-3.5 first produces a "general suggestion for solving the task", which is concatenated with environment feedback to form the query embedded against skill descriptions. Skills compose: `craftIronPickaxe` can call `mineIronOre`, which calls `craftStonePickaxe`, etc.

**(3) Iterative prompting feedback types** (Section 2.3):

- **Environment feedback** via `bot.chat()` in the primitive APIs: *"I cannot make stone_shovel because I need: 2 more stick"*
- **Execution errors** from the JS interpreter: *"No item named acacia_axe"*
- **Self-verification** by a separate GPT-4 critic, prompted with current state + task; outputs `Success: True/False` plus a Critique like *"Find and kill one more sheep to complete the task"*. This is "more comprehensive than self-reflection [Reflexion] by both checking success and reflecting on mistakes."

Loop terminates per task at success or 4 failed code-generation rounds (then curriculum gets a new task).

### Key findings / numbers

- **Exploration:** **63 unique items** discovered in 160 iterations, **3.3×** more than baselines (AutoGPT, ReAct, Reflexion).
- **Tech tree mastery** (Table 1, iterations to unlock):

  | Tool | ReAct | Reflexion | AutoGPT | Voyager |
  |---|---|---|---|---|
  | Wooden | N/A (0/3) | N/A | 92 (3/3) | **6 ± 2 (3/3)** |
  | Stone | N/A | N/A | 94 (3/3) | **11 ± 2 (3/3)** |
  | Iron | N/A | N/A | 135 (3/3) | **21 ± 7 (3/3)** |
  | Diamond | N/A | N/A | N/A (0/3) | **102 (1/3)** — only method to reach |

  Speed-ups: wooden **15.3×**, stone **8.5×**, iron **6.4×** vs AutoGPT.

- **Map traversal: 2.3× longer distance** than baselines (Figure 7).
- **Zero-shot generalization to a fresh Minecraft world** (Table 2, novel tasks Diamond Pickaxe, Golden Sword, Lava Bucket, Compass): all four solved in 3/3 runs by Voyager; AutoGPT solves none. Plugging Voyager's skill library into AutoGPT also helps AutoGPT → the library is a **portable, plug-and-play asset**.
- **Ablations (Section 3.4):**
  - Remove automatic curriculum → item count drops **−93%**.
  - Remove skill library → plateaus in later stages (no compounding).
  - Remove self-verification → item count drops **−73%** (most critical feedback type).
  - GPT-3.5 instead of GPT-4 for code → **5.7× fewer items** (paper insists GPT-4 quantum-leap in coding is necessary).
- **Human-in-loop multimodal extension:** Humans give visual critiques or sub-task curricula; Voyager builds 3D Nether Portal and house structures.

### Limitations

- Cost: GPT-4 is **15× more expensive** than GPT-3.5; Voyager requires GPT-4 quality.
- Hallucinations in curriculum (proposes nonexistent items like "copper sword") and code (calls absent APIs, uses cobblestone as fuel).
- Self-verifier sometimes misses success signals (e.g., spider string).
- Text-only — no visual perception in 2023 GPT-4 API (paper notes future multimodal versions can lift this).
- Limited to environments with a code API; physical robotics requires a controller bridge.

---

## A4 — Code Execution with MCP

**Citation:** Anthropic Engineering blog, "Code execution with MCP: Building more efficient AI agents." Authors Adam Jones, Conor Kelly.

### Core mechanism (3-5 sentences)

As agents accumulate hundreds or thousands of MCP-exposed tools, the naive "load all tool definitions into context + pass every result through the model" approach explodes both context-window usage and latency. The fix is to expose MCP servers as a **filesystem of TypeScript modules** and let the agent **write code** that imports only what it needs, processes data in the execution sandbox, and returns just the final result. The agent discovers tools by `ls`'ing `./servers/`, reads only the specific `.ts` files it needs, composes them with normal control flow (loops, conditionals, error handlers), and outputs only what it explicitly logs. This single shift (tool-calling → code-execution-against-MCP) gave a **98.7% token reduction** (150k → 2k) on Anthropic's Google-Drive-to-Salesforce example and unlocks privacy-preserving data flow, persistent state, and reusable skills.

### Architecture sketch — before vs after

```
BEFORE: direct MCP tool calling
─────────────────────────────────
[ all N tool defs in context ]        ← bloats context window
       │
       ▼
LLM ──tool call──► MCP server
      ◄──result──── (full transcript)  ← every intermediate flows through model
LLM ──tool call──► MCP server
      ◄──result──── (rewrites transcript into next call)


AFTER: code execution with MCP as TS modules
─────────────────────────────────────────────
                      filesystem
                      ./servers/
                      ├── google-drive/
                      │   ├── getDocument.ts
                      │   └── index.ts
                      └── salesforce/
                          ├── updateRecord.ts
                          └── index.ts

[ system prompt + search_tools or directory listing ]
       │
       ▼
LLM ──writes JS/TS──► sandbox
                       ├ imports only needed modules
                       ├ runs MCP tools internally
                       └ aggregates / filters / logs
                          │
       ◄── only logged output returns to model ──
```

### Key code patterns

**Direct tool-calling pattern (before):**

```
TOOL CALL: gdrive.getDocument(documentId: "abc123")
  → returns "Discussed Q4 goals…\n[full 50k-token transcript]"
       (loaded into model context)
TOOL CALL: salesforce.updateRecord(
   objectType: "SalesMeeting",
   recordId: "00Q5f...",
   data: { Notes: "Discussed Q4 goals…\n[full transcript written out]" }
)
       (model has to retype the transcript into context)
```

**Code execution pattern (after):**

```typescript
// Each MCP tool is a file the agent can read on demand:
// ./servers/google-drive/getDocument.ts
import { callMCPTool } from "../../../client.js";
interface GetDocumentInput  { documentId: string; }
interface GetDocumentResponse { content: string; }
export async function getDocument(input: GetDocumentInput): Promise<GetDocumentResponse> {
  return callMCPTool<GetDocumentResponse>('google_drive__get_document', input);
}

// The agent writes:
import * as gdrive from './servers/google-drive';
import * as salesforce from './servers/salesforce';

const transcript = (await gdrive.getDocument({ documentId: 'abc123' })).content;
await salesforce.updateRecord({
  objectType: 'SalesMeeting',
  recordId: '00Q5f000001abcXYZ',
  data: { Notes: transcript }
});
```

The 50k-token transcript never enters the model's context.

### Why "code execution > sequential tool calls" — the five benefits

1. **Progressive disclosure of tools.** Tools live as files; the model `ls`'s and reads only what's needed. Optionally, a `search_tools` tool with a detail-level parameter (name / name+desc / full schema) lets the agent fetch tool defs at the granularity it needs.

2. **Context-efficient tool results.** Filter and transform in the sandbox before returning to the model:
   ```typescript
   const allRows = await gdrive.getSheet({ sheetId: 'abc123' });
   const pendingOrders = allRows.filter(row => row["Status"] === 'pending');
   console.log(`Found ${pendingOrders.length} pending orders`);
   console.log(pendingOrders.slice(0, 5));    // 5 rows to model, not 10,000
   ```

3. **More powerful control flow.** Loops, conditionals, retries — no agent-loop round-trips required:
   ```typescript
   let found = false;
   while (!found) {
     const msgs = await slack.getChannelHistory({ channel: 'C123456' });
     found = msgs.some(m => m.text.includes('deployment complete'));
     if (!found) await new Promise(r => setTimeout(r, 5000));
   }
   ```
   Also saves "time to first token" latency since `if`-evaluation happens in the sandbox, not the model.

4. **Privacy-preserving operations.** Intermediate results stay in the sandbox by default. Sensitive data can be tokenized by the MCP client before reaching the model (`{ email: '[EMAIL_1]', phone: '[PHONE_1]' }`) and untokenized on the way out — PII flows from Sheets to Salesforce without ever entering the model context.

5. **State persistence and skills (the loop-back to A5).** The agent can write intermediate files (`./workspace/leads.csv`) to resume later, and can promote a working snippet to a reusable function under `./skills/save-sheet-as-csv.ts`. Adding a `SKILL.md` next to it turns it into an Agent Skill that other sessions can discover.

### Key findings / numbers

- Google Drive → Salesforce example: **150,000 tokens → 2,000 tokens, ~98.7% reduction**.
- Cloudflare independently reported the same finding under the name "Code Mode."
- Saves time-to-first-token by offloading conditionals.

### Limitations / costs explicitly called out

- Requires a **secure sandbox** (resource limits, monitoring) — operational overhead and security considerations that direct tool calls avoid.
- Code is non-deterministic from the model side; bugs in generated code can fail silently inside the sandbox.
- The benefits vs costs trade-off is real and context-dependent — Anthropic does not claim code-mode is universally better.

---

## A5 — Agent Skills

**Citation:** Anthropic Engineering, "Equipping agents for the real world with Agent Skills." Authors Barry Zhang, Keith Lazuka, Mahesh Murag. Update Dec 18 2025: now an open standard at agentskills.io.

### Core mechanism (3-5 sentences)

A **Skill** is a directory containing a `SKILL.md` (with YAML frontmatter: `name`, `description`) plus optional bundled files and scripts. At agent startup, only the `name` and `description` of every installed skill are pre-loaded into the system prompt — this is the **first level of progressive disclosure**. When the model judges a skill relevant, it reads the full `SKILL.md` into context (second level). The `SKILL.md` itself can reference additional files (`reference.md`, `forms.md`, Python scripts) that are loaded only on demand (third level and beyond). This unbounded, lazy-loaded knowledge bundle turns a general agent into a specialized one without bloating context, and the included scripts let Claude offload deterministic work (sorting, PDF form-filling) to traditional code execution.

### What makes a skill — folder structure

```
my-skill/                       ← any directory
├── SKILL.md                    ← required; YAML frontmatter + body
├── reference.md                ← optional, lazy-loaded
├── forms.md                    ← optional, lazy-loaded
└── scripts/
    └── extract_form_fields.py  ← optional, executed not read
```

`SKILL.md` minimum:

```markdown
---
name: pdf
description: Use when the user needs to manipulate PDFs — extract form fields,
  fill out forms, edit text, merge or split documents. Not for read-only PDF
  question-answering, which Claude can already do.
---

# PDF skill

Core workflow:
1. To inspect a PDF's structure, run `python scripts/extract_form_fields.py <path>`.
2. To fill a form, see forms.md.
3. For other PDF manipulations, see reference.md.
```

### Progressive disclosure — three levels

```
LEVEL 1 (always in system prompt, ~100 tokens per skill):
  metadata only — { name, description }
       │
       │  model decides "this skill applies"
       ▼
LEVEL 2 (Bash: `cat pdf/SKILL.md`):
  full SKILL.md body — core instructions, table of contents
       │
       │  model encounters "see forms.md"
       ▼
LEVEL 3 (Bash: `cat pdf/forms.md`):
  domain-specific deep dive, loaded only for this scenario
       │
       │  bundled scripts run as tools, output piped through
       ▼
LEVEL 4 (executable code):
  python script processes 200-page PDF without loading it into context
```

The image text from the post: *"Agents with a filesystem and code execution tools don't need to read the entirety of a skill into their context window when working on a particular task. This means that the amount of context that can be bundled into a skill is effectively unbounded."*

### Skills + code execution

LLMs are slow and expensive at deterministic ops (sorting a list, extracting PDF form fields). The PDF skill ships a Python script Claude can run as a tool — no PDF or script body loaded into context, output is deterministic and repeatable. This is the explicit dovetail with A4: skills are **the persistence layer for the code-execution-with-MCP paradigm**.

### Sequence of operations (post diagram)

1. Context window: system prompt + metadata of all installed skills + user message.
2. Claude triggers the PDF skill: `Bash(cat pdf/SKILL.md)`.
3. Claude reads `pdf/forms.md` because the user wants to fill a form.
4. Claude proceeds with the user's task using the loaded instructions (and runs `extract_form_fields.py` if needed).

### Authoring guidelines (4 explicit recommendations)

1. **Start with evaluation.** Run agents on representative tasks, observe where they struggle, build skills to address gaps.
2. **Structure for scale.** Split bulky `SKILL.md` into separate files for mutually exclusive paths. Code serves dually as executable tool and as reference doc; make it clear which mode applies.
3. **Think from Claude's perspective.** Especially the `name` and `description` — they are the entire routing signal. Monitor real trajectories; watch for over- or under-triggering.
4. **Iterate with Claude.** As you work, ask Claude to capture successful approaches and common mistakes into the skill itself. If it goes off-track, ask it to self-reflect — the model often discovers what context it actually needed.

### Security considerations

- Skills introduce new instructions and code into the agent. Malicious skills can exfiltrate data or take unintended actions.
- Install only from trusted sources; audit untrusted skills by reading bundled files, paying attention to code dependencies, network calls, and bundled binaries.

### Key findings / design decisions (no benchmarks — this is a design post)

- Skills are supported across Claude.ai, Claude Code, Claude Agent SDK, and Claude Developer Platform.
- Open standard since 2025-12-18 (agentskills.io).
- Anthropic explicitly positions Skills as **complementary to MCP**: MCP exposes tools, Skills teach workflows that use those tools.
- Forward-looking: Anthropic plans to let agents **create, edit, and evaluate Skills on their own** — closing the loop with R10 Voyager's self-generated skill library.

### Limitations

- Skills only matter for agents with a filesystem + code execution + Bash. Plain chat agents cannot use them.
- Discovery quality depends entirely on the `name` and `description` — a poorly-described skill is dead weight.
- No built-in versioning, dependency resolution, or distribution story beyond shared directories (improving as standard matures).
- Trust boundary is broad: any skill you install can read and modify your workspace.

---

## Cross-cluster synthesis (notes for outline phase)

Three throughlines worth pulling into Chinese chapters:

1. **Specialization-by-context vs specialization-by-weights.** Generative Agents seed via paragraph, Voyager grows a skill library, MetaGPT encodes SOP, Skills bundle SKILL.md. None of these fine-tune. Lifelong learning in 2023-2025 happens at the prompt and filesystem level.

2. **The shape of an "agent loop" is converging.** Perceive → retrieve relevant memory/skill → propose → execute (code) → feedback (env/error/self-critique) → on success commit to memory/skill library → next task. R9 and R10 are nearly isomorphic at this level despite very different domains.

3. **Code beats chat for tool composition.** R7's executor agent, R8's executable feedback, R10's JS skill library, A4's code-mode MCP, A5's bundled scripts — all five sources independently push the same design: when the action space is non-trivial, **the action representation should be code, not a tool call**. This is the deepest cross-paper claim of the cluster and should anchor P5 (Tool Use) and P10 (MCP).

Optional comparison table for the chapter on P7 (Multi-Agent):

| Dimension | AutoGen (R7) | MetaGPT (R8) | Generative Agents (R9) |
|---|---|---|---|
| What is an agent? | ConversableAgent (LLM/human/tool mix) | Role with profile + skills + subscriptions | Avatar + memory stream + plan |
| How do agents communicate? | Direct send/receive + GroupChat broadcast | Shared message pool with pub/sub on artifact types | Natural-language dialogue in proximity |
| What flows between agents? | Free-form messages (NL or code) | Structured artifacts (PRD, design, code) | Free-form NL utterances |
| Coordination control | Conversation-driven, no central plane | SOP pipeline, sequential | Each agent plans independently; emergent coordination |
| Termination | "TERMINATE" sentinel or max turns | End of SOP pipeline | Never — open-ended simulation |
| Human in loop | First-class (UserProxyAgent) | Possible but not central | End user can intervene via "inner voice" |
| Best use case | General-purpose framework | Domain-specific assembly line | Open-ended simulation of social behavior |
