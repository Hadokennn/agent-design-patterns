# Sources Inventory — Agent Design Patterns Manual

Discovered during Phase 1 (2026-05-24). Primary sources only — no secondary explainers.

---

## Spine: The Whitebook scaffold (pivoted)

**Original target:** Antonio Gulli's *Agentic Design Patterns: A Hands-On Guide* (424pp free Google Doc preview → Springer print 2025-12). 21-chapter taxonomy.

**Pivot decision (2026-05-24):** The Google Doc public link returns only a 4-page marketing/TOC shell — the full chapter bodies are NOT in the freely-shared preview. The complete book exists on GitHub mirrors but is the commercial Springer edition; reproducing it would be a copyright violation. We use the **21-chapter taxonomy + ColtMercer community-written derivative summaries** as the structural spine, and rely on our other 24 clean primary sources for actual content depth.

| # | Asset | Path | Use |
|---|---|---|---|
| W1a | ColtMercer 21-pattern summaries (community derivative) | `01_raw/whitebook/W1_coltmercer_summaries.md` (67KB) | Scaffold: confirms 21-pattern taxonomy & Gulli's framing for each |
| W1b | Gulli Google Doc shell (TOC + preface) | `01_raw/whitebook/W1_agentic_design_patterns_gulli.md` (5.7KB) | TOC validation only |

**Chapter list** (the spine of our manual):
1. Prompt Chaining
2. Routing
3. Parallelization
4. Reflection
5. Tool Use
6. Planning
7. Multi-Agent Collaboration
8. Memory Management
9. Learning and Adaptation
10. Model Context Protocol (MCP)
11. Goal Setting and Monitoring
12. Exception Handling and Recovery
13. Human-in-the-Loop
14. Knowledge Retrieval (RAG)
15. Inter-Agent Communication (A2A)
16. Resource-Aware Optimization
17. Reasoning Techniques
18. Guardrails / Safety Patterns
19. Evaluation and Monitoring
20. Prioritization
21. Exploration and Discovery

---

## Tier 1: Cross-vendor canonical (5)

| ID | Source | URL | Use for |
|---|---|---|---|
| A1 | Anthropic — Building Effective Agents (Schluntz & Zhang, 2024-12-19) | https://www.anthropic.com/research/building-effective-agents | Workflow vs agent; 5 pattern primitives (chaining, routing, parallelization, orchestrator-workers, evaluator-optimizer) |
| O1 | OpenAI — A Practical Guide to Building Agents (PDF, 2025-03) | https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf | Single-agent loop, manager pattern, decentralized handoffs, guardrails |
| L1 | Lilian Weng — LLM Powered Autonomous Agents (2023-06-23) | https://lilianweng.github.io/posts/2023-06-23-agent/ | Canonical taxonomy: planning, reflection, memory (short/long), tool use |
| N1 | Andrew Ng / DeepLearning.AI — Agentic Design Patterns Part 1 (2024-03-27) | https://www.deeplearning.ai/the-batch/issue-242/ | The 4-pattern framing: Reflection, Tool Use, Planning, Multi-Agent |
| P1 | Philipp Schmid — Zero to One: Learning Agentic Patterns (2025-05-05) | https://www.philschmid.de/agentic-pattern | Workflows (chain/route/parallel) + agentic (Reflection, Tool Use, Planning, Multi-Agent) with Gemini code |

---

## Tier 1: Primary papers (8)

| ID | Paper | URL | Pattern |
|---|---|---|---|
| R1 | ReAct (Yao 2022) | https://arxiv.org/abs/2210.03629 | Reasoning + acting loop |
| R2 | Reflexion (Shinn 2023) | https://arxiv.org/abs/2303.11366 | Verbal self-reflection in episodic memory |
| R3 | Plan-and-Solve (Wang 2023) | https://arxiv.org/abs/2305.04091 | Plan then execute |
| R4 | Tree of Thoughts (Yao 2023) | https://arxiv.org/abs/2305.10601 | Tree search over thoughts |
| R5 | Toolformer (Schick 2023) | https://arxiv.org/abs/2302.04761 | Self-supervised tool use |
| R6 | Self-Refine (Madaan 2023) | https://arxiv.org/abs/2303.17651 | Generate → critique → refine |
| R7 | AutoGen (Wu 2023) | https://arxiv.org/abs/2308.08155 | Multi-agent conversation framework |
| R8 | MetaGPT (Hong 2023) | https://arxiv.org/abs/2308.00352 | SOP-encoded role assembly line |

---

## Tier 2: Memory/Learning patterns (2)

| ID | Paper | URL | Pattern |
|---|---|---|---|
| R9 | Generative Agents (Park 2023) | https://arxiv.org/abs/2304.03442 | Memory stream + reflection + planning |
| R10 | Voyager (Wang 2023) | https://arxiv.org/abs/2305.16291 | Lifelong learning + skill library |

---

## Tier 2: Anthropic engineering follow-ups (4)

| ID | Title | URL | Use for |
|---|---|---|---|
| A2 | Effective Context Engineering for AI Agents (2025-09-29) | https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents | Memory Management, context curation |
| A3 | Writing Effective Tools for AI Agents (2025-09) | https://www.anthropic.com/engineering/writing-tools-for-agents | Tool Use, tool design discipline |
| A4 | Code Execution with MCP (2025-11-04) | https://www.anthropic.com/engineering/code-execution-with-mcp | MCP, code-first orchestration |
| A5 | Equipping Agents with Skills (2025-10) | https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills | Resource-Aware Optimization, Learning |

---

## Tier 2: Frameworks (overview pages only) (4)

| ID | Page | URL | Use for |
|---|---|---|---|
| F1 | LangGraph — Agentic Concepts | https://langchain-ai.github.io/langgraph/concepts/agentic_concepts/ | Router, tool-calling, ReAct, planning, reflection |
| F2 | LangGraph — Multi-agent Systems | https://langchain-ai.github.io/langgraph/concepts/multi_agent/ | Network, supervisor, hierarchical, handoffs |
| F3 | AutoGen — Multi-Agent Design Patterns Intro | https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/intro.html | 8 core patterns catalog (concurrent, sequential, group chat, handoffs, MoA, debate, reflection, code exec) |
| F4 | CrewAI — Processes | https://docs.crewai.com/en/concepts/processes | Sequential vs Hierarchical orchestration |

---

## Tier 2: Google ecosystem (1)

| ID | Source | URL | Use for |
|---|---|---|---|
| G1 | Google Developers — Guide to Multi-Agent Patterns in ADK | https://developers.googleblog.com/developers-guide-to-multi-agent-patterns-in-adk/ | Sequential, parallel, loop, hierarchical/coordinator (Google's own taxonomy) |

---

## Cut from inventory (explicit rejections)

- Wang/Xi LLM agent surveys — taxonomic, low signal per token
- Chain-of-Thought paper — foundational reasoning, not a pattern
- CAMEL — covered by AutoGen multi-agent
- Individual LangGraph tutorials (ReAct/Plan-and-Execute/Reflection/Self-RAG/etc.) — overview F1/F2 sufficient; tutorials read as repeated boilerplate
- AutoGen subpattern pages — intro F3 has the catalog
- Chip Huyen / Eugene Yan / Hamel pieces — adjacent (eval-focused), not pattern taxonomy
- OpenAI AgentKit — product launch, not pattern content
- Google ADK launch / Cloud blog repeats — overlap with G1

**Total kept: 25 primary sources** (1 whitebook + 5 cross-vendor + 8 papers + 2 memory papers + 4 Anthropic follow-ups + 4 frameworks + 1 Google).
