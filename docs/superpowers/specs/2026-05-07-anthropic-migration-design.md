# Anthropic 协议迁移设计文档

## 概述

将 CLI Agent 从 OpenAI SDK + OpenAI 兼容协议迁移到 Anthropic 原生 SDK + Anthropic 协议，实现完整的 tool_use 工具调用框架。

## 目标

- 使用官方 `anthropic` Python SDK
- 适配 Anthropic 原生 `tool_use` / `tool_result` content block 格式
- 支持 Extended Thinking，思考内容存入 memory
- 重构记忆系统，message 同步到 memory 和 messages
- 工具 schema 采用 Anthropic 格式
- 移除 OpenAI 格式的 tool_calls，改用 content blocks

## 架构设计

### SDK 替换

```python
# 旧：OpenAI SDK
from openai import OpenAI
client = OpenAI(base_url=..., api_key=...)
client.chat.completions.create(model=..., messages=..., tools=...)

# 新：Anthropic SDK
import anthropic
client = anthropic.Anthropic(base_url=..., api_key=...)
client.messages.create(
    model=...,
    system=system_prompt,  # 单独传递
    messages=[...],
    tools=[...],
    thinking={"type": "enabled", "budget_tokens": 10000}
)
```

### 消息格式对比

| OpenAI | Anthropic |
|--------|-----------|
| `messages` (扁平列表) | `messages` (content blocks 嵌套) |
| `tool_calls` (独立字段) | `tool_use` (content block) |
| tool result (独立 role=tool 消息) | `tool_result` (user 消息的 content block) |

### Anthropic Content Block 类型

```python
# text block
{"type": "text", "text": "..."}

# thinking block
{"type": "thinking", "thinking": "...", "signature": "..."}

# tool_use block
{"type": "tool_use", "id": "1", "name": "bash", "input": {"command": "..."}}

# tool_result block
{"type": "tool_result", "tool_use_id": "1", "content": "..."}
```

## 组件设计

### 1. Agent.run() 数据流

```
每轮 ReAct:
  1. messages = memory.get_all()
  2. memory.add(user_input)
  3. messages.append(user_input)
  4. client.messages.create(
       model=...,
       system=system_prompt,  # Anthropic 单独传递，不在 messages 中
       messages=messages,
       tools=tools,
       thinking=thinking_config
     )
  5. 解析 response.content:
     - 如果有 tool_use:
       a. memory.add(assistant + tool_use blocks)     # 先记录 assistant
       b. messages.append(assistant + tool_use blocks)
       c. 执行工具                                         # 再执行工具
       d. memory.add(user + tool_result blocks)         # 最后记录结果
       e. messages.append(user + tool_result blocks)
     - 如果无 tool_use:
       a. memory.add(assistant + text blocks)
       b. messages.append(assistant + text blocks)
       c. 返回结果
```

**注意：Anthropic 协议中 system_prompt 通过 `system` 参数单独传递，不并入 messages 列表，避免与 memory 中的历史消息混淆。**

### 2. Memory 系统重构

```python
class Message(BaseModel):
    role: str  # user, assistant
    content: List[ContentBlock]  # 存储完整的 content blocks

class ContentBlock(BaseModel):
    type: str  # text, thinking, tool_use, tool_result
    text: Optional[str] = None
    thinking: Optional[str] = None
    signature: Optional[str] = None
    id: Optional[str] = None
    name: Optional[str] = None
    input: Optional[Dict] = None
    tool_use_id: Optional[str] = None
    content: Optional[str] = None
```

### 3. Tools Schema (Anthropic 格式)

```python
{
  "name": "bash",
  "description": "执行 Windows CMD 或 PowerShell 命令",
  "input_schema": {
    "type": "object",
    "properties": {
      "command": {
        "type": "string",
        "description": "要执行的 Windows 命令"
      },
      "timeout": {
        "type": "integer",
        "description": "超时时间（秒）"
      }
    },
    "required": ["command"]
  }
}
```

### 4. Extended Thinking 支持

```python
thinking_config = {
    "type": "enabled",
    "budget_tokens": 10000  # 可配置
}

# response.content 中包含 thinking block
for block in response.content:
    if block.type == "thinking":
        # 存储到 memory
```

## ReAct 循环终止条件

- 当 assistant 响应中**无 tool_use block** 时，循环终止
- 超过 MAX_ITERATIONS (20) 时强制终止

## 错误处理

- tool 执行失败：结果返回给 LLM，继续循环
- 参数缺失：返回错误给 LLM，让其重试
- API 错误：抛出异常

## 文件变更

| 文件 | 变更 |
|------|------|
| agent.py | 重构 run() 方法，使用 Anthropic SDK |
| prompt.py | 重构 build_tools_schema()，使用 Anthropic schema 格式 |
| memory/session_memory.py | 重构 Message/ContentBlock 模型 |
| tools/bash_tool.py | 适配 Anthropic 错误格式 |
| config.py | 移除 OpenAI 相关配置，添加 thinking 配置 |
| requirements.txt | 添加 anthropic SDK |

## 测试计划

1. 简单命令测试：`dir`、`type file`
2. 连续工具调用：多个工具依次执行
3. 重复调用测试：模型返回相同 tool_use
4. Extended Thinking：验证 thinking 内容存储
5. 历史消息：验证 memory.get_all() 返回完整历史
6. 迭代限制：验证 MAX_ITERATIONS 生效