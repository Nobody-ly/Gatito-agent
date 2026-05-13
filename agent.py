"""ReAct Agent 核心实现"""
import json
from typing import Dict, Any

from anthropic import Anthropic

from config import get_config
from tools import BashTool
from tools.base import ToolResult
from memory.session_memory import SessionMemory, ContentBlock
from prompt import build_system_prompt, build_tools_schema


MAX_ITERATIONS = 200
DEFAULT_MAX_TOKENS = 8192
DEFAULT_TIMEOUT = 300  # 5分钟超时

# 流式输出控制：True=流式获取（默认），False=非流式
USE_STREAMING = True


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

    def _build_request_kwargs(self, messages: list) -> Dict[str, Any]:
        """Build Anthropic request kwargs with compatibility defaults."""
        request_kwargs = {
            "model": self.model,
            "max_tokens": DEFAULT_MAX_TOKENS,
            "system": build_system_prompt(),
            "messages": messages,
            "tools": build_tools_schema(),
            "timeout": DEFAULT_TIMEOUT,
        }

        if self.config.extended_thinking.enabled:
            request_kwargs["thinking"] = {
                "type": "enabled",
                "budget_tokens": min(
                    self.config.extended_thinking.budget_tokens,
                    DEFAULT_MAX_TOKENS - 1,
                ),
            }

        return request_kwargs

    def _stream_response(self, messages: list) -> Any:
        """流式获取 LLM 响应，完整接收后返回

        Args:
            messages: 消息列表
        Returns:
            Anthropic response 对象
        """
        with self.client.messages.stream(**self._build_request_kwargs(messages)) as stream:
            return stream.get_final_message()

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
        """运行 Agent - 即时存储版本"""

        # 1. user input 立即存入 memory
        user_content = [ContentBlock(type="text", text=user_input)]
        self.memory.add_message("user", user_content)

        # 2. ReAct 循环
        for iteration in range(MAX_ITERATIONS):
            # 3. 每次循环开始时从 memory 加载历史
            messages = self.memory.get_messages_for_llm()

            # 4. 调用 LLM
            if USE_STREAMING:
                response = self._stream_response(messages)
            else:
                response = self.client.messages.create(
                    **self._build_request_kwargs(messages)
                )

            # 5. 解析 response.content
            thinking_blocks = []
            tool_use_blocks = []
            text_blocks = []

            for block in response.content:
                if block.type == "thinking" and block.thinking:
                    thinking_blocks.append(block.thinking)
                elif block.type == "tool_use":
                    tool_use_blocks.append(block)
                elif block.type == "text" and block.text:
                    text_blocks.append(block.text)

            # 7. assistant response 立即存入 memory（整块作为单个 message）
            # 使用 ContentBlock 直接构造，让 model_dump 处理序列化
            assistant_content = [
                ContentBlock(
                    type=block.type,
                    thinking=getattr(block, 'thinking', None),
                    signature=getattr(block, 'signature', None),
                    text=getattr(block, 'text', None),
                    id=getattr(block, 'id', None),
                    name=getattr(block, 'name', None),
                    input=getattr(block, 'input', None),
                )
                for block in response.content
            ]
            self.memory.add_message("assistant", assistant_content)

            # 8. 输出本轮内容
            self._print_iteration_start(iteration + 1)

            if thinking_blocks:
                self._print_thinking("\n".join(thinking_blocks))

            # 9. 处理工具调用
            for block in tool_use_blocks:
                tool_name = block.name
                arguments = block.input or {}

                self._print_tool_call(tool_name, arguments)

                if tool_name == "bash" and "command" not in arguments:
                    result = '{"success": false, "error": "缺少必需参数 command"}'
                else:
                    result = self.execute_tool(tool_name, arguments)

                self._print_tool_result(result)

                # 10. tool_result 立即存入 memory
                tool_result_content = [
                    ContentBlock(
                        type="tool_result",
                        tool_use_id=block.id,
                        content=result,
                    )
                ]
                self.memory.add_message("user", tool_result_content)

            if text_blocks:
                self._print_response("\n".join(text_blocks))

            # 11. 无工具调用，输出 Response 并结束
            if not tool_use_blocks:
                return "\n".join(text_blocks) if text_blocks else ""

        return "抱歉，处理过程中超过了最大迭代次数。"
