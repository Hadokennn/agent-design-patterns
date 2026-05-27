# Ch.14 Knowledge Retrieval (RAG) 知识检索

## 定义

Retrieval-Augmented Generation (RAG) 在运行时从外部知识源取出相关材料，注入 LLM 上下文，让回答 grounded 在可引用的事实而非仅靠模型权重 [A1, A2, L1, O1, P1]。RAG 包含两个时态：

- **Classical RAG**：预先把整个语料库 chunk + embed 入 vector DB，query 时按 cosine 取 top-k，注入 prompt。一次性 indexing，可控、可缓存、可冷启动。
- **Agentic / just-in-time RAG**：agent 拿到的是 *轻量级 identifier*（file path、stored query、URL），按需用工具（grep / glob / read / web_search）拉取片段。无预 indexing，按 attention 走到哪儿读到哪儿 [A2]。

2025 年这一章必须讲的是 *轨迹*：classical RAG 仍在生产广泛使用，但 A2 明确提出了向 just-in-time 的范式漂移，并把它绑到 *context as finite resource* 的总论上 [A2]。两种范式不是替代关系，是 hybrid——A2 自己也明说 [A2]：

> In certain settings, the most effective agents might employ a hybrid strategy, retrieving some data up front for speed, and pursuing further autonomous exploration at its discretion. [A2]

## 动机

LLM 权重里装得下世界知识快照（截止日期止），装不下：

- **私有 / 内部数据**：你公司的 Notion、Salesforce、内部 wiki
- **实时数据**：今天的新闻、当前股价、刚部署的 commit
- **大规模长尾**：单条 SKU 描述、单个用户的历史订单
- **可追溯的引用**：法律 / 医疗 / 金融场景必须能指回原文

把这些塞进 fine-tune 不可行（成本、刷新频率、可追溯性都不行），所以必须做 retrieval。

但 *只做 classical RAG* 有两个隐藏代价，A2 把它说得最清楚 [A2]：

1. **Pre-computed embedding 是 stale 的。** 文档变了，embedding 没重算，retrieval 命中的还是旧版本。
2. **Top-k 是固定预算。** 不论 query 是简单事实查找还是复杂多跳推理，都拿 5-10 个 chunk——简单的浪费 budget，复杂的不够用。

> Rather than pre-processing all relevant data up front, agents built with the "just in time" approach maintain lightweight identifiers (file paths, stored queries, web links, etc.) and use these references to dynamically load data into context at runtime using tools. [A2]

> This approach mirrors human cognition: we generally don't memorize entire corpuses of information, but rather introduce external organization and indexing systems like file systems, inboxes, and bookmarks to retrieve relevant information on demand. [A2]

人类不背整本字典，靠的是 *知道去哪查*。agent 给定 grep + glob + read，文件名和目录结构本身就成了高密度的 metadata 信号——`tests/test_utils.py` 跟 `src/core_logic/test_utils.py` 用途完全不同，光看路径就能推。

## 结构

### Classical RAG pipeline

```
┌────────────┐  chunk   ┌──────────┐  embed   ┌────────────┐
│ documents  │ ───────► │ chunks   │ ───────► │ vector DB  │
└────────────┘          └──────────┘          └─────┬──────┘
                                                    │ top-k
                              query                 │
                          ┌──────────┐  embed       ▼
                          │  query   │ ─────────► search
                          └─────┬────┘             │
                                │                  ▼
                                │           ┌────────────┐
                                │           │ candidates │
                                │           └─────┬──────┘
                                │                 │ rerank
                                │                 ▼
                                │           ┌────────────┐
                                ▼           │  top-N     │
                          ┌──────────────────────────────┐
                          │     LLM(query + context)     │
                          └──────────────────────────────┘
```

Classical 的工程模块：

1. **Chunking**：按 token / sentence / semantic boundary 切。最常见 512-1024 token 滑窗，10-20% overlap。激进切法（按句号）容易跨语义边界；保守切法（按章节）chunk 太大降低 precision。
2. **Embedding**：text-embedding-3-large / Cohere embed-v3 / bge / e5 等。多语言任务必须用多语言模型，否则跨语言 retrieval 几乎崩。
3. **Vector store + ANN**：MIPS (Maximum Inner Product Search) 走 ANN 算法——LSH / ANNOY / HNSW / FAISS / ScaNN [L1]。生产主流 HNSW（精度好）或 IVF-PQ（量化省内存）。
4. **Re-ranking**：top-k 拿出来后用 cross-encoder（如 Cohere Rerank、bge-reranker）重打分，截到 top-N。漏掉这一步是新手最常见的精度泄漏点。
5. **Inject + generate**：把 top-N chunk 塞进 prompt，让 LLM 生成 + cite。

