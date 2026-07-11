"""
Bruce MCP Server — 工具服务层
提供天气查询、网页提取、系统信息等标准 MCP 工具
"""
import os
import datetime
import httpx
import psutil
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Bruce Tools", host="0.0.0.0", port=8001)


@mcp.tool()
def get_weather(city: str = "Chongqing") -> str:
    """
    查询指定城市实时天气

    Args:
        city: 城市名（中文或英文），默认重庆
    Returns:
        天气描述
    """
    try:
        resp = httpx.get(f"https://wttr.in/{city}?format=j1", timeout=10)
        data = resp.json()
        c = data["current_condition"][0]
        return (
            f"{city}：{c['temp_C']}°C（体感 {c['FeelsLikeC']}°C），"
            f"{c['weatherDesc'][0]['value']}，"
            f"湿度 {c['humidity']}%，风速 {c['windspeedKmph']}km/h"
        )
    except Exception as e:
        return f"天气查询失败：{e}"


@mcp.tool()
def fetch_webpage(url: str) -> str:
    """
    提取任意网页/视频链接的核心文本内容

    Args:
        url: 网页或视频分享链接
    Returns:
        提取到的文本内容（前 3000 字）
    """
    try:
        resp = httpx.get(f"https://r.jina.ai/{url}", timeout=30)
        return resp.text[:3000]
    except Exception as e:
        return f"内容提取失败：{e}"


@mcp.tool()
def get_time() -> str:
    """
    获取当前日期和时间，包括星期几

    Returns:
        当前时间字符串
    """
    now = datetime.datetime.now()
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    return f"{now.strftime('%Y-%m-%d %H:%M:%S')} {weekdays[now.weekday()]}"


@mcp.tool()
def system_info() -> str:
    """
    查询本机系统状态：CPU 使用率、内存占用、磁盘剩余空间

    Returns:
        系统状态摘要
    """
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:\\"))
    return (
        f"CPU: {cpu}% | "
        f"内存: {mem.percent}%（已用 {mem.used // (1024**3)}GB / 共 {mem.total // (1024**3)}GB）| "
        f"磁盘(C:): 剩余 {disk.free // (1024**3)}GB / 共 {disk.total // (1024**3)}GB"
    )


@mcp.tool()
def find_file(filename: str) -> str:
    """
    在电脑中查找某个文件的位置，告诉你文件在哪

    Args:
        filename: 要查找的文件名（部分匹配即可），比如"agent.py"
    Returns:
        匹配到的文件路径列表（最多 20 条）
    """
    search_dirs = [
        "E:/bruce",
        "E:/chongqing-wenlv-assistant",
        "E:/Aanroidilujing",
        os.path.expanduser("~/Desktop"),
        os.path.expanduser("~/Documents"),
    ]
    results = []
    for root_dir in search_dirs:
        if not os.path.isdir(root_dir):
            continue
        for dirpath, _, filenames in os.walk(root_dir):
            # 限制深度，避免太慢
            depth = dirpath.replace(root_dir, "").count(os.sep)
            if depth > 4:
                continue
            for f in filenames:
                if filename.lower() in f.lower():
                    results.append(os.path.join(dirpath, f))
                    if len(results) >= 20:
                        break
            if len(results) >= 20:
                break
        if len(results) >= 20:
            break
    if not results:
        return f"未找到包含 '{filename}' 的文件。搜索范围: {', '.join(search_dirs)}"
    return "\n".join(results[:20])


if __name__ == "__main__":
    print("Bruce MCP Server started (port 8001)")
    print("  - get_weather(city)")
    print("  - fetch_webpage(url)")
    print("  - get_time()")
    print("  - system_info()")
    print("  - find_file(filename)")
    mcp.run(transport="sse")
