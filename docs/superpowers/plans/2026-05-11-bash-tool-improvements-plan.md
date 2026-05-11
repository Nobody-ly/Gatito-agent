# BashTool 改进实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 优化 BashTool 的 Tool Prompt、工作目录持久化、编码处理和语义错误判断

**Architecture:** 在现有 BashTool 类基础上添加新方法和属性，保持串行执行模式

**Tech Stack:** Python 3.11+, subprocess

---

## 文件变更概览

| 文件 | 变更类型 |
|------|---------|
| `tools/bash_tool.py` | 修改：添加工作目录持久化、语义错误判断、优化 Tool Prompt |

---

## Task 1: Tool Prompt 优化

**Files:**
- Modify: `tools/bash_tool.py:106-121` (_get_parameters_schema 方法)

- [ ] **Step 1: 更新 command 参数的 description**

修改 `tools/bash_tool.py` 第 116-118 行，将：

```python
"command": {
    "type": "string",
    "description": "要执行的 shell 命令"
},
```

替换为：

```python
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
```

- [ ] **Step 2: 测试导入**

Run: `uv run python -c "from tools.bash_tool import BashTool; print('OK')"`
Expected: OK

- [ ] **Step 3: 提交**

```bash
git add tools/bash_tool.py
git commit -m "feat: 优化 BashTool prompt，引导 AI 优先用专用工具"
```

---

## Task 2: 工作目录持久化

**Files:**
- Modify: `tools/bash_tool.py:14-17` (__init__ 方法)
- Modify: `tools/bash_tool.py:60-61` (run 方法)
- Create: `tools/bash_tool.py` (_update_cwd 方法)

- [ ] **Step 1: 在 __init__ 中添加 _cwd 属性**

修改 `tools/bash_tool.py` 第 14-17 行（__init__ 方法），在 `self.config_save_callback = config_save_callback` 后添加：

```python
# 工作目录持久化
self._cwd = None
```

- [ ] **Step 2: 在 run 方法开头添加 cwd 初始化**

修改 `tools/bash_tool.py` 第 60-61 行（run 方法开头），在 `if not command:` 判断前添加：

```python
# 初始化工作目录（首次执行或已重置时）
if self._cwd is None:
    self._cwd = os.getcwd()
```

- [ ] **Step 3: 在 subprocess.run 调用中添加 cwd 参数**

修改 `tools/bash_tool.py` 第 73-78 行（subprocess.run 调用），添加 `cwd=self._cwd`：

```python
result = subprocess.run(
    command,
    shell=True,
    capture_output=True,
    timeout=timeout,
    cwd=self._cwd
)
```

- [ ] **Step 4: 在 import 语句中添加 os**

修改 `tools/bash_tool.py` 第 1-2 行，添加 os import：

```python
"""Bash 工具实现"""
import os
import subprocess
from typing import Any, Dict
```

- [ ] **Step 5: 在 run 方法结尾添加 _update_cwd 调用**

修改 `tools/bash_tool.py` 第 95 行（在 `return ToolResult(...)` 之前），添加：

```python
# 更新工作目录
self._update_cwd(command)
```

- [ ] **Step 6: 添加 _update_cwd 方法**

在 `add_to_whitelist` 方法后（第 58 行后），添加新方法：

```python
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
```

- [ ] **Step 7: 测试导入**

Run: `uv run python -c "from tools.bash_tool import BashTool; print('OK')"`
Expected: OK

- [ ] **Step 8: 提交**

```bash
git add tools/bash_tool.py
git commit -m "feat: 添加工作目录持久化支持 cd 命令"
```

---

## Task 3: 语义错误判断

**Files:**
- Modify: `tools/bash_tool.py:91-95` (run 方法返回值判断)
- Create: `tools/bash_tool.py` (EXPECTED_NONZERO 常量和方法)

- [ ] **Step 1: 添加 EXPECTED_NONZERO 常量**

在 `tools/bash_tool.py` 第 7 行后（import 语句后，class 定义前），添加：

```python
# 语义错误判断：这些命令返回特定退出码不视为错误
EXPECTED_NONZERO = {
    "grep": [1],      # 无匹配项
    "findstr": [1],   # Windows 找不到（类似 grep）
    "diff": [1],      # 有差异
    "find": [1],      # 找不到
    "test": [1],      # 条件不满足
}
```

- [ ] **Step 2: 添加 _is_error 方法**

在 `_update_cwd` 方法后（第 90 行后），添加：

```python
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
```

- [ ] **Step 3: 修改 run 方法中的 success 判断**

修改 `tools/bash_tool.py` 第 91-95 行（return ToolResult 部分），将：

```python
return ToolResult(
    success=result.returncode == 0,
    output=output.strip() if output else "",
    error=None if result.returncode == 0 else f"退出码: {result.returncode}"
)
```

替换为：

```python
is_err = self._is_error(command, result.returncode)
return ToolResult(
    success=not is_err,
    output=output.strip() if output else "",
    error=f"退出码: {result.returncode}" if is_err else None
)
```

- [ ] **Step 4: 测试导入**

Run: `uv run python -c "from tools.bash_tool import BashTool, EXPECTED_NONZERO; print('OK')"`
Expected: OK

- [ ] **Step 5: 提交**

```bash
git add tools/bash_tool.py
git commit -m "feat: 添加语义错误判断，grep/diff 等返回非零不视为错误"
```

---

## Task 4: 清理和测试

**Files:**
- Modify: `tools/bash_tool.py`

- [ ] **Step 1: 验证导入和基本功能**

Run: `uv run python -c "
from tools.bash_tool import BashTool, EXPECTED_NONZERO
bt = BashTool(['python', 'dir'], None)
print('BashTool created')
print('EXPECTED_NONZERO:', EXPECTED_NONZERO)
print('OK')
"`
Expected: 正常输出 OK

- [ ] **Step 2: 检查编码处理是否保留**

确认 run 方法中的 GBK/UTF-8 解码逻辑仍然存在：

```python
try:
    output = result.stdout.decode('gbk', errors='replace') if result.stdout else ""
except Exception:
    output = result.stdout.decode('utf-8', errors='replace') if result.stdout else ""
```

- [ ] **Step 3: 提交**

```bash
git add tools/bash_tool.py
git commit -m "chore: verify bash tool improvements work correctly"
```

---

## 实施检查清单

- [ ] Task 1: Tool Prompt 已优化，引导 AI 用专用工具
- [ ] Task 2: 工作目录持久化，支持 cd 命令
- [ ] Task 3: 语义错误判断，grep/diff 等返回非零不视为错误
- [ ] Task 4: 清理完成，测试通过

---

**Plan complete and saved to `docs/superpowers/plans/2026-05-11-bash-tool-improvements-plan.md`.**

**Two execution options:**

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**
