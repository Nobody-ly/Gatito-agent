"""ReAct Agent 核心实现"""
import json
from typing import Dict, List, Any

from openai import OpenAI

from config import get_config
from tools import BashTool, FileReadTool, FileWriteTool, FileDeleteTool, ListFilesTool
from tools.base import ToolResult
from memory.session_memory import SessionMemory, ToolCall
from prompt import build_system_prompt, build_tools_schema


MAX_ITERATIONS = 10


class ReactAgent:
    """ReAct Agent"""

    def __init__(self, memory: SessionMemory, verbose: bool = True):
        self.config = get_config()
        self.memory = memory
        self.verbose = verbose

        # 初始化 OpenAI 客户端
        self.client = OpenAI(
            base_url=self.config.api.base_url,
            api_key=self.config.api.api_key
        )
        self.model = self.config.api.model

        # 初始化工具
        self.tools: Dict[str, Any] = {
            "bash": BashTool(
                allowed_commands=self.config.allowed_commands,
                config_save_callback=self._save_config
            ),
            "read_file": FileReadTool(),
            "write_file": FileWriteTool(),
            "delete_file": FileDeleteTool(),
            "list_files": ListFilesTool(),
        }

        # 获取工具 schema
        self.tools_schema = build_tools_schema()

        # 工具的必需参数定义
        self._tools_required_params = {
            "bash": ["command"],
            "read_file": ["path"],
            "write_file": ["path", "content"],
            "delete_file": ["path"],
            "list_files": [],  # 无必需参数
        }

    def _save_config(self, key: str, value: Any) -> None:
        """保存配置回调"""
        if key == "allowed_commands":
            self.config.allowed_commands = value
            self.config.save()

    def _print_thinking(self, content: str):
        """打印思考过程"""
        if self.verbose:
            print(f"|-- [Thinking] {content}")

    def _print_assistant_content(self, content: str):
        """打印 assistant 的文本内容（非工具调用部分）"""
        if self.verbose and content and content.strip():
            # 截断显示，避免过长
            display = content[:300] + "..." if len(content) > 300 else content
            try:
                print(f"|-- [Thought] {display}")
            except UnicodeEncodeError:
                safe_display = display.encode('gbk', errors='replace').decode('gbk')
                print(f"|-- [Thought] {safe_display}")

    def _print_tool_call(self, name: str, args: Dict[str, Any]):
        """打印工具调用"""
        if self.verbose:
            args_str = ", ".join(f"{k}={repr(v)[:50]}" for k, v in args.items())
            print(f"|-- [Tool Call] {name}({args_str})")

    def _print_tool_result(self, result: str):
        """打印工具结果"""
        if self.verbose:
            # 截断过长的输出
            display = result[:200] + "..." if len(result) > 200 else result
            status = "[OK]" if '"success": true' in result[:50].lower() else "[FAIL]"
            # 处理 Windows 控制台编码问题，移除 emoji
            try:
                print(f"|   `-- {status} {display}")
            except UnicodeEncodeError:
                # 移除无法编码的字符
                safe_display = display.encode('gbk', errors='replace').decode('gbk')
                print(f"|   `-- {status} {safe_display}")

    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """执行工具并返回 JSON 结果"""
        if tool_name not in self.tools:
            return json.dumps({
                "success": False,
                "error": f"未知工具: {tool_name}"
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
        # 构建消息列表
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": build_system_prompt()}
        ]

        # 添加历史消息
        for msg in self.memory.get_messages_for_llm():
            messages.append(msg)

        # 添加当前用户输入
        messages.append({"role": "user", "content": user_input})

        self._print_thinking("分析用户需求...")

        # ReAct 循环
        for iteration in range(MAX_ITERATIONS):
            # 调用 LLM
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=self.tools_schema,
                tool_choice="auto"
            )

            assistant_message = response.choices[0].message

            # 显示 assistant 的文本内容（思考过程）
            if assistant_message.content:
                self._print_assistant_content(assistant_message.content)

            # 检查是否有工具调用
            if not assistant_message.tool_calls:
                # 没有工具调用，返回最终答案
                self.memory.add_message("assistant", assistant_message.content or "")
                return assistant_message.content or ""

            # 构建 assistant 消息
            assistant_msg = {
                "role": "assistant",
                "content": assistant_message.content or "",
                "tool_calls": []
            }

            tool_calls_record: List[ToolCall] = []

            for tc in assistant_message.tool_calls:
                # 解析参数
                try:
                    arguments = json.loads(tc.function.arguments) if tc.function.arguments else {}
                except json.JSONDecodeError:
                    arguments = {}

                # 检查必需参数是否提供
                required_params = self._tools_required_params.get(tc.function.name, [])
                missing_params = [p for p in required_params if p not in arguments]

                if missing_params:
                    # 必需参数缺失，返回错误给 LLM 让其重试
                    result = json.dumps({
                        "success": False,
                        "error": "参数缺失",
                        "detail": f"工具 '{tc.function.name}' 缺少必需参数: {', '.join(missing_params)}。请重新提供完整参数。"
                    }, ensure_ascii=False)
                    self._print_tool_call(tc.function.name, arguments)
                    self._print_tool_result(result)

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result
                    })
                    assistant_msg["tool_calls"].append({
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}"
                        }
                    })
                    continue

                tool_call_record = ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=arguments
                )
                tool_calls_record.append(tool_call_record)

                self._print_tool_call(tc.function.name, arguments)

                # 执行工具
                result = self.execute_tool(tc.function.name, arguments)
                self._print_tool_result(result)

                # 添加工具结果消息
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result
                })

                # 添加到 assistant 消息
                assistant_msg["tool_calls"].append({
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    }
                })

            # 添加 assistant 消息到历史
            messages.append(assistant_msg)
            self.memory.add_message(
                "assistant",
                assistant_message.content or "",
                tool_calls=tool_calls_record
            )

        # 超过最大迭代次数
        return "抱歉，处理过程中超过了最大迭代次数。请尝试简化您的请求。"
