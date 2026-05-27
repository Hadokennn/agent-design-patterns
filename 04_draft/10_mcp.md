# Ch.10 Model Context Protocol (MCP) 模型上下文协议

## 定义

Model Context Protocol (MCP) 是一个开放的 client-server 协议标准，定义 LLM agent 如何统一地与外部工具、数据源、可重用提示词模板交互 [A1, A3, A4]。它由 Anthropic 在 2024 年 11 月提出，2025 年成为事实标准：社区已经构建了数千个 MCP server，全主流编程语言都有 SDK [A4]。

**坦白一句**：MCP 是 Anthropic 主导的协议。OpenAI、Google、Mistral 等竞品在 2024-2025 年陆续表态采纳或部分兼容，但生态最浓密、文档最厚的还是 Anthropic 自家。所以这一章不可避免地"Anthropic 味道"重——这是事实，不是偏见，读者自行折算。

MCP server 暴露三种 resource [A3, A4]：

- **Resources**：可读数据（数据库行、文件、知识库片段）
- **Tools**：可调用动作（搜索、写入、执行）
- **Prompts**：交互式提示词模板（半结构化的对话脚手架）

agent 端是 MCP client，按需 discover server、加载 schema、发起调用。一次集成、跨厂商复用——这是 MCP 的承诺：

> [MCP] provides a universal protocol—developers implement MCP once in their agent and it unlocks an entire ecosystem of integrations. [A4]

## 动机

不用 MCP 的时候你怎么接工具？每个 agent × 每个 SaaS = 一对自定义集成。10 个 agent × 50 个 SaaS = 500 个适配器，每个都要单独维护 schema、错误处理、auth。这是 LangChain 早期 toolkit 爆炸的根因。

MCP 的第一层动机就是消除 N×M 集成：让 server 端写一次（"Notion MCP server"），所有支持 MCP 的 agent 都能用。

但 2025 年浮出来第二层动机，更深刻——*tool sprawl 本身就是问题*。一个 agent 装了几十个 MCP server，每个 server 暴露几十个 tool，一启动就把成千上万个 tool schema 塞进 system prompt。结果：

> 150,000 tokens → 2,000 tokens — Code execution mode dramatically improves agent efficiency. [A4]

这是 A4 给出的数据：Google Drive → Salesforce 工作流，naïve tool-calling 用 **150,000 token**，code execution with MCP 只用 **2,000 token**，削减 **98.7%** [A4]。Cloudflare 独立报告了同方向的数据，他们取名 "Code Mode"。

> The Model Context Protocol can empower LLM agents with potentially hundreds of tools — but how do we make those tools maximally effective? [A3]

A3 把这个问题命名为 *tool engineering*：MCP 不只是接口，还是一个需要工程化考虑的"context state 组件"。A2 也把 MCP server 列入"engineers must manage"的 context 状态 [A2]。

## 结构

### MCP 协议层结构

```
┌──────────────────────────────────────────────────────────────┐
│                       MCP Client (agent)                     │
│  - discovers servers                                         │
│  - lists tools / resources / prompts                         │
│  - dispatches calls, receives results                        │
└────────────────┬─────────────────────────────────────────────┘
                 │  JSON-RPC over stdio / SSE / HTTP
                 ▼
┌──────────────────────────────────────────────────────────────┐
│                        MCP Server                            │
│                                                              │
│   Resources          Tools              Prompts              │
│   ┌─────────┐       ┌──────────┐       ┌─────────────────┐   │
│   │ readable│       │ callable │       │ interactive     │   │
│   │  data   │       │ actions  │       │ templates       │   │
│   └─────────┘       └──────────┘       └─────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

每种 resource 都有 metadata（name, description, schema），可以带 **annotations** 标明它是 open-world / destructive / authenticated（A3 推荐的最佳实践 [A3]）。

### 传统 tool calling vs Code execution with MCP

这是 A4 的核心范式转移。先看传统模式 [A4]：

```
BEFORE: direct MCP tool calling
─────────────────────────────────
[ all N tool defs in system prompt ]   ← bloats context window
       │
       ▼
LLM ──tool call──► MCP server
      ◄──result──── (full transcript)    ← every intermediate flows through LLM
LLM ──tool call──► MCP server
      ◄──result──── (model rewrites transcript into next call args)
```

两个 token-eater 在这里同时出现：(1) **N 个 tool 的 schema 全装载**，agent 启动就吃几万 token；(2) **每个 tool 的 result 完整经过 LLM**，50k token 的会议纪要要"穿过模型"两次（读一次、写到下一个 call args 时再生成一次）。

A4 的方案：把 MCP server 暴露为 TypeScript 模块的文件系统，让 agent **写代码**调用 [A4]：

```
AFTER: code execution with MCP as TS modules
─────────────────────────────────────────────
                  ./servers/
                  ├── google-drive/
                  │   ├── getDocument.ts
                  │   └── index.ts
                  └── salesforce/
                      ├── updateRecord.ts
                      └── index.ts

