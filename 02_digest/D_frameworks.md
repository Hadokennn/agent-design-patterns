# D_frameworks.md — Cross-framework comparison rows

Source basis:
- LangGraph: F1 (agentic concepts) + F2 (multi-agent)
- AutoGen v0.4+: F3 (combined design patterns: sequential, group chat, reflection, handoffs, mixture of agents)
- CrewAI: F4 (processes: sequential, hierarchical, consensual-planned)
- Google ADK: G1 (8 multi-agent patterns blog: SequentialAgent, LlmAgent coordinator, ParallelAgent, AgentTool, LoopAgent, HITL tools)

Notation in cells:
- "no first-class primitive — workaround: ..." when a framework has no built-in for the pattern
- snippets are minimal extracts adapted from the source docs

---

## Pattern 1: Prompt Chaining

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | `StateGraph` + `add_edge` | Wire nodes in a fixed sequence; each node mutates shared state; next node reads what the previous wrote | `builder = StateGraph(State); builder.add_edge(START, "step1"); builder.add_edge("step1", "step2"); builder.add_edge("step2", END)` |
| AutoGen | Pub-sub topic chain | Each agent has `@type_subscription(topic_type=X)` and publishes a `Message` to the next agent's topic when done | `await self.publish_message(Message(response), topic_id=TopicId(writer_topic_type, source=self.id.key))` |
| CrewAI | `Process.sequential` | Define tasks in a list; the crew runs them in list order; previous task output becomes context for the next via `task.context` | `crew = Crew(agents=my_agents, tasks=my_tasks, process=Process.sequential)` |
| Google ADK | `SequentialAgent` + `output_key` | Wrap sub-agents in a `SequentialAgent`; each agent writes to a named slot in `session.state` via `output_key`; downstream agents reference it with `{slot_name}` in instructions | `pipeline = SequentialAgent(name="PDFProcessingPipeline", sub_agents=[parser, extractor, summarizer])` (each LlmAgent has `output_key="raw_text"` etc.) |

**Key differences:** LangGraph models chains as edges in an explicit graph (state is the carrier); AutoGen uses async pub-sub topics (no central graph — agents subscribe and forward); CrewAI is the most prescriptive (just set `process=sequential` on the crew, list order is execution order); ADK is container-oriented (chains live inside a `SequentialAgent` container with named state slots).

---

## Pattern 2: Routing

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | `add_conditional_edges` + Router pattern | A router node classifies input (often via structured output) and a conditional edge function picks the destination node | `builder.add_conditional_edges("router", route_fn, {"billing": "billing_node", "support": "support_node"})` — also documented as the **Router** multi-agent pattern in F2 |
| AutoGen | Triage agent with delegate tools | A triage `AIAgent` is given `delegate_tools=[transfer_to_X, transfer_to_Y]`; when the LLM picks a delegate tool, the agent publishes the task to that topic | `delegate_tools=[transfer_to_issues_and_repairs_tool, transfer_to_sales_agent_tool, escalate_to_human_tool]` |
| CrewAI | `Process.hierarchical` with manager | The `manager_llm` (or `manager_agent`) reads each incoming task and allocates it to the most capable crew member; no static if/else | `crew = Crew(agents=my_agents, tasks=my_tasks, process=Process.hierarchical, manager_llm="gpt-4o")` |
| Google ADK | Coordinator (LlmAgent with `sub_agents`) | A coordinator `LlmAgent` lists specialists as `sub_agents`; ADK's AutoFlow uses each child's `description` to LLM-delegate | `coordinator = LlmAgent(name="CoordinatorAgent", instruction="Analyze user intent. Route billing issues to BillingSpecialist...", sub_agents=[billing_specialist, tech_support])` |

**Key differences:** LangGraph routing is explicit code (you write the dispatch function); AutoGen and ADK both use LLM-driven delegation but AutoGen routes by publishing to a topic while ADK transfers execution to a sub-agent in-place; CrewAI's hierarchical process makes the manager itself an agent that runs every turn (heavier but more flexible).

---

## Pattern 3: Parallelization

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | `Send` API + fan-in via `Annotated[list, operator.add]` | A conditional edge returns a list of `Send("worker_node", payload)` — the runtime spawns workers in parallel; each worker writes to a list-typed state key that aggregates | `return [Send("llm_call", {"section": s}) for s in state["sections"]]` and worker returns `{"completed_sections": [section.content]}` |
| AutoGen | Pub-sub fan-out (Mixture of Agents) | Orchestrator publishes the same task to N worker topics; workers process concurrently; orchestrator collects results before dispatching the next layer | Orchestrator "Dispatch to workers at layer 0" → N `Worker` agents run simultaneously, return to orchestrator |
| CrewAI | no first-class primitive — workaround: use Python `asyncio` to run multiple `crew.kickoff_async()` calls, or model parallel work as independent tasks in `Process.sequential` (executor may parallelize tool calls but tasks themselves run in list order) | See CrewAI docs on `kickoff_async`; the `Process` enum only defines `sequential` and `hierarchical` | n/a in F4 — F4 explicitly enumerates only sequential & hierarchical |
| Google ADK | `ParallelAgent` | Wrap N sub-agents in a `ParallelAgent`; they run in separate threads but share `session.state` — each must write to a unique `output_key` to avoid race conditions; aggregate with a downstream `LlmAgent` in a `SequentialAgent` | `parallel_reviews = ParallelAgent(name="CodeReviewSwarm", sub_agents=[security_scanner, style_checker, complexity_analyzer])` then `workflow = SequentialAgent(sub_agents=[parallel_reviews, pr_summarizer])` |

