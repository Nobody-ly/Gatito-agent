"""会话记忆管理"""
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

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


def convert_to_content_block(block) -> ContentBlock:
    """将 Anthropic SDK 块转换为 ContentBlock"""
    if isinstance(block, dict):
        return ContentBlock(**block)

    block_type = getattr(block, 'type', 'unknown')

    if block_type == "text":
        return ContentBlock(type="text", text=getattr(block, 'text', None))
    elif block_type == "thinking":
        return ContentBlock(
            type="thinking",
            thinking=getattr(block, 'thinking', None),
            signature=getattr(block, 'signature', None)
        )
    elif block_type == "tool_use":
        return ContentBlock(
            type="tool_use",
            id=getattr(block, 'id', None),
            name=getattr(block, 'name', None),
            input=getattr(block, 'input', None)
        )
    elif block_type == "tool_result":
        return ContentBlock(
            type="tool_result",
            tool_use_id=getattr(block, 'tool_use_id', None),
            content=str(getattr(block, 'content', None))
        )
    else:
        # 未知类型，返回通用 ContentBlock
        return ContentBlock(type=block_type)


class Message(BaseModel):
    """消息记录"""
    role: str  # user, assistant
    content: List[ContentBlock] = Field(default_factory=list)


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


# Helper functions
def add_text_block(text: str) -> ContentBlock:
    """创建文本块"""
    return ContentBlock(type="text", text=text)


def add_thinking_block(thinking: str, signature: str = "") -> ContentBlock:
    """创建思考块"""
    return ContentBlock(type="thinking", thinking=thinking, signature=signature)


def add_tool_use_block(id: str, name: str, input: Dict) -> ContentBlock:
    """创建工具调用块"""
    return ContentBlock(type="tool_use", id=id, name=name, input=input)


def add_tool_result_block(tool_use_id: str, content: str) -> ContentBlock:
    """创建工具结果块"""
    return ContentBlock(type="tool_result", tool_use_id=tool_use_id, content=content)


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

    def add_message(self, role: str, content_blocks) -> Message:
        """添加消息"""
        if not self.current_session:
            self.create_session()

        # 转换 Anthropic SDK 块为 ContentBlock
        converted_blocks = []
        for block in content_blocks:
            if isinstance(block, ContentBlock):
                converted_blocks.append(block)
            else:
                converted_blocks.append(convert_to_content_block(block))

        message = Message(
            role=role,
            content=converted_blocks
        )
        self.current_session.messages.append(message)
        self.save_session()
        return message

    def get_messages_for_llm(self) -> List[Dict[str, Any]]:
        """返回 Anthropic 格式的消息列表"""
        if not self.current_session:
            return []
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

    def get_all(self) -> List[Dict[str, Any]]:
        """获取所有消息，与 get_messages_for_llm 相同"""
        return self.get_messages_for_llm()

    def get_context_summary(self) -> str:
        """获取会话摘要"""
        if not self.current_session:
            return "无活动会话"

        msg_count = len(self.current_session.messages)
        block_count = sum(len(m.content) for m in self.current_session.messages)

        return f"会话: {self.current_session.name} | 消息: {msg_count} | 内容块: {block_count}"
