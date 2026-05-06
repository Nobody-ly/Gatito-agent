"""会话记忆管理"""
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    """工具调用记录"""
    id: str = ""
    name: str = ""
    arguments: Dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    """消息记录"""
    role: str  # user, assistant, system, tool
    content: str = ""
    tool_calls: List[ToolCall] = Field(default_factory=list)
    tool_call_id: Optional[str] = None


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

    def add_message(self, role: str, content: str = "", tool_calls: List[ToolCall] = None, tool_call_id: str = None) -> Message:
        """添加消息"""
        if not self.current_session:
            self.create_session()

        message = Message(
            role=role,
            content=content,
            tool_calls=tool_calls or [],
            tool_call_id=tool_call_id
        )
        self.current_session.messages.append(message)
        self.save_session()
        return message

    def get_messages_for_llm(self) -> List[Dict[str, Any]]:
        """获取 OpenAI 格式的消息列表"""
        if not self.current_session:
            return []

        messages = []
        for msg in self.current_session.messages:
            msg_dict = {"role": msg.role, "content": msg.content}

            if msg.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments, ensure_ascii=False)
                        }
                    }
                    for tc in msg.tool_calls
                ]

            if msg.tool_call_id:
                msg_dict["tool_call_id"] = msg.tool_call_id

            messages.append(msg_dict)

        return messages

    def get_context_summary(self) -> str:
        """获取会话摘要"""
        if not self.current_session:
            return "无活动会话"

        msg_count = len(self.current_session.messages)
        tool_count = sum(len(m.tool_calls) for m in self.current_session.messages)

        return f"会话: {self.current_session.name} | 消息: {msg_count} | 工具调用: {tool_count}"
