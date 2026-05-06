# CLI Agent（非 LangChain 实现）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个基于 OpenAI SDK 直接实现的 ReAct CLI Agent，不依赖 LangChain 框架。

**Architecture:** 使用 OpenAI 原生 dict 格式管理消息，手动构造 tools 参数，实现 ReAct 循环（Thought → Action → Observation）。工具系统使用自定义 BaseTool 基类，会话记忆使用 JSON 文件存储。

**Tech Stack:** Python 3.11+, uv, openai SDK, pydantic, rich

---

## File Structure

| 文件 | 职责 |
|------|------|
| `pyproject.toml` | 项目依赖配置（已创建） |
| `config.json` | 用户配置（已创建） |
| `config.py` | 配置加载与管理 |
| `tools/base.py` | 工具基类，ToolResult，JSON Schema 生成 |
| `tools/bash_tool.py` | Bash 工具，白名单机制 |
| `tools/file_tool.py` | 文件读写删除工具 |
| `tools/__init__.py` | 工具模块导出 |
| `memory/session_memory.py` | 会话记忆，JSON 存储 |
| `memory/__init__.py` | 记忆模块导出 |
| `prompt.py` | System Prompt 构造，Tools Schema 生成 |
| `agent.py` | ReAct Agent 核心逻辑 |
| `main.py` | 主入口，REPL 循环 |

---

## Task 1: 项目初始化与依赖安装

**Files:**
- Modify: `pyproject.toml` (已存在)

- [ ] **Step 1: 安装依赖**

Run: `cd D:/claude-workspace/cli_agent_ && uv sync`
Expected: 生成 .venv 目录和 uv.lock 文件

- [ ] **Step 2: 验证安装**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "import openai; import pydantic; import rich; print('OK')"`
Expected: 输出 OK

---

## Task 2: 配置管理模块

**Files:**
- Create: `config.py`

- [ ] **Step 1: 创建 config.py**

```python
"""配置管理模块"""
import json
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field


class ApiConfig(BaseModel):
    """API 配置"""
    base_url: str
    api_key: str
    model: str = "glm-5"


class Config(BaseModel):
    """应用配置"""
    api: ApiConfig
    allowed_commands: List[str] = Field(default_factory=list)

    @classmethod
    def load(cls, config_path: str = "config.json") -> "Config":
        """从 JSON 文件加载配置"""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)

    def save(self, config_path: str = "config.json") -> None:
        """保存配置到 JSON 文件"""
        path = Path(config_path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.model_dump(), f, indent=2, ensure_ascii=False)

    def add_allowed_command(self, command: str) -> None:
        """添加命令到白名单"""
        command = command.lower().strip()
        if command not in self.allowed_commands:
            self.allowed_commands.append(command)
            self.save()

    def is_command_allowed(self, command: str) -> bool:
        """检查命令是否在白名单中"""
        cmd_name = command.strip().split()[0].lower() if command else ""
        cmd_name = cmd_name.replace(".exe", "")
        return cmd_name in [c.lower() for c in self.allowed_commands]


# 全局配置实例
_config: Optional[Config] = None


def get_config() -> Config:
    """获取全局配置实例"""
    global _config
    if _config is None:
        _config = Config.load()
    return _config


def reload_config() -> Config:
    """重新加载配置"""
    global _config
    _config = Config.load()
    return _config
```

- [ ] **Step 2: 测试配置加载**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "from config import get_config; c = get_config(); print(f'Model: {c.api.model}'); print(f'Commands: {len(c.allowed_commands)}')"`
Expected: 输出 Model: glm-5 和 Commands 数量

- [ ] **Step 3: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add config.py && git commit -m "feat: 添加配置管理模块"
```

---

## Task 3: 工具基类

**Files:**
- Create: `tools/__init__.py`
- Create: `tools/base.py`

- [ ] **Step 1: 创建 tools/base.py**

```python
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
```

- [ ] **Step 2: 创建 tools/__init__.py**

```python
"""工具模块"""
from tools.base import BaseTool, ToolResult
from tools.bash_tool import BashTool
from tools.file_tool import FileReadTool, FileWriteTool, FileDeleteTool, ListFilesTool

__all__ = [
    "BaseTool", "ToolResult",
    "BashTool",
    "FileReadTool", "FileWriteTool", "FileDeleteTool", "ListFilesTool"
]
```

- [ ] **Step 3: 测试工具基类**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "from tools.base import ToolResult; r = ToolResult(True, 'test'); print(f'Success: {r.success}, Output: {r.output}')"`
Expected: 输出 Success: True, Output: test

