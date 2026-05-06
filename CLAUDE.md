# CLI Agent（非 LangChain 实现）

基于 OpenAI SDK 直接实现 ReAct Agent，不依赖 LangChain 框架。

## 项目信息

- **Python版本**: 3.11+
- **包管理器**: uv
- **LLM**: OpenAI 兼容 API (glm-5)
- **运行方式**: 使用 `uv run` 执行

## 快速开始

```bash
# 安装依赖
uv sync

# 启动 CLI Agent
uv run python main.py

# 运行单个文件
uv run python <file_path>
```

## 功能特性

- 🤖 ReAct Agent 架构（非 LangChain 实现）
- 📝 自定义 Prompt 装配系统
- 🔧 OpenAI Function Calling 工具调用
- 💾 跨会话记忆（JSON 存储）
- 🔒 命令白名单权限控制
- 💬 REPL 交互界面

## 项目结构

```
cli_agent_/
├── main.py              # 主入口，REPL 循环
├── config.py            # 配置管理
├── agent.py             # ReAct Agent 核心
├── prompt.py            # Prompt 装配系统
├── tools/               # 工具模块
│   ├── base.py          # 工具基类
│   ├── bash_tool.py     # Bash 工具（白名单）
│   └── file_tool.py     # 文件读写工具
├── memory/              # 记忆系统
│   └── session_memory.py
├── sessions/            # 会话存储
├── config.json          # 用户配置
└── docs/                # 设计文档
```

## 配置说明

编辑 `config.json`:
```json
{
  "api": {
    "base_url": "https://aicoding.bwits.cn:90/v1",
    "api_key": "your-api-key",
    "model": "glm-5"
  },
  "allowed_commands": ["dir", "type", "python", ...]
}
```

## REPL 命令

| 命令 | 说明 |
|------|------|
| `/help` | 显示帮助信息 |
| `/status` | 显示当前会话状态 |
| `/new` | 创建新会话 |
| `/quit` | 退出程序 |

## 权限模型

**命令执行:**
- 白名单命令: 直接执行
- 非白名单命令: 用户确认（可选加入白名单）

## 开发指南

### 环境设置

```bash
# 安装依赖
uv sync

# 激活虚拟环境
.venv\Scripts\activate  # Windows
```

### 运行项目

```bash
# 启动 CLI Agent
uv run python main.py

# 运行单个文件
uv run python <file_path>
```

### 开发规范

- 使用类型注解
- 函数/类添加 docstring
- 模块化设计，单一职责

## 核心设计

### 与 LangChain 实现的差异

| 方面 | LangChain | 本实现 |
|------|-----------|--------|
| LLM 调用 | langchain-openai | openai SDK 直接调用 |
| 工具绑定 | llm.bind_tools() | 手动构造 tools 参数 |
| 消息格式 | LangChain Message 类型 | OpenAI 原生 dict 格式 |
| ReAct 循环 | Agent 抽象 | 手动实现循环逻辑 |

### Prompt 装配结构

```
System Prompt:
├── 角色定义
├── ReAct 框架说明
├── 能力描述（工具列表）
├── 上下文信息
└── 约束条件
```

### 工具调用

- 使用 OpenAI Function Calling 协议
- 错误反馈：使用 OpenAI tool message 格式返回错误信息