### Agentic RAG（just-in-time）

```
┌──────────────────────────────────────────────────────────┐
│                       Agent Loop                         │
│                                                          │
│   query / task                                           │
│        │                                                 │
│        ▼                                                 │
│   ┌──────────────────────────────────────┐               │
│   │   decide: which tool, which args?    │               │
│   └────┬─────────────────────────────────┘               │
│        │                                                 │
│        ├─► glob("**/*.py")          ──► file list        │
│        ├─► grep("pattern", dir)     ──► matches          │
│        ├─► head/tail(file, n)       ──► snippet          │
│        ├─► read(file, start, end)   ──► byte range       │
│        ├─► web_search(q)            ──► URLs             │
│        ├─► fetch(url)               ──► page             │
│        └─► sql(query)               ──► rows             │
│                                                          │
│   each result updates context; agent decides next step   │
└──────────────────────────────────────────────────────────┘
```

agent 拿到的不是 embeddings，是**工具**。它从一个 file system / web / DB 出发，按需展开。Claude Code 是这套范式的范例 [A2]：

> Anthropic's agentic coding solution Claude Code uses this approach to perform complex data analysis over large databases. The model can write targeted queries, store results, and leverage Bash commands like head and tail to analyze large volumes of data without ever loading the full data objects into context. [A2]

关键洞察：**文件名、路径、时间戳本身就是 metadata 信号**。Folder hierarchy / naming convention / file size 让 agent 不读内容也能形成关于"这里大概是什么"的假设。

### Hybrid（A2 推荐）

A2 给的实际建议是混合策略 [A2]：

```
┌──────────────────────────────────────────────────────┐
│  pre-loaded (always in context):                     │
│  - CLAUDE.md / AGENTS.md / project-level invariants  │
│  - structured schemas (DB schema, API spec)          │
└──────────────────────────────────────────────────────┘
                       +
┌──────────────────────────────────────────────────────┐
│  on-demand (agent decides):                          │
│  - glob/grep over filesystem                         │
│  - web_search + fetch                                │
│  - vector_search (classical RAG as one of many tools)│
└──────────────────────────────────────────────────────┘
```

> Claude Code is an agent that employs this hybrid model: CLAUDE.md files are naively dropped into context up front, while primitives like glob and grep allow it to navigate its environment and retrieve files just-in-time, effectively bypassing the issues of stale indexing and complex syntax trees. [A2]

CLAUDE.md 是 *上下文锚*——任何 session 都先看一眼项目的总体约定；具体代码细节按需 grep 拉。这种 hybrid 在 *legal / finance* 这种内容更新慢的领域也适用：preload 不变的 policy / schema，dynamic 拉 case 文件。

## 示例

### Classical RAG vs Agentic RAG 对比

```python
# ============== Classical RAG ==============
def classical_rag(query: str, k: int = 5) -> str:
    q_emb = embed(query)
    candidates = vector_db.search(q_emb, top_k=20)          # 1. ANN search
    reranked   = rerank(query, candidates)[:k]              # 2. cross-encoder re-rank
    context = "\n\n".join(
        f"[{c.source}#{c.chunk_id}] {c.text}" for c in reranked
    )                                                       # 3. inject with citations
    return llm(f"""Use only the provided context to answer.
Always cite sources as [source#chunk_id].

Context:
{context}

Question: {query}""")


# ============== Agentic RAG ==============
TOOLS = {
    "glob":        glob_tool,        # glob(pattern, root) -> list[path]
    "grep":        grep_tool,        # grep(pattern, path) -> list[(path, line, snippet)]
    "head":        head_tool,        # head(path, n)        -> str
    "tail":        tail_tool,        # tail(path, n)        -> str
    "read":        read_tool,        # read(path, start, end) -> str
    "web_search":  web_search_tool,
    "fetch":       fetch_tool,
    "vector_search": vector_search_tool,    # classical RAG AS ONE TOOL
}

def agentic_rag(task: str) -> str:
    return agent_loop(
        task=task,
        tools=TOOLS,
        system_prompt="""You answer using the project's filesystem and web.
Prefer glob+grep over loading large files. Cite specific file:line for every claim.""",
        max_steps=15,
    )
```

差别一句话：classical RAG 把 *what to retrieve* 在 indexing time 决定，agentic RAG 在 runtime 让 agent 决定。

### 一个生产级 chunking 函数（避免跨句切断）

