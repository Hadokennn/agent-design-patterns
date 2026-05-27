# 附录 C：阅读路径推荐

这本手册有 21 章，没人会从头读到尾。下面是 5 条经过验证的阅读路径，按目标场景组织。每条路径列出**章节顺序、一句话理由、估计阅读时间**（按一章约 30 分钟、附录约 10 分钟估算）。最后一节是 "我遇到了 X" → 直接跳到 Y 章的快速索引。

---

## C.1 路径一：新手 — 第一次构建 agent

**目标**：理解 agent 是什么、能跑通一个最小 demo、知道下一步该补什么。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | 0 前言 | 知道 workflow 和 agent 的边界 [A1]，避免一上来就过度工程化 |
| 2 | Ch.1 Prompt Chaining | 90% 真实需求是多步 prompt，不是真 agent |
| 3 | Ch.2 Routing | 当 chain 出现"if 条件"时，你需要的是 router 而不是 chain |
| 4 | Ch.5 Tool Use | 让 LLM 跨出文本边界 — 第一个真正的 agentic 能力 |
| 5 | Ch.4 Reflection | 单步质量差就加 critic loop，最便宜的质量提升 |
| 6 | Ch.8 Memory Management（前半部分：short-term） | 多轮对话基础，别一上来就上长时 memory |
| 7 | Ch.19 Evaluation and Monitoring | **必装**：没有 eval 就不知道是否变好 |
| 附录 | A / B | 装备一张 framework 选型表给自己 |

**估计阅读时间**：约 4.5 小时。  
**输出预期**：能写出一个带 reflection + tool use 的最小 demo，配 1-2 个 eval case。

---

## C.2 路径二：production-ready — demo 已通，要上线

**目标**：把 demo 变成可以放心给真实用户用的系统。重点是**接得住异常、有人兜底、护栏不越界**。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.12 Exception Handling | 上线第一周遇到的所有问题都从这里来 |
| 2 | Ch.13 Human-in-the-Loop | 拦不住的事让人来 — 比想象的更频繁 |
| 3 | Ch.18 Guardrails / Safety | 给 LLM 上输出 schema 和 reject 路径 [A1][O1] |
| 4 | Ch.19 Evaluation and Monitoring（重点：生产 telemetry） | 离线 eval ≠ 上线监控，必须有 trace 流 |
| 5 | Ch.16 Resource-Aware Optimization | 成本会比想象的高 3-10 倍，提前装好开关 |
| 6 | Ch.11 Goal Setting and Monitoring | 明确退出条件，避免 agent 跑飞 |
| 附录 | B（决策表）| 复核当前框架是否还合适 |

**估计阅读时间**：约 4 小时。  
**输出预期**：上线 checklist 上的每一项都有章节对应。

---

## C.3 路径三：multi-agent — 多 agent 协作

**目标**：把单 agent 拆成多 agent，知道何时该拆、怎么拆、怎么通信。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.7 Multi-Agent Collaboration | 先看清四种 collaboration 拓扑（network / supervisor / hierarchical / handoff）[F2] |
| 2 | Ch.6 Planning | 没有 planner 的 multi-agent 等于消息群聊 |
| 3 | Ch.15 Inter-Agent Communication (A2A) | 决定用 AgentTool / Handoff / Pub-sub 哪种通信风格 |
| 4 | Ch.8 Memory Management（重点：shared state / whiteboard） | 多 agent 怎么共享上下文是最大坑 |
| 5 | Ch.20 Prioritization | 多 agent 抢资源 / 抢发言权时需要它 |
| 6 | Ch.16 Resource-Aware Optimization | multi-agent 的 token 用量是单 agent 的 N 倍 — 选不同 model 给不同 role |
| 附录 | A（多 agent 章节关系）+ B（AutoGen vs ADK） | 决定走 pub-sub 还是 container 风格 |

**估计阅读时间**：约 4 小时。  
**输出预期**：能画出 multi-agent 系统的拓扑图 + 通信协议表。

---

## C.4 路径四：lifelong learning — 让 agent 越用越好

**目标**：agent 不止做完任务，还能积累 skill、记住经验、跨 session 复用。Voyager [R10] 和 Generative Agents [R9] 是这条路径的标杆。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.8 Memory Management（重点：long-term + episodic） | 没有长时 memory 谈不上 learning |
| 2 | Ch.9 Learning and Adaptation | 四框架都没 first-class — 学完知道架构怎么自己搭 |
| 3 | Ch.10 MCP | 让 agent 能动态发现工具 — skill library 的基础设施 [A4] |
| 4 | Ch.21 Exploration and Discovery | learning 离不开主动探索新行为 |
| 5 | Ch.11 Goal Setting and Monitoring | 没有目标，"学到了" 也无法判断 |
| 6 | Ch.19 Evaluation and Monitoring | learning loop 的闭环靠 eval 关闭 |
| 附录 | A（依赖矩阵看 9 → 21 → 8 链）| 长链路里别漏环节 |

