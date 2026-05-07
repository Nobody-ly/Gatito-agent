# Anthropic 协议迁移实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 CLI Agent 从 OpenAI SDK 迁移到 Anthropic 原生 SDK，支持 tool_use/tool_result content blocks 和 Extended Thinking。

**Architecture:** 使用官方 anthropic Python SDK，重构 memory 系统支持 Anthropic 消息格式，工具调用通过 content blocks 而非 tool_calls。

**Tech Stack:** Python 3.11+, anthropic SDK, pydantic

---

## 文件变更概览

| 文件 | 变更类型 |
|------|---------|
| `config.py` | 修改：更新 API 配置，添加 thinking 配置 |
| `requirements.txt` | 修改：添加 anthropic SDK |
| `memory/session_memory.py` | 重构：Message/ContentBlock 模型支持 Anthropic 格式 |
| `prompt.py` | 修改：build_tools_schema() 改为 Anthropic schema 格式 |
| `tools/bash_tool.py` | 修改：适配 Anthropic 错误格式 |
| `agent.py` | 重构：使用 Anthropic SDK，重构 run() 方法 |

---

## Task 1: 更新配置和依赖

**Files:**
- Modify: `config.py:1-50`
- Modify: `requirements.txt:1-10`

- [ ] **Step 1: 添加 anthropic SDK 到 requirements.txt**

```
anthropic>=0.40.0
```

- [ ] **Step 2: 更新 config.py 添加 thinking 配置**

```python
# 在 Config 类中添加
self.extended_thinking = config.get("extended_thinking", {
    "enabled": True,
    "budget_tokens": 10000
})

# 更新 get_config() 确保向后兼容
```

- [ ] **Step 3: 提交**

```bash
git add requirements.txt config.py
git commit -m "feat: add anthropic SDK dependency and thinking config"
```

---

## Task 2: 重构 Memory 系统

**Files:**
- Modify: `memory/session_memory.py:1-163`

- [ ] **Step 1: 添加 ContentBlock 模型**

```python
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field

class ContentBlock(BaseModel):
    """Anthropic Content Block"""
    type: str  # text, thinking, tool_use, tool_result
    text: Optional[str] = None
    thinking: Optional[str] = None
    signature: Optional[str] = None
    id: Optional[str] = None
    name: Optional[str] = None
    input: Optional[Dict[str, Any]] = None
    tool_use_id: Optional[str] = None
    content: Optional[str] = None
```

- [ ] **Step 2: 更新 Message 模型**

```python
class Message(BaseModel):
    """消息记录"""
    role: str  # user, assistant
    content: List[ContentBlock] = Field(default_factory=list)
```

- [ ] **Step 3: 添加 helper 方法**

```python
def add_text_block(text: str) -> ContentBlock:
    return ContentBlock(type="text", text=text)

def add_thinking_block(thinking: str, signature: str = "") -> ContentBlock:
    return ContentBlock(type="thinking", thinking=thinking, signature=signature)

def add_tool_use_block(id: str, name: str, input: Dict) -> ContentBlock:
    return ContentBlock(type="tool_use", id=id, name=name, input=input)

def add_tool_result_block(tool_use_id: str, content: str) -> ContentBlock:
    return ContentBlock(type="tool_result", tool_use_id=tool_use_id, content=content)
```

- [ ] **Step 4: 更新 add_message 方法签名**

```python
def add_message(self, role: str, content_blocks: List[ContentBlock]) -> Message:
```

- [ ] **Step 5: 更新 get_messages_for_llm() 返回 Anthropic 格式**

```python
def get_messages_for_llm(self) -> List[Dict[str, Any]]:
    """返回 Anthropic 格式的消息列表"""
    messages = []
    for msg in self.current_session.messages:
        content = []
        for block in msg.content:
            block_dict = {"type": block.type}
            if block.text:
                block_dict["text"] = block.text
            if block.thinking:
                block_dict["thinking"] = block.thinking
            if block.signature:
                block_dict["signature"] = block.signature
            if block.id:
                block_dict["id"] = block.id
            if block.name:
                block_dict["name"] = block.name
            if block.input:
                block_dict["input"] = block.input
            if block.tool_use_id:
                block_dict["tool_use_id"] = block.tool_use_id
            if block.content is not None:
                block_dict["content"] = block.content
            content.append(block_dict)
        messages.append({"role": msg.role, "content": content})
    return messages
```

- [ ] **Step 6: 添加 get_all() 方法**

```python
def get_all(self) -> List[Dict[str, Any]]:
    """获取所有消息，与 get_messages_for_llm 相同"""
    return self.get_messages_for_llm()
```

- [ ] **Step 7: 提交**

```bash
git add memory/session_memory.py
git commit -m "refactor: rewrite memory system for Anthropic content blocks"
```

---

## Task 3: 更新 Tools Schema 为 Anthropic 格式

**Files:**
- Modify: `prompt.py:96-121`

- [ ] **Step 1: 重写 build_tools_schema()**

```python
def build_tools_schema() -> List[Dict[str, Any]]:
    """构建 Anthropic 格式的工具 JSON Schema"""
    bash_schema = {
        "name": "bash",
        "description": "执行 Windows CMD 或 PowerShell 命令。每次只执行一条命令，禁止重复执行。",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "要执行的 Windows 命令（必需）。例如: 'dir', 'type config.json', 'mkdir workspace'"
                },
                "timeout": {
                    "type": "integer",
                    "description": "执行超时时间（秒），默认 60 秒"
                }
            },
            "required": ["command"]
        }
    }
    return [bash_schema]
```

