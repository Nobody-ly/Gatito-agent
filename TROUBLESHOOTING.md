# Troubleshooting Notes

## LLM 调用卡住：读取 user input 后无输出

### 现象

- CLI 可以正常启动，也能读取用户输入。
- 输入内容后进入 LLM 调用阶段，程序长时间无输出。
- `Ctrl+C` 有时不能及时恢复交互。
- 使用 `httpx` 直接调用同一个 API 可以正常返回。
- 简化版 `test_api.py` 不带 tools/thinking 参数时可以正常返回。

### 排查结论

问题不在 user input，也不在基础网络连通性，而在 Agent 发出的 Anthropic Messages 请求参数组合。

当前 `config.json` 没有显式配置 `extended_thinking` 时，`config.py` 里的默认值曾经是：

```python
enabled: bool = True
budget_tokens: int = 10000
```

因此 Agent 每次都会发送 `thinking` 参数。与此同时，Agent 的 `max_tokens` 是 `8192`，但 thinking budget 是 `10000`，预算大于最大输出 token。对于真实 Anthropic Claude 端点，这类参数会被严格校验；对于 OpenAI/Anthropic 兼容代理服务，则可能表现为请求已建立但服务端迟迟不返回，从外部看就是“卡住”。

这也解释了为什么 `httpx` 直接测试能通：直接测试通常只发送最小 chat/messages 请求，没有携带 `tools` 和 `thinking` 等 Anthropic 扩展字段。

### 修改方式

1. `extended_thinking.enabled` 默认改为 `False`。
2. 关闭 thinking 时，完全不发送 `thinking` 字段，而不是发送 `{"type": "disabled"}`。
3. 只有显式开启 thinking 时才发送该字段。
4. 开启 thinking 时，将 `budget_tokens` 限制到小于 `max_tokens`。

核心逻辑位于 `agent.py` 的 `_build_request_kwargs()`：

```python
if self.config.extended_thinking.enabled:
    request_kwargs["thinking"] = {
        "type": "enabled",
        "budget_tokens": min(
            self.config.extended_thinking.budget_tokens,
            DEFAULT_MAX_TOKENS - 1,
        ),
    }
```

### 后续建议

- 本地真实 `config.json` 不应提交到仓库。
- 仓库中保留 `config.example.json` 更安全。
- 如果真实 API key 曾被提交到远端，应立即轮换。

## 流式读取后没有正常输出内容

### 现象

- 新版本启用 session 管理和 streaming 后，请求似乎完成得很快。
- CLI 没有正常展示 LLM 的文本内容，像是直接跳过。

### 根因

这里有两个问题叠在一起。

第一个问题在 session 写入。新版本为了即时保存会先把 user input 写入 memory，但传入的是 `dict`：

```python
{"type": "text", "text": "..."}
```

旧的 `SessionMemory.add_message()` 只正确处理 `ContentBlock` 或 Anthropic SDK 对象。遇到 `dict` 时会走 `getattr(block, "type", "unknown")`，结果把真实 user input 存成：

```python
{"type": "unknown"}
```

后续从 session 读取历史再发给 LLM 时，就丢失了用户文本。

第二个问题在流式返回结构。原流式实现手动监听 `content_block_*` 事件，并自己组装 `response.content`。但组装出的 block 也是 `dict`：

```python
{"type": "text", "text": "..."}
```

而后续解析逻辑使用的是 Anthropic SDK 对象访问方式：

```python
block.type
block.text
block.name
```

两边结构不一致，会导致文本块、工具调用块解析失败。更稳的方式是让 Anthropic SDK 自己聚合最终 message。

### 修改方式

`SessionMemory` 先支持 dict 到 `ContentBlock` 的转换：

```python
if isinstance(block, dict):
    return ContentBlock(**block)
```

Agent 写入 user input 和 tool result 时也直接使用 `ContentBlock`，避免隐式结构不一致。

流式分支改为：

```python
with self.client.messages.stream(**self._build_request_kwargs(messages)) as stream:
    return stream.get_final_message()
```

这样 `messages.create()` 和 `messages.stream()` 最终都返回 SDK 原生 message，后续的 session 存储、文本展示、工具调用解析可以共用同一套逻辑。
