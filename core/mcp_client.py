"""
Bruce MCP 客户端桥接层
通过 MCP SSE 协议连接工具服务器，发现并调用工具

支持两种使用场景：
  1. 同步脚本: mcp.connect() + mcp.call_tool()
  2. 异步环境 (FastAPI lifespan): await mcp.connect_async() + mcp.call_tool()
"""
import asyncio
import threading
from mcp.client.sse import sse_client
from mcp.client.session import ClientSession


class MCPClientBridge:
    """
    同步友好的 MCP 客户端桥接。

    用法:
        client = MCPClientBridge("http://localhost:8001/sse")

        # 异步环境（FastAPI lifespan）
        await client.connect_async()

        # 同步脚本
        client.connect()

        # 工具调用（两种环境通用）
        result = client.call_tool("get_weather", {"city": "Beijing"})
    """

    def __init__(self, server_url: str = "http://localhost:8001/sse"):
        self.server_url = server_url
        self._tools: dict[str, dict] = {}  # {name: {description, inputSchema}}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

    # ── 异步连接（供 FastAPI lifespan 等异步环境使用） ──

    async def connect_async(self) -> None:
        """异步连接 MCP Server 并发现工具。"""
        async with sse_client(self.server_url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                for tool in result.tools:
                    self._tools[tool.name] = {
                        "description": (tool.description or "").strip(),
                        "inputSchema": tool.inputSchema or {},
                    }

    # ── 同步连接（供测试脚本使用） ──

    def connect(self) -> None:
        """同步连接 MCP Server（不能在已有事件循环的环境中调用）。"""
        asyncio.run(self.connect_async())

    # ── 工具调用（通过后台线程的独立事件循环） ──

    def _ensure_loop(self):
        """确保后台事件循环已启动。"""
        if self._loop is None or self._loop.is_closed():
            self._loop = asyncio.new_event_loop()
            self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
            self._thread.start()

    def call_tool(self, name: str, arguments: dict) -> str:
        """通过 MCP 协议调用工具，返回文本结果（线程安全）。"""
        self._ensure_loop()

        async def _do():
            async with sse_client(self.server_url) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(name, arguments)
                    if result.content and len(result.content) > 0:
                        return result.content[0].text
                    return "（工具返回空结果）"

        future = asyncio.run_coroutine_threadsafe(_do(), self._loop)
        return future.result(timeout=60)

    # ── 查询接口 ──

    def list_tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def get_tool_descriptions(self) -> str:
        """生成 Planner 可用的工具描述文本。"""
        if not self._tools:
            return "（无可用工具）"
        lines = []
        for name, info in self._tools.items():
            desc = info["description"].split("\n")[0]
            schema = info.get("inputSchema", {})
            props = schema.get("properties", {})
            required = schema.get("required", [])
            params = []
            for pname, pinfo in props.items():
                ptype = pinfo.get("type", "str")
                is_req = "必填" if pname in required else "可选"
                params.append(f"{pname}({ptype}, {is_req})")
            param_str = ", ".join(params) if params else "无参数"
            lines.append(f"- {name}({param_str}): {desc}")
        return "\n".join(lines)

    def get_tool_param_names(self, name: str) -> list[str]:
        """返回工具的参数名列表。"""
        schema = self._tools.get(name, {}).get("inputSchema", {})
        return list(schema.get("properties", {}).keys())

    @property
    def tools(self) -> dict:
        return self._tools
