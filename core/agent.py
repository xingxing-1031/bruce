"""
Bruce Agent 核心 — Planner-Worker-Reviewer 三层架构
"""
from openai import OpenAI


class BruceAgent:
    """
    Planner: 拆解用户指令为子任务
    Worker:  按顺序执行各子任务
    Reviewer: 检查输出质量，不合格则重试
    """

    def __init__(self, llm_client: OpenAI, model: str = "qwen3:4b", system_prompt: str = ""):
        self.llm = llm_client
        self.model = model
        self.tools = {}       # {name: callable(context) -> str}
        self.tool_info = {}   # {name: description}  供 Planner 使用
        self.skills = {}      # {name: prompt_template}  技能模板
        self.system_prompt = system_prompt

    def register_skill(self, name: str, template: str):
        self.skills[name] = template

    def load_skills_from_dir(self, dir_path: str):
        """从 skills/ 目录加载 .skill 文件"""
        import os
        if not os.path.isdir(dir_path):
            return
        for fname in sorted(os.listdir(dir_path)):
            if not fname.endswith('.skill'):
                continue
            fpath = os.path.join(dir_path, fname)
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                # 取第一行 # 后面的作为技能名
                lines = content.split('\n')
                name = fname.replace('.skill', '')
                if lines[0].startswith('#'):
                    name = lines[0][1:].strip() or name
                # 压缩成一行给 Planner
                flat = ' | '.join(l.strip() for l in lines[1:] if l.strip() and not l.startswith('#'))
                self.skills[name] = flat or content[:120]
                print(f"  [Skill] 加载: {name}")
            except Exception as e:
                print(f"  [Skill] 加载失败 {fname}: {e}")

    def _chat(self, content: str, temperature: float = 0.7, max_tokens: int = 2000) -> str:
        """统一 LLM 调用入口，自动注入 system prompt 到每条消息"""
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.append({"role": "user", "content": content})
        resp = self.llm.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content

    def _chat_stream(self, content: str, temperature: float = 0.7, max_tokens: int = 2000):
        """流式 LLM 调用，逐 token yield"""
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.append({"role": "user", "content": content})
        stream = self.llm.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def register_tool(self, name: str, func, description: str = ""):
        self.tools[name] = func
        self.tool_info[name] = description or (func.__doc__ or "").strip()

    def run(self, user_input: str) -> str:
        # 1. Planner — 拆解任务
        plan = self._plan(user_input)
        print(f"  [Planner] 计划: {plan}")

        # 2. Worker — 执行
        results = []
        for step in plan:
            r = self._execute(step)
            results.append(r)
            print(f"  [Worker] {step} -> {r[:50]}...")

        # 3. Reviewer — 生成最终回答
        answer = self._review(user_input, results)
        return answer

    def run_stream(self, user_input: str):
        """流式运行：先发状态，再逐 token 输出最终回答"""
        # 1. Planner
        plan = self._plan(user_input)
        yield {"type": "plan", "data": plan}
        print(f"  [Planner] 计划: {plan}")

        # 2. Worker
        results = []
        for i, step in enumerate(plan):
            yield {"type": "status", "data": f"正在执行: {step}"}
            r = self._execute(step)
            results.append(r)
            print(f"  [Worker] {step} -> {r[:50]}...")

        # 3. Reviewer — 流式输出
        context = "\n".join(results) if results else "（无工具结果，直接回答）"
        is_chat = (
            context == "（无工具结果，直接回答）"
            or all(not r.startswith(("CPU", "内存", "磁盘", "天气", "北京",
                "上海", "深圳", "重庆", "202", "E:/", "未找到")) for r in results)
        )
        if is_chat:
            review_prompt = f"用户说: {user_input}\n\n请自然回答，记住你是布鲁斯。"
        else:
            review_prompt = (
                f"用户问: {user_input}\n"
                f"工具返回的真实数据:\n{context}\n\n"
                f"规则：\n"
                f"1. 仅基于上述真实数据回答，禁止编造人名、地名、时间、故事、事件\n"
                f"2. 如果工具数据是错误或空的，直接回复：「这个我暂时查不到，试试问我天气、时间或者系统状态？」\n"
                f"3. 有真实数据时正常回答"
            )
        for token in self._chat_stream(review_prompt, temperature=0.7, max_tokens=2000):
            yield {"type": "token", "data": token}

    def _plan(self, user_input: str) -> list:
        # 从 tool_info 动态生成工具描述
        tool_block = ""
        if self.tool_info:
            lines = []
            for name, desc in self.tool_info.items():
                desc_one_line = desc.split("\n")[0] if desc else name
                lines.append(f"- {name}: {desc_one_line}")
            tool_block = "\n".join(lines)

        # 技能模板
        skill_block = ""
        if self.skills:
            lines = ["可用技能模板（优先匹配）："]
            for name, tmpl in self.skills.items():
                lines.append(f"- {name}: {tmpl}")
            skill_block = "\n".join(lines) + "\n"

        prompt = f"""将用户指令拆解为 1-3 个独立子任务。
优先使用工具完成任务，能调工具就不要自己编答案。
需要调用工具时，用「使用 TOOL:工具名 具体参数」格式。
{skill_block}
{tool_block or '（无可用工具）'}
仅闲聊、问候、无匹配工具时输出「回答: 直接回答用户」。
只输出任务列表，每行一个，不要其他解释。

用户: {user_input}
任务:"""
        # Planner 不需要 system prompt（专注做任务拆解，不闲聊）
        resp = self.llm.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=4000,
        )
        content = resp.choices[0].message.content
        raw_lines = content.strip().split("\n")
        return [l.strip("- ・•") for l in raw_lines if l.strip()]

    def _execute(self, step: str) -> str:
        import re
        # 如果是直接回答标记
        if step.startswith("回答:") or step.startswith("回答："):
            return self._llm_answer(step)
        # 解析 TOOL:工具名 前缀
        match = re.search(r'TOOL:(\w+)', step)
        if match:
            tool_name = match.group(1)
            if tool_name in self.tools:
                try:
                    return self.tools[tool_name](step)
                except Exception as e:
                    return f"工具 {tool_name} 执行失败: {e}"
            else:
                return f"未知工具 {tool_name}，可用: {list(self.tools.keys())}"
        # 回退：无法识别，交给 LLM
        return self._llm_answer(step)

    def _review(self, original: str, results: list) -> str:
        context = "\n".join(results) if results else "（无工具结果，直接回答）"

        # 闲聊模式：结果无工具数据时，跳过防幻觉校验
        is_chat = (
            context == "（无工具结果，直接回答）"
            or all(not r.startswith(("CPU", "内存", "磁盘", "天气", "北京",
                "上海", "深圳", "重庆", "202", "E:/", "未找到")) for r in results)
        )

        if is_chat:
            return self._chat(
                f"用户说: {original}\n\n请自然回答，记住你是布鲁斯。",
                temperature=0.7, max_tokens=2000,
            )

        return self._chat(
            f"用户问: {original}\n"
            f"工具返回的真实数据:\n{context}\n\n"
            f"规则：\n"
            f"1. 仅基于上述真实数据回答，禁止编造人名、地名、时间、故事、事件\n"
            f"2. 如果工具数据是错误信息或空壳（如「未找到」），直接回复：\n"
            f"   「这个我暂时查不到，试试问我天气、时间或者系统状态？」\n"
            f"3. 有真实数据时按你的性格正常回答",
            temperature=0.7, max_tokens=2000,
        )

    def _llm_answer(self, step: str) -> str:
        return self._chat(
            f"你是布鲁斯（Bruce），用户的个人 AI 助手，跑在一台笔记本上。\n"
            f'不要说「通义千问」「Qwen」「OpenAI」「ChatGPT」这些名字。\n'
            f"不知道就说不知道，不要编造。\n\n"
            f"用户: {step}",
            temperature=0.7, max_tokens=2000,
        )