**Key differences:** LangGraph's `Send` API dynamically spawns workers at runtime (count not known until the planner runs); ADK's `ParallelAgent` is static (sub-agents declared up front); AutoGen achieves parallelism implicitly via the async pub-sub runtime (no special primitive — just publish to multiple topics); CrewAI lacks a process-level parallel primitive and pushes the work to the user.

---

## Pattern 4: Reflection

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Evaluator-optimizer (conditional edge loop) | Generator node and critic node connected by a conditional edge: critic returns "approved" → END or "revise" → loop back to generator | F1 describes this as the **Evaluator-optimizer** pattern: "one LLM call creates a response and the other evaluates that response. If the evaluator... determines the response needs refinement, feedback is provided and the response is recreated" |
| AutoGen | Reflection (pub-sub Coder/Reviewer) | `CoderAgent` publishes `CodeReviewTask`; `ReviewerAgent` publishes `CodeReviewResult(approved=bool)`; if `approved=False`, coder generates again and republishes — loop continues until reviewer returns `approval: APPROVE` | Message types: `CodeWritingTask` → `CodeReviewTask` → `CodeReviewResult{approved: bool}` → loop or `CodeWritingResult` (from F3 Reflection logs) |
| CrewAI | no first-class primitive — workaround: chain a generator task and a reviewer task in `Process.sequential`; manual re-run if reviewer rejects (the framework has no built-in loop construct) | Define `task_generate` and `task_review` with `task_review.context = [task_generate]`; restart crew on rejection in app code | n/a in F4 — F4 lists only sequential & hierarchical, no loop primitive |
| Google ADK | `LoopAgent` with exit condition (Generator-and-Critic pattern) | Generator and Critic are sub-agents of a `LoopAgent`; loop exits when critic writes `PASS` to `condition_key`; alternatively agent can signal `escalate=True` to exit early | `loop = LoopAgent(name="ValidationLoop", sub_agents=[generator, critic], condition_key="feedback", exit_condition="PASS")` |

**Key differences:** LangGraph builds reflection out of graph edges (no dedicated loop container — you wire the cycle yourself); AutoGen builds it out of pub-sub message-passing (loop emerges from agents republishing); ADK has a dedicated `LoopAgent` container that makes reflection a first-class structure; CrewAI has no loop primitive at all and forces a hand-rolled retry in user code.

---

## Pattern 5: Tool Use

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | `bind_tools` + `ToolNode` | Decorate Python functions with `@tool`, bind to LLM with `llm.bind_tools([...])`, and use the prebuilt `ToolNode` to execute calls in the graph (handles parallel calls, errors, state injection) | `tools = [add, multiply, divide]; llm_with_tools = llm.bind_tools(tools); builder.add_node("tools", ToolNode([search, calculator]))` |
| AutoGen | `FunctionTool` + agent tool list | Wrap Python callables in `FunctionTool`; pass to agent constructor as `tools=[...]`; agent executes via `tool.run_json(arguments, ctx.cancellation_token)` and feeds `FunctionExecutionResult` back to the LLM | `tools=[execute_refund_tool, look_up_item_tool]` and inside the agent: `result = await self._tools[call.name].run_json(arguments, ctx.cancellation_token)` |
| CrewAI | `Agent(tools=[...])` and `Task(tools=[...])` | Tools are attached to agents (or overridden per task); the agent decides when to use them | F4 doesn't define tool API directly; standard CrewAI usage: `agent = Agent(role="...", tools=[my_tool])` — F4 focuses on processes, tools assumed defined elsewhere |
| Google ADK | `tools=[...]` on `LlmAgent` | Pass tools (plain Python functions or `AgentTool` wrappers) to `LlmAgent`; the LLM decides when to call | `parser = LlmAgent(name="ParserAgent", instruction="...", tools=[PDFParser], output_key="raw_text")` |

**Key differences:** All four expose tool use through an `LLM.bind_tools` style API; LangGraph adds a dedicated `ToolNode` graph node for explicit control over tool execution; AutoGen distinguishes regular tools from `delegate_tools` (which trigger handoffs); ADK uniquely lets you wrap an entire agent as a tool via `AgentTool` so the parent can invoke a sub-workflow as a single tool call.

---

