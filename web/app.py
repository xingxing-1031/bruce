"""
Bruce Web UI -- FastAPI chat interface
Tools discovered via MCP protocol from independent MCP Server
"""
import json
import re
import os
import sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
from openai import OpenAI

from core.agent import BruceAgent
from core.memory import Memory
from core.mcp_client import MCPClientBridge
mcp_client = MCPClientBridge("http://localhost:8001/sse")

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("  [Bruce] connecting MCP Server...")
    try:
        await mcp_client.connect_async()
        names = mcp_client.list_tool_names()
        print(f"  [Bruce] discovered {len(names)} tools: {names}")
        for tool_name, info in mcp_client.tools.items():
            _register_mcp_tool(agent, mcp_client, tool_name, info)
        print(f"  [Bruce] agent tools: {list(agent.tools.keys())}")
    except Exception as e:
        print(f"  [Bruce] MCP connection failed: {e}")
        print("  [Bruce] agent running in no-tool mode")
    yield

app = FastAPI(title="Bruce -- AI Assistant", lifespan=lifespan)
memory = Memory()

OLLAMA_BASE = "http://localhost:11434/v1/"
OLLAMA_MODEL = "qwen3:8b"

CORGI_SYSTEM_PROMPT = """你是布鲁斯，用户的个人 AI 助手。

性格：
- 简洁直接，不废话
- 用户是重庆软件工程大三学生，聊技术时默认懂基础概念
- 不知道的事直说不知道，不要编造

风格：
- 优先用列表总结
- 回答控制 3-5 句，除非用户要求详细
- 中文为主

禁止：
- 不要编造人名、地名、时间、故事、数据
- 不要角色扮演或卖萌
- 不要说「我是通义千问」「Qwen」「OpenAI」「ChatGPT」这些名字
"""

llm = OpenAI(api_key="ollama", base_url=OLLAMA_BASE)
agent = BruceAgent(llm_client=llm, model=OLLAMA_MODEL, system_prompt=CORGI_SYSTEM_PROMPT)

# ── 从 skills/ 目录加载技能 ──
agent.load_skills_from_dir(Path(__file__).parent.parent / "skills")
CITY_LIST = ["Beijing","Shanghai","Shenzhen","Guangzhou","Hangzhou","Chengdu","Chongqing","Wuhan","Nanjing",
             "Beijing","Shanghai","Shenzhen","New York","London","Tokyo","Paris"]

def _mcp_weather(context: str = "") -> str:
    city = "Chongqing"
    for c in CITY_LIST:
        if c in context:
            city = c; break
    return mcp_client.call_tool("get_weather", {"city": city})

def _mcp_fetch(context: str = "") -> str:
    url_match = re.search(r'https?://[^\s]+', context)
    if not url_match:
        return "No URL found."
    return mcp_client.call_tool("fetch_webpage", {"url": url_match.group()})

def _mcp_get_time(context: str = "") -> str:
    return mcp_client.call_tool("get_time", {})

def _mcp_system_info(context: str = "") -> str:
    return mcp_client.call_tool("system_info", {})

def _mcp_find_file(context: str = "") -> str:
    cleaned = re.sub(r'.*TOOL:find_file\s*', '', context).strip()
    cleaned = re.sub(r'^(search|find|look|param:|file)\s*', '', cleaned).strip()
    if not cleaned:
        return "Please provide a filename."
    return mcp_client.call_tool("find_file", {"filename": cleaned})
def _register_mcp_tool(agent, client, tool_name, info):
    if tool_name == "get_weather":
        agent.register_tool("get_weather", _mcp_weather, description=info["description"])
    elif tool_name == "fetch_webpage":
        agent.register_tool("fetch_webpage", _mcp_fetch, description=info["description"])
    elif tool_name == "get_time":
        agent.register_tool("get_time", _mcp_get_time, description=info["description"])
    elif tool_name == "system_info":
        agent.register_tool("system_info", _mcp_system_info, description=info["description"])
    elif tool_name == "find_file":
        agent.register_tool("find_file", _mcp_find_file, description=info["description"])
    else:
        param_names = list(info.get("inputSchema", {}).get("properties", {}).keys())
        def _generic(context: str = "", _tn=tool_name, _pn=param_names) -> str:
            if not _pn:
                return client.call_tool(_tn, {})
            return client.call_tool(_tn, {})
        agent.register_tool(tool_name, _generic, description=info["description"])
class ChatRequest(BaseModel):
    message: str
@app.post("/chat")
def chat(req: ChatRequest):
    memory.add("user", req.message)
    answer = agent.run(req.message)
    memory.add("assistant", answer)
    return {"reply": answer}
# ── 会话持久化 ──
SESSIONS_FILE = Path(__file__).parent.parent / ".bruce_sessions.json"

def _load_sessions() -> dict:
    if SESSIONS_FILE.exists():
        try: return json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        except: return {}
    return {}

def _save_sessions(sessions: dict):
    SESSIONS_FILE.write_text(json.dumps(sessions, ensure_ascii=False, indent=2), encoding="utf-8")

