# W1: ColtMercer Agentic Design Patterns — Community Summaries

Source: https://github.com/ColtMercer/agentic-design-patterns (main branch)
Fetched: 2026-05-24
Derivative community summaries of the Gulli 'Agentic Design Patterns' book.

---


## 01-prompt-chaining.md

# Ch. 1 — Prompt Chaining

> Decompose a complex task into an explicit sequence of focused LLM calls where each step's output feeds the next.

[← Back to README](../README.md)

---

## What It Is

Prompt Chaining breaks a complex request into a pipeline of smaller, focused prompts. Each step has a well-defined input and output, and the output of one step becomes the input to the next. You can insert deterministic logic, tool calls, or validation between LLM steps to keep the chain grounded and correct.

Think of it as the difference between asking one person to "write a research report from scratch" vs. having a researcher gather facts, a writer draft from those facts, and an editor review the draft — each role focused on one thing.

---

## When to Use

- The task requires multiple distinct reasoning steps (research → draft → edit)
- A single prompt produces inconsistent or low-quality results
- You need to inject external tool calls or database lookups between reasoning steps
- You want explicit, auditable intermediate outputs for debugging or compliance
- The task involves data transformation pipelines (extract → transform → summarize)

---

## Key Implementation Insight

Design each step with a strict **input/output contract** — preferably machine-readable (JSON schemas work well). Validate and sanitize outputs between steps before passing them forward. Avoid passing raw, unstructured LLM outputs directly into the next prompt. Frameworks like LangChain, LangGraph, and LCEL make chain construction and error-handling straightforward — use them rather than rolling your own.

---

## Quick Checklist

- [ ] Each step has a defined input schema and expected output format?
- [ ] Validation/sanitization applied between every step?
- [ ] Deterministic tools (calculators, DB queries, APIs) used where LLM reasoning isn't needed?
- [ ] Error handling defined at each link — what happens if a step fails?
- [ ] Intermediate outputs logged for debugging?
- [ ] Tested with malformed or unexpected intermediate outputs?

---

## Related Patterns

- [Planning](06-planning.md) — generates the step sequence before execution begins
- [Routing](02-routing.md) — dispatches each step to the right model or specialist
- [Parallelization](03-parallelization.md) — run independent steps concurrently to reduce latency

---

## 02-routing.md

# Ch. 2 — Routing

> Dispatch incoming requests to the best specialist model, agent, or tool based on intent, metadata, or embeddings.

[← Back to README](../README.md)

---

## What It Is

Routing is a dispatcher pattern. When a request arrives, a lightweight router classifies it and forwards it to the most appropriate handler — whether that's a specialized agent, a cheaper/faster model, a domain-specific tool, or a fallback. This mirrors how a support team routes tickets: billing questions go to billing, technical issues go to engineering.

The router itself is typically a fast, cheap LLM classifier or an embedding-based nearest-neighbor lookup — not a heavyweight model.

---

## When to Use

- You have multiple specialized agents or models with different strengths
- Requests vary widely in domain, complexity, or cost tolerance
- You want to route cheap/simple queries to a fast cheap model and complex ones to a more capable model
- You need to scale horizontally by adding new specialists without changing the core system
- Improving accuracy through specialization is more valuable than one-model-does-all

---

## Key Implementation Insight

Build a **router + registry** architecture: the router classifies intent and the registry maps intents to agents/models with their capabilities, costs, and SLAs. Enforce input/output schemas on downstream handlers so the router doesn't need to know implementation details. Always define **confidence thresholds** — if the router isn't confident, route to a safe fallback or human escalation. Log every routing decision so you can improve the router over time.

---

## Quick Checklist

- [ ] Router has a fallback for low-confidence classifications?
- [ ] Agent/model capabilities documented in a central registry?
- [ ] Input/output schemas enforced on every downstream handler?
- [ ] Routing decisions logged for analysis and improvement?
- [ ] Cost and latency of each route monitored separately?
- [ ] New routes can be added without modifying the router logic?

---

## Related Patterns

- [Prompt Chaining](01-prompt-chaining.md) — chains steps after routing dispatches the request
- [Planning](06-planning.md) — a planner can use routing to assign subtasks to the right agents
- [Multi-Agent Collaboration](07-multi-agent.md) — routing is the entry point for multi-agent orchestration

---

## 03-parallelization.md

# Ch. 3 — Parallelization

> Decompose work into independent subtasks, execute them concurrently, and aggregate the results.

[← Back to README](../README.md)

---

## What It Is

Parallelization is a map-reduce pattern applied to LLM workflows. You split a large task into independent chunks, fan out to multiple concurrent LLM calls or agents (map), then merge and reconcile the outputs into a final result (reduce). A classic example: summarizing 50 documents by summarizing each in parallel, then synthesizing the summaries.

The key constraint is that parallel tasks must be **truly independent** — no shared mutable state between them.

---

## When to Use

- Processing large datasets, multiple documents, or many data sources simultaneously
- Any workload where subtasks don't depend on each other's outputs
- Latency matters and sequential execution is too slow
- You want to generate multiple candidate outputs and pick the best (self-consistency voting)
- Multi-perspective analysis where different agents analyze the same input independently

---

## Key Implementation Insight

Shard inputs sensibly (by document, by question, by chunk), enforce **structured outputs** from parallel workers (JSON makes aggregation deterministic), and build a robust aggregator that handles conflicts, duplicates, and partial failures. Don't assume all workers finish — handle timeouts and partial results gracefully. Manage **rate limits** carefully: fan-out of 50 concurrent calls will hit API limits fast. Cache results to avoid redundant calls on retry.

---

## Quick Checklist

- [ ] Tasks are truly independent (no shared mutable state)?
- [ ] API rate limits accounted for in fan-out size?
- [ ] Structured outputs enforced so aggregation is deterministic?
- [ ] Partial failures handled — system doesn't crash if one worker fails?
- [ ] Aggregation logic tested with conflicting or duplicate inputs?
- [ ] Results cached to avoid redundant work on retry?

---

## Related Patterns

- [Multi-Agent Collaboration](07-multi-agent.md) — parallelization is the core mechanism behind ParallelAgent
- [Prompt Chaining](01-prompt-chaining.md) — parallelization often feeds into a chained synthesis step
- [Routing](02-routing.md) — route different subtasks to different specialists before parallelizing

---

## 04-reflection.md

# Ch. 4 — Reflection

> Add a critic/reviewer loop so the agent evaluates and iteratively improves its own outputs.

[← Back to README](../README.md)

---

## What It Is

Reflection is a feedback loop pattern where an agent generates an output (Producer), then a second pass critiques it (Critic), and the process repeats until quality criteria are met or a stop condition is hit. The Producer and Critic can be the same model with different prompts, or separate specialized models.

This mirrors how a software team does code review — the author writes, the reviewer critiques, the author revises, repeat.

---

## When to Use

- Output quality, factual correctness, or constraint adherence is critical
- Code generation that needs to compile and pass tests
- Long-form content that needs to meet specific criteria (tone, structure, accuracy)
- Planning where plans need to be validated against constraints before execution
- Any task where "first draft" quality is consistently insufficient

---

## Key Implementation Insight

