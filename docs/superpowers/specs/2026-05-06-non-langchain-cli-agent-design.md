# CLI Agent 设计文档（非 LangChain 实现）

## 概述

基于 OpenAI SDK 直接实现 ReAct Agent，不依赖 LangChain 框架。系统自行管理 prompt 装配、工具调用循环、上下文管理和错误处理。

## 与 LangChain 实现的核心差异

| 方面 | LangChain 实现 | 本实现 |
|------|---------------|--------|
| LLM 调用 | `langchain-openai.ChatOpenAI` | `openai.OpenAI` 直接调用 |
| 工具绑定 | `llm.bind_tools()` | 手动构造 `tools` 参数 |
| 消息格式 | LangChain Message 类型 | OpenAI 原生 dict 格式 |
| ReAct 循环 | LangChain Agent 抽象 | 手动实现循环逻辑 |
| 工具执行 | LangChain Tool 抽象 | 自定义 BaseTool + 直接调用 |

## 技术栈

- **语言**: Python 3.11+
- **包管理**: uv
- **LLM SDK**: openai（官方库）
- **数据验证**: pydantic
- **终端美化**: rich
- **LLM 后端**: OpenAI 兼容 API (glm-5)

## 项目结构

```
cli_agent_/
├── main.py              # 主入口，REPL 循环
├── config.py            # 配置管理（API、白名单）
├── agent.py             # ReAct Agent 核心逻辑
├── prompt.py            # System Prompt 构造
├── tools/
│   ├── __init__.py
│   ├── base.py          # 工具基类，JSON Schema 生成
│   ├── bash_tool.py     # Bash 工具（Win11 适配，白名单）
│   └── file_tool.py     # 文件读写工具
├── memory/
│   ├── __init__.py
│   └── session_memory.py # 会话记忆（JSON 存储）
├── sessions/            # 会话存储目录
├── config.json          # 用户配置
└── docs/                # 设计文档
```

## 核心组件设计

### 1. Prompt 装配系统 (prompt.py)

#### System Prompt 与 Tools 的关系

OpenAI Function Calling 协议中，`tools` 是 API 调用的**独立参数**，不是嵌在 system prompt 里：

```python
response = client.chat.completions.create(
    model="glm-5",
    messages=messages,        # system prompt 在这里
    tools=tools_schema,       # JSON Schema 是独立参数
    tool_choice="auto"
)
```

**分工：**
- **`tools` 参数**：完整的 JSON Schema（名称、描述、参数类型、required 等）
- **system prompt**：简要的工具列表和能力概述，不重复参数细节

#### System Prompt 结构

```
┌─────────────────────────────────────────────────────────┐
│ 1. 角色定义 (Role)                                       │
│    - 定义 Agent 身份和职责                               │
├─────────────────────────────────────────────────────────┤
│ 2. 目标与框架说明 (Goal & Framework)                     │
│    - ReAct 框架说明                                      │
│    - Thought → Action → Observation 循环描述            │
├─────────────────────────────────────────────────────────┤
│ 3. 能力描述 (Capabilities)                               │
│    - 简要工具列表（详细 Schema 由 tools 参数提供）       │
├─────────────────────────────────────────────────────────┤
│ 4. 上下文信息 (Context)                                  │
│    - 当前工作目录                                        │
│    - 操作系统信息                                        │
├─────────────────────────────────────────────────────────┤
│ 5. 约束条件 (Constraints)                                │
│    - 安全限制                                            │
│    - 非白名单命令需确认                                  │
└─────────────────────────────────────────────────────────┘
```

#### System Prompt 模板

```python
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
- delete_file: 删除文件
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
```

#### Tools Schema 构造

通过 API 的 `tools` 参数传递完整的 JSON Schema：

```python
tools_schema = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "执行 shell 命令",
            "parameters": {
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
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取文件内容",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件路径"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "写入文件内容",
            "parameters": {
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
        }
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "删除文件",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件路径"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "列出目录内容",
            "parameters": {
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
        }
    }
]
```

### 2. ReAct Agent 核心 (agent.py)

#### 消息格式

