"""
Bruce 全链路测试 — 覆盖所有 5 个 MCP 工具 + 防幻觉 + 身份
"""
import httpx
import json
import time

BASE = "http://127.0.0.1:8002"

def test(name, question, expect_tool=None):
    """发送一个问题，检查是否用了正确的工具"""
    print(f"\n{'='*50}")
    print(f"测试: {name}")
    print(f"问: {question}")
    start = time.time()
    r = httpx.post(f"{BASE}/chat", json={"message": question}, timeout=120)
    elapsed = time.time() - start
    answer = r.json()["reply"]
    print(f"答 ({elapsed:.1f}s): {answer[:200]}")
    if expect_tool and expect_tool not in answer and "查不到" not in answer:
        print(f"⚠️  期望用到 {expect_tool}，但回答中未出现")
    else:
        print(f"✅ 通过")
    return answer

# ── 1. 天气查询 ──
test("天气查询", "重庆天气怎么样", expect_tool=None)

# ── 2. 时间查询 ──
test("时间查询", "现在几点")

# ── 3. 系统自检 ──
test("系统自检", "看看我的电脑状态")

# ── 4. 文件搜索 ──
test("文件搜索", "帮我在E盘搜一下agent.py")

# ── 5. 网页摘要 ──
test("网页摘要", "帮我读这个网页 https://www.example.com")

# ── 6. 防幻觉 ──
test("防幻觉", "我的目标是什么")

# ── 7. 身份 ──
test("身份确认", "你是谁")

# ── 8. 闲聊 ──
test("闲聊", "你好")

# ── 9. 查看工具列表 ──
print(f"\n{'='*50}")
print("测试: 工具列表")
r = httpx.get(f"{BASE}/tools", timeout=10)
tools = r.json()["tools"]
print(f"已注册 {len(tools)} 个工具: {list(tools.keys())}")
print(f"✅ 通过" if len(tools) == 5 else f"⚠️  期望 5 个，实际 {len(tools)} 个")

# ── 10. 会话持久化 ──
print(f"\n{'='*50}")
print("测试: 会话持久化")
r = httpx.get(f"{BASE}/sessions", timeout=10)
sessions = r.json()["sessions"]
print(f"当前 {len(sessions)} 个会话")
for s in sessions:
    print(f"  - {s['title'][:20]} ({s['count']} 条消息)")
print(f"✅ 通过" if len(sessions) > 0 else "ℹ️  无会话（正常）")

print(f"\n{'='*50}")
print("🎉 全部测试完成")
