# Cluster A — Cross-vendor Digest

Sources:
- **A1** = Anthropic, Schluntz & Zhang, "Building Effective AI Agents"
- **A2** = Anthropic, Applied AI team, "Effective context engineering for AI agents"
- **A3** = Anthropic, Aizawa et al., "Writing effective tools for AI agents-using AI agents"
- **O1** = OpenAI, "A Practical Guide to Building Agents"
- **L1** = Lilian Weng, "LLM Powered Autonomous Agents" (Jun 2023)
- **N1** = Andrew Ng, The Batch Issue 242 (Reflection-focused; 4-patterns framing)
- **P1** = Philipp Schmid, "Zero to One: Learning Agentic Patterns"

## Source coverage matrix

| Pattern | A1 | A2 | A3 | O1 | L1 | N1 | P1 |
|---|---|---|---|---|---|---|---|
| 1. Prompt Chaining | ✓ deep | — | — | — | — | — | ✓ deep |
| 2. Routing | ✓ deep | — | — | ✓ light | — | — | ✓ deep |
| 3. Parallelization | ✓ deep | ✓ (sub-agents) | — | — | — | — | ✓ deep |
| 4. Reflection | ✓ (evaluator-optimizer) | — | — | — | ✓ deep | ✓ deep | ✓ deep |
| 5. Tool Use | ✓ | ✓ | ✓ deep | ✓ deep | ✓ deep | ✓ | ✓ deep |
| 6. Planning | ✓ (orchestrator-workers) | — | — | ✓ light | ✓ deep | ✓ | ✓ deep |
| 7. Multi-Agent Collaboration | — | ✓ (sub-agents) | — | ✓ deep | ✓ (generative agents) | ✓ | ✓ deep |
| 8. Memory Management | — | ✓ deep | — | — | ✓ deep | — | — |
| 9. Learning and Adaptation | — | — | — | — | ✓ (CoH, AD) | — | — |
| 10. Model Context Protocol (MCP) | ✓ light | ✓ light | ✓ deep | — | — | — | — |
| 11. Goal Setting and Monitoring | ✓ light | — | — | ✓ | ✓ (AutoGPT) | — | ✓ light |
| 12. Exception Handling and Recovery | ✓ light | — | ✓ (errors) | ✓ | ✓ (Reflexion) | — | ✓ |
| 13. Human-in-the-Loop | ✓ | — | — | ✓ deep | — | — | — |
| 14. Knowledge Retrieval (RAG) | ✓ (augmented LLM) | ✓ (just-in-time) | — | ✓ (data tools) | ✓ (MIPS) | — | ✓ light |
| 15. Inter-Agent Communication (A2A) | — | — | — | ✓ (handoffs) | ✓ (generative agents) | — | ✓ (handoffs) |
| 16. Resource-Aware Optimization | ✓ light | ✓ deep | ✓ deep | ✓ | ✓ light | — | ✓ light |
| 17. Reasoning Techniques (CoT/ToT/Self-Consistency) | — | — | ✓ light (CoT in evals) | — | ✓ deep | — | — |
| 18. Guardrails / Safety | ✓ light | — | ✓ light | ✓ deep | ✓ light (ChemCrow risks) | — | ✓ light |
| 19. Evaluation and Monitoring | ✓ | ✓ light | ✓ deep | ✓ | ✓ (API-Bank) | — | ✓ light |
| 20. Prioritization | — | ✓ (attention budget) | — | — | ✓ (memory retrieval) | — | — |
| 21. Exploration and Discovery | ✓ light (agent loop) | ✓ (progressive disclosure) | — | — | ✓ (ToT, generative agents) | — | — |

---

## Pattern 1: Prompt Chaining

**Canonical definition:** Decompose a task into a fixed, linear sequence of LLM calls; each call processes the previous output. Optional programmatic "gates" validate intermediate steps. [A1, P1]

**Key insights:**
- [A1] Explicit tradeoff: trade latency for higher accuracy by making each step an easier sub-task
- [A1] Gates between steps catch drift early (e.g., outline must meet criteria before drafting)
- [P1] Best for tasks with predictable, sequential subtasks — not for branching logic
- [P1] Real example: summarize → translate; outline → validate → write

**Quotable:**
> "The main goal is to trade off latency for higher accuracy, by making each LLM call an easier task." [A1]
> "The output of one LLM call sequentially feeds into the input of the next LLM call." [P1]

**Workflow vs agent:** **Workflow** — predefined code path, no model-directed control flow.

**Convergence/Divergence:** A1 and P1 agree completely. A1 emphasizes programmatic gates; P1 emphasizes the structured I/O contract between stages. Neither L1 nor N1 names this pattern explicitly (they treat it as a degenerate planning case).

---

## Pattern 2: Routing

**Canonical definition:** A classifier (LLM or traditional model) inspects input and dispatches it to one of N specialized downstream handlers, each with its own prompt/model/tools. [A1, P1, O1]