## Pattern 6: Planning

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Orchestrator-worker | Orchestrator node runs a planner LLM that returns a list of `Section` objects; a conditional edge uses `Send` to spawn a worker per section; synthesizer node aggregates | `report_sections = planner.invoke([...]); return {"sections": report_sections.sections}` then `return [Send("llm_call", {"section": s}) for s in state["sections"]]` |
| AutoGen | Orchestrator agent with dispatch | A custom `Orchestrator` agent decomposes the task, publishes work to worker topics layer-by-layer, then performs "final aggregation" — pattern shown in Mixture of Agents | "Dispatch to workers at layer 0" → "Received results from workers at layer 0" → "Dispatch to workers at layer 1" → "Performing final aggregation" |
| CrewAI | `Process.hierarchical` manager planning | The manager agent itself does the planning: it "oversees task execution, including planning, delegation, and validation" and "allocates tasks to agents based on their capabilities" | `crew = Crew(agents=my_agents, tasks=my_tasks, process=Process.hierarchical, manager_agent=my_manager_agent)` |
| Google ADK | Hierarchical decomposition via `AgentTool` | Top-level `LlmAgent` plans by calling sub-agents wrapped as `AgentTool`; sub-agents may have their own `sub_agents` (russian-doll nesting) | `report_writer = LlmAgent(name="ReportWriter", instruction="Write a report. Use the ResearchAssistant to gather info.", tools=[AgentTool(research_assistant)])` |

**Key differences:** LangGraph treats the plan as data (a list flowing through state) and the worker count is dynamic via `Send`; CrewAI's hierarchical manager re-plans every turn (planning is the manager's job, not a separate phase); AutoGen's orchestrator coordinates layer-by-layer dispatch in the pub-sub runtime; ADK uses nested agent hierarchies where each level can plan independently via `AgentTool`.

---

## Pattern 7: Multi-Agent Collaboration

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Four named patterns: Subagents, Handoffs, Skills, Router | Per F2: `Subagents` (main agent invokes subagents as tools), `Handoffs` (tool calls update state to switch agent), `Skills` (load prompt/knowledge on-demand), `Router` (classify then dispatch); mix freely | F2 explicitly catalogs these four patterns plus `Custom workflow` for bespoke flows |
| AutoGen | Group Chat + selector | A `GroupChatManager` agent picks the next speaker each turn; agents publish to a shared topic and the manager arbitrates ordering (F3 Group Chat) | Group chat with Writer, Illustrator, Editor agents — manager schedules turns until task is complete |
| CrewAI | Crew + process (sequential or hierarchical) | The crew is the collaboration unit; agents collaborate via shared task context (sequential) or manager delegation (hierarchical); planned `Consensual` process is not yet implemented | `Crew(agents=[researcher, writer, editor], tasks=[research_task, draft_task, edit_task], process=Process.sequential)` |
| Google ADK | Coordinator + sub_agents (+ composite patterns) | A parent `LlmAgent` collaborates with `sub_agents`; compose with `SequentialAgent` / `ParallelAgent` / `LoopAgent` for richer team shapes | Composite example in G1: "Coordinator routes; technical branch triggers Parallel search of docs+history; final answer goes through Generator-and-Critic loop" |

**Key differences:** LangGraph offers the most explicit taxonomy of multi-agent shapes (4 named patterns with comparative tables); AutoGen's collaboration is emergent from the pub-sub runtime — multi-agent is just multiple subscribers on shared topics; CrewAI prescribes a single collaboration unit (the Crew) with only two process modes; ADK leans on composition of typed containers (Sequential/Parallel/Loop) plus LlmAgent coordinators.

---

## Pattern 8: Memory Management

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Short-term memory (state) + checkpointer / Store for long-term | Short-term memory lives in `StateGraph` state (per-thread, persisted by checkpointer); long-term memory uses LangGraph's persistence layer / Store | F1 lists "short term memory" as one of the LLM augmentations; persistence is a documented LangGraph feature |
| AutoGen | Agent-managed `context: List[LLMMessage]` | Each `UserTask` carries its own message context list; agents append to it before publishing onward; no built-in long-term memory primitive in core | `message.context.append(AssistantMessage(content=llm_result.content, source=self.id.type))` |
| CrewAI | Crew memory (built-in but not in F4) | CrewAI supports short-term, long-term, entity, and contextual memory at the crew level; not covered in F4 (which focuses on processes) | n/a in F4 — F4 doesn't cover memory; standard CrewAI usage: `Crew(memory=True, ...)` |
| Google ADK | `session.state` shared whiteboard | Sub-agents read/write a shared `session.state` dict; downstream agents reference upstream output by key via `{key}` in instruction templates | "session.state is your whiteboard. Use descriptive keys when using output_key so downstream agents know exactly what they are reading." (G1 pro-tips) |

**Key differences:** LangGraph's state is typed and thread-scoped (checkpointer makes it persistent); AutoGen passes context explicitly inside messages (no shared store in core); CrewAI offers a multi-tier memory abstraction (not shown in F4); ADK uses an untyped session-state whiteboard accessed by string keys — simplest model but easy to collide.