```python
def chunk_by_paragraphs(text: str, target_tokens: int = 512,
                        overlap_tokens: int = 64) -> list[str]:
    """Chunk text honoring paragraph boundaries; merge small paragraphs to fill."""
    paragraphs = text.split("\n\n")
    chunks, buffer, buffer_tokens = [], [], 0
    for p in paragraphs:
        p_tokens = count_tokens(p)
        if buffer_tokens + p_tokens > target_tokens and buffer:
            chunks.append("\n\n".join(buffer))
            # overlap: keep tail
            tail = []
            tail_tokens = 0
            for prev in reversed(buffer):
                tail.insert(0, prev)
                tail_tokens += count_tokens(prev)
                if tail_tokens >= overlap_tokens:
                    break
            buffer = tail
            buffer_tokens = tail_tokens
        buffer.append(p)
        buffer_tokens += p_tokens
    if buffer:
        chunks.append("\n\n".join(buffer))
    return chunks
```

实战注意：(1) 段落不是万能边界，长文档要二级分（先按 H2/H3 标题，再按段落）；(2) 代码 / 表格 / list 不要按段落切，按结构单元（function、row、list-item）切；(3) overlap 不是免费午餐，它放大存储和检索冗余——大库慎用大 overlap。

### 一个 RAG 加引用、防幻觉的 prompt 模板

```python
RAG_SYSTEM = """
You are answering a question using ONLY the provided context.

Rules:
1. If the context does not contain enough information, say "I don't know based on the provided context." — do not invent facts.
2. Every factual claim MUST end with a citation in [source#chunk_id] form.
3. Quote directly when the exact wording matters (e.g., legal definitions).
4. Distinguish between what the documents say and your inference: prefix inference with "Inferred:".

Context follows below.
"""

def rag_with_citations(query, contexts):
    formatted = "\n\n---\n\n".join(
        f"[{c.source}#{c.chunk_id}]\n{c.text}" for c in contexts
    )
    return llm([
        {"role": "system", "content": RAG_SYSTEM},
        {"role": "user", "content": f"Context:\n{formatted}\n\nQuestion: {query}"},
    ])
```

引用是 RAG 的"安全带"：没引用 = 没法 audit = 幻觉混进去没人发现。生产 RAG 必须强制引用。

## 框架对比

D Pattern 14 的结论一致：**四家都把 RAG 当 tool / knowledge_source 挂在 agent 上，没 pattern 级原语** [D Pattern 14]。

| Framework | RAG 抽象 | 关键特性 |
|---|---|---|
| **LangGraph** | retriever tool / 专用 retrieval node | 走 LangChain 生态；自定义检索逻辑成本最低 |
| **AutoGen** | retriever agent / function tool | 配合 `autogen-ext` 接 vector store |
| **CrewAI** | `knowledge_sources` + 内置 RAG tool 库 | 内置 `PDFSearchTool`、`WebsiteSearchTool` 等几十个，开箱最丰富 |
| **Google ADK** | `VertexAiSearchTool` + 自定义 tool | 与 Vertex AI Search 整合最深 |

CrewAI 的内置 RAG tool 库最丰富（PDF、网页、CSV、docx、JSON 等几十种 source 都有专用 tool），适合 "我不想搭 vector DB 就要个能跑的 RAG"。LangGraph + LangChain 生态最深、灵活度最高，但样板代码也最多。ADK 走 managed search 路线，吃 Vertex AI 的生态红利。AutoGen 留给用户最多自由，意味着用户也要写最多代码。

四家都不把 *agentic RAG with grep/glob* 当成内置原语——这是 A2 提出的新范式，框架适配需要时间。今天想要 agentic RAG，最直接的做法是把 grep / glob / read / fetch 这些 tool 自己写一遍挂到 agent 上。Claude Code 是引用最频繁的现成实现参考。

## 坑

**Chunking 跨语义边界。** 句子被切两半，retrieval 命中率掉。fix：尊重段落 / 章节 / 代码单元边界；不要无脑滑窗。

**没 re-ranking。** top-k 是高余弦但低相关——cosine 衡量的是语义相似，不是 *回答度*。fix：cross-encoder 再排一遍。这步给 retrieval 精度通常涨 10-20%，不可省。

**没 source citation → 幻觉混进答案没人察觉。** RAG 最大的反价值。fix：强制 prompt 要求 `[source#chunk_id]`，下游 UI 把 citation 渲染成可点击链接。审计样本时优先看 *无引用的句子*。

**用一个 embedding 模型搜全公司数据，跨域效果差。** 法律文档 + 客服对话 + 代码 commit 同一个 collection——cosine 把它们都映射到一个空间，cross-domain query 检索质量差。fix：domain-specific embedding（CodeBERT / LegalBERT），或者分 collection。

**Embedding stale。** 文档改了，索引没更新。fix：write-through pipeline（写文档时同步重 embed），或者 nightly 全量重建小库 / 增量更新大库；监控 *文档时间戳 > embedding 时间戳* 的差距。

