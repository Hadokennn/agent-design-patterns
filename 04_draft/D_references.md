# 附录 D：参考文献清单

25 个 primary source，按类型分组。每条给出：**ID / 作者 / 标题 / 年份 / URL / 本手册引用章节 / 一句话评价**。

末尾的 *Further reading* 列出 5 个没用上但值得深入的资源。

---

## D.1 Spine — Whitebook scaffold (1)

### W1 — Gulli, Antonio. *Agentic Design Patterns: A Hands-On Guide* (Springer, 2025-12)

- **Google Doc 预览**（4 页 TOC）：`01_raw/whitebook/W1_agentic_design_patterns_gulli.md`
- **ColtMercer 社区衍生版 21-pattern summaries**：`01_raw/whitebook/W1_coltmercer_summaries.md`
- **被本手册引用**：附录 A (整体 21 章 taxonomy), 全书的章节划分
- **评价**：本手册的脊柱是 Gulli 这本书的 21 章 taxonomy。原书完整版是 Springer 商业版，公开预览只有 4 页 marketing shell，所以章节正文走我们自己的 25 个 source。**推荐读者购买原书**作为本手册的对照参考。

---

## D.2 Tier 1 — Cross-vendor canonical (5)

### A1 — Schluntz, Erik & Zhang, Barry. *Building Effective Agents* (Anthropic, 2024-12-19)

- URL：https://www.anthropic.com/research/building-effective-agents
- **被本手册引用**：前言, Ch.1–7, 附录 A
- **评价**：本手册关于 "workflow vs agent" 的根本区分来自这篇。5 个 pattern primitive (chaining / routing / parallelization / orchestrator-workers / evaluator-optimizer) 是 Part I + Part II 的骨架。**强制必读**。

### A2 — Anthropic. *Effective Context Engineering for AI Agents* (2025-09-29)

- URL：https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- **被本手册引用**：Ch.8 Memory Management
- **评价**：定义了"context engineering" 与 prompt engineering 的边界。memory pruning / 长时窗口经济学的当代标准。

### A3 — Anthropic. *Writing Effective Tools for AI Agents* (2025-09)

- URL：https://www.anthropic.com/engineering/writing-tools-for-agents
- **被本手册引用**：Ch.5 Tool Use
- **评价**：工程角度告诉你 tool 描述、错误信息、命名规则怎么写。比纯学术 ReAct paper 更有 practitioner 价值。

### A4 — Anthropic. *Code Execution with MCP* (2025-11-04)

- URL：https://www.anthropic.com/engineering/code-execution-with-mcp
- **被本手册引用**：Ch.10 MCP
- **评价**：把 MCP 从"协议规范"推进到"code-first orchestration"。读懂这篇才知道 MCP 不只是"另一个 tool 协议"。

### A5 — Anthropic. *Equipping Agents with Skills* (2025-10)

- URL：https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- **被本手册引用**：Ch.9 Learning, Ch.16 Resource-Aware Optimization
- **评价**：从 Anthropic 自家产品视角讲 skill abstraction — 与 Voyager [R10] 的学术 skill library 形成对照。

### O1 — OpenAI. *A Practical Guide to Building Agents* (PDF, 2025-03)

- URL：https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf
- **被本手册引用**：Ch.2 Routing, Ch.7 Multi-Agent, Ch.18 Guardrails
- **评价**：OpenAI 官方的 single-agent loop / manager pattern / decentralized handoffs / guardrails 框架。与 A1 互补 — A1 偏 pattern primitive，O1 偏架构 archetype。

### L1 — Weng, Lilian. *LLM Powered Autonomous Agents* (2023-06-23)

- URL：https://lilianweng.github.io/posts/2023-06-23-agent/
- **被本手册引用**：Ch.6 Planning, Ch.4 Reflection, Ch.8 Memory, Ch.5 Tool Use, 附录 A
- **评价**：领域 canonical 综述。"Planning + Reflection + Memory + Tool Use" 四件套的命名定型基本来自这篇。**首读推荐**。

### N1 — Ng, Andrew. *Agentic Design Patterns Part 1* (DeepLearning.AI, 2024-03-27)

- URL：https://www.deeplearning.ai/the-batch/issue-242/
- **被本手册引用**：前言, Ch.4, Ch.5, Ch.6, Ch.7
- **评价**：4-pattern 框架（Reflection / Tool Use / Planning / Multi-Agent）的最知名陈述。短小精悍，适合给非工程师同事入门。

### P1 — Schmid, Philipp. *Zero to One: Learning Agentic Patterns* (2025-05-05)

- URL：https://www.philschmid.de/agentic-pattern
- **被本手册引用**：Ch.1–Ch.7
- **评价**：用 Gemini 代码示例把 A1 + N1 的概念实现一遍。**适合需要可运行代码的读者**作为入门参考。

---