**Key insights:**
- [A1] Two motivations: separation of concerns AND tiered cost optimization (Haiku for easy queries, Sonnet for hard)
- [A1] Without routing, optimizing one input type can hurt others — routing prevents prompt-bloat
- [P1] When routed, the selected agent "takes over" the request — no synthesis back to router
- [O1] Closely related to handoffs in decentralized multi-agent pattern (handoff = routing where the receiver is itself an agent)

**Quotable:**
> "Without this workflow, optimizing for one kind of input can hurt performance on other inputs." [A1]
> "An initial LLM acts as a router, classifying the user's input and directing it to the most appropriate specialized task or LLM." [P1]

**Workflow vs agent:** **Workflow** — fixed dispatch table, even when the classifier itself is an LLM.

**Convergence/Divergence:** Universal agreement. A1 uniquely frames routing as a cost-tiering tool. O1 reframes routing as "handoff" once the receivers are agents (decentralized pattern).

---

## Pattern 3: Parallelization

**Canonical definition:** Run multiple LLM calls concurrently — either on independent sub-tasks (**sectioning**) or on the same task for diverse outputs (**voting**) — then aggregate. [A1, P1]

**Key insights:**
- [A1] Two distinct variations with different semantics: sectioning (divide-and-conquer) vs voting (consensus/diversity)
- [A1] Splitting "guardrails + response" into parallel calls outperforms one LLM doing both
- [A2] Sub-agent architectures are a parallelization pattern at the agent level — each sub-agent has clean context, returns 1-2k token summaries from 10k+ token exploration
- [P1] Aggregator LLM synthesizes parallel branches — map-reduce flavor
- [A2] Multi-agent research system showed "substantial improvement over single-agent systems on complex research tasks"

**Quotable:**
> "LLMs generally perform better when each consideration is handled by a separate LLM call, allowing focused attention on each specific aspect." [A1]
> "Each subagent might explore extensively, using tens of thousands of tokens or more, but returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)." [A2]

**Workflow vs agent:** Both — sectioning/voting is workflow; sub-agent fan-out can be agentic (lead agent decides when to spawn).

**Convergence/Divergence:** A1's sectioning/voting taxonomy is the cleanest. A2 elevates it to a context-management technique. P1 emphasizes latency benefits; A2 emphasizes context-isolation benefits.

---

## Pattern 4: Reflection

**Canonical definition:** An agent (or pair of agents) critiques its own output and iterates. Same pattern as **Evaluator-Optimizer** in A1, **Self-Refine/Reflexion/CRITIC** in N1/L1. [A1, N1, P1, L1]

**Key insights:**
- [N1] "Relatively basic type of agentic workflow" but "delighted by how much it improved my applications' results"
- [N1] Three flavors: (1) single-LLM self-critique, (2) tool-augmented reflection (run unit tests, web-check facts), (3) two-agent generator/critic split
- [A1] Two preconditions for fit: human feedback demonstrably improves the response, AND the LLM can produce feedback of that quality
- [L1] Reflexion adds a heuristic that detects hallucination (consecutive identical actions) or inefficient planning and resets the trial
- [L1] Chain of Hindsight presents a model with a sequence of past outputs ranked by feedback, training it to extrapolate the improvement trajectory
- [P1] Explicitly equates Reflection with Evaluator-Optimizer — confirms the cross-vendor naming collapse

**Quotable:**
> "What if you automate the step of delivering critical feedback, so the model automatically criticizes its own output and improves its response? This is the crux of Reflection." [N1]
> "This is analogous to the iterative writing process a human writer might go through when producing a polished document." [A1]

**Workflow vs agent:** **Workflow** — fixed generate→critique→regenerate loop with exit condition (PASS or max iterations).

**Convergence/Divergence:** Strong convergence that Reflection = Evaluator-Optimizer = Self-Refine. L1 adds the academic lineage (Reflexion, CoH, AD) showing reflection can also be a *training* signal, not just an inference-time loop. N1 and P1 emphasize the inference-time loop.

---

## Pattern 5: Tool Use

**Canonical definition:** LLM invokes external functions/APIs (via structured output, e.g., JSON function calls) to act on or perceive the world beyond its training data. [All sources]

**Key insights:**
- [A3] Tools are a *new* kind of software: "a contract between deterministic systems and non-deterministic agents" — fundamentally different from APIs for humans or other software
- [A3] Don't 1-to-1 wrap existing APIs. Build tools for agent affordances: `get_customer_context` beats `get_customer_by_id` + `list_transactions` + `list_notes`
- [A3] Token efficiency matters: pagination, filtering, truncation defaults, `response_format` enum (concise vs detailed)
- [A3] Namespacing (prefix/suffix) materially affects tool selection accuracy
- [A3] Return semantic identifiers (names) not opaque IDs (UUIDs) — significantly reduces hallucination
- [A1] ACI (Agent-Computer Interface) deserves the same engineering investment as HCI; poka-yoke your tools
- [L1] MRKL framing: LLM as router to expert modules (neural or symbolic) — knowing *when* to use a tool is as crucial as knowing *how*
- [L1] HuggingGPT shows tools-as-models: LLM picks among many model "experts"
- [O1] Three tool types: data, action, orchestration (agents-as-tools)

