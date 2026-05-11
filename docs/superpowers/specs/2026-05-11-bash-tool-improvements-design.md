# BashTool 改进设计文档

## 目标

优化 BashTool 在 Windows 环境下的使用体验，提高 Agent 执行 bash 命令的准确性和输出可读性。

## 改进项

### 1. Tool Prompt 优化

**目的：** 引导 AI 优先使用专用工具，而非用 bash 解决一切。

**改动：** 修改 `BashTool._get_parameters_schema()` 中的 description 字段：

```python
BASH_TOOL_DESCRIPTION = """执行 shell 命令并返回输出。

重要：以下操作请优先使用专用工具，而非 bash 命令：
- 读取文件内容：使用其他工具（而非 cat/head/tail）
- 搜索文件：使用其他工具（而非 find/ls）

# 执行规范
- 独立命令可串行执行
- 包含空格的路径用双引号包裹：cd "path with spaces"
- 长时间命令建议拆分或检查

# 超时
- 默认超时 60 秒，可通过 timeout 参数指定
"""
```

### 2. 工作目录持久化

**目的：** 支持 `cd` 后继续在新目录操作。

**改动：**
- `BashTool.__init__()` 添加 `self._cwd = os.getcwd()`
- `BashTool.run()` 执行时传入 `cwd=self._cwd`
- 执行后检查命令是否为 `cd`，如果是则更新 `self._cwd`

```python
def run(self, command: str, timeout: int = 60) -> ToolResult:
    # ...
    result = subprocess.run(command, shell=True, cwd=self._cwd, ...)
    self._update_cwd(command)
    return result

def _update_cwd(self, command: str):
    """检查并更新工作目录"""
    if command.strip().startswith("cd "):
        # 提取目标目录，更新 self._cwd
        pass
```

### 3. 编码处理

**目的：** 改善 Windows GBK/UTF-8 乱码问题。

**改动：** 保持现有 `decode('gbk', errors='replace')` 优先策略，增加 UTF-8 fallback：

```python
try:
    output = result.stdout.decode('gbk', errors='replace') if result.stdout else ""
except Exception:
    output = result.stdout.decode('utf-8', errors='replace') if result.stdout else ""
```

### 4. 语义错误判断

**目的：** 某些命令返回非零退出码不等于错误。

**改动：** 添加已知命令的特殊判断：

```python
# 这些命令返回特定退出码不视为错误
EXPECTED_NONZERO = {
    'grep': [1],   # 无匹配
    'diff': [1],   # 有差异
    'findstr': [1], # Windows 找不到（类似 grep）
}

def _is_error(self, command: str, returncode: int) -> bool:
    if returncode == 0:
        return False
    cmd_name = command.strip().split()[0].lower()
    return returncode not in EXPECTED_NONZERO.get(cmd_name, [])
```

## 暂不实施

- **输出截断** - 后续按需添加

## 文件变更

| 文件 | 变更 |
|------|------|
| `tools/bash_tool.py` | 上述所有改进 |

## 实施顺序

1. Tool Prompt 优化
2. 工作目录持久化
3. 编码处理
4. 语义错误判断