- [ ] **Step 4: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add tools/ && git commit -m "feat: 添加工具基类"
```

---

## Task 4: Bash 工具（白名单机制）

**Files:**
- Create: `tools/bash_tool.py`

- [ ] **Step 1: 创建 tools/bash_tool.py**

```python
"""Bash 工具实现"""
import subprocess
from typing import Any, Dict

from tools.base import BaseTool, ToolResult


class BashTool(BaseTool):
    """Bash/Shell 命令执行工具"""

    name = "bash"
    description = "执行 shell 命令"

    def __init__(self, allowed_commands: list[str], config_save_callback=None):
        self.allowed_commands = [c.lower() for c in allowed_commands]
        self.config_save_callback = config_save_callback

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

    def run(self, command: str, timeout: int = 60) -> ToolResult:
        """执行命令"""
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
                text=True,
                timeout=timeout
            )

            output = result.stdout
            if result.stderr:
                output += f"\n[stderr]: {result.stderr}"

            return ToolResult(
                success=result.returncode == 0,
                output=output.strip(),
                error=None if result.returncode == 0 else f"退出码: {result.returncode}"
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
                    "description": "要执行的 shell 命令"
                },
                "timeout": {
                    "type": "integer",
                    "description": "执行超时时间（秒）",
                    "default": 60
                }
            },
            "required": ["command"]
        }
```

- [ ] **Step 2: 测试 Bash 工具（白名单内的命令）**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "from tools.bash_tool import BashTool; t = BashTool(['echo']); r = t.run('echo hello'); print(f'Success: {r.success}, Output: {r.output}')"`
Expected: 输出 Success: True, Output: hello

- [ ] **Step 3: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add tools/bash_tool.py && git commit -m "feat: 添加 Bash 工具（白名单机制）"
```

---

## Task 5: 文件操作工具

**Files:**
- Create: `tools/file_tool.py`

- [ ] **Step 1: 创建 tools/file_tool.py**

```python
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
```

- [ ] **Step 2: 更新 tools/__init__.py**

```python
"""工具模块"""
from tools.base import BaseTool, ToolResult
from tools.bash_tool import BashTool
from tools.file_tool import FileReadTool, FileWriteTool, FileDeleteTool, ListFilesTool

__all__ = [
    "BaseTool", "ToolResult",
    "BashTool",
    "FileReadTool", "FileWriteTool", "FileDeleteTool", "ListFilesTool"
]
```

- [ ] **Step 3: 测试文件工具**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "
from tools.file_tool import FileWriteTool, FileReadTool, ListFilesTool
import tempfile
import os

# 在临时目录测试
tmpdir = tempfile.mkdtemp()
w = FileWriteTool()
r = FileReadTool()
l = ListFilesTool()

# 写入测试
result = w.run(os.path.join(tmpdir, 'test.txt'), 'Hello World')
print(f'Write: {result.success}')

# 读取测试
result = r.run(os.path.join(tmpdir, 'test.txt'))
print(f'Read: {result.output}')

# 列出测试
result = l.run(tmpdir)
print(f'List: {result.output}')
"`
Expected: 写入成功，读取返回 Hello World，列出包含 test.txt

- [ ] **Step 4: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add tools/ && git commit -m "feat: 添加文件操作工具"
```

---

## Task 6: 会话记忆系统

**Files:**
- Create: `memory/__init__.py`
- Create: `memory/session_memory.py`

- [ ] **Step 1: 创建 memory/session_memory.py**

```python
"""会话记忆管理"""
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    """工具调用记录"""
    id: str = ""
    name: str = ""
    arguments: Dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    """消息记录"""
    role: str  # user, assistant, system, tool
    content: str = ""
    tool_calls: List[ToolCall] = Field(default_factory=list)
    tool_call_id: Optional[str] = None


