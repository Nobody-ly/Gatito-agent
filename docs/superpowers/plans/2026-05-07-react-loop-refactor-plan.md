# React Loop 重构实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重构 agent.py 的 ReAct 循环，实现清晰的消息管理、记忆管理和分块输出展示。

**Architecture:**
- 使用非流式 API 调用（`messages.create` 而非 `messages.stream`）
- 每轮从 memory 重建 messages 列表
- 分块输出：Thinking → Tool Call(+Result) → Response

**Tech Stack:** Python 3.11+, anthropic SDK, pydantic

---

## 文件变更概览

| 文件 | 变更类型 |
|------|---------|
| `agent.py` | 重构：删除旧方法，添加新方法，重构 run() 循环 |

---

## Task 1: 添加打印方法

**Files:**
- Modify: `agent.py:49-120`

- [ ] **Step 1: 替换现有打印方法**

删除以下旧方法：
- `_print_separator`
- `_print_stream_start`
- `_print_stream_end`
- `_print_content_block`
- `_print_thinking`

添加新方法：

```python
def _print_iteration_start(self, i: int):
    """打印迭代开始标记"""
    print(f"\n{'='*80}\n{'[ 迭 代 ' + str(i) + ' ]':^80}\n{'='*80}\n")

def _print_thinking(self, content: str):
    """打印 Thinking 内容"""
    print(f"  [ Thinking ]\n  {content}\n")

def _print_tool_call(self, name: str, args: dict):
    """打印 Tool Call"""
    print(f"  [ Tool Call ]\n  -> {name}({args})")

def _print_tool_result(self, result: str):
    """打印 Tool Result（配对在 Tool Call 后）"""
    display = result[:200] + "..." if len(result) > 200 else result
    print(f"     Result: {display}\n")

def _print_response(self, content: str):
    """打印 Response 内容"""
    print(f"  [ Response ]\n  {content}\n")
```

- [ ] **Step 2: 删除无用的 import 和变量**

检查并删除：
- 第172行的 `text_output = []`（未使用）

- [ ] **Step 3: 提交**

```bash
git add agent.py
git commit -m "refactor: add new print methods for clear output"
```

---

## Task 2: 重构 run() 方法 - 基础结构

**Files:**
- Modify: `agent.py:144-267`

- [ ] **Step 1: 替换 run() 方法开头**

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

    # ReAct 循环
    for iteration in range(MAX_ITERATIONS):
        # 4. 调用 LLM
        thinking_param = (
            {"type": "enabled", "budget_tokens": self.config.extended_thinking.budget_tokens}
            if self.config.extended_thinking.enabled
            else {"type": "disabled"}
        )

        response = self.client.messages.create(
            model=self.model,
            max_tokens=DEFAULT_MAX_TOKENS,
            system=build_system_prompt(),
            messages=messages,
            tools=build_tools_schema(),
            thinking=thinking_param,
            timeout=DEFAULT_TIMEOUT
        )

        # 5. 解析 response.content，分类收集
        thinking_blocks = []
        tool_use_blocks = []
        text_blocks = []
        response_content = []

        for block in response.content:
            response_content.append(block)
            if block.type == "thinking" and block.thinking:
                thinking_blocks.append(block.thinking)
            elif block.type == "tool_use":
                tool_use_blocks.append(block)
            elif block.type == "text" and block.text:
                text_blocks.append(block.text)

        # 6. 保存 assistant 消息
        self.memory.add_message("assistant", response_content)
        messages.append({"role": "assistant", "content": response_content})

        # 7. 输出本轮内容
        self._print_iteration_start(iteration + 1)

        # 打印 Thinking（合并）
        if thinking_blocks:
            combined_thinking = "\n".join(thinking_blocks)
            self._print_thinking(combined_thinking)

        # 8. 处理工具调用（配对展示）
        tool_results = []
        for block in tool_use_blocks:
            tool_name = block.name
            arguments = block.input or {}

            self._print_tool_call(tool_name, arguments)

            # 执行工具
            if tool_name == "bash" and "command" not in arguments:
                result = '{"success": false, "error": "缺少必需参数 command"}'
            else:
                result = self.execute_tool(tool_name, arguments)

            self._print_tool_result(result)

            # 保存 tool_result
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result
            })

        # 保存 tool_result 到 memory 和 messages
        if tool_results:
            self.memory.add_message("user", [ContentBlock(**tr) for tr in tool_results])
            messages.append({"role": "user", "content": tool_results})

        # 9. 无工具调用，输出 Response 并结束
        if not tool_use_blocks:
            if text_blocks:
                combined_text = "\n".join(text_blocks)
                self._print_response(combined_text)
                return combined_text
            return ""

        # 10. 有工具调用，进入下一轮循环

    return "抱歉，处理过程中超过了最大迭代次数。"
```

- [ ] **Step 2: 提交**

```bash
git add agent.py
git commit -m "refactor: rewrite run() method with clear message management"
```

---

## Task 3: 清理和测试

**Files:**
- Modify: `agent.py`

- [ ] **Step 1: 清理无用代码**

检查并确保：
- 没有未使用的变量（如 `text_output`）
- 没有遗留的旧方法引用
- import 语句干净

- [ ] **Step 2: 测试运行**

```bash
uv run python -c "from agent import ReactAgent; print('Import OK')"
```

- [ ] **Step 3: 提交**

```bash
git add agent.py
git commit -m "chore: cleanup unused code and verify imports"
```

---

## 实施检查清单

- [ ] Task 1: 新打印方法已添加，旧方法已删除
- [ ] Task 2: run() 方法已重构，消息管理清晰
- [ ] Task 3: 代码清理完成，测试通过

---

**Plan complete and saved to `docs/superpowers/plans/2026-05-07-react-loop-refactor-plan.md`. Two execution options:**

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**