**Separate Producer and Critic roles clearly** in your prompts — the Critic should be given explicit evaluation criteria, not a vague "is this good?" instruction. Define a concrete **stopping condition** (max N iterations, or a specific signal like `APPROVED`) to prevent infinite loops. Track conversation state across iterations so context isn't lost. Be deliberate about the latency and cost trade-off — each iteration adds 1–2x the original cost and latency.

---

## Quick Checklist

- [ ] Producer and Critic prompts are clearly separated with distinct roles?
- [ ] Critic has explicit, measurable evaluation criteria (not just "improve this")?
- [ ] Stopping condition defined — max iterations or approval signal?
- [ ] State and context preserved across reflection iterations?
- [ ] Latency and token budget accounted for in production SLAs?
- [ ] Critic output is structured enough to drive targeted revisions?

---

## Related Patterns

- [Prompt Chaining](01-prompt-chaining.md) — reflection is often implemented as a specialized chain
- [Planning](06-planning.md) — reflect on a plan before executing it
- [Human-in-the-Loop](13-human-in-the-loop.md) — replace or augment the Critic with a human reviewer for high-stakes output

---

## 05-tool-use.md

# Ch. 5 — Tool Use

> Give your agent deterministic external capabilities — APIs, search, databases, calculators — instead of asking it to invent answers.

[← Back to README](../README.md)

---

## What It Is

Tool Use augments an LLM with the ability to call external, deterministic systems: web search, database queries, calculators, code executors, APIs, file systems. The agent decides when a tool is needed, calls it with the right inputs, and incorporates the result into its reasoning. This is how you ground agents in reality instead of relying on (often wrong) parametric knowledge.

---

## When to Use

- You need reliable, up-to-date external data (current prices, live search, recent events)
- The task requires side-effecting actions (send email, create record, book appointment)
- Precise computation is needed (use a calculator, not LLM arithmetic)
- Domain-specific functionality exists as an API and shouldn't be reimplemented in prompts
- You want to reduce hallucinations by grounding responses in tool outputs

---

## Key Implementation Insight

