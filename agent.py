"""ReAct Agent 核心实现"""
import json
from typing import Dict, Any

from anthropic import Anthropic

from config import get_config
from tools import BashTool
from tools.base import ToolResult
from memory.session_memory import SessionMemory, ContentBlock, Message
from prompt import build_system_prompt, build_tools_schema


MAX_ITERATIONS = 20
DEFAULT_MAX_TOKENS = 8192
DEFAULT_TIMEOUT = 300  # 5分钟超时


class ReactAgent:
    """ReAct Agent"""

    def __init__(self, memory: SessionMemory, verbose: bool = True):
        self.config = get_config()
        self.memory = memory
        self.verbose = verbose

        # 初始化 Anthropic 客户端
        self.client = Anthropic(
            base_url=self.config.api.base_url,
            api_key=self.config.api.api_key
        )
        self.model = self.config.api.model

        # 初始化工具 - 只保留 bash
        self.tools: Dict[str, Any] = {
            "bash": BashTool(
                allowed_commands=self.config.allowed_commands,
                config_save_callback=self._save_config
            ),
        }

    def _save_config(self, key: str, value: Any) -> None:
        """保存配置回调"""
        if key == "allowed_commands":
            self.config.allowed_commands = value
            self.config.save()

    def _print_iteration_start(self, i: int):
        """打印迭代开始标记"""
        print(f"\n\n{'='*80}\n{'[ 迭 代 ' + str(i) + ' ]':^80}\n{'='*80}\n")

    def _print_thinking(self, content: str):
        """打印 Thinking 内容"""
        print(f"  [ Thinking ]\n  {content}\n")

    def _print_tool_call(self, name: str, args: dict):
        """打印 Tool Call"""
        print(f"  [ Tool Call ]\n  -> {name}({args})")

    def _print_tool_result(self, result: str):
        """打印 Tool Result（配对在 Tool Call 后）"""
        display = result[:200] + "..." if len(result) > 200 else result
        print(f"     Result: {display}\n")

    def _print_response(self, content: str):
        """打印 Response 内容"""
        print(f"  [ Response ]\n  {content}\n")

    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """执行工具并返回 JSON 结果"""
        if tool_name not in self.tools:
            return json.dumps({
                "success": False,
                "error": "未知工具: " + tool_name
            }, ensure_ascii=False)

        try:
            result: ToolResult = self.tools[tool_name].run(**arguments)
            return json.dumps({
                "success": result.success,
                "output": result.output,
                "error": result.error
            }, ensure_ascii=False)
        except Exception as e:
            return json.dumps({
                "success": False,
                "error": "工具执行异常",
                "detail": str(e)
            }, ensure_ascii=False)

    def run(self, user_input: str) -> str:
        """运行 Agent"""

        # 1. 获取历史消息（只读一次）
        history = self.memory.get_all()

        # 2. 构建 user 消息
        user_content = [ContentBlock(type="text", text=user_input)]

        # 3. 构建完整的 messages（history + user）
        messages = []
        for msg in history:
            messages.append(msg)
        messages.append({"role": "user", "content": user_content})

        # 4. 构建 thinking_param（只构建一次，在循环外）
        thinking_param = (
            {"type": "enabled", "budget_tokens": self.config.extended_thinking.budget_tokens}
            if self.config.extended_thinking.enabled
            else {"type": "disabled"}
        )

        # ReAct 循环
        for iteration in range(MAX_ITERATIONS):
            # 5. 调用 LLM
            response = self.client.messages.create(
                model=self.model,
                max_tokens=DEFAULT_MAX_TOKENS,
                system=build_system_prompt(),
                messages=messages,
                tools=build_tools_schema(),
                thinking=thinking_param,
                timeout=DEFAULT_TIMEOUT
            )

            # 6. 解析 response.content，分类收集
            thinking_blocks = []
            tool_use_blocks = []
            text_blocks = []
            response_content = []

            for block in response.content:
                response_content.append(block)
                if block.type == "thinking" and block.thinking:
                    thinking_blocks.append(block.thinking)
                elif block.type == "tool_use":
                    tool_use_blocks.append(block)
                elif block.type == "text" and block.text:
                    text_blocks.append(block.text)

            # 保存 assistant 消息到 messages
            messages.append({"role": "assistant", "content": response_content})

            # 7. 输出本轮内容
            self._print_iteration_start(iteration + 1)

            # 打印 Thinking（合并）
            if thinking_blocks:
                combined_thinking = "\n".join(thinking_blocks)
                self._print_thinking(combined_thinking)

            # 8. 处理工具调用（配对展示）
            tool_results = []
            for block in tool_use_blocks:
                tool_name = block.name
                arguments = block.input or {}

                self._print_tool_call(tool_name, arguments)

                # 执行工具
                if tool_name == "bash" and "command" not in arguments:
                    result = '{"success": false, "error": "缺少必需参数 command"}'
                else:
                    result = self.execute_tool(tool_name, arguments)

                self._print_tool_result(result)

                # 保存 tool_result
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result
                })

            # 保存 tool_result 到 messages
            if tool_results:
                messages.append({"role": "user", "content": tool_results})

            # 8. 输出 Text（即使同时有 tool_use_blocks）
            if text_blocks:
                combined_text = "\n".join(text_blocks)
                self._print_response(combined_text)

            # 9. 无工具调用，输出 Response 并结束
            if not tool_use_blocks:
                # 保存所有消息到 memory（只写一次）
                for msg in messages:
                    self.memory.add_message(msg["role"], msg["content"])
                return combined_text if text_blocks else ""

        # 10. 保存所有消息到 memory
        for msg in messages:
            self.memory.add_message(msg["role"], msg["content"])
        return "抱歉，处理过程中超过了最大迭代次数。"
