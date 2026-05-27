# Agent 设计模式手册 — 总索引

**21 个核心模式的中文系统指南**

> 本手册的章节结构借用 Antonio Gulli《Agentic Design Patterns》的目录，但内容不引用书的原文。
> 实质内容来自 25 份独立的一手资料：5 篇跨厂商权威文、10 篇原始论文、4 份框架文档、1 篇 Google 官方博客。

整理日期：2026-05-24

---

## 阅读方式

本手册按 Part 拆分为 7 个文件。你可以：

- **顺序读**：按 00 → 06 依次读完，建立完整心智模型（约 12-15 小时）
- **按需查**：根据下表跳到对应文件
- **要单文件版本**：使用 `manual.md`（486KB，全部内容拼接）

---

## 总览

| 文件 | 内容 | 章节 | 体量 |
|---|---|---|---|
| [00_preface.md](00_preface.md) | 前言：workflow vs agent、复杂度阶梯、命名重映射 | — | 17 KB |
| [01_part_I_workflow.md](01_part_I_workflow.md) | **Part I 工作流模式** — 由代码驱动 LLM | Ch.1 Prompt Chaining / Ch.2 Routing / Ch.3 Parallelization | 65 KB |
| [02_part_II_agentic.md](02_part_II_agentic.md) | **Part II 自主行动模式** — 由 LLM 驱动控制流 | Ch.4 Reflection / Ch.5 Tool Use / Ch.6 Planning / Ch.7 Multi-Agent | 100 KB |
| [03_part_III_state.md](03_part_III_state.md) | **Part III 状态与知识层** | Ch.8 Memory / Ch.9 Learning / Ch.10 MCP / Ch.11 Goal / Ch.14 RAG | 92 KB |
| [04_part_IV_reliability.md](04_part_IV_reliability.md) | **Part IV 可靠性层** | Ch.12 Exception / Ch.13 HITL / Ch.18 Guardrails / Ch.19 Evaluation | 72 KB |
| [05_part_V_advanced.md](05_part_V_advanced.md) | **Part V 高级与运营** | Ch.15 A2A / Ch.16 Resource / Ch.17 Reasoning / Ch.20 Prioritization / Ch.21 Exploration | 81 KB |
| [06_appendices.md](06_appendices.md) | **附录** A 关系图 / B 框架对比 / C 阅读路径 / D 参考文献 + 后记 | — | 48 KB |

---

## 21 模式速查

**Part I 工作流模式**
1. **Prompt Chaining** 提示链 — Ch.1 → [01_part_I_workflow.md](01_part_I_workflow.md#ch1-prompt-chaining-提示链)
2. **Routing** 路由 — Ch.2 → [01_part_I_workflow.md](01_part_I_workflow.md#ch2-routing-路由)
3. **Parallelization** 并行化 — Ch.3 → [01_part_I_workflow.md](01_part_I_workflow.md#ch3-parallelization-并行化)

**Part II 自主行动模式**
1. **Reflection** 反思 — Ch.4 → [02_part_II_agentic.md](02_part_II_agentic.md#ch4-reflection-反思)
2. **Tool Use** 工具调用 — Ch.5 → [02_part_II_agentic.md](02_part_II_agentic.md#ch5-tool-use-工具调用)
3. **Planning** 规划 — Ch.6 → [02_part_II_agentic.md](02_part_II_agentic.md#ch6-planning-规划)
4. **Multi-Agent Collaboration** 多 Agent 协作 — Ch.7 → [02_part_II_agentic.md](02_part_II_agentic.md#ch7-multi-agent-collaboration-多-agent-协作)

**Part III 状态与知识层**
1. **Memory Management** 记忆管理 — Ch.8 → [03_part_III_state.md](03_part_III_state.md#ch8-memory-management-记忆管理)
2. **Learning and Adaptation** 学习与自适应 — Ch.9 → [03_part_III_state.md](03_part_III_state.md#ch9-learning-and-adaptation-学习与自适应)
3. **Model Context Protocol (MCP)** — Ch.10 → [03_part_III_state.md](03_part_III_state.md#ch10-model-context-protocol-mcp-模型上下文协议)
4. **Goal Setting and Monitoring** 目标设定与监控 — Ch.11 → [03_part_III_state.md](03_part_III_state.md#ch11-goal-setting-and-monitoring-目标设定与监控)
5. **Knowledge Retrieval (RAG)** 知识检索 — Ch.14 → [03_part_III_state.md](03_part_III_state.md#ch14-knowledge-retrieval-rag-知识检索)

**Part IV 可靠性层**
1. **Exception Handling** 异常处理 — Ch.12 → [04_part_IV_reliability.md](04_part_IV_reliability.md#ch12-异常处理exception-handling-and-recovery)
2. **Human-in-the-Loop** 人工介入 — Ch.13 → [04_part_IV_reliability.md](04_part_IV_reliability.md#ch13-人工介入human-in-the-loop)
3. **Guardrails** 安全护栏 — Ch.18 → [04_part_IV_reliability.md](04_part_IV_reliability.md#ch18-安全护栏guardrails)
4. **Evaluation and Monitoring** 评估与监控 — Ch.19 → [04_part_IV_reliability.md](04_part_IV_reliability.md#ch19-评估与监控evaluation-and-monitoring)

**Part V 高级与运营**
1. **Inter-Agent Communication (A2A)** Agent 间通信 — Ch.15 → [05_part_V_advanced.md](05_part_V_advanced.md#ch15-agent-间通信a2a)
2. **Resource-Aware Optimization** 资源感知优化 — Ch.16 → [05_part_V_advanced.md](05_part_V_advanced.md#ch16-资源感知优化)
3. **Reasoning Techniques** 推理技术 — Ch.17 → [05_part_V_advanced.md](05_part_V_advanced.md#ch17-推理技术)
4. **Prioritization** 优先级 — Ch.20 → [05_part_V_advanced.md](05_part_V_advanced.md#ch20-优先级)
5. **Exploration and Discovery** 探索与发现 — Ch.21 → [05_part_V_advanced.md](05_part_V_advanced.md#ch21-探索与发现)

---

## 推荐阅读路径

- **新手第一次读**：00 → 01（Ch.1, 2）→ 02（Ch.5, 4）→ 03（Ch.8）→ 04（Ch.19）
- **要做 production-ready**：04 整个 Part → 05 Ch.16 → 03 Ch.11
- **要做 multi-agent**：02 Ch.7, 6 → 05 Ch.15 → 03 Ch.8
- **要做 lifelong learning agent**：03 Ch.9, 10 → 05 Ch.21 → 03 Ch.8
- **优化已上线的 agent**：04 Ch.19 → 05 Ch.16, 20 → 03 Ch.8

更详细的路径见 [06_appendices.md](06_appendices.md#附录-c阅读路径推荐) 附录 C。