---

## Pattern 9: Learning and Adaptation

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | no first-class primitive — workaround: store feedback in long-term memory / Store; replay episodes; integrate with external eval/fine-tune pipelines | None of the in-graph primitives target online learning | n/a in F1/F2 |
| AutoGen | no first-class primitive — workaround: agents can persist conversation traces and feed them back to fine-tuning pipelines externally; reflection patterns (Coder/Reviewer) approximate within-session learning | n/a — F3 documents no learning primitive | n/a in F3 |
| CrewAI | no first-class primitive — workaround: hand off telemetry to external training; reuse memory across runs | F4 doesn't address learning | n/a in F4 |
| Google ADK | no first-class primitive — workaround: capture session traces; use Vertex AI / external eval for offline improvement | G1 doesn't address learning | n/a in G1 |

**Key differences:** All four: no first-class primitive — implementation is custom (typically: persist traces → offline fine-tune or prompt-tune → redeploy). The closest in-runtime approximation is iterative-refinement loops (LangGraph evaluator-optimizer, AutoGen reflection, ADK `LoopAgent`), which "learn" within a single task but not across tasks.

---

## Pattern 10: MCP (Model Context Protocol)

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | MCP tool adapter (in LangChain ecosystem) | LangChain provides MCP client integrations; MCP tools surface as regular `@tool` objects and bind via `llm.bind_tools` | Not in F1/F2 directly; documented in broader LangChain MCP integration |
| AutoGen | MCP support via `autogen_ext` | MCP servers can be wrapped as `Tool` objects and passed to agents via `tools=[...]`; AutoGen v0.4+ has MCP extensions | Not in F3 snippets directly; AutoGen has `autogen_ext.tools.mcp` |
| CrewAI | MCP tools (community / official integrations) | CrewAI supports MCP tools as standard `BaseTool` subclasses attachable to agents | Not in F4; standard CrewAI MCP usage applies |
| Google ADK | MCP toolset integration | ADK ships an `MCPToolset` that connects to MCP servers and exposes them to `LlmAgent` via the `tools=[...]` parameter | Not in G1 (G1 covers multi-agent patterns, not MCP); ADK has dedicated MCP support |

**Key differences:** All four: no pattern-level primitive — MCP appears as a tool-loading mechanism, not a structural pattern. In every framework, MCP servers surface as the framework's native tool abstraction, and the multi-agent patterns above are unchanged.

---