**Quotable:**
> "Tools are a new kind of software which reflects a contract between deterministic systems and non-deterministic agents." [A3]
> "More tools don't always lead to better outcomes... If a human engineer can't definitively say which tool should be used in a given situation, an AI agent can't be expected to do better." [A2/A3]
> "When [...] external symbolic tools can work reliably, knowing when to and how to use the tools are crucial." [L1]

**Workflow vs agent:** Foundational primitive — appears in both. Tool use in a fixed sequence = workflow; tool use in a model-driven loop = agent.

**Convergence/Divergence:** All sources agree tool use is foundational. A3 is by far the deepest: it argues ACI design dominates everything else (more time spent on tools than on prompts for SWE-bench). L1 historicizes (MRKL → Toolformer → HuggingGPT → ChatGPT plugins). P1 and O1 give the practical function-calling mechanics. A clear divergence: A3 says **build fewer, consolidated tools**; vanilla MCP server practice often adds many thin wrappers.

---

## Pattern 6: Planning

**Canonical definition:** Decompose a complex goal into a (dynamic) list of subtasks before execution. May be hierarchical (orchestrator-workers) or sequential (CoT-style). [A1, L1, P1]

**Key insights:**
- [A1] Orchestrator-Workers: central LLM dynamically decomposes and delegates, then synthesizes. Differs from parallelization because subtasks are *not* pre-defined
- [L1] Three decomposition methods: simple prompting ("Steps for X.\n1."), task-specific instructions, or human input
- [L1] LLM+P: outsource planning to a classical PDDL planner for long-horizon problems
- [L1] Tree of Thoughts extends CoT into a search tree (BFS/DFS) with state evaluation
- [P1] Planning differs from Routing in that Planner generates a *multi-step plan*, not a single next-step choice
- [L1] Open challenge: "LLMs struggle to adjust plans when faced with unexpected errors, making them less robust compared to humans who learn from trial and error"
- [O1] Implicit in agent loops; explicit in multi-agent manager pattern

**Quotable:**
> "Whereas it's topographically similar, the key difference from parallelization is its flexibility—subtasks aren't pre-defined, but determined by the orchestrator." [A1]
> "Planning over a lengthy history and effectively exploring the solution space remain challenging." [L1]

**Workflow vs agent:** **Hybrid leaning agent** — Orchestrator-Workers is an agent pattern because subtasks are not pre-defined, but the overall envelope can be a workflow.

**Convergence/Divergence:** All sources cover planning but at different abstraction layers: L1 is research-academic (CoT, ToT, LLM+P), A1 is production-architectural (orchestrator-workers), P1 codifies it as a named pattern. L1 uniquely surfaces the open planning *fragility* problem.

---

## Pattern 7: Multi-Agent Collaboration

**Canonical definition:** Multiple specialized agents with distinct roles cooperate to achieve a shared goal, coordinated either by a central manager (manager pattern) or via direct handoffs (decentralized pattern). [O1, P1, A2, L1]

**Key insights:**
- [O1] Two canonical topologies: **Manager** (agents as tools, edges = tool calls) and **Decentralized** (agents as peers, edges = handoffs that transfer execution state)
- [O1] Don't jump to multi-agent prematurely: "maximize a single agent's capabilities first." Split only when prompts get unwieldy or tools overlap
- [O1] Practical splitting signals: complex if-then-else branches, tool overload (similarity matters more than count — some succeed with 15+ distinct tools)
- [A2] Sub-agent architecture as context-isolation strategy (not just decomposition) — lead agent stays on plan; sub-agents handle deep dives
- [L1] Generative Agents (Park et al.): 25 LLM-driven characters in a sandbox with memory + reflection + planning; emergent social behavior (info diffusion, relationship memory, party coordination)
- [P1] Coordinator/Manager vs Swarm topologies; explicit handoff field in structured output

**Quotable:**
> "More agents can provide intuitive separation of concepts, but can introduce additional complexity and overhead, so often a single agent with tools is sufficient." [O1]
> "The detailed search context remains isolated within sub-agents, while the lead agent focuses on synthesizing and analyzing the results." [A2]

**Workflow vs agent:** **Agent** — but the orchestration *between* agents can itself be a workflow (manager pattern with declarative graph) or fully dynamic (swarm).

**Convergence/Divergence:** O1 and P1 align almost perfectly on the manager/decentralized split. A2 reframes multi-agent as primarily a *context engineering* technique, not a decomposition strategy — meaningful angle shift. A1 conspicuously *does not* list multi-agent as a named pattern (sub-agents appear only in coding/research examples). L1 covers the simulation angle (Generative Agents).

---

## Pattern 8: Memory Management