## D.3 Tier 1 — Primary papers (8)

### R1 — Yao, Shunyu et al. *ReAct: Synergizing Reasoning and Acting in Language Models* (2022)

- URL：https://arxiv.org/abs/2210.03629
- **被本手册引用**：Ch.5 Tool Use, Ch.17 Reasoning Techniques
- **评价**：Tool use + reasoning 编织的原型论文。所有 framework 的 `create_react_agent` / agent loop 直接源于此。

### R2 — Shinn, Noah et al. *Reflexion: Language Agents with Verbal Reinforcement Learning* (2023)

- URL：https://arxiv.org/abs/2303.11366
- **被本手册引用**：Ch.4 Reflection, Ch.9 Learning
- **评价**：把 reflection 写进 episodic memory 形成 "verbal RL"。Self-Refine [R6] 的 in-context 版本。

### R3 — Wang, Lei et al. *Plan-and-Solve Prompting* (2023)

- URL：https://arxiv.org/abs/2305.04091
- **被本手册引用**：Ch.6 Planning
- **评价**："先规划再执行" 在 zero-shot 设置下的代表论文。比 CoT 更接近 agent 的运行结构。

### R4 — Yao, Shunyu et al. *Tree of Thoughts: Deliberate Problem Solving with Large Language Models* (2023)

- URL：https://arxiv.org/abs/2305.10601
- **被本手册引用**：Ch.3 Parallelization, Ch.6 Planning, Ch.17 Reasoning, Ch.21 Exploration
- **评价**：树搜索 over thoughts。本手册 4 个章节都引用 — 因为它跨 parallel / planning / reasoning / exploration 四个 pattern 维度。

### R5 — Schick, Timo et al. *Toolformer: Language Models Can Teach Themselves to Use Tools* (2023)

- URL：https://arxiv.org/abs/2302.04761
- **被本手册引用**：Ch.5 Tool Use, Ch.9 Learning
- **评价**：self-supervised tool 学习的开山论文。今天的 fine-tune-for-tool-use pipeline 多是它的延伸。

### R6 — Madaan, Aman et al. *Self-Refine: Iterative Refinement with Self-Feedback* (2023)

- URL：https://arxiv.org/abs/2303.17651
- **被本手册引用**：Ch.4 Reflection
- **评价**：generate → critique → refine 的最简洁陈述。ADK `LoopAgent` 的 Generator-and-Critic 直接是它的 architecture 化。

### R7 — Wu, Qingyun et al. *AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation* (2023)

- URL：https://arxiv.org/abs/2308.08155
- **被本手册引用**：Ch.7 Multi-Agent, Ch.15 A2A
- **评价**：AutoGen framework 的原始论文。读完才理解 AutoGen v0.4+ 为什么坚持 pub-sub actor 模型。

### R8 — Hong, Sirui et al. *MetaGPT: Meta Programming for a Multi-Agent Collaborative Framework* (2023)

- URL：https://arxiv.org/abs/2308.00352
- **被本手册引用**：Ch.7 Multi-Agent, Ch.6 Planning
- **评价**：SOP-encoded 角色装配流水线。CrewAI 的 role + process 设计哲学在精神上接近 MetaGPT。

---

## D.4 Tier 2 — Memory & Learning papers (2)

### R9 — Park, Joon Sung et al. *Generative Agents: Interactive Simulacra of Human Behavior* (2023)

- URL：https://arxiv.org/abs/2304.03442
- **被本手册引用**：Ch.8 Memory, Ch.9 Learning, Ch.11 Goal Setting
- **评价**：memory stream + reflection + planning 三件套在 simulacra 中的完整闭环。memory pattern 教学最常被引用的论文。

### R10 — Wang, Guanzhi et al. *Voyager: An Open-Ended Embodied Agent with Large Language Models* (2023)

- URL：https://arxiv.org/abs/2305.16291
- **被本手册引用**：Ch.9 Learning, Ch.21 Exploration, Ch.8 Memory (skill as memory)
- **评价**：lifelong learning + skill library 的标杆。任何想做 "agent 越用越好" 的人都要读。

---

## D.5 Tier 2 — Frameworks (4)

### F1 — LangGraph. *Agentic Concepts* (官方文档)

- URL：https://langchain-ai.github.io/langgraph/concepts/agentic_concepts/
- **被本手册引用**：Ch.1, Ch.2, Ch.3, Ch.4, Ch.5, Ch.6, Ch.13, Ch.19, 附录 B
- **评价**：LangGraph workflow vs agent 区分、router / tool-calling / ReAct / planning / reflection 概念的官方陈述。

### F2 — LangGraph. *Multi-agent Systems* (官方文档)

- URL：https://langchain-ai.github.io/langgraph/concepts/multi_agent/
- **被本手册引用**：Ch.7, Ch.15, Ch.16 (cost table), 附录 B
- **评价**：四种命名 multi-agent 模式 (Subagents / Handoffs / Skills / Router) 与**唯一的量化 cost 对比表**的出处。

