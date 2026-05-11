"""CLI Agent 主入口"""
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from config import get_config
from memory.session_memory import SessionMemory
from agent import ReactAgent

console = Console()


def print_banner():
    """打印欢迎横幅"""
    banner = """
  ╔═══════════════════════════════════════╗
  ║         CLI Agent v0.1.0              ║
  ║     基于 Anthropic SDK ReAct 实现       ║
  ╚═══════════════════════════════════════╝
    """
    console.print(banner, style="bold cyan")


def select_session(memory: SessionMemory) -> SessionMemory:
    """选择或创建会话"""
    sessions = memory.list_sessions()

    if not sessions:
        console.print("\n📭 没有找到现有会话，创建新会话...", style="yellow")
        name = Prompt.ask("请输入会话名称", default="新会话")
        memory.create_session(name)
        return memory

    # 显示会话列表
    table = Table(title="📁 现有会话")
    table.add_column("序号", style="cyan", justify="center")
    table.add_column("ID", style="dim")
    table.add_column("名称", style="green")
    table.add_column("消息数", justify="right")
    table.add_column("更新时间", style="dim")

    for i, s in enumerate(sessions[:10], 1):
        table.add_row(
            str(i),
            s["id"],
            s["name"],
            str(s["message_count"]),
            s["updated_at"][:16] if s["updated_at"] else "N/A"
        )

    console.print(table)

    # 用户选择
    console.print("\n选项:")
    console.print("  [cyan]1-9[/] - 选择对应会话")
    console.print("  [cyan]n[/] - 创建新会话")
    console.print("  [cyan]q[/] - 退出")

    choice = Prompt.ask("请选择", default="n")

    if choice.lower() == 'q':
        console.print("\n👋 再见！", style="bold green")
        sys.exit(0)
    elif choice.lower() == 'n':
        name = Prompt.ask("请输入会话名称", default="新会话")
        memory.create_session(name)
    elif choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(sessions):
            session_id = sessions[idx]["id"]
            memory.load_session(session_id)
            console.print(f"\n✅ 已加载会话: {memory.current_session.name}", style="green")
        else:
            console.print("\n⚠️ 无效选择，创建新会话", style="yellow")
            memory.create_session()
    else:
        memory.create_session()

    return memory


def print_help():
    """打印帮助信息"""
    help_text = """
[cyan]可用命令:[/]
  /help     - 显示帮助信息
  /status   - 显示当前会话状态
  /clear    - 清屏
  /new      - 创建新会话
  /quit     - 退出程序

[cyan]示例对话:[/]
  • 帮我创建一个 hello.py 文件
  • 列出当前目录下的文件
  • 执行 python --version 命令
    """
    console.print(Panel(help_text, title="帮助", border_style="cyan"))


def main():
    """主函数"""
    print_banner()

    # 加载配置
    try:
        config = get_config()
        console.print(f"\n✅ 配置加载成功", style="green")
        console.print(f"   模型: {config.api.model}")
        console.print(f"   白名单命令: {len(config.allowed_commands)} 个")
    except Exception as e:
        console.print(f"\n❌ 配置加载失败: {e}", style="red")
        sys.exit(1)

    # 初始化记忆系统
    memory = SessionMemory()

    # 选择会话
    select_session(memory)

    # 初始化 Agent
    agent = ReactAgent(memory)

    console.print(f"\n🤖 Agent 已就绪，开始对话吧！输入 /help 查看帮助。\n", style="bold green")

    # REPL 循环
    while True:
        try:
            # 获取用户输入
            user_input = Prompt.ask("\n[bold cyan]You[/]").strip()

            if not user_input:
                continue

            # 处理命令
            if user_input.startswith('/'):
                cmd = user_input.lower()
                if cmd in ['/help', '/h']:
                    print_help()
                elif cmd in ['/status', '/s']:
                    console.print(f"\n📊 {memory.get_context_summary()}", style="cyan")
                elif cmd in ['/clear', '/c']:
                    console.clear()
                elif cmd in ['/new']:
                    name = Prompt.ask("会话名称", default="新会话")
                    memory.create_session(name)
                    agent = ReactAgent(memory)
                    console.print(f"\n✅ 新会话已创建", style="green")
                elif cmd in ['/quit', '/q', '/exit']:
                    memory.save_session()
                    console.print("\n👋 再见！", style="bold green")
                    break
                else:
                    console.print(f"\n⚠️ 未知命令: {user_input}", style="yellow")
                    console.print("输入 /help 查看可用命令")
                continue

            # 运行 Agent
            console.print(f"\n🤖 [bold]Agent[/]:")
            response = agent.run(user_input)
            # console.print(f"└── {response}")

            # 保存会话
            memory.save_session()

        except KeyboardInterrupt:
            console.print("\n\n⚠️ 收到中断信号，保存会话中...", style="yellow")
            memory.save_session()
            console.print("👋 再见！", style="bold green")
            break
        except Exception as e:
            console.print(f"\n❌ 错误: {e}", style="red")


if __name__ == "__main__":
    main()