**Canonical definition:** Strategies for persisting and retrieving information beyond the LLM's context window — short-term (in-context), long-term (external store), or hybrid. [L1, A2]

**Key insights:**
- [L1] Maps human memory taxonomy to LLM components: sensory ≈ embeddings, short-term ≈ in-context, long-term ≈ external vector store with MIPS retrieval
- [L1] ANN algorithms for fast retrieval: LSH, ANNOY, HNSW, FAISS, ScaNN
- [A2] **Compaction**: summarize conversation near context limit, restart with summary + N most recent items. Tune by maximizing recall first, then precision
- [A2] **Structured note-taking**: agent writes NOTES.md / to-do list / memory tool, reads it back after context resets. Claude Plays Pokémon tracks "1,234 steps in Route 1"
- [A2] **Tool result clearing**: lightest-touch compaction — drop raw tool outputs from history once they're stale
- [L1] Generative Agents retrieval: weighted sum of recency + importance + relevance scores
- [L1] Finite context length is a fundamental open limitation; even with vector stores, "representation power is not as powerful as full attention"

**Quotable:**
> "Long-term memory as the external vector store that the agent can attend to at query time, accessible via fast retrieval." [L1]
> "The art of compaction lies in the selection of what to keep versus what to discard, as overly aggressive compaction can result in the loss of subtle but critical context whose importance only becomes apparent later." [A2]

**Workflow vs agent:** Infrastructure layer for agents (mostly).

**Convergence/Divergence:** L1 gives the cognitive-science grounding and retrieval algorithms; A2 gives the production strategies (compaction, notes, sub-agents). Complementary, no conflict. Neither A1 nor O1 emphasizes memory as a top-level pattern.

---

## Pattern 9: Learning and Adaptation

**Canonical definition:** Mechanisms for an agent to improve over time, either through in-context experience or via fine-tuning on trajectories. [L1]

**Key insights:**
- [L1] **Chain of Hindsight (CoH)**: present the model with a sequence of past outputs ranked by feedback ratings; fine-tune to predict only the highest-ranked output. Model learns to extrapolate the improvement trajectory
- [L1] **Algorithm Distillation (AD)**: distill the *RL learning process itself* into a long history-conditioned policy. Cross-episode trajectories teach the model to learn in-context — "the next predicted action should lead to better performance than previous trials"
- [L1] AD demonstrates emergent in-context RL approaching RL² performance using only offline RL
- [A2] Implicit: "smarter models require less prescriptive engineering, allowing agents to operate with more autonomy" — capability scaling reduces the need for hand-crafted adaptation

**Quotable:**
> "Multi-episodic contexts of 2-4 episodes are necessary to learn a near-optimal in-context RL algorithm. The emergence of in-context RL requires long enough context." [L1]

**Workflow vs agent:** Orthogonal — this is about how the agent is *trained/updated*, not how it executes.

**Convergence/Divergence:** Only L1 covers this with depth. Production-oriented sources (A1, A3, O1, P1) treat learning as out of scope — they assume a fixed model. This is a clear gap the papers cluster will need to fill.

---

## Pattern 10: Model Context Protocol (MCP)

**Canonical definition:** An open protocol/standard for connecting LLM agents to external tools, data sources, and prompts via a client-server model. [A1, A2, A3]

**Key insights:**
- [A1] Positioned as one way to implement the "augmented LLM" building block; integration with a growing third-party ecosystem
- [A3] MCP can give agents "hundreds of tools" — making tool curation, namespacing, and token-efficient responses critical
- [A3] MCP-specific concerns: tool annotations to disclose open-world or destructive operations; namespacing across multiple MCP servers
- [A3] Best practice for MCP server tools: don't 1-to-1 wrap existing APIs; consolidate around agent workflows
- [A2] MCP servers count as part of the context state engineers must manage

**Quotable:**
> "The Model Context Protocol (MCP) can empower LLM agents with potentially hundreds of tools to solve real-world tasks. But how do we make those tools maximally effective?" [A3]

**Workflow vs agent:** Infrastructure/protocol — orthogonal to workflow-vs-agent distinction.

**Convergence/Divergence:** Only Anthropic sources cover MCP (Anthropic invented it). O1, P1, L1, N1 do not mention it. Expect this to be Anthropic-flavored throughout — note for balance in chapter writing.

---

## Pattern 11: Goal Setting and Monitoring

**Canonical definition:** Explicitly defining task goals and exit conditions, then monitoring progress against them throughout execution. [O1, A1, L1, P1]

**Key insights:**
- [O1] Every orchestration approach needs a "run" — a loop until an exit condition (final-output tool, no tool calls, error, max turns)
- [A1] "It's also common to include stopping conditions (such as a maximum number of iterations) to maintain control"
- [A1] During execution, agents must "gain 'ground truth' from the environment at each step" to assess progress
- [L1] AutoGPT system prompt explicitly enumerates goals 1-5 and instructs "Continuously review and analyze your actions"; "Every command has a cost, so be smart and efficient. Aim to complete tasks in the least number of steps."
- [P1] Reflection patterns naturally embed goal checks (PASS/FAIL evaluator)