[ system prompt + search_tools OR directory listing ]
       │
       ▼
LLM ──writes TS──► sandbox
                    ├ imports only needed modules
                    ├ runs MCP tools internally
                    └ aggregates / filters / logs
                       │
       ◄── only logged output returns to LLM ──
```

agent `ls ./servers/` 看有哪些 server，需要某个 tool 再 `cat` 对应的 `.ts` 读 schema，然后写一段 TS 把数据拉过来、在 sandbox 内处理、只 `console.log` 最终结果。中间那 50k token 的 transcript **从未进入 model context**。

### Code mode 五大收益

A4 明确列出五条 [A4]，每条都要讲：

**1. Progressive disclosure of tools。** Tool 以文件形式存在，agent 用 `ls` 和 `cat` 按需读 schema。可选搭配一个 `search_tools` 工具，带 detail-level 参数（仅 name / name+description / 完整 schema），agent 自己决定要多详细 [A4]。1000 个工具不再是 1000 × full-schema 的硬开销。

**2. Context-efficient tool results。** 在 sandbox 里 filter/transform 后再返回 LLM：

```typescript
const allRows = await gdrive.getSheet({ sheetId: 'abc123' });
const pendingOrders = allRows.filter(row => row["Status"] === 'pending');
console.log(`Found ${pendingOrders.length} pending orders`);
console.log(pendingOrders.slice(0, 5));   // 5 rows to model, not 10,000
```

`allRows` 可能是 10,000 行；只有 `pendingOrders.slice(0, 5)` 进 context。

**3. More powerful control flow。** Loop、条件、retry 都在 sandbox 里跑，不消耗 LLM 轮次：

```typescript
let found = false;
while (!found) {
  const msgs = await slack.getChannelHistory({ channel: 'C123456' });
  found = msgs.some(m => m.text.includes('deployment complete'));
  if (!found) await new Promise(r => setTimeout(r, 5000));
}
```

传统模式下这个 while 要 LLM 每轮做一次 yes/no 判断，每次都吃 model latency。code mode 下整个 loop 在 sandbox 内执行，time-to-first-token 也更快。

**4. Privacy-preserving operations。** 中间结果默认留在 sandbox。敏感数据可以由 MCP client 在进入 LLM 前 tokenize（`{ email: '[EMAIL_1]', phone: '[PHONE_1]' }`），出去时再 untokenize——PII 从 Google Sheet 流到 Salesforce 全程未进 model context [A4]。

**5. State persistence + Skills。** agent 可以写中间文件（`./workspace/leads.csv`）下次继续；写好的 snippet 可以提升为 `./skills/save-sheet-as-csv.ts` 加一个 `SKILL.md` 就变成 reusable Agent Skill [A4, A5]——这就和 Ch.9 的 Skills 标准 dovetail 上了。

## 示例

### Code mode 的一段 TS

来自 A4 的范例 [A4]：

```typescript
// Each MCP tool is a file the agent can read on demand:
// ./servers/google-drive/getDocument.ts
import { callMCPTool } from "../../../client.js";

interface GetDocumentInput   { documentId: string; }
interface GetDocumentResponse { content: string; }

export async function getDocument(input: GetDocumentInput): Promise<GetDocumentResponse> {
  return callMCPTool<GetDocumentResponse>('google_drive__get_document', input);
}
```

```typescript
// The agent writes:
import * as gdrive from './servers/google-drive';
import * as salesforce from './servers/salesforce';

const doc = await gdrive.getDocument({ documentId: 'abc123' });
const summary = doc.content.slice(0, 5000);    // sandbox 内处理

await salesforce.updateRecord({
  objectType: 'SalesMeeting',
  recordId: '00Q5f000001abcXYZ',
  data: { Notes: summary }
});
```

注意：`doc.content` 可能是 50,000 token 的完整 transcript，但 LLM 看到的只有 `summary`（5,000 字符截断版本）的 prompt 上下文——而 `summary` 本身在 sandbox 里生成、直接喂给下一个 MCP call，**整个变量从未离开 sandbox**。

### 一个最小的 MCP client + code mode loop

```python
# 1. MCP client 暴露 server 目录
class MCPCodeModeClient:
    def __init__(self, servers_dir: str = "./servers"):
        self.servers_dir = servers_dir
        self.sandbox = TypeScriptSandbox()

    def list_servers(self) -> list[str]:
        return os.listdir(self.servers_dir)

    def read_tool_schema(self, server: str, tool: str) -> str:
        return open(f"{self.servers_dir}/{server}/{tool}.ts").read()

    def run_code(self, code: str) -> str:
        return self.sandbox.execute(code, timeout_s=30, mem_mb=512)