**Just-in-time 模式没限速，agent 自由探索可能跑到敏感目录。** glob / read 可能撞到 `.env`、`secrets/` 这种敏感路径。fix：path allowlist / denylist 写在 tool 实现里，不要靠 prompt 约束。

**Just-in-time 模式没 cache，反复 grep 同一个大库。** 探索性 agent 在 1 个 task 内 grep 同一个 pattern 三次——浪费 token 也浪费 latency。fix：在 tool 层加 LRU cache（同 query + 同 path → 同 result），或者让 agent 显式 "我之前 grep 过 X" 在 NOTES.md 里。

**Query 与 retrieval 用不同 phrasing。** 用户问"how do I cancel"，文档里写"to terminate your subscription"。embedding 模型不够强时余弦不够。fix：query rewriting（让 LLM 先把 query 改成多个 paraphrase 再分别 retrieve）、HyDE（让 LLM 先生成一段 hypothetical answer，用它的 embedding 做 retrieval）、混合 BM25 + dense（lexical 兜底语义模型漏掉的字面匹配）。

**Top-k 固定。** 简单 query 拿 10 个浪费；复杂 query 拿 10 个不够。fix：让 agent 决定 k（小 → 大动态扩张），或者用 confidence-based stopping（拿到第 i 个之后 marginal 信息量低于阈值就停）。

## 何时不该用

- **知识完全在 model parameters 里。** 基础数学、常识、广泛已知的事实——retrieval 引入噪音 + 延迟，不引入价值。
- **Retrieval 比直接回答还贵。** 一次 LLM call 5ms，加一次 retrieval 200ms——简单事实问答性能折半，边际收益不明。先用 model-only 跑 baseline，再决定要不要加 RAG。
- **强结构化查询。** "用户上个月订单总额"——这是 SQL，不是 RAG。把数据库 query 当 retrieval 是工程退化。
- **超低延迟交互。** ASR / TTS 链路里加 RAG 把端到端拖到秒级。退而求其次：pre-fetch + cache 常见 retrieval 结果。
- **小规模知识库。** 几百条 FAQ，直接全塞进 system prompt 比 RAG 简单可靠。当语料 < 30k token 又稳定时，long-context 直接吃了就好。

## 与其他模式关系

- **Memory Management (Ch.8)** 与 RAG 同源——都是 retrieval-augmented context。差别在 source：memory 检索 agent 自己产生过的（observation, reflection, plan），RAG 检索外部静态知识（文档、网页、数据库）。底层 vector store + ANN + retrieval scoring 都共用。R9 的 recency + importance + relevance 三因子公式对 memory 适用，对 RAG 一般退化为只用 relevance（文档没有 last_accessed 概念）。
- **Tool Use (Ch.5)** 是 agentic RAG 的实现机制。grep / glob / read / web_search / fetch / sql 全是 tool。Tool 设计质量直接决定 agentic RAG 上限。
- **MCP (Ch.10)** 让 RAG 变成 *retrieval as MCP server*：你的 vector DB 暴露为一个 MCP server 的 search tool，agent 在 code mode 下写 TS 调用、在 sandbox 内 filter，最终结果才回到 prompt。这把 RAG 完全纳入 A4 的 token-saving 框架。
- **Reflection (Ch.4)** 可以包住 RAG：critic 检查"答案里的引用是否真的支持论点"——这是 anti-hallucination 的最佳实践。
- **Planning (Ch.6)** 在 multi-hop QA 里把复杂 query 分解成子 query，每个子 query 单独 RAG，最后聚合。这是 *query decomposition + RAG* 模式，P1 把它列为 parallelization 的典型 use case。
- **Guardrails (Ch.18)** 必须配合：防止 agent 探到敏感数据（个人 PII、商业机密），防止 RAG injection（恶意文档里塞 prompt injection payload）。最近研究表明 RAG 是 prompt injection 的高发面，因为检索内容直接进 prompt，可信度往往未经审查。
- **Resource-Aware Optimization (Ch.16)** 与 RAG 是 token-cost 大头。Code mode + agentic RAG 是 A4 + A2 的合流，2025 末最 active 的 token reduction 路线。
- **Evaluation (Ch.19)** 的 RAG eval 自成体系：retrieval 评 recall@k / precision@k / nDCG，generation 评 faithfulness / answer relevance / context utilization。RAGAS、TruLens 等专门工具就是为这套指标做的。

RAG 在 2023 是"接个 vector DB 就行"，在 2025 已经变成了一整套权衡：classical 与 agentic 之间不是替代，是按场景配比。Anthropic 的 thesis 是 *let intelligent models act intelligently*——把决策权下放给 agent，前提是给 agent 配好工具。这条路对工程能力的要求比"调通一个 RAG demo"高一个台阶，但回报是不再被 stale embedding 和固定 top-k 卡死。