## Pattern 11: Goal Setting

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | no first-class primitive — workaround: encode goal in initial state field; planning node decomposes; reducer/synthesizer checks against goal | Goal lives in `State` TypedDict (e.g., `topic: str` in F1's orchestrator-worker example) | `class State(TypedDict): topic: str  # Report topic` |
| AutoGen | no first-class primitive — workaround: encode goal in initial published `Message`; orchestrator decomposes layer-by-layer | Goal is the content of the first `Message` published to the runtime | `await runtime.publish_message(Message(content="..."), topic_id=TopicId(concept_extractor_topic_type, source="default"))` |
| CrewAI | `Task.description` + `Task.expected_output` + `Agent.goal` | Goals are first-class fields on Agent and Task; `expected_output` defines completion criteria; manager (in hierarchical mode) validates | Standard CrewAI: `Agent(role="...", goal="Find and summarize X")`, `Task(description="...", expected_output="A 200-word summary")` |
| Google ADK | `instruction` field on `LlmAgent` | The agent's goal is expressed in its `instruction` string; for multi-step goals, decompose into a `SequentialAgent` pipeline with per-step output keys | `report_writer = LlmAgent(name="ReportWriter", instruction="Write a comprehensive report on AI trends. Use the ResearchAssistant to gather info.")` |

**Key differences:** CrewAI is the only framework with explicit goal fields on its agent/task types (`goal`, `expected_output`); the other three embed goals in instructions or initial state and treat completion-checking as a user concern. ADK's pattern 5 (Generator and Critic) plus `LoopAgent.exit_condition` is the closest thing to a built-in goal-satisfaction loop.

---

## Pattern 12: Exception Handling

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | `ToolNode` built-in error handling + graph-level retries | `ToolNode` "handles parallel tool execution, error handling, and state injection automatically"; nodes can route to error-recovery nodes via conditional edges | `ToolNode([search, calculator])` (built-in error wrapping) |
| AutoGen | `cancellation_token` + try/except in `@message_handler` | Each handler receives a `MessageContext` with a `cancellation_token`; agents wrap `FunctionExecutionResult(is_error=True)` on tool failure; runtime continues with other handlers | `result = await self._tools[call.name].run_json(arguments, ctx.cancellation_token)` returns errors as `FunctionExecutionResult(is_error=True)` |
| CrewAI | no first-class primitive — workaround: tasks have retry / guardrail hooks; hierarchical manager can re-delegate on failure | F4 doesn't cover error handling explicitly; standard CrewAI has `Task.guardrail` and retry settings | n/a in F4 |
| Google ADK | Custom error tools / escalate flag | Agents can signal failure with `escalate=True` in `EventActions` (exits a `LoopAgent` early); HITL pattern (#7) handles unrecoverable cases by pausing for human input | "An agent can trigger an exit by signaling escalate=True within its EventActions if the quality threshold is met" |

**Key differences:** LangGraph is the most explicit (dedicated error handling in `ToolNode`); AutoGen treats errors as just another message type the runtime forwards; ADK uses `escalate` signals to break out of loops or hand off to humans; CrewAI is the lightest (mostly relies on user-coded guardrails).

---

## Pattern 13: Human-in-the-Loop

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | `interrupt` / `interrupts` (persistence-based) | Use `interrupt()` inside a node to pause graph execution; checkpointer persists state; resume by passing human input back into the graph | F1 mentions "[human-in-the-loop](https://docs.langchain.com/oss/python/langgraph/interrupts) determines the response needs refinement"; standard usage: `interrupt({"question": "..."})` |
| AutoGen | `HumanAgent` as a peer agent | A `HumanAgent` subscribes to its own topic; when triaged to, it reads from console (or external chat) and publishes back as `AgentResponse` — fully symmetric with AI agents | `class HumanAgent(RoutedAgent): async def handle_user_task(self, message, ctx): human_input = input("Human agent input: "); ... publish AgentResponse` |
| CrewAI | `human_input=True` on Task | A task can require human approval before continuing; CrewAI prompts the user before passing output to the next task | Standard CrewAI: `Task(description="...", agent=writer, human_input=True)` (not shown in F4 but framework-supported) |
| Google ADK | HITL pattern via approval tool | An `ApprovalTool` (or `ApprovalToolAgent`) pauses execution and requests human input on high-stakes actions; routine work proceeds without interrupt | `transaction_agent = LlmAgent(name="TransactionAgent", instruction="Handle routine. If high stakes, call ApprovalTool.", tools=[ApprovalTool])` |

**Key differences:** LangGraph's `interrupt` is the most general (any node can pause, state persists via checkpointer, resume from anywhere); AutoGen elevates the human to a full peer agent in the pub-sub topology (most symmetric model); CrewAI exposes it as a boolean per task (simplest API, least flexible); ADK treats it as a tool the LLM chooses to call (clean separation but relies on the LLM to decide when humans are needed).

---

## Pattern 14: RAG

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Retriever tool / dedicated retrieval node | Wrap a vector store as a `@tool` for an agent, or add a retrieval node before the LLM node in the graph | Not in F1/F2 snippets; standard pattern: `tools=[retriever_tool]` or `builder.add_node("retrieve", retriever_fn)` |
| AutoGen | Retriever agent / tool | A dedicated `RetrieverAgent` publishes context, or a regular agent uses a retrieval tool; integrates with the broader autogen-ext ecosystem | Not in F3 snippets; standard pattern: agent with vector-store-backed `FunctionTool` |
| CrewAI | Knowledge sources + RAG tools | CrewAI has built-in knowledge sources at the crew/agent level and a library of RAG tools (e.g., `PDFSearchTool`, `WebsiteSearchTool`) | Not in F4; standard CrewAI: `Agent(..., knowledge_sources=[...])` or `tools=[PDFSearchTool(...)]` |
| Google ADK | Vertex AI Search tool + custom retrieval tools | Use `VertexAiSearchTool` or define custom retrieval tools; common pattern is a retriever sub-agent in a `SequentialAgent` before the answerer | Not in G1; standard ADK: `LlmAgent(..., tools=[VertexAiSearchTool(data_store_id="...")])` |

**Key differences:** None of the four pattern catalogs we're digesting treat RAG as a structural pattern — all four expose RAG as either a tool or a knowledge source plugged into an existing agent. CrewAI has the richest built-in RAG-tool library; ADK is the closest to a managed-search story via Vertex; LangGraph and AutoGen leave it entirely to the user / LangChain ecosystem.

---

## Pattern 15: A2A (Agent-to-Agent communication)

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Handoff (state-driven) | Per F2 Handoffs: "Behavior changes dynamically based on state. Tool calls update a state variable that triggers routing or configuration changes, switching agents or adjusting the current agent's tools and prompt." | F2 describes Handoffs as a top-level multi-agent pattern; mechanism is conditional edges + state updates |
| AutoGen | Pub-sub messaging (the runtime IS A2A) | Agents communicate exclusively via typed messages published to topics; runtime routes; scales to distributed deployments | `await self.publish_message(Message(response), topic_id=TopicId(writer_topic_type, source=self.id.key))` — every interaction is A2A |
| CrewAI | Task context passing | Agents talk via task outputs and `task.context`; in hierarchical mode the manager mediates all A2A traffic | `Task(..., context=[previous_task])` — output of previous_task is injected as context |
| Google ADK | `AgentTool` and sub_agent delegation | A parent agent calls a child agent either via `sub_agents` (LLM-driven transfer) or `AgentTool(child)` (explicit tool call) | `tools=[AgentTool(research_assistant)]` — parent invokes child agent as a function |

**Key differences:** AutoGen is the only framework where A2A is *the* communication model (everything is pub-sub messages) and the runtime explicitly supports distributed deployments ("scale to distributed environment by using distributed agent runtime"); the other three treat A2A as a special case of either tool calling (LangGraph handoffs, ADK `AgentTool`) or task chaining (CrewAI). None implement the public Google A2A protocol natively as of these docs.

---

## Pattern 16: Resource-Aware Optimization

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Performance comparison tables (design guidance) + streaming | F2's "Performance comparison" section quantifies model-call and token cost across patterns (Subagents/Handoffs/Skills/Router); LangGraph also supports streaming, persistence, and partial execution | F2 tables: "Subagents: 4 calls; Handoffs: 3 calls; Skills: 3 calls; Router: 3 calls (one-shot)" — design guidance, not a runtime knob |
| AutoGen | no first-class primitive — workaround: pick lighter model per agent (`OpenAIChatCompletionClient(model="gpt-4o-mini")`); cap token usage in `ChatCompletionClient` config | F3 uses `gpt-4o-mini` in examples specifically because it's cheap | `OpenAIChatCompletionClient(model="gpt-4o-mini")` |
| CrewAI | `manager_llm` separate from agent LLMs | Hierarchical process lets you pick a stronger model for the manager and cheaper models for workers | `Crew(..., process=Process.hierarchical, manager_llm="gpt-4o")` — agents can use different / cheaper models |
| Google ADK | `max_iterations` on `LoopAgent` + per-agent model choice | `LoopAgent(max_iterations=3)` caps refinement budget; each `LlmAgent` can choose its own model | `loop = LoopAgent(name="RefinementLoop", max_iterations=3, sub_agents=[critic, refiner])` |

**Key differences:** LangGraph is the only framework whose docs quantify pattern-level cost trade-offs (the comparison tables are themselves a tool); CrewAI and ADK expose simple budget knobs (different LLMs per role, `max_iterations`); AutoGen has no built-in primitive but its model-client API makes per-agent model selection trivial. None have automatic cost-aware routing.

---

## Pattern 17: Reasoning Techniques

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | ReAct agent (`create_react_agent`) + structured output | Prebuilt `create_react_agent` wraps tool-using LLM in the classic Thought-Action-Observation loop; structured outputs constrain reasoning shape | F1 mentions structured output: `structured_llm = llm.with_structured_output(SearchQuery)`; ReAct is covered in adjacent docs |
| AutoGen | Reasoning as agent scratchpad | The reflection example shows `code_writing_scratchpad` as a "Thoughts: ..." field on the message — chain-of-thought is encoded in the message protocol | `'code_writing_scratchpad': 'Thoughts: To find the sum of all even numbers in a list, we can use a list comprehension...'` |
| CrewAI | Reasoning is implicit in agent prompts | `Agent.role`, `Agent.goal`, `Agent.backstory` shape reasoning style; no explicit ReAct/CoT primitive | Standard CrewAI: `Agent(role="Senior Researcher", goal="...", backstory="You think step by step...")` |
| Google ADK | Iterative refinement (sculptor pattern) | A `LoopAgent` with Generator → Critic → Refiner sub-agents implements multi-step reasoning as architecture, not prompting | `loop = LoopAgent(sub_agents=[critic, refiner], max_iterations=3)` wrapped after a `generator` in a `SequentialAgent` |

**Key differences:** LangGraph operationalizes ReAct as a prebuilt agent; AutoGen encodes reasoning state in the message schema (visible scratchpad); CrewAI relies on prompting (backstory/role) without a structural primitive; ADK turns reasoning into a multi-agent architecture (Generator/Critic/Refiner as separate agents in a loop).

---

## Pattern 18: Guardrails

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | Critic node + conditional routing to END | Evaluator-optimizer doubles as a guardrail: critic node inspects generator output; on policy violation route to a fallback/refusal node | F1 evaluator-optimizer pattern — critic decides "needs refinement" vs accept |
| AutoGen | Reviewer agent in pub-sub | A `ReviewerAgent` inspects every output and only forwards if `approved=True`; pattern is identical to Reflection (Pattern 4) | `'approval': 'REVISE'` vs `'approval': 'APPROVE'` from the reviewer (F3 reflection logs) |
| CrewAI | `Task.guardrail` callable + output validation | CrewAI tasks can specify a `guardrail` function that validates output before passing it downstream | Standard CrewAI: `Task(description="...", guardrail=validate_output_fn)` (not in F4) |
| Google ADK | Generator-and-Critic with hard exit_condition | `LoopAgent` enforces a quality gate: only `PASS` from critic exits the loop, so non-compliant output cannot escape | `LoopAgent(condition_key="feedback", exit_condition="PASS")` |

**Key differences:** Three frameworks (LangGraph, AutoGen, ADK) implement guardrails by reusing the Reflection pattern with a strict reviewer; CrewAI uniquely exposes a dedicated `guardrail` callable on tasks (most ergonomic for simple validation rules). None of the framework docs cover prompt-injection / safety guardrails as a first-class concern — that work falls to model-level safety or external libraries.

---

## Pattern 19: Evaluation and Monitoring

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | LangSmith tracing + streaming + persistence | LangGraph integrates with LangSmith for traces, evals, and dataset-driven testing; F1 mentions "persistence, streaming, and support for debugging as well as deployment" | Standard LangGraph: trace via `LANGSMITH_API_KEY`; eval via LangSmith datasets |
| AutoGen | Structured logging via `INFO:autogen_core:` | The runtime emits structured logs for every message handler call, LLM call, and publish event; usable for offline analysis | `INFO:autogen_core:Publishing message of type CodeReviewTask to all subscribers: {...}` (visible in F3 reflection example) |
| CrewAI | `Task.callback` + crew-level outputs | Tasks expose callbacks fired on completion; crew returns task outputs for inspection; CrewAI also has telemetry hooks | Standard CrewAI: `Task(..., callback=on_done_fn)` |
| Google ADK | Vertex AI eval + ADK trace events | ADK emits trace events through its runtime; integrates with Vertex AI evaluation for systematic benchmarking | Standard ADK: trace events surface via the runner; integrate with Vertex AI Eval |

**Key differences:** LangGraph (via LangSmith) has the most mature eval story baked into the docs; AutoGen exposes the rawest trace stream (structured logs out of the box, visible in F3 logs); CrewAI and ADK rely more on platform integrations (CrewAI cloud / Vertex AI). None of the catalogs we digested treat evaluation as a structural pattern — it's a cross-cutting concern.

---

## Pattern 20: Prioritization

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | no first-class primitive — workaround: routing pattern with priority logic in the router function; or a planner node that orders subtasks | Use `add_conditional_edges` with a priority-aware router function | n/a in F1/F2 |
| AutoGen | no first-class primitive — workaround: orchestrator agent decides dispatch order; Group Chat manager controls speaker selection | Group chat manager in F3 picks next speaker based on conversation state | n/a in F3 |
| CrewAI | Task list order + manager decisions | In `sequential` mode, task list order *is* the priority; in `hierarchical` mode the manager prioritizes based on agent capabilities | `crew = Crew(agents=..., tasks=[high_priority_task, low_priority_task], process=Process.sequential)` |
| Google ADK | no first-class primitive — workaround: Coordinator pattern's routing instruction encodes priority; `SequentialAgent` order encodes priority statically | Coordinator `instruction` includes priority rules: "Route urgent billing issues to BillingSpecialist first" | n/a in G1 |

**Key differences:** All four: no first-class primitive — prioritization is encoded either in router/orchestrator logic (LangGraph, AutoGen, ADK) or in task list order (CrewAI). The Coordinator/Dispatcher pattern is the closest shared abstraction, with priority logic living inside the dispatcher's prompt or routing function.

---

## Pattern 21: Exploration and Discovery

| Framework | Primitive name | How you build it | Idiomatic snippet |
|---|---|---|---|
| LangGraph | no first-class primitive — workaround: parallelization pattern to explore alternatives concurrently; orchestrator-worker to generate-and-evaluate candidates | F1's parallelization: "Run tasks multiple times to check for different outputs, which increases confidence" | n/a as explicit primitive |
| AutoGen | no first-class primitive — workaround: Mixture of Agents (multi-layer worker pools) generates diverse perspectives at each layer | F3 MoA: multiple workers per layer produce diverse drafts; orchestrator aggregates | "Dispatch to workers at layer 0" → 3 diverse worker answers → "Dispatch to workers at layer 1" |
| CrewAI | no first-class primitive — workaround: define multiple agents with different roles/backstories and aggregate; or use hierarchical manager to spawn exploration tasks | n/a in F4 | n/a in F4 |
| Google ADK | no first-class primitive — workaround: `ParallelAgent` with diverse instructions across siblings; iterative refinement loop for exploration-exploitation | `ParallelAgent(sub_agents=[security_scanner, style_checker, complexity_analyzer])` — diverse perspectives in parallel | G1 parallel pattern, repurposed |

**Key differences:** All four: no first-class primitive — implementation is custom. The closest shared abstractions are parallelization (run multiple variants, aggregate) and iterative refinement (explore then exploit). AutoGen's Mixture of Agents is the most explicit exploration architecture across the four catalogs.

---

## Framework profiles (1-paragraph each)

### LangGraph

**Philosophy: graph-as-code; state is the unit of design.** Every workflow is a `StateGraph` of typed nodes and edges that mutate a shared `State` TypedDict. The primitives are minimal — `add_node`, `add_edge`, `add_conditional_edges`, and the `Send` API for dynamic fan-out — but they're enough to express the full Anthropic agentic-patterns catalog (chaining, routing, parallelization, orchestrator-worker, evaluator-optimizer, ReAct) explicitly. The framework distinguishes **workflows** (predetermined paths) from **agents** (LLM-driven dynamic flow) and provides four named multi-agent patterns (Subagents, Handoffs, Skills, Router) with quantitative performance tables comparing model-call and token cost. Persistence, streaming, human-in-the-loop via `interrupt`, and LangSmith eval integration come built-in. The bet: if you make the graph explicit, you can reason about cost, observability, and correctness.

### AutoGen (v0.4+)

**Philosophy: agents as actors with messages.** The v0.4+ rewrite is built on an event-driven pub-sub runtime where agents subscribe to typed topics, exchange typed messages, and run asynchronously in `@message_handler` coroutines. There is no central graph and no shared state — collaboration emerges from who subscribes to which topic. Multi-agent patterns (Sequential, Group Chat, Reflection, Handoffs, Mixture of Agents) are recipes for wiring subscriptions, not framework primitives. Three architectural wins fall out: it scales to distributed agent runtimes natively, lets you bring your own agent implementation, and the async API integrates cleanly with UIs and external systems. Humans are modeled as peer agents (`HumanAgent` subscribes to its own topic). Tool calls and handoffs are unified — handoffs are just `delegate_tools` that publish to another topic. The bet: actor model with typed messages is the right substrate for production agent systems.

### CrewAI

**Philosophy: prescribed roles + tasks + processes.** CrewAI takes the most opinionated stance of the four: every system is a `Crew` of `Agent`s executing `Task`s under a `Process` (currently `sequential` or `hierarchical`; `consensual` is planned but unimplemented). Agents have explicit `role`, `goal`, and `backstory` fields; tasks have `description`, `expected_output`, and optional `context` chaining or `human_input` gates. Sequential mode runs tasks in list order, passing each output as context to the next; hierarchical mode requires a `manager_llm` or `manager_agent` that plans, delegates, and validates every turn. The framework trades flexibility for clarity — you cannot easily build a graph or a custom loop, but you can stand up a working crew with very little code. Memory, knowledge sources, RAG tools, and guardrails come as first-class crew/agent/task attributes. The bet: most real teams are best modeled as a small set of role-specialized agents working through a planned task list.

### Google ADK

**Philosophy: container types (Sequential/Parallel/Loop) + LlmAgent leaves.** ADK composes systems from four orchestration primitives — `LlmAgent` (the reasoning leaf), `SequentialAgent` (linear pipeline), `ParallelAgent` (concurrent fan-out), and `LoopAgent` (iterative refinement with `exit_condition` and `max_iterations`) — plus `AgentTool` for treating any sub-agent as a callable tool. State is a shared `session.state` whiteboard accessed via string keys; each `LlmAgent` writes its output to an `output_key` and downstream agents reference it with `{key}` interpolation in instructions. Multi-agent coordination uses two complementary mechanisms: `sub_agents` (LLM-driven `AutoFlow` transfers based on child `description` fields) and `AgentTool` (explicit invocation as a tool). The 8 documented patterns (Sequential, Coordinator, Parallel, Hierarchical, Generator-and-Critic, Iterative Refinement, HITL, Composite) all reduce to combinations of these containers. The bet: a small set of typed orchestration containers, composed freely, beats either raw graphs or fully prescriptive crews.

---

## Cross-cutting observations (for the manual writer)

1. **Pattern coverage asymmetry.** All four frameworks have first-class support for Prompt Chaining, Routing, Tool Use, Reflection, and Multi-Agent Collaboration. None have first-class primitives for Learning, MCP-as-pattern, Prioritization, or Exploration — these are cross-cutting concerns or external integrations everywhere.

2. **Three competing mental models.** LangGraph = graph of nodes mutating state. AutoGen = actors exchanging typed messages. CrewAI = crew of roles executing tasks. ADK = container types composing LlmAgent leaves. When the manual translates a pattern, name which mental model the reader is in.

3. **Loop primitives are the cleanest separator.** Only ADK has a dedicated `LoopAgent`. LangGraph builds loops from conditional edges; AutoGen from agents republishing; CrewAI has no loop primitive at all. Patterns 4 (Reflection), 12 (Exception Handling), 17 (Reasoning), and 18 (Guardrails) all benefit from `LoopAgent`-style structure, so ADK pulls ahead specifically in iterative-refinement use cases.

4. **Handoff semantics differ subtly.** LangGraph handoff = state update triggers conditional edge. AutoGen handoff = `delegate_tool` publishes to another topic. CrewAI handoff = manager re-delegates. ADK handoff = `sub_agents` AutoFlow transfer OR `AgentTool` invocation. The manual should make clear these are not the same operation — they have different cost, observability, and resumability profiles.

5. **Performance/cost tables are a missing capability everywhere except LangGraph.** F2 is uniquely useful for design-time decisions because it quantifies the trade-offs. The manual could borrow this table format when explaining when to pick which framework.