# 2. Agent loop
SYSTEM_PROMPT = """
You have a sandbox. Available MCP servers live under ./servers/.
- Use `ls ./servers/` to see what's available.
- Use `cat ./servers/<name>/<tool>.ts` to read a specific tool's schema.
- To act, emit TypeScript inside ```ts ... ``` blocks. Code runs in sandbox.
- Only console.log output returns to you.
"""

def code_mode_agent(task: str, client: MCPCodeModeClient, llm, max_turns: int = 10):
    history = [{"role": "system", "content": SYSTEM_PROMPT},
               {"role": "user",   "content": task}]
    for _ in range(max_turns):
        reply = llm(history)
        history.append({"role": "assistant", "content": reply})
        if "```ts" in reply:
            code = extract_ts_block(reply)
            output = client.run_code(code)
            history.append({"role": "tool", "content": output})
        else:
            return reply    # final answer
    return "max_turns reached"
```

### MCP server 的 tool annotation（A3 风格）

A3 建议每个 tool 暴露 annotations 让 client 端能做权限分级 [A3]：

```typescript
export const tools = [
  {
    name: "list_documents",
    description: "List documents in a Google Drive folder.",
    inputSchema: { folderId: "string" },
    annotations: {
      readOnly: true,
      openWorld: false,            // 已知数据源
    },
  },
  {
    name: "delete_record",
    description: "Permanently delete a Salesforce record.",
    inputSchema: { recordId: "string" },
    annotations: {
      readOnly: false,
      destructive: true,           // ← client 应触发 HITL 确认
      requiresAuth: ["sf:write"],
    },
  },
];
```

client 端的 guardrail 层看到 `destructive: true` 就插入 human-in-the-loop confirm step（Ch.13）。这是把 MCP 协议级别 metadata 和上层 safety pattern 结合起来的正确做法。

## 框架对比

D Pattern 10 的结论：**四个框架都没把 MCP 当 pattern 级原语**，都是"把 MCP server 包装成本框架的 tool 抽象"[D Pattern 10]。

| Framework | MCP 支持现状 | 包装方式 |
|---|---|---|
| **LangGraph** | LangChain 生态的 MCP adapter | MCP tool 转成 `@tool` 对象，`llm.bind_tools(...)` 绑定 |
| **AutoGen** | `autogen_ext.tools.mcp` | MCP server 包装为 `Tool`，传给 agent 的 `tools=[...]` |
| **CrewAI** | 社区/官方 MCP 集成 | MCP tool 作为标准 `BaseTool` 子类挂在 agent 上 |
| **Google ADK** | `MCPToolset` 内置 | 连接 MCP server，通过 `tools=[...]` 暴露给 `LlmAgent` |

四家的共同点：MCP 出现在 *tool loading* 层，不影响上层 multi-agent / planning / reflection 结构。这从工程角度很合理——MCP 是基础设施，不该改变协作模式。但也意味着 *code execution with MCP* 这种范式转移目前还没有 first-class framework 支持，需要自己搭 sandbox。

唯一例外：Anthropic 自家的 Claude Agent SDK 已经把 Skills + code execution + MCP 当成 stack 一体化对外，等于把 A4 + A5 + 本章三件事打包。如果你的部署目标就是 Claude，stack 已经在那里；如果是多模型部署，需要自己拼。

## 坑

**把 MCP 当万能胶 → 包装了一堆糟糕 API 本身。** A3 反复强调 "garbage in, garbage out" [A3]：MCP server 不是 1-to-1 wrap 现有 REST API，应该围绕 agent workflow 重新设计。一个常见反模式：把 Salesforce 50 个端点全转成 50 个 MCP tool，每个都是"调一次 SF API"。agent 拿到这些 atomic tool 根本不会用——它需要的是 `lookupCustomerByEmail` + `attachNoteToOpportunity` 这种 *workflow-shaped* tool。MCP server 设计要做 agent-shaped consolidation。

**没设计 namespace，两个 server 同名 tool 互相覆盖。** A3 明确警告：MCP 多 server 场景必须有 namespace 策略 [A3]。生产推荐 `<server>__<tool>` 这种 prefix（A4 范例里就是 `google_drive__get_document`）。client 端发现 collision 要拒绝注册，不能静默覆盖。

**没分等级 disclosure，agent 一启动就把 100 个 tool schema 塞 context。** 这就是 A4 想解决的问题。fix：要么用 code mode + filesystem 让 agent 按需 `cat` 工具；要么实现 `search_tools` meta-tool；要么按 task 类型预筛 toolset。

**Code execution mode 没 sandbox → 安全洞。** A4 把这条列在 limitations 第一位 [A4]：

> Requires a secure sandbox (resource limits, monitoring) — operational overhead and security considerations that direct tool calls avoid. [A4]

agent 写的 TS 是 LLM 生成的 untrusted code。生产环境最低线：独立 process / container、CPU/memory/wallclock 限制、文件系统只读 + 写入白名单目录、网络出站白名单（只允许 MCP server 域名）、syscall 限制。Deno/Workerd/Firecracker 都是常见选择。

**Code mode 静默失败。** A4 也明确：

> Code is non-deterministic from the model side; bugs in generated code can fail silently inside the sandbox. [A4]

sandbox 抛了异常，stdout 里没有期望的 console.log，model 以为"调了但没结果"。fix：sandbox 必须把 stderr / 退出码 / unhandled rejection 一起返回，让 model 看得见。

**把所有 tools 都暴露给 agent。** 实际 agent 只需要一小部分。生产里按 agent role 切 toolset：客服 agent 只挂 CRM + 工单 MCP server，研发 agent 才挂 GitHub + Sentry。这是 *least-privilege for agents* 的最直接体现。

**MCP server 返回错误信息糟糕。** A3 强调"prompt-engineer your error responses" [A3]：错误要写成对 agent 有指导意义的句子，不是 stack trace。`{"error": "ENOTFOUND"}` 不如 `{"error": "Folder ID not found. Try listing parent folders with list_documents(folderId='root') first."}`——后者直接告诉 agent 下一步该干嘛。

## 何时不该用

- **单 agent 单产品场景。** 自家 agent 调自家 API，根本不需要"vendor-agnostic"。直接 SDK 调用，省掉 MCP 这层 indirection 和 protocol overhead。
- **高度受控环境，不允许 sandbox 代码执行。** Code mode 的最大收益依赖 sandbox；如果合规禁止任意代码执行，code mode 就用不了。这种环境下退回 direct tool calling，但要做严格的 tool consolidation。
- **极少量 tool（< 10）。** 全装载进 system prompt 也就几百 token，progressive disclosure 的收益没法 amortize 协议复杂度。
- **超低延迟场景。** MCP 走 JSON-RPC 增加一层 RTT；sub-100ms 实时交互场景里这个开销不可忽略。

## 与其他模式关系

- **Tool Use (Ch.5)** 是 MCP 的上层抽象——MCP 是 *standardized tool interface*，Tool Use 是 *agent 如何选择和调用 tool* 的模式。MCP 不取代 Tool Use，它替换 tool 的 *实现层*。
- **A2A (Ch.15)** 是 agent-to-agent 协议（Google 主推），MCP 是 agent-to-tool 协议（Anthropic 主推）。两者目标不同、不互斥。理论上一个 agent 可以同时是 A2A peer 和 MCP client。
- **Skills (Ch.9)** 与 MCP 互补 [A5]：MCP 提供 *what tools exist*，Skills 提供 *how to compose them into a workflow*。code mode 把两者粘起来——agent 写 TS 调 MCP tool，按 SKILL.md 的步骤组合。
- **Memory (Ch.8)** 的 sub-agent isolation 思路在 code mode 下天然成立：sandbox 内的中间变量本身就是"isolated context"，永远不污染 lead agent 的 attention budget。
- **RAG (Ch.14)** 在 MCP 下变成 *retrieval as MCP server*——你的 vector DB 可以暴露为一个 MCP server 的 search tool，agent 写代码 query 它。这把 RAG 也纳入 MCP 生态。
- **Guardrails (Ch.18)** 必须配合：MCP 让 agent 拿到太多能力时，需要在 client 端按 tool annotation（`destructive`、`requiresAuth`）插入审批层。HITL (Ch.13) 是常见 escalation 路径。
- **Resource-Aware Optimization (Ch.16)** 与 code mode 高度相关：A4 的 98.7% token reduction 本身就是 resource optimization 的代表案例。

MCP 是 2024-2025 agent 基础设施层最大的标准化事件。它的真正价值不只是"agent 能接更多工具"，而是把 *tool ecosystem* 当成 first-class context state 来管理——这才是 A2 context engineering thesis 的延伸。code mode 是这条路线在 2025 末走出来的一个具体战术：把 tool 从 prompt 移到 filesystem，把 result 从 prompt 移到 sandbox。它能不能成主流，未来 12-18 个月会有答案。