**Quotable:**
> "Common exit conditions include tool calls, a certain structured output, errors, or reaching a maximum number of turns." [O1]
> "During execution, it's crucial for the agents to gain 'ground truth' from the environment at each step." [A1]

**Workflow vs agent:** Core to agent loops; less critical for workflows where structure already encodes goals.

**Convergence/Divergence:** No source treats goal-setting as a *standalone* pattern with capital letters — it's embedded in agent loop discussions everywhere. Likely needs framing from the papers cluster.

---

## Pattern 12: Exception Handling and Recovery

**Canonical definition:** Detect failures (tool errors, hallucination, infinite loops) and recover gracefully via retries, fallbacks, or escalation. [A1, L1, P1, A3]

**Key insights:**
- [A1] Agents need to "recover from errors" as a core capability; recommends extensive sandbox testing
- [P1] "Agency introduces inherent unpredictability and potential errors. Agentic systems must incorporate robust error logging, exception handling, and retry mechanisms, allowing the system (or the underlying LLM) a chance to self-correct"
- [A3] Helpful error responses guide recovery: "prompt-engineer your error responses to clearly communicate specific and actionable improvements, rather than opaque error codes or tracebacks"
- [L1] Reflexion's heuristic detects two failure modes: inefficient planning (too many steps without success) and hallucination (consecutive identical actions); can reset the trial
- [O1] Exceeding failure thresholds is a primary trigger for human handoff

**Quotable:**
> "Agentic systems must incorporate robust error logging, exception handling, and retry mechanisms, allowing the system (or the underlying LLM) a chance to self-correct." [P1]
> "Hallucination is defined as encountering a sequence of consecutive identical actions that lead to the same observation in the environment." [L1]

**Workflow vs agent:** Essential for both, but agents need it more (compounding errors).

**Convergence/Divergence:** Universal agreement that recovery is necessary; A3 uniquely emphasizes that error *message design* is part of tool engineering. L1 contributes the most concrete failure detectors (Reflexion).

---

## Pattern 13: Human-in-the-Loop

**Canonical definition:** Mechanism for transferring control to a human when the agent hits high-risk actions, exceeds failure thresholds, or needs clarification. [O1, A1]

**Key insights:**
- [O1] Two primary triggers: (1) exceeding failure thresholds, (2) high-risk actions (irreversible, sensitive, high-stakes — e.g., refunds, payments, cancellations)
- [O1] "Especially important early in deployment, helping identify failures, uncover edge cases, and establish a robust evaluation cycle"
- [A1] Agents "begin their work with either a command from, or interactive discussion with, the human user… Agents can then pause for human feedback at checkpoints or when encountering blockers"
- [O1] Tool safeguards assign risk ratings (low/medium/high) to each tool, triggering automated guardrail checks or human escalation
- [A1] Coding agent example: "human review remains crucial for ensuring solutions align with broader system requirements" even when automated tests pass

**Quotable:**
> "Human intervention is a critical safeguard enabling you to improve an agent's real-world performance without compromising user experience." [O1]
> "Agents can then pause for human feedback at checkpoints or when encountering blockers." [A1]

**Workflow vs agent:** Predominantly an agent concern (workflows already encode human checkpoints structurally).

**Convergence/Divergence:** O1 treats HITL most systematically (risk ratings, triggers). A1 frames it as a checkpoint/blocker pause. Both align that HITL is necessary, not optional. L1, N1, P1 don't treat it as a named pattern.

---

## Pattern 14: Knowledge Retrieval (RAG)

**Canonical definition:** Retrieve relevant external information (documents, DB rows, web pages) at runtime and inject into the LLM's context to ground responses. [A1, A2, L1, O1, P1]

**Key insights:**
- [A1] Retrieval is part of the foundational "augmented LLM" building block
- [A2] **Just-in-time retrieval** vs pre-inference embedding-based retrieval — agent maintains lightweight identifiers (file paths, queries) and fetches data on demand using tools
- [A2] Hybrid approach: pre-load high-priority context (e.g., CLAUDE.md), let agent use glob/grep/head/tail for the rest
- [A2] Folder hierarchies, naming conventions, timestamps act as metadata signals for both humans and agents
- [L1] MIPS (Maximum Inner Product Search) with ANN algorithms (LSH/ANNOY/HNSW/FAISS/ScaNN) is the standard substrate
- [O1] Data tools are one of three core tool types; query CRMs, PDFs, web search
- [P1] RAG with query decomposition is a parallelization use case

**Quotable:**
> "Rather than pre-processing all relevant data up front, agents built with the 'just in time' approach maintain lightweight identifiers (file paths, stored queries, web links, etc.) and use these references to dynamically load data into context at runtime using tools." [A2]
> "This approach mirrors human cognition: we generally don't memorize entire corpuses of information, but rather introduce external organization and indexing systems like file systems, inboxes, and bookmarks." [A2]