### F3 — AutoGen. *Multi-Agent Design Patterns Intro* (官方文档)

- URL：https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/intro.html
- **被本手册引用**：Ch.1, Ch.4, Ch.7, Ch.15, Ch.21, 附录 B
- **评价**：8 个 core pattern (sequential / group chat / handoffs / MoA / reflection / code exec 等) 的官方 catalog，含 pub-sub 代码示例。

### F4 — CrewAI. *Processes* (官方文档)

- URL：https://docs.crewai.com/en/concepts/processes
- **被本手册引用**：Ch.1, Ch.2, Ch.6, Ch.7, 附录 B
- **评价**：sequential vs hierarchical process 的官方说明。`consensual` process 已规划未实现 — 本附录提醒读者别等。

---

## D.6 Tier 2 — Google ecosystem (1)

### G1 — Google Developers. *Guide to Multi-Agent Patterns in ADK* (2025)

- URL：https://developers.googleblog.com/developers-guide-to-multi-agent-patterns-in-adk/
- **被本手册引用**：Ch.1, Ch.2, Ch.3, Ch.4, Ch.7, Ch.13, 附录 B
- **评价**：Google ADK 的 8 个 multi-agent 模式 (Sequential / Coordinator / Parallel / Hierarchical / Generator-and-Critic / Iterative Refinement / HITL / Composite) 的权威陈述。**Container-type 心智模型的源头**。

---

## D.7 引用统计 — 总览

| 类型 | 数量 | 出处 |
|---|---|---|
| Spine scaffold | 1 | W1 (Gulli + ColtMercer) |
| Cross-vendor canonical | 5 | A1, O1, L1, N1, P1 + A2-A5 共 9 篇 Anthropic 系 |
| Primary papers | 8 | R1-R8 |
| Memory / Learning papers | 2 | R9, R10 |
| Framework docs | 4 | F1-F4 |
| Google blog | 1 | G1 |
| **合计** | **25** | |

---

## D.8 Further reading（没用上，但相关）

下面 5 个资源**没有进入本手册的 25 个 primary source**（理由：内容重复、产品页非 pattern 内容、或属于工具而非 pattern 文档），但对深入研究的读者非常有用。

### FR1 — Gulli, Antonio. *Agentic Design Patterns: A Hands-On Guide* (Springer, 2025-12 print edition)

- **购书链接**（待 Springer 上线）：搜索 ISBN 或 "Gulli Agentic Design Patterns"
- **Save the Children 捐款说明**：Gulli 公开承诺将本书全部版税捐赠给 Save the Children；购书即支持儿童救助。
- **推荐理由**：本手册的 21-章 taxonomy 来源。读完本手册想看原作者的完整叙事，去买这本。

### FR2 — Anthropic. *Claude Agent SDK* (2025)

- URL：https://docs.anthropic.com/claude/docs/claude-agent-sdk（路径待确认）
- **推荐理由**：Anthropic 官方 agent SDK。把 A1-A5 的所有 engineering 实践代码化的最直接产品。如果用 Claude 系列，跳过 LangGraph 直接用它。

### FR3 — OpenAI. *Agents SDK* (2025)

- URL：https://github.com/openai/openai-agents-python
- **推荐理由**：OpenAI 官方 agent SDK。Python 优先、与 GPT-5 / Responses API 深度集成。如果生态在 OpenAI，跳过 AutoGen 直接用它。

### FR4 — LangChain Academy. *Introduction to LangGraph* (免费课程)

- URL：https://academy.langchain.com/courses/intro-to-langgraph
- **推荐理由**：LangGraph 团队官方的免费课程，视频 + 代码 + 作业完整。本手册 Ch.1–7 的 LangGraph 例子全部可以在课里找到可运行版本。

### FR5 — Anthropic. *Model Context Protocol Specification* (官方协议规范)

- URL：https://modelcontextprotocol.io
- **推荐理由**：Ch.10 MCP 的协议规范本体。手册讲 pattern，规范讲 wire format — 想自己写 MCP server 的人必读。

### FR6 — DeepLearning.AI. *Multi AI Agent Systems with crewAI* (短课)

- URL：https://www.deeplearning.ai/short-courses/multi-ai-agent-systems-with-crewai/
- **推荐理由**：CrewAI 官方与 DeepLearning.AI 合作的短课。配合 F4 文档使用，CrewAI 入门最快路径。

---

## 引用格式约定

正文中引用：

- **[A1]** = source ID 引用
- **[A1, p. 12]** = 带页码的引用（仅 PDF source 适用，如 O1）
- **[A1; A2]** = 多 source 并列引用
- 整章主要依赖某 source 时，在章节小节标题旁标注 `(主要 source: A1)`
