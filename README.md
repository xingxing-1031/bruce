# Bruce — 本地 AI 助手

> 基于 **MCP 协议** + 自研 **Planner-Worker-Reviewer 三层 Agent** 的个人 AI 助手。  
> 本地运行 Ollama，工具可插拔，架构可扩展。

---

## 项目亮点

- **MCP 协议工具解耦** — 5 个工具通过标准 MCP 协议接入，Agent 不需要知道工具实现
- **Skills 文件系统** — `skills/` 目录下 `.skill` 文件即配即用，Planner 自动读取
- **LangGraph 级架构** — 手写 Planner-Worker-Reviewer 三层 Agent，不调包
- **Web UI** — FastAPI + SSE 流式输出，完整会话管理
- **防幻觉 + 身份绑定** — Reviewer 校验工具数据，禁止编造
- **会话持久化** — 本地 JSON 存储，标题自动由 LLM 总结

---

## 架构

```
用户 → Web UI (8002) → BruceAgent (Planner → Worker → Reviewer)
                              │
              ┌───────────────┼───────────────┐
              ▼                               ▼
     Skills (skills/*.skill)        MCP Server (8001)
        自动路由匹配              ├── get_weather(city)
                                ├── fetch_webpage(url)
                                ├── get_time()
                                ├── system_info()
                                └── find_file(filename)
```

| 层级 | 职责 |
|------|------|
| **Planner** | 读取 Skills + 工具列表，拆解用户意图为子任务 |
| **Worker** | 通过 MCP 客户端执行子任务 |
| **Reviewer** | 校验 Worker 输出，防幻觉，生成最终回答 |
| **Skills** | 预配意图模板，减少 LLM 推理开销 |

---

## 快速启动

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动 MCP Server
PYTHONPATH=. python mcp_server.py

# 3. 启动 Web UI
PYTHONPATH=. python web/app.py
```

打开 `http://localhost:8002`

---

## 技能系统

`skills/` 目录下的 `.skill` 文件在启动时自动加载到 Planner。格式如下：

```markdown
# 天气查询
触发: 天气、气温、温度、今天热不热
工具: get_weather
步骤: 1. 使用 TOOL:get_weather [城市名，默认重庆]
```

新增 Skill 只需新建一个 `.skill` 文件，重启服务即生效。

---

## 项目结构

```
bruce/
├── mcp_server.py          # MCP 工具服务（端口 8001）
├── web/
│   ├── app.py             # FastAPI Web UI + Agent 管理（端口 8002）
│   └── templates/
│       └── index.html     # 前端界面
├── core/
│   ├── agent.py           # Planner-Worker-Reviewer 三层 Agent
│   ├── mcp_client.py      # MCP SSE 客户端桥接
│   └── memory.py          # 短期 + 长期记忆
├── skills/                # 技能模板（.skill 文件）
│   ├── weather.skill
│   ├── time.skill
│   ├── system-check.skill
│   ├── file-search.skill
│   └── web-fetch.skill
├── test_full.py           # 全链路测试
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 对话管理

- 首页 → "开始对话" → 侧边栏"当前对话"
- 左上"新建对话" → 生成"新对话 1/2/3"
- 侧边栏右键 → 重命名 / 删除
- 侧边栏底部"管理对话" → 多选删除
- 首次提问后 AI 自动生成标题，替换默认名

---

## 环境

- Python 3.13
- Ollama + qwen3:8b（本地推理）
- FastAPI + Uvicorn（Web 服务）
- MCP SDK 1.x（工具协议）
- httpx / psutil

---

## License

MIT