使用 OpenAI 原生 dict 格式：

```python
messages = [
    {"role": "system", "content": "系统提示词..."},
    {"role": "user", "content": "用户输入..."},
    {"role": "assistant", "content": "助手回复", "tool_calls": [...]},
    {"role": "tool", "tool_call_id": "xxx", "content": "工具结果..."},
]
```

#### ReAct 循环实现

```python
def run(self, user_input: str) -> str:
    # 1. 添加用户消息
    self.messages.append({"role": "user", "content": user_input})

    # 2. ReAct 循环
    for iteration in range(MAX_ITERATIONS):
        # 2.1 调用 LLM
        response = self.client.chat.completions.create(
            model=self.model,
            messages=self.messages,
            tools=self.tools_schema,
            tool_choice="auto"
        )

        assistant_message = response.choices[0].message

        # 2.2 检查是否有工具调用
        if not assistant_message.tool_calls:
            # 没有工具调用，返回最终答案
            self.messages.append({"role": "assistant", "content": assistant_message.content})
            return assistant_message.content

        # 2.3 添加 assistant 消息（包含 tool_calls）
        self.messages.append({
            "role": "assistant",
            "content": assistant_message.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    }
                }
                for tc in assistant_message.tool_calls
            ]
        })

        # 2.4 执行每个工具调用
        for tool_call in assistant_message.tool_calls:
            result = self.execute_tool(tool_call)

            # 2.5 添加工具结果
            self.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result
            })

    return "超过最大迭代次数"
```

### 3. 工具执行与错误返回

```python
def execute_tool(self, tool_call) -> str:
    """执行工具并返回结果"""
    tool_name = tool_call.function.name

    try:
        arguments = json.loads(tool_call.function.arguments)
    except json.JSONDecodeError as e:
        return json.dumps({
            "success": False,
            "error": "参数解析失败",
            "detail": str(e)
        }, ensure_ascii=False)

    if tool_name not in self.tools:
        return json.dumps({
            "success": False,
            "error": f"未知工具: {tool_name}"
        }, ensure_ascii=False)

    try:
        result = self.tools[tool_name].run(**arguments)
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
```

### 4. Bash 工具设计 (tools/bash_tool.py)

#### 白名单机制

```python
class BashTool(BaseTool):
    name = "bash"
    description = "执行 shell 命令"

    def __init__(self, allowed_commands: list[str], config_save_callback):
        self.allowed_commands = [c.lower() for c in allowed_commands]
        self.config_save_callback = config_save_callback  # 保存配置的回调

    def is_command_allowed(self, command: str) -> bool:
        """检查命令是否在白名单中"""
        cmd_name = command.strip().split()[0].lower()
        cmd_name = cmd_name.replace(".exe", "")
        return cmd_name in self.allowed_commands

    def request_approval(self, command: str) -> tuple[bool, bool]:
        """
        请求用户批准
        返回: (是否批准, 是否加入白名单)
        """
        print(f"\n⚠️  命令需要确认: {command}")
        print("  [y] 允许本次执行")
        print("  [a] 允许并加入白名单")
        print("  [n] 拒绝执行")

        choice = input("请选择 [y/a/n]: ").strip().lower()
        if choice == 'y':
            return True, False
        elif choice == 'a':
            return True, True
        return False, False

    def add_to_whitelist(self, command: str):
        """添加命令到白名单"""
        cmd_name = command.strip().split()[0].lower()
        cmd_name = cmd_name.replace(".exe", "")
        if cmd_name not in self.allowed_commands:
            self.allowed_commands.append(cmd_name)
            self.config_save_callback("allowed_commands", self.allowed_commands)

    def run(self, command: str, timeout: int = 60) -> ToolResult:
        if not command:
            return ToolResult(False, "", "命令不能为空")

        # 白名单检查
        if not self.is_command_allowed(command):
            approved, add_to_whitelist = self.request_approval(command)
            if not approved:
                return ToolResult(False, "", "用户拒绝执行")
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
            return ToolResult(False, "", f"执行超时（{timeout}秒）")
        except Exception as e:
            return ToolResult(False, "", f"执行错误: {str(e)}")
```

