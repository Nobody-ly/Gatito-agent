# React Loop 重构设计文档

## 目标

重构 agent.py 的 ReAct 循环部分，实现清晰的消息管理、记忆管理和输出展示。

## 核心原则

1. **每轮重建 messages**：messages 列表每轮从 memory 重建，避免累积混乱
2. **清晰输出格式**：分块输出，按 Thinking → Tool Call(+Result) → Response 顺序
3. **配对展示**：Tool Use 和 Tool Result 配对展示，保持关联性

## 消息管理

### 消息流设计

```
每轮 ReAct 循环：
  1. messages = [system] + memory.get_all()     # 从 memory 重建
  2. 添加当前 user input 到 memory
  3. 添加当前 user input 到 messages
  4. 调用 LLM
  5. 解析 response.content:
     - 保存 assistant 消息到 memory
     - 保存 assistant 消息到 messages
     - 如果有 tool_use:
       a. 执行工具
       b. 保存 tool_result 到 memory
       c. 保存 tool_result 到 messages
     - 如果无 tool_use:
       a. 返回最终结果
  6. 循环直到无 tool_use 或达到最大迭代次数
```

### Memory vs Messages

| 数据结构 | 用途 | 生命周期 |
|---------|------|---------|
| `memory` | 持久化存储 | 跨会话 |
| `messages` | 传递给 LLM | 单轮 |

## 输出格式

### 单轮输出格式

```
================================================================================
                              [ 迭 代 1 ]
================================================================================

--------------------------------------------------------------------------------
  [ Thinking ]
--------------------------------------------------------------------------------
Thinking 内容完整显示（不截断）


--------------------------------------------------------------------------------
  [ Tool Call ]
--------------------------------------------------------------------------------
  -> bash({"command": "..."})
     [Result] {"success": true, "output": "...截断显示...", "error": null}


--------------------------------------------------------------------------------
  [ Response ]
--------------------------------------------------------------------------------
Response 内容完整显示（不截断）

================================================================================
                            [ 迭 代 1 完 成 ]
================================================================================
```

### 多轮输出格式

```
================================================================================
                              [ 迭 代 1 ]
================================================================================
[Thinking 区块]
[Tool Call 1 -> Result 1 配对]
[Tool Call 2 -> Result 2 配对]（如果有多次工具调用）

================================================================================
                              [ 迭 代 2 ]
================================================================================
[Thinking 区块]
[Tool Call -> Result 配对]

================================================================================
                          [ 迭 代 3 完 成 ]
================================================================================
[Response 区块]
```

### 输出规范

| 元素 | 分隔线 | 截断 | 缩进 |
|------|-------|------|------|
| 轮次标题 | 80个 `=` | - | 居中 |
| Thinking | 40个 `-` | 不截断 | 2空格 |
| Tool Call | 40个 `-` | 不截断 | 2空格 |
| Tool Result | - | 截断200字符 | 5空格 |
| Response | 40个 `-` | 不截断 | 2空格 |
| 轮次结束 | 80个 `=` | - | 居中 |

### 轮次间隔

- 轮次之间间隔 **2 行空行**

## 打印方法设计

```python
def _print_iteration_start(iteration: int):
    """打印迭代开始标记"""
    print("\n" + "="*80)
    print(f"{'':^40}[ 迭 代 {iteration} ]{'':^40}")
    print("="*80 + "\n")

def _print_thinking(content: str):
    """打印 Thinking 内容"""
    print("-"*80)
    print("  [ Thinking ]")
    print("-"*80)
    print(content)

def _print_tool_call(name: str, args: dict):
    """打印 Tool Call"""
    print("-"*80)
    print("  [ Tool Call ]")
    print("-"*80)
    print(f"  -> {name}({args})")

def _print_tool_result(result: str):
    """打印 Tool Result（配对在 Tool Call 后）"""
    display = result[:200] + "..." if len(result) > 200 else result
    print(f"     [Result] {display}")

def _print_response(content: str):
    """打印 Response 内容"""
    print("-"*80)
    print("  [ Response ]")
    print("-"*80)
    print(content)

def _print_iteration_end(iteration: int, completed: bool = False):
    """打印迭代结束标记"""
    status = " 完 成 " if completed else ""
    print("\n" + "="*80)
    print(f"{'':^40}[ 迭 代 {iteration}{status} ]{'':^40}")
    print("="*80 + "\n\n")  # 两行空行间隔
```

## 数据结构

### 迭代结果

```python
class IterationResult:
    thinking: Optional[str] = None  # 合并后的 Thinking 内容
    tool_calls: List[ToolCallPair] = []  # [(tool_use, tool_result), ...]
    text: Optional[str] = None  # 最终回复
    has_tool_use: bool = False
    iteration: int = 0
```

## 实现步骤

1. 定义 `IterationResult` 数据结构
2. 实现各个 `_print_*` 方法
3. 重构 `run()` 方法的核心循环
4. 简化消息管理逻辑
5. 移除无用的旧方法和变量

## 移除的代码

- 删除 `_print_separator`
- 删除 `_print_stream_start`
- 删除 `_print_stream_end`
- 删除 `_print_content_block`（被新方法替代）
- 删除 `_print_thinking`（用新方法替代）
