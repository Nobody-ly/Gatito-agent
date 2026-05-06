"""文件操作工具实现"""
import shutil
from pathlib import Path
from typing import Any, Dict

from tools.base import BaseTool, ToolResult


class FileReadTool(BaseTool):
    """文件读取工具"""

    name = "read_file"
    description = "读取文件内容"

    def run(self, path: str) -> ToolResult:
        """读取文件"""
        try:
            target = Path(path).resolve()
            if not target.exists():
                return ToolResult(False, "", f"文件不存在: {path}")
            if not target.is_file():
                return ToolResult(False, "", f"不是文件: {path}")

            # 尝试 UTF-8 编码
            try:
                content = target.read_text(encoding="utf-8")
                return ToolResult(True, content)
            except UnicodeDecodeError:
                # 尝试 GBK 编码（Windows 常见）
                try:
                    content = target.read_text(encoding="gbk")
                    return ToolResult(True, content)
                except Exception as e:
                    return ToolResult(False, "", f"编码错误: {str(e)}")

        except Exception as e:
            return ToolResult(False, "", f"读取错误: {str(e)}")

    def _get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "文件路径"
                }
            },
            "required": ["path"]
        }


class FileWriteTool(BaseTool):
    """文件写入工具"""

    name = "write_file"
    description = "写入文件内容"

    def run(self, path: str, content: str) -> ToolResult:
        """写入文件"""
        try:
            target = Path(path).resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return ToolResult(True, f"文件写入成功: {target}")
        except Exception as e:
            return ToolResult(False, "", f"写入错误: {str(e)}")

    def _get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "文件路径"
                },
                "content": {
                    "type": "string",
                    "description": "要写入的内容"
                }
            },
            "required": ["path", "content"]
        }


class FileDeleteTool(BaseTool):
    """文件删除工具"""

    name = "delete_file"
    description = "删除文件或目录"

    def run(self, path: str) -> ToolResult:
        """删除文件或目录"""
        try:
            target = Path(path).resolve()
            if not target.exists():
                return ToolResult(False, "", f"路径不存在: {path}")

            if target.is_file():
                target.unlink()
                return ToolResult(True, f"文件已删除: {target}")
            elif target.is_dir():
                shutil.rmtree(target)
                return ToolResult(True, f"目录已删除: {target}")
            else:
                return ToolResult(False, "", f"未知类型: {path}")

        except Exception as e:
            return ToolResult(False, "", f"删除错误: {str(e)}")

    def _get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "文件或目录路径"
                }
            },
            "required": ["path"]
        }


class ListFilesTool(BaseTool):
    """列出目录内容工具"""

    name = "list_files"
    description = "列出目录内容"

    def run(self, path: str = ".") -> ToolResult:
        """列出目录内容"""
        try:
            target = Path(path).resolve()
            if not target.exists():
                return ToolResult(False, "", f"目录不存在: {path}")
            if not target.is_dir():
                return ToolResult(False, "", f"不是目录: {path}")

            items = []
            for item in sorted(target.iterdir()):
                item_type = "📁" if item.is_dir() else "📄"
                items.append(f"{item_type} {item.name}")

            if not items:
                return ToolResult(True, "目录为空")

            return ToolResult(True, "\n".join(items))

        except Exception as e:
            return ToolResult(False, "", f"列出错误: {str(e)}")

    def _get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "目录路径，默认当前目录",
                    "default": "."
                }
            },
            "required": []
        }