Wrap every tool with a **strict typed I/O contract** — the LLM needs clear descriptions of what each tool does, what inputs it expects, and what it returns. Tool descriptions are part of your prompt engineering: vague descriptions lead to wrong tool selection. Implement **retries and fallbacks** for each tool, and **sandboxing** for side-effecting tools (you don't want to send 50 emails because the agent looped). Log all tool calls — they're your best debugging signal.

---

## Quick Checklist

- [ ] Every tool has a strict typed input/output schema?
- [ ] Tool descriptions clear enough for the LLM to select correctly?
- [ ] Retries and fallbacks defined per tool?
- [ ] Side-effecting tools sandboxed or require confirmation?
- [ ] Tool call logs retained for debugging and auditing?
- [ ] Invalid tool inputs handled gracefully (don't crash the agent)?

---

## Related Patterns

- [Planning](06-planning.md) — plans are often sequences of tool calls
- [Model Context Protocol (MCP)](10-mcp.md) — standardizes how tools are exposed and discovered
- [Exception Handling](12-exception-handling.md) — essential for handling tool call failures gracefully

---

## 06-planning.md

# Ch. 6 — Planning

> Generate an explicit, machine-readable plan before executing — then monitor, replan, and adapt as needed.

[← Back to README](../README.md)

---

## What It Is

Planning separates the "thinking about what to do" phase from the "doing it" phase. The agent first generates a structured plan — an ordered sequence of steps with dependencies, conditions, and expected outputs — then hands it to an executor. If a step fails, the executor can trigger replanning rather than silently failing or hallucinating its way forward.

This is the difference between a chef who improvises at the stove (often fine for simple dishes, chaotic for a 12-course meal) and one who has a prep list and mise en place (reliable at scale).

---

## When to Use

- Tasks have multiple steps with dependencies between them
- Some steps can be parallelized if planned correctly up front
- You want to validate the approach before committing to expensive actions
- The task involves tool calls or external side effects that are hard to undo
- Multi-turn interactions where the agent needs to maintain a goal across many steps

---

## Key Implementation Insight

Store plans in a **machine-readable structure** (JSON with steps, conditions, expected outputs) rather than free-form text. Keep planning and execution as **separate phases** — the planner generates, the executor runs and monitors. Validate the plan before execution begins (is it coherent? are dependencies correct?). Build **replanning** into the executor: when a step fails or produces unexpected output, trigger a new planning cycle rather than continuing blindly. Combine with Parallelization to identify and run independent steps concurrently.

---

## Quick Checklist

- [ ] Plan is stored in machine-readable format (not free text)?
- [ ] Planning and execution are clearly separate phases?
- [ ] Plan validated before execution starts?
- [ ] Replanning triggered on step failure (not silent continuation)?
- [ ] Independent steps identified and parallelized where possible?
- [ ] Plan steps are atomic and individually verifiable?

---

## Related Patterns

- [Prompt Chaining](01-prompt-chaining.md) — a plan is executed as a chain
- [Reflection](04-reflection.md) — reflect on the plan before executing to catch issues early
- [Multi-Agent Collaboration](07-multi-agent.md) — planning assigns subtasks to the right agents

---

## 07-multi-agent.md

# Ch. 7 — Multi-Agent Collaboration

> Compose specialized agents — researchers, critics, coordinators, executors — that coordinate to solve tasks no single agent handles well alone.

[← Back to README](../README.md)

---

## What It Is

Multi-Agent Collaboration orchestrates a system of specialized agents, each with a focused role, that work together toward a shared goal. Common patterns: a **SequentialAgent** where agents hand off in order, a **ParallelAgent** where agents work concurrently and results are merged, or a **Supervisor** agent that coordinates and routes work between specialists.

Think of it as building a team with distinct roles rather than expecting one generalist to do everything.

---

## When to Use

- Tasks benefit from specialization (researcher + writer + fact-checker > one all-purpose agent)
- Parallel data collection or analysis can happen simultaneously to reduce latency
- Quality improves with independent review by a separate agent
- The task is too large for a single context window
- You want modularity — swap out one specialist without rebuilding the whole system

---

## Key Implementation Insight

Define **clear agent roles** with single responsibilities, and standardize how they communicate (shared state schema, message passing, or blackboard pattern). At merge/synthesis time, the coordinator should **validate inputs** rather than blindly trust what other agents produced. Handle **failure isolation** — one agent failing should not cascade to the whole system. Security matters: agents that can call tools or other agents need scoped permissions, not unrestricted access.

---

## Quick Checklist

- [ ] Each agent has a single, well-defined responsibility?
- [ ] Shared state schema documented and typed?
- [ ] Coordinator validates inputs before synthesizing?
- [ ] One agent's failure doesn't cascade to others?
- [ ] Security boundaries enforced — agents have scoped tool/resource access?
- [ ] Attribution tracked — which agent produced which output?

---

## Related Patterns

- [Routing](02-routing.md) — routing is often the entry point for a multi-agent system
- [Parallelization](03-parallelization.md) — ParallelAgent is parallelization applied to agents
- [Inter-Agent Communication (A2A)](15-a2a-inter-agent.md) — the open protocol for cross-framework multi-agent comms

---

## 08-memory-management.md

# Ch. 8 — Memory Management

> Manage short-term context and long-term persistent memory so agents maintain coherence across turns and sessions.

[← Back to README](../README.md)

---

## What It Is

Memory Management defines how an agent stores and retrieves information across two horizons: **short-term** (the active context window for the current session) and **long-term** (persistent storage, typically a vector database, that survives across sessions). A well-designed memory system lets agents personalize behavior, recall past interactions, and combine fresh retrieved knowledge with immediate reasoning.

The primitives: **Session** (ephemeral, in-memory context), **session.state** (structured key-value within a session), and **MemoryService** (persistent, semantically queryable long-term storage).

---

## When to Use

- Conversational agents that need to remember context across a multi-turn dialogue
- Personalization — the agent should adapt to the user's history and preferences
- Long-running tasks that span multiple sessions or interactions
- Any agent that benefits from retrieving relevant past context (similar to RAG but for interaction history)
- Systems where rebuilding context from scratch every session is too expensive or impractical

---

## Key Implementation Insight

**Keep the context window focused** — don't just append everything; summarize or prune older context as the session grows. For long-term memory, store embeddings in a vector DB and retrieve only **relevant** memories at each turn (don't flood the context with everything ever remembered). Choose your storage backend based on scale: InMemory for tests and prototypes, Database or managed vector stores (VertexAI, Pinecone, etc.) for production. Inject retrieved long-term context into short-term context only when it's relevant to the current turn.

---

## Quick Checklist

- [ ] Context window managed to prevent overflow (summarization or pruning strategy)?
- [ ] Long-term storage is semantically queryable (vector DB)?
- [ ] Only relevant memories retrieved and injected per turn?
- [ ] Memory freshness and staleness handled (old memories don't mislead)?
- [ ] Privacy and data retention policies defined for stored memories?
- [ ] Storage backend chosen appropriately for scale (InMemory vs. Database vs. Cloud)?

---

## Related Patterns

- [Knowledge Retrieval (RAG)](14-rag.md) — RAG applies the same retrieval principle to document corpora
- [Learning and Adaptation](09-learning-adaptation.md) — learning updates long-term memory based on feedback
- [Goal Setting and Monitoring](11-goal-setting.md) — goals often need to persist in memory across sessions

---

## 09-learning-adaptation.md

# Ch. 9 — Learning and Adaptation

> Let agents continuously improve from interaction data, environment feedback, and human corrections.

[← Back to README](../README.md)

---

## What It Is

Learning and Adaptation describes how agents evolve beyond their initial training. Rather than static models with fixed behavior, agents equipped with this pattern capture interaction data, infer rewards from outcomes or human feedback, and use that signal to improve — through fine-tuning, reinforcement learning, experience replay, or in-context adaptation. The goal is a system that gets measurably better with use.

---

## When to Use

- Agents operating in dynamic environments where the right behavior changes over time
- Personalization at scale — agent should adapt to individual user preferences and history
- Quality metrics that need to improve post-deployment (task success rate, user satisfaction, error rates)
- Domain-specific tasks where labeled data accumulates from production use
- Any system where human corrections should feed back into future agent behavior

---

## Key Implementation Insight

Build a **data pipeline** that captures interactions, outcomes, and labels before worrying about model updates. Use **parameter-efficient fine-tuning** (LoRA, adapters) for updates — full retraining is expensive and risks catastrophic forgetting. Implement a **safety/validation gate** before any updated model goes live — automated eval + human spot-check. Monitor for **concept drift** after deployment: a model that was good last month may have drifted. Keep humans in the loop for labeling, reward shaping, and any high-risk correction decisions.

---

## Quick Checklist

- [ ] Interaction data captured systematically with labels or inferred rewards?
- [ ] Retraining cadence defined (and not too frequent)?
- [ ] Catastrophic forgetting mitigated (LoRA, replay buffers, regularization)?
- [ ] Safety gate before updated model is deployed (automated eval + human check)?
- [ ] Concept drift monitored post-deployment?
- [ ] Human oversight maintained for high-risk correction decisions?

---

## Related Patterns

- [Memory Management](08-memory-management.md) — long-term memory stores the interaction history that drives learning
- [Human-in-the-Loop](13-human-in-the-loop.md) — humans provide labels and corrections that feed learning
- [Evaluation and Monitoring](19-evaluation-monitoring.md) — evaluation pipeline validates learned improvements before deployment

---

## 10-mcp.md

# Ch. 10 — Model Context Protocol (MCP)

> Standardize how LLMs discover and call external resources, tools, and functions — vendor-agnostic and composable.

[← Back to README](../README.md)

---

## What It Is

The Model Context Protocol (MCP) is an open client-server protocol that standardizes how LLMs interact with external resources: tools, data sources, APIs, and interactive templates. Instead of building custom integrations for every model × tool combination, MCP defines a common contract so any MCP-compatible agent can discover and call any MCP-compatible server. Think of it as HTTP for agent-tool communication.

MCP servers expose: **Resources** (readable data), **Tools** (callable actions), and **Prompts** (interactive templates).

---

## When to Use

- You need vendor-agnostic tool integration that works across multiple LLM providers
- You're exposing legacy systems or microservices to agentic workflows and want a clean abstraction
- Building a platform where multiple agents from different frameworks need to share tools
- You want a federated ecosystem of reusable capability servers that any agent can consume
- Standardizing tool discovery and capability metadata across a team or organization

---

## Key Implementation Insight

**MCP is only as useful as the underlying API design.** A poorly designed API wrapped in MCP is still a poorly designed API. Build agent-friendly endpoints: deterministic filters and sorting, **structured textual outputs** (Markdown, JSON — not binary blobs the LLM can't reason about), and rich capability metadata so agents can make intelligent tool selection decisions. Treat MCP servers as **service contracts** — define error semantics, paging behavior, rate limits, and latency guarantees explicitly. Observability is critical: instrument every MCP call.

---

## Quick Checklist

- [ ] Endpoint outputs are structured and textual (not binary blobs)?
- [ ] Rich capability metadata exposed for discovery and selection?
- [ ] Error semantics clearly defined in the contract?
- [ ] Rate limits and latency guarantees provided to callers?
- [ ] Protocol versioning handled with backward compatibility?
- [ ] Every MCP call instrumented for observability (tracing, logging)?

---

## Related Patterns

- [Tool Use](05-tool-use.md) — MCP is the standardized protocol layer for tool exposure
- [Inter-Agent Communication (A2A)](15-a2a-inter-agent.md) — A2A handles agent-to-agent; MCP handles agent-to-tool
- [Planning](06-planning.md) — plans reference MCP tools as callable actions

---

## 11-goal-setting.md

# Ch. 11 — Goal Setting and Monitoring

> Define explicit agent objectives, track progress toward them, and intervene when goals drift, stall, or conflict.

[← Back to README](../README.md)

---

## What It Is

Goal Setting and Monitoring gives agents explicit, structured objectives — not just a prompt to "do a good job." The pattern defines how to encode goals in a machine-readable format (with success criteria, time bounds, and priority weights), monitor progress at runtime, and trigger replanning or human escalation when the agent drifts off course, stalls, or encounters conflicting objectives.

Without this pattern, long-running agents silently wander. With it, they have a compass.

---

## When to Use

- Long-running agents or autonomous pipelines that operate over extended periods
- Multi-step tasks where you need to verify progress, not just final output
- Systems with multiple competing objectives that need explicit priority resolution
- Any agent where "did it actually accomplish the goal?" is not trivially checkable at the end
- Regulatory or compliance contexts requiring auditable goal tracking

---

## Key Implementation Insight

Make goals **explicit, structured, and machine-readable** — not just a natural language instruction. A goal spec should include: what success looks like (measurable criteria), time bounds, priority weight vs. other goals, and conditions for escalation. Implement lightweight **monitoring loops** that check progress metrics at intervals. Build **goal-revision handlers**: when drift is detected, the handler decides whether to replan, reduce scope, or escalate to a human. Conflicting goals should be resolved by priority weights, not silently ignored.

---

## Quick Checklist

- [ ] Goals are machine-readable with explicit success criteria?
- [ ] Time bounds and priority weights defined?
- [ ] Progress monitored at regular intervals (not just at completion)?
- [ ] Goal drift detection implemented with a defined escalation path?
- [ ] Conflicting goals resolved via priority — not ignored?
- [ ] Goal states logged for auditing and post-hoc analysis?

---

## Related Patterns

- [Planning](06-planning.md) — planning decomposes goals into executable steps
- [Evaluation and Monitoring](19-evaluation-monitoring.md) — goal monitoring is a specialized form of agent evaluation
- [Human-in-the-Loop](13-human-in-the-loop.md) — goal drift often triggers human escalation

---

## 12-exception-handling.md

# Ch. 12 — Exception Handling and Recovery

> Make agents resilient by treating failures as first-class state — with retries, fallbacks, rollbacks, and escalation paths.

[← Back to README](../README.md)

---

## What It Is

Exception Handling and Recovery is the pattern for making agents production-grade. Rather than crashing or silently producing wrong outputs when something goes wrong, this pattern gives agents a structured approach: classify the error, retry with backoff if transient, fall back to an alternative if persistent, roll back to a checkpoint if needed, or escalate to a human if none of the above resolves it.

In a real deployment, things go wrong constantly — API timeouts, malformed tool outputs, rate limits, partial state. This pattern is how you build agents that keep running.

---

## When to Use

- Any agent deployed in a production or semi-production environment
- Agents calling external APIs, databases, or tools (all of which fail intermittently)
- Long-running workflows where a single failure shouldn't abort everything
- Safety-critical or compliance-sensitive systems where silent failures are unacceptable
- Systems that need audit trails of what went wrong and how it was handled

---

## Key Implementation Insight

**Design recovery logic separately from business logic** — don't inline error handling in every tool call. Build a centralized error handler that classifies errors (transient vs. fatal, known vs. unknown), applies the right strategy per class, and logs every failure event. Make operations **idempotent** wherever possible so retries are safe. Use **state checkpoints** so a failed 20-step workflow can resume from step 15, not restart from scratch. Test failure modes explicitly — don't discover your error handling at 3am.

---

## Quick Checklist

- [ ] Error types classified (transient vs. fatal, known vs. unknown)?
- [ ] Retry logic bounded — max attempts + exponential backoff?
- [ ] Operations idempotent where retries are expected?
- [ ] State checkpoints implemented for long-running workflows?
- [ ] Clear escalation path defined (fallback system or human)?
- [ ] Failure events logged with context for post-mortem analysis?

---

## Related Patterns

- [Human-in-the-Loop](13-human-in-the-loop.md) — the final escalation path when automated recovery fails
- [Planning](06-planning.md) — plans should include replanning steps on failure
- [Guardrails / Safety](18-guardrails-safety.md) — guardrails detect failure conditions before they propagate

---

## 13-human-in-the-loop.md

# Ch. 13 — Human-in-the-Loop

> Combine automated agent actions with targeted human judgment at the points where it matters most.

[← Back to README](../README.md)

---

## What It Is

Human-in-the-Loop (HITL) is the pattern for inserting human judgment into an agent's workflow at defined decision points — not everywhere (that defeats the purpose of automation), but specifically where the stakes are high, confidence is low, or regulatory/audit requirements demand it. The agent handles the high-volume, low-risk work; humans handle the exceptions and edge cases.

Well-designed HITL feels like a smart assistant that handles 90% autonomously and only surfaces the 10% that genuinely needs a human.

---

## When to Use

- High-risk or irreversible actions (send a legal document, process a large financial transaction, delete data)
- Low-confidence agent outputs where the model knows it's uncertain
- Regulated domains (healthcare, finance, legal) where human sign-off is legally required
- Content moderation or approval workflows
- As part of a learning loop — human corrections generate training signal

---

## Key Implementation Insight

Define **explicit escalation triggers** — don't make humans review everything. Trigger review on: confidence score below threshold, specific action types (irreversible, high-value), anomaly detection, or explicit uncertainty signals from the agent. **Minimize friction** for reviewers: pre-fill context, batch similar reviews together, provide one-click approve/reject. Log every human decision with context and reason — it's your audit trail and future training data. Feed corrections back into the model improvement pipeline.

---

## Quick Checklist

- [ ] Escalation triggers defined — confidence threshold, action type, risk level?
- [ ] Review UI designed to minimize friction (pre-filled context, clear approve/reject)?
- [ ] SLA defined for human review response time?
- [ ] All human decisions logged with context for audit?
- [ ] Corrections fed back into learning/improvement pipeline?
- [ ] Humans not overwhelmed — only genuine exceptions escalated?

---

## Related Patterns

- [Exception Handling](12-exception-handling.md) — the final escalation path when automated recovery fails
- [Learning and Adaptation](09-learning-adaptation.md) — human corrections are the highest-quality training signal
- [Guardrails / Safety](18-guardrails-safety.md) — guardrails determine what gets escalated to humans

---

## 14-rag.md

# Ch. 14 — Knowledge Retrieval (RAG)

> Ground LLM generation in retrieved, up-to-date external knowledge rather than relying on stale parametric memory.

[← Back to README](../README.md)

---

## What It Is

Retrieval-Augmented Generation (RAG) combines a retrieval pipeline with an LLM generator. When a query comes in, the system retrieves the most relevant documents or chunks from an external knowledge source (vector database, document store, search index), injects that context into the LLM's prompt, and generates a grounded answer. The model doesn't need to "know" the answer — it reads and reasons from retrieved evidence.

RAG is now a foundational pattern for any agent that needs to work with documents, domain-specific knowledge, or information that changes over time.

---

## When to Use

- The model's built-in knowledge is stale or insufficient for the domain
- Long documents that don't fit in a single context window
- Domain-specific corpora (internal docs, legal documents, technical manuals)
- Factual grounding and source citations are required
- Real-time or frequently updated information (news, prices, policies)

---

## Key Implementation Insight

The quality of RAG is determined by retrieval quality, not just generation quality. Focus on: **chunking strategy** (how you split documents affects what gets retrieved), **embedding quality** (the retrieval model matters), **metadata filters** (let users and agents narrow the search scope), and **re-ranking** (a second pass to reorder top-k results by relevance). After retrieval, prompt the LLM to include **source citations** and add a verification layer to catch hallucinated citations. Evaluate retrieval and generation **end-to-end** — a retrieval metric alone doesn't tell you if the answer was good.

---

## Quick Checklist

- [ ] Chunking strategy optimized for retrieval quality (not just ingestion speed)?
- [ ] Metadata attached to chunks for filtering (date, source, category)?
- [ ] Re-ranking applied to top-k retrieved results?
- [ ] Source citations included in generated output?
- [ ] End-to-end evaluation pipeline (not just retrieval in isolation)?
- [ ] Incremental updates strategy for keeping the index fresh?

---

## Related Patterns

- [Memory Management](08-memory-management.md) — memory applies the same retrieval principle to interaction history
- [Tool Use](05-tool-use.md) — retrieval is often implemented as a tool call
- [Evaluation and Monitoring](19-evaluation-monitoring.md) — RAG pipelines need end-to-end eval (precision, recall, groundedness)

---

## 15-a2a-inter-agent.md

# Ch. 15 — Inter-Agent Communication (A2A)

> Standardize messaging, discovery, and task coordination between heterogeneous AI agents.

[← Back to README](../README.md)

---

## What It Is

Inter-Agent Communication (A2A) is an open protocol and design pattern for letting agents talk to each other across frameworks, vendors, and runtimes. Instead of hard-coding one agent to call another with bespoke glue, A2A defines shared contracts for discovery, metadata, task exchange, and results. That makes agents composable, replaceable, and easier to orchestrate as a network.

A2A is to agent-to-agent coordination what MCP is to agent-to-tool interaction.

---

## When to Use

- You want multiple specialized agents to collaborate on one workflow
- Agents come from different vendors or frameworks
- You need a federated ecosystem rather than one monolithic supervisor
- Third-party agents need to plug into your system cleanly
- You want swappable agents without rewriting orchestration logic

---

## Key Implementation Insight

Treat the protocol itself as the contract. Standardize **Agent Cards** (capabilities and metadata), message schemas, authentication, provenance, and versioning. Orchestration should depend on those contracts, not on vendor-specific behavior. Add tracing and graceful degradation so one unavailable downstream agent doesn't collapse the whole system.

---

## Quick Checklist

- [ ] Agent capability metadata published clearly?
- [ ] Message schemas versioned and documented?
- [ ] Authentication and provenance enforced end-to-end?
- [ ] Tracing/logging in place for inter-agent calls?
- [ ] Timeouts and fallback behavior defined for unavailable agents?
- [ ] Agents swappable without changing orchestration code?

---

## Related Patterns

- [Multi-Agent Collaboration](07-multi-agent.md) — A2A provides the coordination layer for multi-agent systems
- [Model Context Protocol (MCP)](10-mcp.md) — MCP standardizes agent-to-tool calls, while A2A standardizes agent-to-agent calls
- [Routing](02-routing.md) — routing decides which downstream agent should receive a task

---

## 16-resource-optimization.md

# Ch. 16 — Resource-Aware Optimization

> Adapt agent architecture and execution to cost, latency, and compute constraints in real time.

[← Back to README](../README.md)

---

## What It Is

Resource-Aware Optimization is the pattern for making agents economically and operationally viable in production. Instead of treating every task the same, the system dynamically selects the right model, hardware profile, batching strategy, cache path, or async workflow based on workload characteristics and budget. The point is not maximum quality at any cost — it's the best trade-off for the situation.

---

## When to Use

- Production systems with strict latency or cost targets
- Multi-tenant platforms where compute usage must be controlled
- Real-time or edge deployments with constrained resources
- High-volume workloads where inefficiency compounds quickly
- Systems using multiple models with different capability/cost profiles

---

## Key Implementation Insight

Instrument **token usage, latency, and cost** first. Then implement adaptive strategies like multi-model routing, batching, caching, quantization/distillation, async processing, and autoscaling. The system should dynamically trade accuracy for efficiency only where acceptable — not blindly everywhere. Budget caps and alerts matter just as much as architecture.

---

## Quick Checklist

- [ ] Token, latency, and cost metrics instrumented?
- [ ] Model-routing strategy based on task complexity defined?
- [ ] Cache layer implemented for repeated or idempotent queries?
- [ ] Async path available for non-latency-sensitive tasks?
- [ ] Budget caps and alerts configured?
- [ ] Performance trade-offs evaluated, not assumed?

---

## Related Patterns

- [Routing](02-routing.md) — routing often chooses the cheapest acceptable model
- [Prioritization](20-prioritization.md) — prioritization helps allocate scarce resources
- [Evaluation and Monitoring](19-evaluation-monitoring.md) — optimization requires measurement to avoid hidden regressions

---

## 17-reasoning-techniques.md

# Ch. 17 — Reasoning Techniques

> Use structured reasoning methods to improve multi-step logic, correctness, and traceability.

[← Back to README](../README.md)

---

## What It Is

Reasoning Techniques are a family of prompting and architectural methods that improve how agents think through complex problems. The chapter covers patterns like chain-of-thought, tree-of-thoughts, decomposition, self-consistency, reflexion, verifier agents, and external tool-backed checking. These techniques make intermediate reasoning more explicit and final answers more reliable.

---

## When to Use

- Problems require multi-step logic or planning
- Mathematical or symbolic correctness matters
- Tasks are ambiguous and benefit from multiple candidate reasoning paths
- You need traceability for how the answer was produced
- Hallucination risk is high and outputs need verification

---

## Key Implementation Insight

Make intermediate steps **explicit and auditable**. Decompose large problems into smaller subqueries or roles, add verification layers, and use multiple reasoning passes or voting when ambiguity is high. The win is not from one magic prompt; it's from combining decomposition, validation, and consistency checks into a repeatable reasoning workflow.

---

## Quick Checklist

- [ ] Intermediate reasoning steps visible or logged?
- [ ] Problem decomposed into smaller verifiable parts?
- [ ] Verification layer added for high-stakes outputs?
- [ ] Self-consistency or voting used where ambiguity is high?
- [ ] Tool-backed checks used where deterministic verification is possible?
- [ ] Reasoning process evaluated for faithfulness, not just final accuracy?

---

## Related Patterns

- [Reflection](04-reflection.md) — reflection critiques and improves the reasoning trace
- [Planning](06-planning.md) — planning is structured reasoning applied to actions
- [Evaluation and Monitoring](19-evaluation-monitoring.md) — reasoning quality should be measured, not assumed

---

## 18-guardrails-safety.md

# Ch. 18 — Guardrails / Safety Patterns

> Constrain agent behavior with layered safeguards before, during, and after generation or tool use.

[← Back to README](../README.md)

---

## What It Is

Guardrails are the safety architecture of an agent system. They include input sanitization, schema validation, policy-enforcing models, runtime restrictions, output filters, and human escalation paths. The point is defense in depth: no one safeguard is enough, especially once agents can call tools or take actions.

---

## When to Use

- Any production or semi-autonomous agent
- User-facing systems with safety, legal, or brand risk
- Agents with tool access or side effects
- Regulated workflows requiring policy enforcement and auditability
- Systems where prompt injection or unsafe tool calls are realistic threats

---

## Key Implementation Insight

Build **layered safety**, not a single classifier. Use lightweight checks up front, a mid-latency policy layer where needed, and post-generation filters plus human review for high-risk outputs. Log every safety decision for auditability. Test guardrails in shadow mode or canary mode before turning them into hard blockers.

---

## Quick Checklist

- [ ] Input sanitization applied at the entry point?
- [ ] Policy checks run before sensitive generation or tool use?
- [ ] Output filters in place for unsafe or non-compliant content?
- [ ] High-risk cases escalated to humans?
- [ ] Safety decisions logged with reasons?
- [ ] New rules tested in shadow/canary mode before hard enforcement?

---

## Related Patterns

- [Human-in-the-Loop](13-human-in-the-loop.md) — humans handle the exceptions guardrails surface
- [Exception Handling](12-exception-handling.md) — safety violations are another class of recoverable failure
- [Evaluation and Monitoring](19-evaluation-monitoring.md) — guardrails need continuous measurement and tuning

---

## 19-evaluation-monitoring.md

# Ch. 19 — Evaluation and Monitoring

> Measure agent correctness, robustness, latency, cost, and safety continuously — before and after deployment.

[← Back to README](../README.md)

---

## What It Is

Evaluation and Monitoring treats agent behavior like production software, not magic. Offline tests, synthetic benchmarks, human evaluation, live telemetry, structured logs, traces, and alerts work together to show whether the system is actually performing well. Without this pattern, regressions hide until users feel them.

---

## When to Use

- Any deployed agent or workflow
- Before rolling out model or prompt changes
- Systems exposed to changing data, user behavior, or cost pressure
- Safety-sensitive applications where regressions must be caught early
- Multi-agent or tool-using systems where failures are hard to debug without telemetry

---

## Key Implementation Insight

Implement **model CI** plus **runtime observability**. Run automated offline tests before release, then instrument live inputs, actions, tool calls, outputs, latency, and cost in production. Add alerts for regression thresholds. Human spot-checks are still necessary because many real failures are qualitative, not just numerical.

---

## Quick Checklist

- [ ] Offline regression suite exists and runs before release?
- [ ] Live latency, cost, and error metrics dashboarded?
- [ ] Human eval loop included for qualitative review?
- [ ] Inputs, tool calls, and outputs logged for reproduction?
- [ ] Alert thresholds defined for regressions?
- [ ] Canary/A-B framework available for changes?

---

## Related Patterns

- [Guardrails / Safety](18-guardrails-safety.md) — guardrails need monitoring to know if they're effective
- [Learning and Adaptation](09-learning-adaptation.md) — learned improvements should be validated continuously
- [Human-in-the-Loop](13-human-in-the-loop.md) — humans provide qualitative review where metrics miss nuance

---

## 20-prioritization.md

# Ch. 20 — Prioritization

> Decide what the agent should work on first when tasks, budgets, and urgency compete.

[← Back to README](../README.md)

---

## What It Is

Prioritization is the pattern for ranking tasks, requests, or subtasks based on urgency, value, risk, deadlines, and resource constraints. In a real system, agents rarely have infinite compute or infinite time. Prioritization gives them a rational way to decide what gets attention first and what can wait.

---

## When to Use

- Agents handle many simultaneous requests
- Workloads have mixed criticality or SLA requirements
- Compute budgets or token budgets are constrained
- Multi-step plans generate more work than can be executed at once
- You need to balance urgency, value, and cost rather than optimize just one of them

---

## Key Implementation Insight

Attach **explicit priority metadata** to tasks — urgency, reward, budget, deadlines, risk — then use schedulers that support preemption and dynamic reprioritization. Simple heuristics often go far, but multi-objective optimization may be needed at scale. Also protect against starvation: low-priority work should not wait forever.

---

## Quick Checklist

- [ ] Priority metadata attached to all incoming tasks?
- [ ] Scheduler supports reprioritization or preemption?
- [ ] Time/token budget caps enforced?
- [ ] Priority decisions logged for audit and debugging?
- [ ] Starvation prevention defined for low-priority tasks?
- [ ] Priorities tied to business value, not just intuition?

---

## Related Patterns

- [Resource-Aware Optimization](16-resource-optimization.md) — prioritization decides where scarce resources go
- [Planning](06-planning.md) — plans often create queued subtasks that need ranking
- [Goal Setting and Monitoring](11-goal-setting.md) — priorities should align with explicit goals and success criteria

---

## 21-exploration-discovery.md

# Ch. 21 — Exploration and Discovery

> Let agents actively seek new information or strategies while managing uncertainty and risk.

[← Back to README](../README.md)

---

## What It Is

Exploration and Discovery covers the patterns that help agents go beyond known answers: curiosity-driven objectives, uncertainty-based querying, active learning, tree search, Monte Carlo exploration, and staged curricula. Rather than only exploiting what they already know, agents deliberately gather information and test options to reduce uncertainty.

---

## When to Use

- The agent faces unknowns and needs to gather more information
- Planning requires testing multiple future paths or strategies
- The system is learning from data collection over time
- Search or discovery quality matters more than immediate certainty
- There is value in asking better follow-up questions instead of guessing

---

## Key Implementation Insight

Balance **exploration vs. exploitation** explicitly. Use uncertainty estimates or information-gain heuristics to decide when to explore, and sandbox risky actions before they touch real systems. Log exploration trajectories so you can learn which paths were useful. In high-risk settings, conservative fallback policies and human oversight keep curiosity from becoming chaos.

---

## Quick Checklist

- [ ] Exploration budget defined explicitly?
- [ ] Uncertainty or information-gain estimate available?
- [ ] Risky exploration sandboxed before real execution?
- [ ] Exploration traces logged for offline analysis?
- [ ] Conservative fallback policy exists when uncertainty stays high?
- [ ] Human review added where exploratory actions could have serious consequences?

---

## Related Patterns

- [Planning](06-planning.md) — exploration can generate better plans by testing alternatives
- [Reasoning Techniques](17-reasoning-techniques.md) — structured search methods are a form of guided exploration
- [Learning and Adaptation](09-learning-adaptation.md) — exploration creates the data that future adaptation learns from

---

## A-advanced-prompting.md

# Appendix A — Advanced Prompting Techniques

[← Back to README](../README.md)

---

## Summary

Appendix A distills the prompting techniques that make agentic systems more reliable in practice:

- **Clear system instructions and personas** to establish role and constraints
- **Few-shot exemplars** to demonstrate the desired structure, tone, and behavior
- **Chain-of-thought / scratchpad prompts** for multi-step reasoning
- **ReAct-style prompting** to interleave reasoning and tool use
- **Explicit output schemas** so agents produce machine-readable results
- **Self-review and iterative refinement** to reduce hallucinations and improve correctness

The big theme: prompting is not just about sounding clever. It's about creating predictable interfaces between the model and the rest of your system. The more structured your prompts and outputs, the easier the agent is to debug, compose, and trust.

---

## Why It Matters for Agents

Agents break when prompts are vague, outputs are messy, and tool descriptions are underspecified. This appendix reinforces a core message of the whole book: prompt design is interface design. If you want composable, production-grade agents, you need prompts that are explicit, constrained, and testable.

---

## B-G-overview.md

# Appendices B–G — Supporting Topics

[← Back to README](../README.md)

---

## Appendix B — AI Agentic Interactions: From GUI to Real World

Shows how agents move from text-only interfaces into GUIs and physical environments. Topics include screenshots, element recognition, DOM mapping, and multimodal perception for real-world interaction.

## Appendix C — Quick Overview of Agentic Frameworks

Surveys the ecosystem — LangChain, LangGraph, CrewAI, Google ADK — and compares them on extensibility, tool integration, and safety primitives.

## Appendix D — Building an Agent with AgentSpace

Walks through constructing an agent with tools, resources, planning modules, prompts, and runtime loops.

## Appendix E — AI Agents on the CLI

Covers agent design for command-line environments: intent parsing, command mapping, streaming output, and safe shell composition.

## Appendix F — Under the Hood: Agents' Reasoning Engines

Looks inside agent internals: planners, short-term vs. long-term memory, Chain-of-Thought, Self-Consistency, Tree of Thoughts, and structured validators.

## Appendix G — Coding Agents

Focuses on code-writing agents: prompt templates, test-driven synthesis, sandboxed execution, debugging workflows, and CI integration.

---

## Why These Appendices Matter

The appendices broaden the book from core patterns into implementation context: how to prompt well, which frameworks to use, how agents interact with GUIs and terminals, and what reasoning engines and coding agents look like under the hood. They're less about one standalone pattern and more about the practical environment where all 21 patterns actually get built.

---

## README.md

# 🤖 Agentic Design Patterns

<p align="center">
  <img src="https://img.shields.io/badge/Patterns-21-blue?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Pages-424-green?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Author-Antonio%20Gulli-purple?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Frameworks-LangChain%20%7C%20CrewAI%20%7C%20Google%20ADK-orange?style=for-the-badge" />
</p>

> A consumable reference distilled from *Agentic Design Patterns* by Antonio Gulli (424 pages).  
> Use the README to orient yourself. Click into any pattern for the full cheat sheet.

---

## 📖 About the Book

*Agentic Design Patterns* is a hands-on handbook for engineers and architects building autonomous AI systems. It distills 21 reusable patterns — from prompt pipelines to multi-agent coordination to safety guardrails — and pairs each with runnable code examples in LangChain/LangGraph, CrewAI, and Google ADK.

The book's thesis: raw LLM calls are unreliable at scale. Patterns are how you make agents predictable, maintainable, and production-ready.

---

## 🤖 What Makes an AI System an Agent?

An agent is a goal-oriented software entity that perceives its environment, reasons about objectives, executes actions via tools or APIs, and adapts from feedback.

```
┌─────────────────────────────────────────────────────────────────────┐
│                      THE 5-STEP AGENT LOOP                          │
│                                                                     │
│   ┌──────────┐    ┌──────────────────┐    ┌─────────┐              │
│   │  PERCEIVE │───▶│ GOAL ASSESSMENT  │───▶│  PLAN   │              │
│   │          │    │                  │    │         │              │
│   │ Ingest   │    │ Interpret        │    │ Generate│              │
│   │ inputs & │    │ objectives &     │    │ ordered │              │
│   │ API state│    │ constraints      │    │ steps   │              │
│   └──────────┘    └──────────────────┘    └────┬────┘              │
│                                                │                   │
│   ┌──────────────────────┐    ┌───────────────▼──────────┐        │
│   │   OBSERVE & LEARN    │◀───│    ACT / EXECUTE         │        │
│   │                      │    │                          │        │
│   │ Update memory/state  │    │ Call tools, services,    │        │
│   │ Reflect & adapt      │    │ or perform actions       │        │
│   └──────────────────────┘    └──────────────────────────┘        │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 🗺️ Pattern Relationships

```
                        ┌─────────────────────────────────────────────┐
                        │           FOUNDATION PATTERNS               │
                        │                                             │
                        │  Prompt Chaining → Routing → Planning       │
                        │         ↕              ↕                    │
                        │  Parallelization   Reflection               │
                        │         ↕              ↕                    │
                        │    Multi-Agent  ←  Tool Use                 │
                        └──────────────┬──────────────────────────────┘
                                       │
              ┌───────────────────────▼────────────────────────┐
              │                 STATE LAYER                     │
              │  Memory Management · MCP · Learning · Goals     │
              └───────────────────────┬────────────────────────┘
                                      │
              ┌───────────────────────▼────────────────────────┐
              │               RELIABILITY LAYER                 │
              │   Exception Handling · Human-in-Loop · RAG      │
              └───────────────────────┬────────────────────────┘
                                      │
              ┌───────────────────────▼────────────────────────┐
              │                ADVANCED LAYER                   │
              │  A2A · Resources · Reasoning · Guardrails       │
              │     Evaluation · Prioritization · Exploration   │
              └────────────────────────────────────────────────┘
```

---

## ⚡ Quick Reference

| # | Pattern | Part | One-Liner |
|---|---------|------|-----------|
| 1 | [Prompt Chaining](patterns/01-prompt-chaining.md) | Core | Chain LLM calls so each output feeds the next |
| 2 | [Routing](patterns/02-routing.md) | Core | Dispatch requests to the best specialist model or agent |
| 3 | [Parallelization](patterns/03-parallelization.md) | Core | Run independent subtasks concurrently and merge results |
| 4 | [Reflection](patterns/04-reflection.md) | Core | Let the agent critique and iteratively improve its outputs |
| 5 | [Tool Use](patterns/05-tool-use.md) | Core | Give the agent deterministic external capabilities |
| 6 | [Planning](patterns/06-planning.md) | Core | Generate an explicit, executable plan before acting |
| 7 | [Multi-Agent Collaboration](patterns/07-multi-agent.md) | Core | Compose specialized agents to solve complex tasks |
| 8 | [Memory Management](patterns/08-memory-management.md) | State | Manage short-term context and long-term persistence |
| 9 | [Learning & Adaptation](patterns/09-learning-adaptation.md) | State | Continuously improve from interaction data and feedback |
| 10 | [Model Context Protocol (MCP)](patterns/10-mcp.md) | State | Standardize how LLMs discover and call external resources |
| 11 | [Goal Setting & Monitoring](patterns/11-goal-setting.md) | State | Define, track, and revise agent objectives dynamically |
| 12 | [Exception Handling](patterns/12-exception-handling.md) | Reliability | Detect failures and restore stable operation |
| 13 | [Human-in-the-Loop](patterns/13-human-in-the-loop.md) | Reliability | Gate high-risk decisions on targeted human judgment |
| 14 | [Knowledge Retrieval (RAG)](patterns/14-rag.md) | Reliability | Ground generation in retrieved, up-to-date knowledge |
| 15 | [Inter-Agent Comms (A2A)](patterns/15-a2a-inter-agent.md) | Advanced | Standardize messaging between heterogeneous agents |
| 16 | [Resource Optimization](patterns/16-resource-optimization.md) | Advanced | Adapt to cost, latency, and compute constraints |
| 17 | [Reasoning Techniques](patterns/17-reasoning-techniques.md) | Advanced | CoT, ToT, self-consistency for multi-step reasoning |
| 18 | [Guardrails / Safety](patterns/18-guardrails-safety.md) | Advanced | Layered safety architecture for production agents |
| 19 | [Evaluation & Monitoring](patterns/19-evaluation-monitoring.md) | Advanced | Measure correctness, cost, and safety continuously |
| 20 | [Prioritization](patterns/20-prioritization.md) | Advanced | Decide what the agent works on first |
| 21 | [Exploration & Discovery](patterns/21-exploration-discovery.md) | Advanced | Actively seek new information while managing risk |

---

## 🎯 Patterns by Use Case

Not sure which pattern to reach for? Start here.

### 🏗️ "I'm building something new"
| Goal | Start With |
|------|-----------|
| Simple multi-step task | [Prompt Chaining](patterns/01-prompt-chaining.md) |
| Different requests need different handling | [Routing](patterns/02-routing.md) |
| Big task that needs a blueprint | [Planning](patterns/06-planning.md) |
| Need external data or API calls | [Tool Use](patterns/05-tool-use.md) |
| Want to analyze multiple documents fast | [Parallelization](patterns/03-parallelization.md) |

### 🔒 "I'm making it production-ready"
| Goal | Start With |
|------|-----------|
| Handle API failures gracefully | [Exception Handling](patterns/12-exception-handling.md) |
| Add safety filters | [Guardrails / Safety](patterns/18-guardrails-safety.md) |
| Know if it's working | [Evaluation & Monitoring](patterns/19-evaluation-monitoring.md) |
| Escalate edge cases to a human | [Human-in-the-Loop](patterns/13-human-in-the-loop.md) |
| Reduce hallucinations with real data | [RAG](patterns/14-rag.md) |

### 🧠 "I'm improving quality"
| Goal | Start With |
|------|-----------|
| Outputs aren't good enough | [Reflection](patterns/04-reflection.md) |
| Need better multi-step reasoning | [Reasoning Techniques](patterns/17-reasoning-techniques.md) |
| Agent should remember context | [Memory Management](patterns/08-memory-management.md) |
| System should improve over time | [Learning & Adaptation](patterns/09-learning-adaptation.md) |
| Multiple specialists would do better | [Multi-Agent Collaboration](patterns/07-multi-agent.md) |

### 💰 "I'm optimizing for cost/scale"
| Goal | Start With |
|------|-----------|
| Reduce latency or API spend | [Resource Optimization](patterns/16-resource-optimization.md) |
| Triage what gets compute first | [Prioritization](patterns/20-prioritization.md) |
| Share tools across multiple agents | [MCP](patterns/10-mcp.md) |
| Connect agents from different systems | [A2A](patterns/15-a2a-inter-agent.md) |
| Track long-running goals | [Goal Setting & Monitoring](patterns/11-goal-setting.md) |

### 🚀 "I'm going advanced"
| Goal | Start With |
|------|-----------|
| Agent needs to find unknowns | [Exploration & Discovery](patterns/21-exploration-discovery.md) |
| Connect to third-party agents | [A2A](patterns/15-a2a-inter-agent.md) |
| Balance cost vs. accuracy dynamically | [Resource Optimization](patterns/16-resource-optimization.md) |
| Agent must work across frameworks | [MCP](patterns/10-mcp.md) |

---

## 📦 Part One: Core Patterns (Ch. 1–7)

Foundational patterns every agentic system needs.

| | Pattern | Summary |
|-|---------|---------|
| 1 | [Prompt Chaining](patterns/01-prompt-chaining.md) | Pipeline where each LLM output is the next step's input |
| 2 | [Routing](patterns/02-routing.md) | Smart dispatch to the right specialist |
| 3 | [Parallelization](patterns/03-parallelization.md) | Concurrent execution with deterministic merge |
| 4 | [Reflection](patterns/04-reflection.md) | Producer/Critic loop for iterative self-improvement |
| 5 | [Tool Use](patterns/05-tool-use.md) | Ground agents in external APIs, search, databases |
| 6 | [Planning](patterns/06-planning.md) | Generate structured plans, then execute and replan |
| 7 | [Multi-Agent](patterns/07-multi-agent.md) | Orchestrate specialized agents with defined roles |

---

## 🧠 Part Two: State & Learning (Ch. 8–11)

Patterns for persistence, adaptation, and goal tracking.

| | Pattern | Summary |
|-|---------|---------|
| 8 | [Memory Management](patterns/08-memory-management.md) | Short-term context + long-term vector storage |
| 9 | [Learning & Adaptation](patterns/09-learning-adaptation.md) | Fine-tuning, RL, and feedback loops |
| 10 | [MCP](patterns/10-mcp.md) | Open protocol for tool/resource interoperability |
| 11 | [Goal Setting](patterns/11-goal-setting.md) | Track and revise objectives at runtime |

---

## 🛡️ Part Three: Reliability (Ch. 12–14)

Making agents resilient and trustworthy.

| | Pattern | Summary |
|-|---------|---------|
| 12 | [Exception Handling](patterns/12-exception-handling.md) | Retries, fallbacks, rollbacks, escalation |
| 13 | [Human-in-the-Loop](patterns/13-human-in-the-loop.md) | Gating, review UIs, correction feedback |
| 14 | [RAG](patterns/14-rag.md) | Retrieval stack, chunking, vector search, citations |

---

## 🚀 Part Four: Advanced Patterns (Ch. 15–21)

Scaling, safety, and optimization for production.

| | Pattern | Summary |
|-|---------|---------|
| 15 | [A2A](patterns/15-a2a-inter-agent.md) | Open protocol for heterogeneous agent ecosystems |
| 16 | [Resource Optimization](patterns/16-resource-optimization.md) | Cost/latency-adaptive routing and execution |
| 17 | [Reasoning Techniques](patterns/17-reasoning-techniques.md) | CoT, ToT, self-consistency, verifier agents |
| 18 | [Guardrails](patterns/18-guardrails-safety.md) | Defense-in-depth safety architecture |
| 19 | [Evaluation & Monitoring](patterns/19-evaluation-monitoring.md) | Model CI, telemetry, regression detection |
| 20 | [Prioritization](patterns/20-prioritization.md) | Schedulers, preemption, budget caps |
| 21 | [Exploration & Discovery](patterns/21-exploration-discovery.md) | Curiosity-driven agents with safe exploration |

---

## 📎 Appendices

- [Appendix A — Advanced Prompting Techniques](appendices/A-advanced-prompting.md)
- [Appendices B–G — Frameworks, GUI Agents, CLI, Reasoning Engines, Coding Agents](appendices/B-G-overview.md)

---

## 🔑 Key Takeaways

1. **Patterns > prompts** — raw LLM calls break at scale; reusable patterns give you reliability, debuggability, and maintainability
2. **Separate concerns** — always decouple Planning from Execution, Producer from Critic, Routing from Implementation
3. **Treat memory explicitly** — context window management, long-term storage, and retrieval are engineering problems, not LLM magic
4. **Tools are the bridge to reality** — ground your agents in deterministic tool calls, not model imagination
5. **Safety is layered** — input sanitization + policy models + output filters + human review; no single guardrail is enough
6. **Evaluate like production software** — offline test suites, live telemetry, regression detection, and human spot-checks
7. **Composition is the goal** — the real skill is knowing which patterns to combine (e.g., RAG + Reflection + Guardrails for a production Q&A agent)

---

<p align="center">
  <i>Based on <strong>"Agentic Design Patterns"</strong> by Antonio Gulli (424 pages).<br>
  All author royalties donated to <a href="https://www.savethechildren.org">Save the Children</a>.</i>
</p>

---