**Workflow vs agent:** Both. Workflow RAG = retrieve once before answer; agentic RAG = model decides when and how to search.

**Convergence/Divergence:** Field is converging on agentic/just-in-time RAG over pre-computed embedding retrieval (A2's explicit thesis). L1 documents the embedding infrastructure era; A2 documents the shift past it. Worth highlighting as a *trajectory* in the chapter.

---

## Pattern 15: Inter-Agent Communication (A2A)

**Canonical definition:** Protocols and patterns for agents to exchange messages, hand off control, or pass state to other agents. [O1, P1, L1]

**Key insights:**
- [O1] **Handoffs** are a one-way transfer of control + conversation state. In the OpenAI Agents SDK, a handoff is implemented as a tool/function call
- [O1] Decentralized pattern: any agent can hand off to any other; triage agent is a common entry point
- [O1] Optional handoff-back lets the receiving agent return control to the original
- [P1] Structured-output `handoff` field encodes which agent to invoke next
- [L1] Generative Agents communicate via natural-language statements injected into each other's observation streams — leads to emergent information diffusion
- [A2] Sub-agents return condensed summaries (1-2k tokens) to the lead agent; this is a constrained communication channel
- L1 (AutoGPT prompt): explicit `start_agent` / `message_agent` / `list_agents` commands

**Quotable:**
> "Handoffs are a one way transfer that allow an agent to delegate to another agent. In the Agents SDK, a handoff is a type of tool, or function." [O1]
> "Inter-agent communication can trigger new natural language statements." [L1, on Generative Agents]

**Workflow vs agent:** Multi-agent infrastructure layer.

**Convergence/Divergence:** O1 and P1 frame this as structured handoff (programming language constructs). L1 frames it as message-passing in a simulation. A2 frames it as compressed return-values. No formalized "A2A protocol" exists across sources — Google's A2A protocol is conspicuously not mentioned in these 7 sources; this will need the papers cluster.

---

## Pattern 16: Resource-Aware Optimization

**Canonical definition:** Designing agents to be efficient with finite resources — context tokens, latency, dollar cost, attention budget. [A2, A3, A1, O1]

**Key insights:**
- [A2] Core thesis: context is a finite resource with diminishing marginal returns. "Context rot": recall degrades as context grows due to n² attention pairs
- [A2] "Attention budget" framing — every token spent depletes a finite pool
- [A2] "Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome"
- [A3] Token-efficient tools: pagination, range selection, filtering, truncation defaults (Claude Code caps tool responses at 25k tokens)
- [A3] Concise vs detailed response format enum — ~3x token savings on Slack tool example
- [A1] Tiered model routing for cost: Haiku for easy, Sonnet for hard
- [O1] Build prototype with strongest model first, swap in smaller models where accuracy permits
- [P1] "Agentic systems often trade increased latency and computational cost for potentially better performance… Be sure the benefits outweigh these costs"

**Quotable:**
> "Context, therefore, must be treated as a finite resource with diminishing marginal returns." [A2]
> "Like humans, who have limited working memory capacity, LLMs have an 'attention budget' that they draw on when parsing large volumes of context." [A2]

**Workflow vs agent:** Cross-cutting design constraint.

**Convergence/Divergence:** A2 makes this the spine of its entire argument. A3 operationalizes it at the tool level. A1 and O1 mention it but don't theorize it. L1 mentions finite context as a "challenge" but predates the attention-budget framing.

---

## Pattern 17: Reasoning Techniques (CoT, ToT, Self-Consistency)

**Canonical definition:** Prompting and structural techniques that elicit explicit intermediate reasoning to improve final answer quality. [L1, A3]

**Key insights:**
- [L1] **Chain of Thought (CoT)**: "think step by step" — standard technique; transforms big tasks into smaller manageable steps; shows the model's thinking process
- [L1] **Tree of Thoughts (ToT)**: extends CoT by exploring multiple reasoning paths per step; tree search (BFS/DFS) with classifier or majority-vote state evaluation
- [L1] CoT/ToT are *task decomposition* methods, sitting under Planning in Weng's taxonomy
- [A3] In evaluation agents, instructing the LLM to output "reasoning and feedback blocks" *before* tool calls "may increase LLMs' effective intelligence by triggering chain-of-thought (CoT) behaviors"
- [A3] Interleaved thinking (Claude extended thinking) gives this off-the-shelf
- [L1] ReAct format `Thought / Action / Observation` integrates reasoning with acting — outperforms Act-only baseline

**Quotable:**
> "CoT transforms big tasks into multiple manageable tasks and shed lights into an interpretation of the model's thinking process." [L1]
> "Instructing agents to output these before tool call and response blocks may increase LLMs' effective intelligence by triggering chain-of-thought (CoT) behaviors." [A3]

**Workflow vs agent:** Foundational prompting technique used inside both.

**Convergence/Divergence:** L1 owns the academic depth (CoT, ToT, ReAct, Self-Consistency implicit in voting). A3 confirms CoT is still relevant operationally in 2025. No other source treats reasoning techniques as a top-level pattern — they're assumed.

---

## Pattern 18: Guardrails / Safety

**Canonical definition:** Layered defensive mechanisms that vet inputs/outputs and constrain dangerous actions, combining LLM-based classifiers, rules-based filters, and moderation APIs. [O1, A1, P1]

**Key insights:**
- [O1] **Layered defense**: combine LLM-based guardrails + rules-based (regex, blocklists, length limits) + moderation API
- [O1] Categories: Relevance classifier, Safety classifier (jailbreak/injection), PII filter, Moderation, Tool safeguards (risk ratings), Rules-based protections, Output validation
- [O1] Optimistic execution: primary agent generates outputs while guardrails run concurrently and raise tripwire exceptions on violation
- [O1] Heuristic: "Focus on data privacy and content safety first… add new guardrails based on real-world edge cases… optimize for both security and user experience"
- [A1] Parallelization use case: one model handles core response while another screens for inappropriate content — better than one model doing both
- [A3] MCP tool annotations to disclose destructive or open-world tools
- [L1] ChemCrow risk study: 4/11 chemical-weapon synthesis requests were accepted; underscores need for guardrails on dual-use domains
- [P1] Guardrails are a separate concern from the agent loop itself

**Quotable:**
> "Think of guardrails as a layered defense mechanism. While a single one is unlikely to provide sufficient protection, using multiple, specialized guardrails together creates more resilient agents." [O1]

**Workflow vs agent:** Cross-cutting safety layer for both.

**Convergence/Divergence:** O1 has the most complete taxonomy. A1 and P1 endorse the concept without enumerating. L1 surfaces the dual-use threat case. Solid consensus that defense-in-depth is the right model.

---

## Pattern 19: Evaluation and Monitoring

**Canonical definition:** Systematic measurement of agent behavior — accuracy, tool-call patterns, latency, token cost, error rates — using held-out test sets and verifiable rubrics. [A3, A1, O1, L1]

**Key insights:**
- [A3] Evaluation is the central practice for tool improvement. Generate prompt-response pairs grounded in real workflows (not toy sandboxes). Strong tasks require many tool calls
- [A3] Verifiers: simple string compare → LLM-judge. Avoid over-strict verifiers that reject correct-but-differently-phrased answers
- [A3] Beyond accuracy, collect: runtime per tool call, total tool calls, token consumption, tool errors
- [A3] Read CoT transcripts; read between the lines — "what agents omit in their feedback and responses can often be more important than what they include"
- [A3] Use held-out test sets to avoid overfitting to your "training" evals
- [A1] "The key to success, as with any LLM features, is measuring performance and iterating"
- [O1] "Set up evals to establish a performance baseline" — foundational step before model selection
- [L1] API-Bank evaluates tool use at 3 levels: call API → retrieve API → plan beyond retrieve+call
- [L1] Caveat: ChemCrow case shows LLM-as-judge can fail in domains requiring deep expertise

**Quotable:**
> "Even small refinements to tool descriptions can yield dramatic improvements." [A3]
> "Agents are your helpful partners in spotting issues and providing feedback on everything from contradictory tool descriptions to inefficient tool implementations and confusing tool schemas." [A3]

**Workflow vs agent:** Foundational engineering discipline for both.

**Convergence/Divergence:** A3 is the deepest treatment — evaluation as a *practice* that drives all other improvements. L1 contributes benchmark scaffolding (API-Bank). Convergence across sources: don't ship without evals.

---

## Pattern 20: Prioritization

**Canonical definition:** Mechanisms for ranking what to attend to next — which memory to surface, which sub-task to tackle, which token to keep. [A2, L1]

**Key insights:**
- [A2] Context curation IS prioritization: under finite attention budget, every token must justify its inclusion. "Smallest possible set of high-signal tokens"
- [A2] Compaction prioritization rubric: preserve architectural decisions, unresolved bugs, implementation details; discard redundant tool outputs
- [L1] Generative Agents retrieval score = weighted sum of **recency** + **importance** + **relevance** — explicit multi-factor prioritization
- [L1] Importance: distinguish mundane vs core memories by asking LM directly
- [A2] Tool result clearing: oldest stale tool outputs go first
- [L1] AutoGPT prompt: "Aim to complete tasks in the least number of steps" — implicit step prioritization

**Quotable:**
> "Find the smallest possible set of high-signal tokens that maximize the likelihood of some desired outcome." [A2]
> "Each element is an observation… Retrieval model: surfaces the context to inform the agent's behavior, according to relevance, recency and importance." [L1]

**Workflow vs agent:** Underlies both, but more critical in agents (more state to manage).

**Convergence/Divergence:** A2 and L1 converge on the same underlying problem (rank by signal, discard noise) but at different layers — L1 at memory retrieval, A2 at context window curation. No source names "Prioritization" as a top-level pattern.

---

## Pattern 21: Exploration and Discovery

**Canonical definition:** Mechanisms that let an agent discover unknown structure in its environment — branching reasoning, file-system navigation, or open-ended experimentation. [A2, L1, A1]

**Key insights:**
- [A2] **Progressive disclosure**: agents discover relevant context through exploration. "Each interaction yields context that informs the next decision: file sizes suggest complexity; naming conventions hint at purpose; timestamps can be a proxy for relevance"
- [A2] "Letting agents navigate and retrieve data autonomously also enables progressive disclosure"
- [L1] Tree of Thoughts explicitly explores multiple reasoning branches per step
- [L1] Generative Agents emergent behavior demonstrates exploration in social space (planning + reacting)
- [L1] Reflexion uses exploration with a heuristic to detect dead-ends and reset
- [A1] Coding/computer-use agents inherently explore (file paths to edit aren't pre-specified)
- [A2] Tradeoff: "runtime exploration is slower than retrieving pre-computed data" — must be balanced against the freshness/discovery benefits

**Quotable:**
> "Agents can assemble understanding layer by layer, maintaining only what's necessary in working memory and leveraging note-taking strategies for additional persistence." [A2]
> "[Tree of Thoughts] explores multiple reasoning possibilities at each step. It first decomposes the problem into multiple thought steps and generates multiple thoughts per step, creating a tree structure." [L1]

**Workflow vs agent:** Predominantly an **agent** concern — workflows have fixed paths by definition.

**Convergence/Divergence:** A2 frames exploration as a context-engineering virtue (progressive disclosure beats up-front dump). L1 frames it as a reasoning-search technique (ToT). Both views are complementary. No source treats "Exploration" as a standalone capital-P pattern; expected to be deepened by the papers cluster.

---

## Cross-cutting insights

These themes recur across sources but don't map cleanly onto any single pattern.

### 1. The workflow-vs-agent distinction is the field's foundational dichotomy
A1 establishes it; A2, P1, O1 all reuse it. The cleanest test: **predefined code paths** (workflow) vs **LLM-driven control flow** (agent). The 21 patterns can be sorted: chaining/routing/parallelization/reflection are workflows; tool-use loops, orchestrator-workers, multi-agent swarms are agents.

### 2. Build vs framework debate
- [A1] "Many patterns can be implemented in a few lines of code… Frameworks often create extra layers of abstraction that can obscure the underlying prompts and responses."
- [O1] Declarative graph frameworks vs code-first SDK — OpenAI explicitly positions Agents SDK as code-first against LangGraph-style declarative graphs
- [P1] Illustrates all patterns "using pure API calls, without relying on specific frameworks"

**Cross-vendor convergence: start without a framework; understand the underlying prompts; only add abstraction when complexity demands it.**

### 3. Simplicity as a North Star
Every source independently arrives at "start simple, add complexity only when warranted":
- [A1] "Find the simplest solution possible, and only increasing complexity when needed"
- [O1] "Start small, validate with real users, and grow capabilities over time"
- [P1] "Always seek the simplest solution first"
- [A2] "Do the simplest thing that works"

### 4. The ACI (Agent-Computer Interface) philosophy
- [A1] coins ACI as analog to HCI; "plan to invest just as much effort in creating good agent-computer interfaces"
- [A3] is essentially a 5000-word manifesto on ACI design (tool naming, namespacing, response formats, error messages)
- [A2] extends ACI thinking to context layout (system prompts at "right altitude", structured sections)

### 5. The complexity ladder
A natural progression appears across sources:
1. Single LLM call with prompting → 2. Augmented LLM (tools + retrieval + memory) → 3. Workflow (chaining/routing/parallelization/reflection) → 4. Single agent (tool-use loop) → 5. Multi-agent (manager/decentralized)

Most sources warn against skipping levels; A1/O1 are most explicit.

### 6. Naming collisions to flag for translation
- **Reflection** (Ng, P1) = **Evaluator-Optimizer** (A1) = **Self-Refine/Reflexion/CRITIC** (academic)
- **Planning** (Ng, P1) = **Orchestrator-Workers** (A1) when hierarchical; = **Task Decomposition / CoT / ToT** (L1) when single-agent
- **Handoff** (O1, P1) ⊂ **Routing** (A1) when receivers are agents
- **Tool Use** (universal) = **Function Calling** (P1) = **MRKL** (L1, historical)

Chapter authors must be explicit about these aliases.

### 7. Open challenges (per L1, still mostly unresolved)
1. Finite context length — partly addressed by A2's compaction/notes/sub-agents but not solved
2. Long-term planning fragility — LLMs still struggle to adjust plans on unexpected errors
3. Reliability of natural-language interface — formatting errors, refusals; "much of the agent demo code focuses on parsing model output"

A2 implicitly answers #1 with new techniques; #2 and #3 remain open even in 2025 sources.
