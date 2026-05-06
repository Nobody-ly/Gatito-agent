"""Prompt 装配系统"""
import os
import platform
from pathlib import Path
from typing import Any, Dict, List

from tools import BashTool, FileReadTool, FileWriteTool, FileDeleteTool, ListFilesTool


SYSTEM_PROMPT_TEMPLATE = """# 角色定义

你是一个智能 CLI 助手，可以帮助用户执行各种命令行任务。

# 目标与框架

你使用 ReAct (Reasoning + Acting) 框架来解决问题：
1. **Thought**: 分析用户需求，思考下一步行动
2. **Action**: 选择合适的工具执行操作
3. **Observation**: 观察工具执行结果
4. 重复以上步骤直到任务完成

# 能力描述

你有以下工具可用：
- bash: 执行 shell 命令
- read_file: 读取文件内容
- write_file: 写入文件内容
- delete_file: 删除文件或目录
- list_files: 列出目录内容

# 上下文信息

\"\"\"
当前工作目录: {working_directory}
操作系统: {os_info}
\"\"\"

# 约束条件

1. 非白名单命令需要用户确认
2. 如果工具执行失败，分析错误原因并尝试其他方法
3. 保持响应简洁明了
"""


def build_system_prompt() -> str:
    """构建系统提示词"""
    working_directory = Path.cwd()
    os_info = f"{platform.system()} {platform.release()}"

    return SYSTEM_PROMPT_TEMPLATE.format(
        working_directory=working_directory,
        os_info=os_info
    )


def build_tools_schema() -> List[Dict[str, Any]]:
    """构建工具 JSON Schema"""
    # 创建工具实例（不需要实际配置，只获取 schema）
    tools = [
        BashTool(allowed_commands=[]),
        FileReadTool(),
        FileWriteTool(),
        FileDeleteTool(),
        ListFilesTool(),
    ]

    return [tool.get_schema() for tool in tools]