- [ ] **Step 2: 提交**

```bash
git add prompt.py
git commit -m "feat: adopt Anthropic tool schema format"
```

---

## Task 4: 更新 BashTool 错误格式

**Files:**
- Modify: `tools/bash_tool.py:1-80`

- [ ] **Step 1: 查看当前 execute_tool 返回格式**

```python
def run(self, command: str, timeout: int = 60) -> ToolResult:
    # 当前返回 ToolResult(success, output, error)
```

- [ ] **Step 2: 保持 ToolResult 格式不变**

ToolResult 格式保持不变，因为它是在工具内部使用的，最终会包装成 tool_result content block。

- [ ] **Step 3: 提交**

```bash
git add tools/bash_tool.py
git commit -m "chore: bash_tool unchanged - ToolResult used internally"
```

---

## Task 5: 重构 Agent.run() 方法

**Files:**
- Modify: `agent.py:1-252`

- [ ] **Step 1: 更新 imports**

```python
import anthropic
from anthropic import Anthropic
from config import get_config
from tools import BashTool
from tools.base import ToolResult
from memory.session_memory import SessionMemory, ContentBlock, Message
from prompt import build_system_prompt, build_tools_schema
```

- [ ] **Step 2: 替换 OpenAI 客户端初始化**

```python
self.client = Anthropic(
    base_url=self.config.api.base_url,
    api_key=self.config.api.api_key
)
```

- [ ] **Step 3: 删除 OpenAI 格式的 _tools_required_params，改为从 input_schema 推导**

```python
# 不再需要此字典，从 tools_schema 动态获取
```

- [ ] **Step 4: 重写 _print_thinking 等辅助方法**

```python
def _print_thinking(self, content: str):
    if self.verbose:
        print(f"|-- [Thinking] {content}")

def _print_content_block(self, block: Dict):
    if self.verbose:
        block_type = block.get("type", "unknown")
        if block_type == "text":
            text = block.get("text", "")
            print(f"|-- [Text] {text[:100]}...")
        elif block_type == "thinking":
            print(f"|-- [Thinking] ...")
        elif block_type == "tool_use":
            name = block.get("name", "")
            args = block.get("input", {})
            print(f"|-- [Tool Use] {name}({args})")
        elif block_type == "tool_result":
            content = block.get("content", "")[:100]
            print(f"|-- [Tool Result] {content}...")

def _print_tool_result(self, result: str):
    if self.verbose:
        display = result[:200] + "..." if len(result) > 200 else result
        status = "[OK]" if '"success": true' in result[:50].lower() else "[FAIL]"
        print(f"|   `-- {status} {display}")
```

- [ ] **Step 5: 重写 execute_tool 方法**

```python
def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
    if tool_name not in self.tools:
        return '{"success": false, "error": "未知工具: ' + tool_name + '"}'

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
```

- [ ] **Step 6: 重写 run() 方法核心逻辑**

```python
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
        response = self.client.messages.create(
            model=self.model,
            system=build_system_prompt(),
            messages=messages,
            tools=build_tools_schema(),
            thinking=self.config.extended_thinking
        )

        # 5. 解析 response.content
        response_content = []
        has_tool_use = False

        for block in response.content:
            response_content.append(block)

            if block.type == "tool_use":
                has_tool_use = True
                self._print_content_block(block)

        # 打印 thinking blocks
        for block in response.content:
            if block.type == "thinking":
                self._print_thinking("[Extended Thinking]")

        # 打印 text blocks
        for block in response.content:
            if block.type == "text" and block.text:
                self._print_thinking(f"[Text] {block.text[:100]}...")

        # 6. 无 tool_use，结束循环
        if not has_tool_use:
            # 保存 assistant 消息
            self.memory.add_message("assistant", response_content)
            messages.append({"role": "assistant", "content": response_content})
            return response.text if hasattr(response, 'text') else ""

        # 7. 处理 tool_use: 先记录 assistant，再执行工具，最后记录 tool_result
        tool_results = []

        # 收集所有 tool_use blocks
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]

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
```

- [ ] **Step 7: 提交**

```bash
git add agent.py
git commit -m "refactor: migrate agent to Anthropic SDK with tool_use content blocks"
```

---

## Task 6: 集成测试

**Files:**
- Test: `main.py` 交互测试

- [ ] **Step 1: 安装 anthropic SDK**

```bash
uv sync
```

- [ ] **Step 2: 简单命令测试**

```bash
uv run python main.py
# 输入: dir
# 预期: 执行成功，显示目录
```

- [ ] **Step 3: 连续工具调用测试**

```bash
uv run python main.py
# 输入: 先查看当前目录，再查看某个文件
# 预期: 多个工具依次执行
```

- [ ] **Step 4: Extended Thinking 验证**

观察日志，确认 thinking blocks 被正确处理。

---

## 实施检查清单

- [ ] Task 1: config.py 更新，anthropic SDK 添加
- [ ] Task 2: memory/session_memory.py ContentBlock 模型
- [ ] Task 3: prompt.py Anthropic schema
- [ ] Task 4: tools/bash_tool.py (无变更)
- [ ] Task 5: agent.py Anthropic SDK 重构
- [ ] Task 6: 集成测试通过

---

**Plan complete and saved to `docs/superpowers/plans/2026-05-07-anthropic-migration-plan.md`. Two execution options:**

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**