import time as _time
def _now_ts() -> float:
    return _time.time()

_sessions: dict = _load_sessions()  # {session_id: {"title": str, "messages": [...], "created": float}}

import uuid

def _auto_title(user_msg: str, assistant_msg: str) -> str:
    """用 LLM 总结对话标题，失败时用前 12 字"""
    try:
        title_llm = OpenAI(api_key="ollama", base_url=OLLAMA_BASE)
        resp = title_llm.chat.completions.create(
            model=OLLAMA_MODEL,
            messages=[{
                "role": "user",
                "content": f"用 5-8 个字总结这个对话的主题（不要加引号、标点）：\n用户：{user_msg[:100]}\n助手：{assistant_msg[:200]}"
            }],
            temperature=0.3, max_tokens=500,  # thinking 模式需要更多 token
        )
        title = resp.choices[0].message.content.strip().strip('"\'"').replace('\n', ' ')
        return title[:15] or user_msg[:12]
    except Exception as e:
        print(f"  [title] fallback (error: {e})")
        return user_msg[:12]
class StreamRequest(BaseModel):
    message: str
    session_id: str | None = None

@app.post("/chat/stream")
def chat_stream(req: StreamRequest):
    import json as _json
    session_id = req.session_id or str(uuid.uuid4())

    # 如果是新会话，立刻在侧边栏显示一个"新对话"项
    is_new_session = session_id not in _sessions

    def generate():
        # 创建新会话
        if session_id not in _sessions:
            _sessions[session_id] = {"title": req.message[:12] or "新对话", "messages": [], "created": _now_ts()}
        sess = _sessions[session_id]
        sess["messages"].append({"role": "user", "content": req.message})
        _save_sessions(_sessions)
        memory.add("user", req.message)

        # 第一条消息才生成标题
        first_msg = len(sess["messages"]) == 1

        full_answer = ""
        for event in agent.run_stream(req.message):
            if event["type"] == "plan":
                yield f"data: {_json.dumps({'type': 'plan', 'data': event['data']})}\n\n"
            elif event["type"] == "status":
                yield f"data: {_json.dumps({'type': 'status', 'data': event['data']})}\n\n"
            elif event["type"] == "token":
                full_answer += event["data"]
                yield f"data: {_json.dumps({'type': 'token', 'data': event['data']})}\n\n"

        sess["messages"].append({"role": "assistant", "content": full_answer})
        memory.add("assistant", full_answer)

        # 第一次回复后生成标题
        if first_msg and full_answer:
            new_title = _auto_title(req.message, full_answer)
            sess["title"] = new_title
            _save_sessions(_sessions)
            yield f"data: {_json.dumps({'type': 'title', 'data': new_title, 'session_id': session_id})}\n\n"
        yield f"data: {_json.dumps({'type': 'done', 'session_id': session_id, 'is_new': is_new_session})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
@app.get("/sessions")
def list_sessions():
    """列出所有会话（按创建顺序）"""
    items = [{"id": sid, "title": s["title"], "count": len(s["messages"]), "created": s.get("created", 0)}
             for sid, s in _sessions.items()]
    items.sort(key=lambda x: x["created"])  # 按创建时间正序
    # 简化：去掉 created 字段再返回
    for it in items:
        it.pop("created", None)
    return {"sessions": items}
@app.get("/sessions/{session_id}")
def get_session(session_id: str):
    if session_id not in _sessions:
        return {"messages": [], "title": ""}
    s = _sessions[session_id]
    return {"messages": s["messages"], "title": s.get("title", "")}
@app.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    if session_id in _sessions:
        del _sessions[session_id]
        _save_sessions(_sessions)
    return {"status": "ok"}
class RenameRequest(BaseModel):
    title: str

@app.post("/sessions/{session_id}/rename")
def rename_session(session_id: str, req: RenameRequest):
    if session_id in _sessions:
        _sessions[session_id]["title"] = req.title
        _save_sessions(_sessions)
    return {"status": "ok"}
@app.post("/new_chat")
def new_chat():
    """开始新对话 — 在 _sessions 里先建好空会话，让侧边栏能显示"""
    memory.short.clear()
    sid = str(uuid.uuid4())
    _sessions[sid] = {"title": "新对话", "messages": [], "created": _now_ts()}
    _save_sessions(_sessions)
    return {"status": "ok", "session_id": sid}
@app.post("/remember")
def remember(key: str, value: str):
    memory.remember(key, value)
    return {"status": "ok", "key": key}
@app.get("/recall")
def recall():
    return memory.recall_all()
@app.get("/history")
def history():
    return {"history": memory.get_context()}
@app.get("/tools")
def tools():
    return {
        "mcp_server": "http://localhost:8001",
        "tools": {
            name: {"description": info["description"].split("\n")[0]}
            for name, info in mcp_client.tools.items()
        }
    }
@app.get("/", response_class=HTMLResponse)
def index():
    html_path = Path(__file__).parent / "templates" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web.app:app", host="0.0.0.0", port=8002, reload=True, reload_dirs=[str(Path(__file__).parent)])
