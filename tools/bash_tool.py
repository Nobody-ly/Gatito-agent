"""Bash 工具实现"""
import os
import subprocess
from typing import Any, Dict

from tools.base import BaseTool, ToolResult

# 语义错误判断：这些命令返回特定退出码不视为错误
EXPECTED_NONZERO = {
    "grep": [1],      # 无匹配项
    "findstr": [1],   # Windows 找不到（类似 grep）
    "diff": [1],      # 有差异
    "find": [1],      # 找不到
    "test": [1],      # 条件不满足
}


class BashTool(BaseTool):
    """Bash/Shell 命令执行工具"""

    name = "bash"
    description = "执行 shell 命令"

    def __init__(self, allowed_commands: list[str], config_save_callback=None):
        self.allowed_commands = [c.lower() for c in allowed_commands]
        self.config_save_callback = config_save_callback
        # 工作目录持久化
        self._cwd = None

    def is_command_allowed(self, command: str) -> bool:
        """检查命令是否在白名单中"""
        if not command:
            return False
        cmd_name = command.strip().split()[0].lower()
        cmd_name = cmd_name.replace(".exe", "")
        return cmd_name in self.allowed_commands

    def request_approval(self, command: str) -> tuple[bool, bool]:
        """
        请求用户批准执行命令
        返回: (是否批准, 是否加入白名单)
        """
        print(f"\n⚠️  命令需要确认: {command}")
        print("  [y] 允许本次执行")
        print("  [a] 允许并加入白名单")
        print("  [n] 拒绝执行")

        while True:
            try:
                choice = input("请选择 [y/a/n]: ").strip().lower()
                if choice == 'y':
                    return True, False
                elif choice == 'a':
                    return True, True
                elif choice == 'n':
                    return False, False
                else:
                    print("无效选择，请输入 y/a/n")
            except (EOFError, KeyboardInterrupt):
                return False, False

    def add_to_whitelist(self, command: str):
        """添加命令到白名单"""
        cmd_name = command.strip().split()[0].lower()
        cmd_name = cmd_name.replace(".exe", "")
        if cmd_name not in self.allowed_commands:
            self.allowed_commands.append(cmd_name)
            if self.config_save_callback:
                self.config_save_callback("allowed_commands", self.allowed_commands)
            print(f"✅ 已将 '{cmd_name}' 加入白名单")

    def _update_cwd(self, command: str) -> None:
        """检查并更新工作目录（支持 cd 命令）"""
        stripped = command.strip()
        if stripped.startswith("cd ") or stripped.startswith("chdir "):
            # 提取目标目录
            parts = stripped.split(None, 1)
            if len(parts) > 1:
                target = parts[1].strip()
                # 移除引号
                if target.startswith('"') and target.endswith('"'):
                    target = target[1:-1]
                elif target.startswith("'") and target.endswith("'"):
                    target = target[1:-1]
                # 计算新目录（相对路径基于当前 _cwd）
                if os.path.isabs(target):
                    new_cwd = target
                else:
                    new_cwd = os.path.join(self._cwd, target)
                # 验证目录存在
                if os.path.isdir(new_cwd):
                    self._cwd = os.path.abspath(new_cwd)

    def _is_error(self, command: str, returncode: int) -> bool:
        """判断命令是否真正出错（考虑语义退出码）"""
        if returncode == 0:
            return False
        cmd_name = command.strip().split()[0].lower()
        # 移除 .exe 后缀
        cmd_name = cmd_name.replace(".exe", "")
        # 检查是否是已知返回非零却不代表错误的命令
        expected = EXPECTED_NONZERO.get(cmd_name, [])
        return returncode not in expected

    def run(self, command: str, timeout: int = 60) -> ToolResult:
        """执行命令"""
        # 初始化工作目录（首次执行或已重置时）
        if self._cwd is None:
            self._cwd = os.getcwd()

        if not command:
            return ToolResult(False, "", "命令不能为空")

        # 白名单检查
        if not self.is_command_allowed(command):
            approved, add_to_whitelist = self.request_approval(command)
            if not approved:
                return ToolResult(False, "", "用户拒绝执行该命令")
            if add_to_whitelist:
                self.add_to_whitelist(command)

        # 执行命令
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                timeout=timeout,
                cwd=self._cwd
            )

            # Windows 上 stdout/stderr 通常是 GBK 编码，需要正确处理
            try:
                output = result.stdout.decode('gbk', errors='replace') if result.stdout else ""
            except Exception:
                output = result.stdout.decode('utf-8', errors='replace') if result.stdout else ""

            if result.stderr:
                try:
                    stderr = result.stderr.decode('gbk', errors='replace')
                except Exception:
                    stderr = result.stderr.decode('utf-8', errors='replace')
                output += f"\n[stderr]: {stderr}"

            # 更新工作目录
            self._update_cwd(command)

            is_err = self._is_error(command, result.returncode)
            return ToolResult(
                success=not is_err,
                output=output.strip() if output else "",
                error=f"退出码: {result.returncode}" if is_err else None
            )

        except subprocess.TimeoutExpired:
            return ToolResult(False, "", f"命令执行超时（{timeout}秒）")
        except Exception as e:
            return ToolResult(False, "", f"执行错误: {str(e)}")

    def _get_parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": """要执行的 shell 命令。

重要：以下操作请优先使用专用工具，而非 bash 命令：
- 读取文件内容：不要用 cat/head/tail
- 搜索文件：不要用 find/ls -la
- 搜索内容：不要用 grep/findstr

# 执行规范
- 包含空格的路径用双引号包裹
- 长时间命令建议拆分
"""
                },
                "timeout": {
                    "type": "integer",
                    "description": "执行超时时间（秒）",
                    "default": 60
                }
            },
            "required": ["command"]
        }