class Session(BaseModel):
    """会话数据"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = "新会话"
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    messages: List[Message] = Field(default_factory=list)

    def update_time(self):
        """更新修改时间"""
        self.updated_at = datetime.now().isoformat()


class SessionMemory:
    """会话记忆管理器"""

    def __init__(self, sessions_dir: str = "sessions"):
        self.sessions_dir = Path(sessions_dir)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.current_session: Optional[Session] = None

    def list_sessions(self) -> List[Dict[str, Any]]:
        """列出所有会话"""
        sessions = []
        for file in sorted(self.sessions_dir.glob("*.json"), reverse=True):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                sessions.append({
                    "id": data.get("id", file.stem),
                    "name": data.get("name", "未命名"),
                    "created_at": data.get("created_at", ""),
                    "updated_at": data.get("updated_at", ""),
                    "message_count": len(data.get("messages", [])),
                    "file": str(file)
                })
            except Exception:
                continue
        return sessions

    def create_session(self, name: str = "新会话") -> Session:
        """创建新会话"""
        session = Session(name=name)
        self.current_session = session
        self.save_session()
        return session

    def load_session(self, session_id: str) -> Optional[Session]:
        """加载会话"""
        # 尝试匹配 session_id
        for file in self.sessions_dir.glob(f"{session_id}_*.json"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.current_session = Session(**data)
                return self.current_session
            except Exception:
                continue

        # 尝试直接匹配文件中的 id
        for file in self.sessions_dir.glob("*.json"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("id") == session_id:
                    self.current_session = Session(**data)
                    return self.current_session
            except Exception:
                continue

        return None

    def save_session(self) -> None:
        """保存当前会话"""
        if not self.current_session:
            return

        self.current_session.update_time()
        filename = f"{self.current_session.id}_{self.current_session.created_at[:10]}.json"
        filepath = self.sessions_dir / filename

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.current_session.model_dump(), f, indent=2, ensure_ascii=False)

    def add_message(self, role: str, content: str = "", tool_calls: List[ToolCall] = None, tool_call_id: str = None) -> Message:
        """添加消息"""
        if not self.current_session:
            self.create_session()

        message = Message(
            role=role,
            content=content,
            tool_calls=tool_calls or [],
            tool_call_id=tool_call_id
        )
        self.current_session.messages.append(message)
        self.save_session()
        return message

    def get_messages_for_llm(self) -> List[Dict[str, Any]]:
        """获取 OpenAI 格式的消息列表"""
        if not self.current_session:
            return []

        messages = []
        for msg in self.current_session.messages:
            msg_dict = {"role": msg.role, "content": msg.content}

            if msg.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments, ensure_ascii=False)
                        }
                    }
                    for tc in msg.tool_calls
                ]

            if msg.tool_call_id:
                msg_dict["tool_call_id"] = msg.tool_call_id

            messages.append(msg_dict)

        return messages

    def get_context_summary(self) -> str:
        """获取会话摘要"""
        if not self.current_session:
            return "无活动会话"

        msg_count = len(self.current_session.messages)
        tool_count = sum(len(m.tool_calls) for m in self.current_session.messages)

        return f"会话: {self.current_session.name} | 消息: {msg_count} | 工具调用: {tool_count}"
```

- [ ] **Step 2: 创建 memory/__init__.py**

```python
"""记忆模块"""
from memory.session_memory import SessionMemory, Session, Message, ToolCall

__all__ = ["SessionMemory", "Session", "Message", "ToolCall"]
```

- [ ] **Step 3: 测试会话记忆**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "
from memory.session_memory import SessionMemory
import tempfile

# 使用临时目录
tmpdir = tempfile.mkdtemp()
mem = SessionMemory(tmpdir)
session = mem.create_session('测试会话')
print(f'Created: {session.id}')

mem.add_message('user', '你好')
mem.add_message('assistant', '你好！有什么可以帮你的？')
print(f'Messages: {len(mem.current_session.messages)}')

# 获取 LLM 格式消息
msgs = mem.get_messages_for_llm()
print(f'LLM Messages: {len(msgs)}')
"`
Expected: 创建会话，添加消息，输出消息数量

- [ ] **Step 4: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add memory/ && git commit -m "feat: 添加会话记忆系统"
```

---

## Task 7: Prompt 装配系统

**Files:**
- Create: `prompt.py`

- [ ] **Step 1: 创建 prompt.py**

```python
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
```

- [ ] **Step 2: 测试 Prompt 装配**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "
from prompt import build_system_prompt, build_tools_schema

# 测试系统提示词
sys_prompt = build_system_prompt()
print(f'System Prompt Length: {len(sys_prompt)}')
print('Contains 工作目录:', '当前工作目录' in sys_prompt)

# 测试工具 schema
tools = build_tools_schema()
print(f'Tools Count: {len(tools)}')
print(f'Tool Names: {[t[\"function\"][\"name\"] for t in tools]}')
"`
Expected: 输出 prompt 长度和工具数量

- [ ] **Step 3: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add prompt.py && git commit -m "feat: 添加 Prompt 装配系统"
```

---

## Task 8: ReAct Agent 核心

**Files:**
- Create: `agent.py`

- [ ] **Step 1: 创建 agent.py**

```python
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

    def _save_config(self, key: str, value: Any) -> None:
        """保存配置回调"""
        if key == "allowed_commands":
            self.config.allowed_commands = value
            self.config.save()

    def _print_thinking(self, content: str):
        """打印思考过程"""
        if self.verbose:
            print(f"├── 🤔 [Thinking] {content}")

    def _print_tool_call(self, name: str, args: Dict[str, Any]):
        """打印工具调用"""
        if self.verbose:
            args_str = ", ".join(f"{k}={repr(v)[:50]}" for k, v in args.items())
            print(f"├── 🔧 [Tool Call] {name}({args_str})")

    def _print_tool_result(self, result: str):
        """打印工具结果"""
        if self.verbose:
            # 截断过长的输出
            display = result[:200] + "..." if len(result) > 200 else result
            status = "✅" if '"success": true' in result[:50].lower() else "❌"
            print(f"│   └── {status} {display}")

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
                    arguments = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    arguments = {}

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
```

- [ ] **Step 2: 测试 Agent（简单对话）**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python -c "
from agent import ReactAgent
from memory.session_memory import SessionMemory
import tempfile

tmpdir = tempfile.mkdtemp()
mem = SessionMemory(tmpdir)
mem.create_session('测试')
agent = ReactAgent(mem, verbose=True)

# 测试简单对话（不需要工具调用）
response = agent.run('你好，请简单介绍一下你自己')
print(f'\\nResponse: {response[:100]}...')
"`
Expected: Agent 回复自我介绍

- [ ] **Step 3: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add agent.py && git commit -m "feat: 添加 ReAct Agent 核心实现"
```

---

## Task 9: 主入口与 REPL 循环

**Files:**
- Create: `main.py`

- [ ] **Step 1: 创建 main.py**

```python
"""CLI Agent 主入口"""
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from config import get_config
from memory.session_memory import SessionMemory
from agent import ReactAgent

console = Console()


def print_banner():
    """打印欢迎横幅"""
    banner = """
  ╔═══════════════════════════════════════╗
  ║         CLI Agent v0.1.0              ║
  ║     基于 OpenAI SDK ReAct 实现         ║
  ╚═══════════════════════════════════════╝
    """
    console.print(banner, style="bold cyan")


def select_session(memory: SessionMemory) -> SessionMemory:
    """选择或创建会话"""
    sessions = memory.list_sessions()

    if not sessions:
        console.print("\n📭 没有找到现有会话，创建新会话...", style="yellow")
        name = Prompt.ask("请输入会话名称", default="新会话")
        memory.create_session(name)
        return memory

    # 显示会话列表
    table = Table(title="📁 现有会话")
    table.add_column("序号", style="cyan", justify="center")
    table.add_column("ID", style="dim")
    table.add_column("名称", style="green")
    table.add_column("消息数", justify="right")
    table.add_column("更新时间", style="dim")

    for i, s in enumerate(sessions[:10], 1):
        table.add_row(
            str(i),
            s["id"],
            s["name"],
            str(s["message_count"]),
            s["updated_at"][:16] if s["updated_at"] else "N/A"
        )

    console.print(table)

    # 用户选择
    console.print("\n选项:")
    console.print("  [cyan]1-9[/] - 选择对应会话")
    console.print("  [cyan]n[/] - 创建新会话")
    console.print("  [cyan]q[/] - 退出")

    choice = Prompt.ask("请选择", default="n")

    if choice.lower() == 'q':
        console.print("\n👋 再见！", style="bold green")
        sys.exit(0)
    elif choice.lower() == 'n':
        name = Prompt.ask("请输入会话名称", default="新会话")
        memory.create_session(name)
    elif choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(sessions):
            session_id = sessions[idx]["id"]
            memory.load_session(session_id)
            console.print(f"\n✅ 已加载会话: {memory.current_session.name}", style="green")
        else:
            console.print("\n⚠️ 无效选择，创建新会话", style="yellow")
            memory.create_session()
    else:
        memory.create_session()

    return memory


def print_help():
    """打印帮助信息"""
    help_text = """