**估计阅读时间**：约 4 小时。  
**输出预期**：能描述 agent 跨 session 学习的 pipeline（trace → eval → memory update → policy update）。

---

## C.5 路径五：优化已上线的 agent

**目标**：agent 已经在生产跑，要降本、提质、加新能力。**评估先行**：没有数据就别动。

| 顺序 | 章节 | 一句话理由 |
|---|---|---|
| 1 | Ch.19 Evaluation and Monitoring | **第一步永远是 measure** — 没有 baseline 改了也不知道是好是坏 |
| 2 | Ch.16 Resource-Aware Optimization | LangGraph 的 cost table [F2] 是设计期最有用的工具 |
| 3 | Ch.20 Prioritization | 拒绝低价值请求，让算力流向高价值 |
| 4 | Ch.8 Memory Management（重点：context pruning） | 90% 的 token 浪费在带太多无用上下文 [A2] |
| 5 | Ch.17 Reasoning Techniques | 把 5 步推理压到 2 步 — 通常 cost 砍半且质量不降 |
| 6 | Ch.4 Reflection | 加 critic loop 提质，但有 model-call cost — 用之前先看 Ch.16 |
| 附录 | B 热力图 | 看是不是该换框架（一般不该，但要确认） |

**估计阅读时间**：约 4 小时。  
**输出预期**：一份带 baseline 数据和改动 ROI 的优化清单。

---

## C.6 症状索引 — "我遇到了 X" 直接跳 Y

不知道按路径读？按下面表查就行。

| 症状 | 直接读 | 配套 |
|---|---|---|
| Token 成本爆炸 | Ch.16 | Ch.8 (context pruning), Ch.6 (减少规划深度) |
| Agent 跑进死循环 | Ch.4（设 `max_iterations`）| Ch.11 (退出条件), Ch.12 |
| 输出质量不稳定 | Ch.4 Reflection | Ch.19 (先 eval), Ch.11 (明确 goal) |
| 长对话忘了早期内容 | Ch.8 Memory | Ch.14 RAG (替代方案), [A2] context engineering |
| 多 agent 互相等待死锁 | Ch.15 A2A | Ch.20 (优先级), Ch.7 (collaboration 拓扑) |
| 用户 / 监管不放行 | Ch.18 Guardrails | Ch.13 HITL, Ch.19 (审计 trace) |
| 工具调用链太长 | Ch.6 Planning | Ch.17 Reasoning (压缩思考步数) |
| 同 prompt 多次结果完全不同 | Ch.3 Parallelization (多采样)| Ch.21 Exploration, Ch.19 (测稳定性) |
| Agent 上线后行为漂移 | Ch.19 Evaluation | Ch.9 Learning (建闭环), Ch.11 (重设 goal) |
| 想接 MCP server | Ch.10 MCP | Ch.5 Tool Use (前置概念), [A4] |
| Coding agent 改坏代码 | Ch.18 Guardrails (强制 schema) | Ch.4 Reflection (review loop), Ch.13 HITL |
| RAG 召回不准 | Ch.14 RAG | Ch.17 (query rewriting), Ch.4 (rerank loop) |
| 想让 agent 学新技能 | Ch.9 Learning | Ch.10 MCP, Ch.21 Exploration, [R10] Voyager |
| Browser / 浏览器 agent 卡死 | Ch.12 Exception | Ch.13 HITL fallback, Ch.16 (超时预算) |
| 多 LLM 投票提升准确率 | Ch.3 Parallelization | Ch.21 Exploration, Ch.4 (聚合判断) |
| 输出格式必须严格 | Ch.18 Guardrails (schema) | Ch.4 Reflection, Ch.19 (case eval) |
| 想做 Tree of Thoughts 风格搜索 | Ch.6 Planning | Ch.3 Parallel, Ch.17 Reasoning, Ch.21 Exploration [R4] |
| 不知道选哪个框架 | 附录 B.4 决策表 | 附录 B.3 热力图 |
| 改完代码不知是否变好 | Ch.19 Evaluation | LangSmith [F1] 或 Vertex AI eval [G1] |
| Agent 行为难以解释 / 审计 | Ch.19 (trace) | Ch.18 (审计 hook), AutoGen 结构化日志 [F3] |
