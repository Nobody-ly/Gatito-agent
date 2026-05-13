"""配置管理模块"""
import json
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field


class ApiConfig(BaseModel):
    """API 配置"""
    base_url: str
    api_key: str
    model: str = "glm-5"


class ExtendedThinkingConfig(BaseModel):
    """扩展思考配置"""
    enabled: bool = False
    budget_tokens: int = 10000


class Config(BaseModel):
    """应用配置"""
    api: ApiConfig
    allowed_commands: List[str] = Field(default_factory=list)
    extended_thinking: ExtendedThinkingConfig = Field(
        default_factory=ExtendedThinkingConfig
    )

    @classmethod
    def load(cls, config_path: str = "config.json") -> "Config":
        """从 JSON 文件加载配置"""
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)

    def save(self, config_path: str = "config.json") -> None:
        """保存配置到 JSON 文件"""
        path = Path(config_path)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.model_dump(), f, indent=2, ensure_ascii=False)

    def add_allowed_command(self, command: str) -> None:
        """添加命令到白名单"""
        command = command.lower().strip()
        if command not in self.allowed_commands:
            self.allowed_commands.append(command)
            self.save()

    def is_command_allowed(self, command: str) -> bool:
        """检查命令是否在白名单中"""
        cmd_name = command.strip().split()[0].lower() if command else ""
        cmd_name = cmd_name.replace(".exe", "")
        return cmd_name in [c.lower() for c in self.allowed_commands]


# 全局配置实例
_config: Optional[Config] = None


def get_config() -> Config:
    """获取全局配置实例"""
    global _config
    if _config is None:
        _config = Config.load()
    return _config


def reload_config() -> Config:
    """重新加载配置"""
    global _config
    _config = Config.load()
    return _config