[cyan]可用命令:[/]
  /help     - 显示帮助信息
  /status   - 显示当前会话状态
  /clear    - 清屏
  /new      - 创建新会话
  /quit     - 退出程序

[cyan]示例对话:[/]
  • 帮我创建一个 hello.py 文件
  • 列出当前目录下的文件
  • 执行 python --version 命令
    """
    console.print(Panel(help_text, title="帮助", border_style="cyan"))


def main():
    """主函数"""
    print_banner()

    # 加载配置
    try:
        config = get_config()
        console.print(f"\n✅ 配置加载成功", style="green")
        console.print(f"   模型: {config.api.model}")
        console.print(f"   白名单命令: {len(config.allowed_commands)} 个")
    except Exception as e:
        console.print(f"\n❌ 配置加载失败: {e}", style="red")
        sys.exit(1)

    # 初始化记忆系统
    memory = SessionMemory()

    # 选择会话
    select_session(memory)

    # 初始化 Agent
    agent = ReactAgent(memory)

    console.print(f"\n🤖 Agent 已就绪，开始对话吧！输入 /help 查看帮助。\n", style="bold green")

    # REPL 循环
    while True:
        try:
            # 获取用户输入
            user_input = Prompt.ask("\n[bold cyan]You[/]").strip()

            if not user_input:
                continue

            # 处理命令
            if user_input.startswith('/'):
                cmd = user_input.lower()
                if cmd in ['/help', '/h']:
                    print_help()
                elif cmd in ['/status', '/s']:
                    console.print(f"\n📊 {memory.get_context_summary()}", style="cyan")
                elif cmd in ['/clear', '/c']:
                    console.clear()
                elif cmd in ['/new']:
                    name = Prompt.ask("会话名称", default="新会话")
                    memory.create_session(name)
                    agent = ReactAgent(memory)
                    console.print(f"\n✅ 新会话已创建", style="green")
                elif cmd in ['/quit', '/q', '/exit']:
                    memory.save_session()
                    console.print("\n👋 再见！", style="bold green")
                    break
                else:
                    console.print(f"\n⚠️ 未知命令: {user_input}", style="yellow")
                    console.print("输入 /help 查看可用命令")
                continue

            # 运行 Agent
            console.print(f"\n🤖 [bold]Agent[/]:")
            response = agent.run(user_input)
            console.print(f"└── {response}")

            # 保存会话
            memory.save_session()

        except KeyboardInterrupt:
            console.print("\n\n⚠️ 收到中断信号，保存会话中...", style="yellow")
            memory.save_session()
            console.print("👋 再见！", style="bold green")
            break
        except Exception as e:
            console.print(f"\n❌ 错误: {e}", style="red")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 运行 CLI Agent**

Run: `cd D:/claude-workspace/cli_agent_ && uv run python main.py`
Expected: 显示欢迎界面，会话选择，进入 REPL 循环

- [ ] **Step 3: 提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add main.py && git commit -m "feat: 添加主入口与 REPL 循环"
```

---

## Task 10: 集成测试

**Files:**
- Modify: `CLAUDE.md` (更新)

- [ ] **Step 1: 运行完整测试**

手动测试以下场景：

1. 启动程序：`uv run python main.py`
2. 创建新会话
3. 发送 "你好" 测试对话
4. 发送 "列出当前目录文件" 测试 list_files 工具
5. 发送 "读取 config.json 文件" 测试 read_file 工具
6. 发送 "创建一个 test.txt 文件，内容是 hello" 测试 write_file 工具
7. 发送 "/status" 查看会话状态
8. 发送 "/quit" 退出

- [ ] **Step 2: 最终提交**

```bash
cd D:/claude-workspace/cli_agent_ && git add -A && git commit -m "feat: CLI Agent 完成"
```

---

## Self-Review Checklist

**1. Spec Coverage:**
- ✅ 角色定义 - Task 7 prompt.py
- ✅ ReAct 框架说明 - Task 7 prompt.py
- ✅ 能力描述 - Task 7 prompt.py, build_tools_schema
- ✅ 上下文信息 - Task 7 prompt.py
- ✅ 约束条件 - Task 7 prompt.py
- ✅ Tools JSON Schema - Task 3-5, Task 7
- ✅ ReAct 循环 - Task 8 agent.py
- ✅ 工具执行与错误返回 - Task 8 agent.py
- ✅ 白名单机制 - Task 4 bash_tool.py
- ✅ 会话记忆 - Task 6 session_memory.py
- ✅ REPL 交互 - Task 9 main.py

**2. Placeholder Scan:**
- 无 TBD/TODO 占位符
- 所有代码块完整

**3. Type Consistency:**
- `ToolResult` 在 base.py 定义，bash_tool.py 和 file_tool.py 使用一致
- `SessionMemory` 在 session_memory.py 定义，agent.py 使用一致
- 工具名称字符串在 tools 字典和 schema 中一致
