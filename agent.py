"""ReAct Agent 核心实现"""
import json
from typing import Dict, List, Any

import anthropic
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
        print(f"\n{'='*80}\n{'[ 迭 代 ' + str(i) + ' ]':^80}\n{'='*80}\n")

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

        # 1. 获取历史消息
        messages = self.memory.get_all()

        # 2. 构建 user 消息并添加到 memory
        user_content = [ContentBlock(type="text", text=user_input)]
        self.memory.add_message("user", user_content)

        # 3. 添加到当前轮次 messages
        messages.append({"role": "user", "content": user_content})

        self._print_thinking("分析用户需求...")

        # ReAct 循环
        for iteration in range(MAX_ITERATIONS):
            # 4. 调用 LLM (system 单独传递)
            thinking_param = (
                {"type": "enabled", "budget_tokens": self.config.extended_thinking.budget_tokens}
                if self.config.extended_thinking.enabled
                else {"type": "disabled"}
            )

            # 流式响应处理
            response_content = []
            has_tool_use = False
            thinking_content = []
            text_output = []

            with self.client.messages.stream(
                model=self.model,
                max_tokens=DEFAULT_MAX_TOKENS,
                system=build_system_prompt(),
                messages=messages,
                tools=build_tools_schema(),
                thinking=thinking_param,
                timeout=DEFAULT_TIMEOUT
            ) as stream:
                # 收集流式输出
                thinking_content = []
                text_content = []
                final_response = stream.get_final_message()
                # 流式输出已完成，以上下文管理器的结果为准

            # 使用完整响应解析 content
            for block in final_response.content:
                response_content.append(block)

                if block.type == "tool_use":
                    has_tool_use = True
                    self._print_content_block(block)
                elif block.type == "thinking" and block.thinking:
                    thinking_content.append(block.thinking)
                elif block.type == "text" and block.text:
                    text_content.append(block.text)

            # 打印 Extended Thinking 内容
            if thinking_content:
                print("\n" + "="*50)
                print("  [ Extended Thinking ]")
                print("="*50)
                for th in thinking_content:
                    print(th)
                print("="*50)

            # 打印 Text 内容
            if text_content:
                print("\n" + "="*50)
                print("  [ Response ]")
                print("="*50)
                for txt in text_content:
                    print(txt)
                print("="*50)

            # 6. 无 tool_use，结束循环
            if not has_tool_use:
                # 保存 assistant 消息
                self.memory.add_message("assistant", response_content)
                messages.append({"role": "assistant", "content": response_content})
                # 从 content blocks 中提取 text
                for block in final_response.content:
                    if block.type == "text" and block.text:
                        return block.text
                return ""

            # 7. 处理 tool_use: 先记录 assistant，再执行工具，最后记录 tool_result
            tool_results = []

            # 收集所有 tool_use blocks
            tool_use_blocks = [b for b in final_response.content if b.type == "tool_use"]

            # 7a. 记录 assistant(tool_use)
            self.memory.add_message("assistant", response_content)
            messages.append({"role": "assistant", "content": response_content})

            # 7b. 执行工具
            for block in tool_use_blocks:
                tool_name = block.name
                arguments = block.input or {}

                # 检查必需参数
                if tool_name == "bash" and "command" not in arguments:
                    result = '{"success": false, "error": "缺少必需参数 command"}'
                else:
                    result = self.execute_tool(tool_name, arguments)

                self._print_tool_result(result)

                # 构建 tool_result content block
                tool_result_block = {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result
                }
                tool_results.append(tool_result_block)

            # 7c. 记录 user(tool_result)
            self.memory.add_message("user", [ContentBlock(**tb) for tb in tool_results])
            messages.append({"role": "user", "content": tool_results})

            self._print_thinking(f"[迭代 {iteration + 1}] 完成，等待下一轮...")

        return "抱歉，处理过程中超过了最大迭代次数。"