### 5. 文件操作工具设计 (tools/file_tool.py)

无权限限制，直接操作：

```python
class FileReadTool(BaseTool):
    """文件读取"""
    name = "read_file"
    description = "读取文件内容"

    def run(self, path: str) -> ToolResult:
        target = Path(path).resolve()
        if not target.exists():
            return ToolResult(False, "", f"文件不存在: {path}")
        if not target.is_file():
            return ToolResult(False, "", f"不是文件: {path}")
        try:
            content = target.read_text(encoding="utf-8")
            return ToolResult(True, content)
        except UnicodeDecodeError:
            # 尝试其他编码
            try:
                content = target.read_text(encoding="gbk")
                return ToolResult(True, content)
            except Exception as e:
                return ToolResult(False, "", f"编码错误: {str(e)}")
        except Exception as e:
            return ToolResult(False, "", f"读取错误: {str(e)}")


class FileWriteTool(BaseTool):
    """文件写入"""
    name = "write_file"
    description = "写入文件内容"

    def run(self, path: str, content: str) -> ToolResult:
        target = Path(path).resolve()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return ToolResult(True, f"文件写入成功: {target}")
        except Exception as e:
            return ToolResult(False, "", f"写入错误: {str(e)}")


class FileDeleteTool(BaseTool):
    """文件删除"""
    name = "delete_file"
    description = "删除文件"

    def run(self, path: str) -> ToolResult:
        target = Path(path).resolve()
        if not target.exists():
            return ToolResult(False, "", f"文件不存在: {path}")
        try:
            if target.is_file():
                target.unlink()
            elif target.is_dir():
                import shutil
                shutil.rmtree(target)
            return ToolResult(True, f"删除成功: {target}")
        except Exception as e:
            return ToolResult(False, "", f"删除错误: {str(e)}")


class ListFilesTool(BaseTool):
    """列出目录内容"""
    name = "list_files"
    description = "列出目录内容"

    def run(self, path: str = ".") -> ToolResult:
        target = Path(path).resolve()
        if not target.exists():
            return ToolResult(False, "", f"目录不存在: {path}")
        if not target.is_dir():
            return ToolResult(False, "", f"不是目录: {path}")
        try:
            items = []
            for item in sorted(target.iterdir()):
                item_type = "📁" if item.is_dir() else "📄"
                items.append(f"{item_type} {item.name}")
            return ToolResult(True, "\n".join(items) if items else "目录为空")
        except Exception as e:
            return ToolResult(False, "", f"列出错误: {str(e)}")
```

### 6. 会话记忆 (memory/session_memory.py)

使用 JSON 文件存储会话：

```python
class SessionMemory:
    """会话记忆管理器"""

    def get_messages_for_llm(self) -> list[dict]:
        """获取 OpenAI 格式的消息列表"""
        messages = []
        for msg in self.current_session.messages:
            msg_dict = {"role": msg.role, "content": msg.content}
            if msg.tool_calls:
                msg_dict["tool_calls"] = msg.tool_calls
            if msg.tool_call_id:
                msg_dict["tool_call_id"] = msg.tool_call_id
            messages.append(msg_dict)
        return messages
```

## API 配置

```json
{
    "api": {
        "base_url": "https://api.anthropic.com/v1",
        "api_key": "your-api-key",
        "model": "glm-5"
    },
    "allowed_commands": [
        "dir", "type", "cd", "mkdir", "copy", "move",
        "python", "pip", "git", "npm", "node",
        "echo", "where", "date", "time", "powershell"
    ]
}
```

## 实现阶段

1. 项目初始化与依赖配置
2. 配置管理模块
3. 工具基类与 JSON Schema 生成
4. Prompt 装配系统
5. Bash 工具（含白名单确认）
6. 文件操作工具
7. 会话记忆系统
8. ReAct Agent 核心
9. 主入口与 REPL 循环
10. 集成测试

## 非功能性需求

- **响应时间**: 工具执行超时默认 60 秒
- **安全性**: 非白名单命令需用户确认
- **可扩展性**: 新增工具只需继承 BaseTool 并注册
