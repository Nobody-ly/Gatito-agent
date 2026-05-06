"""工具基类"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class ToolResult:
    """工具执行结果"""

    def __init__(self, success: bool, output: str, error: Optional[str] = None):
        self.success = success
        self.output = output
        self.error = error

    def __str__(self) -> str:
        if self.success:
            return self.output
        return f"Error: {self.error}\n{self.output}"


class BaseTool(ABC):
    """工具基类"""

    name: str = ""
    description: str = ""

    @abstractmethod
    def run(self, *args, **kwargs) -> ToolResult:
        """执行工具"""
        pass

    def get_schema(self) -> Dict[str, Any]:
        """返回工具的 JSON Schema（用于 Function Calling）"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self._get_parameters_schema()
            }
        }

    def _get_parameters_schema(self) -> Dict[str, Any]:
        """获取参数 schema，子类可覆盖"""
        return {
            "type": "object",
            "properties": {},
            "required": []
        }