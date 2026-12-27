"""Rich UI components for the Harness CLI.

Contains all terminal rendering: banner, input prompt, spinner, approval
dialog, tool call/output display, agent response, usage footer, plan table,
and info/error messages.

The ``format_args`` helper is shared by ``get_approval`` and
``show_tool_call`` so argument summarisation lives in one place.
"""

import os
from contextlib import contextmanager
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

console = Console()


def format_args(args: dict) -> str:
    """Summarise a dict of tool arguments into a single-line display string.

    Long values are truncated to keep the terminal readable.  Used by both
    ``get_approval`` and ``show_tool_call``.
    """
    return ", ".join(
        f"{k}={repr(v) if len(str(v)) <= 80 else repr(str(v)[:77] + '...')}"
        for k, v in args.items()
    )


def show_banner(model: str):
    """Display the startup header with active model and working directory."""
    cwd = os.getcwd()
    header = Text()
    header.append("Harness ", style="bold cyan")
    header.append("CLI\n", style="bold white")
    header.append(f"Model: ", style="dim")
    header.append(f"{model}\n", style="green")
    header.append(f"CWD:   ", style="dim")
    header.append(f"{cwd}\n", style="white")
    header.append("Commands: ", style="dim")
    header.append("/clear", style="yellow")
    header.append(" to reset history · ", style="dim")
    header.append("exit", style="yellow")
    header.append(" or ", style="dim")
    header.append("quit", style="yellow")
    header.append(" to leave", style="dim")

    console.print(Panel(header, border_style="cyan", padding=(0, 2)))


def get_user_input() -> str:
    """Prompt the user for input with a styled indicator."""
    console.print()
    try:
        return console.input("[bold cyan]❯ [/bold cyan]").strip()
    except (KeyboardInterrupt, EOFError):
        return "exit"


@contextmanager
def thinking(label: str = "Thinking..."):
    """Show a spinner while waiting on the LLM or a tool."""
    try:
        with console.status(f"[bold cyan]{label}[/bold cyan]", spinner="dots"):
            yield
    except KeyboardInterrupt:
        console.print("\n[dim]Cancelled.[/dim]")
        raise


def get_approval(tool_name: str, args: dict) -> str:
    """Prompt the user for y/n/a approval before running a tool.

    Returns 'y', 'n', or 'a' (always for this tool this session).
    """
    arg_summary = format_args(args)
    console.print()
    console.print(
        f"[bold yellow]? Approve[/bold yellow] [bold cyan]{tool_name}[/bold cyan]"
        f"([dim]{arg_summary}[/dim])?"
    )
    while True:
        try:
            prompt = Text()
            prompt.append("❯ ", style="bold cyan")
            prompt.append("[", style="dim")
            prompt.append("y", style="bold")
            prompt.append("]es / ", style="dim")
            prompt.append("[", style="dim")
            prompt.append("n", style="bold")
            prompt.append("]o / ", style="dim")
            prompt.append("[", style="dim")
            prompt.append("a", style="bold")
            prompt.append("]lways: ", style="dim")
            choice = console.input(prompt).strip().lower()
        except (KeyboardInterrupt, EOFError):
            return "n"
        if choice in ("y", "yes"):
            return "y"
        if choice in ("n", "no"):
            return "n"
        if choice in ("a", "always"):
            return "a"
        console.print("[dim]Please answer y, n, or a.[/dim]")


def show_tool_call(name: str, args: dict):
    """Display the tool being invoked and its arguments."""
    arg_summary = format_args(args)
    console.print(f"  [bold yellow]⚡ {name}[/bold yellow]([dim]{arg_summary}[/dim])")


def show_tool_output(output: str, max_lines: int = 12):
    """Display truncated tool output in a subtle box so long files don't flood the terminal."""
    lines = output.splitlines()
    if len(lines) > max_lines:
        preview = "\n".join(lines[:max_lines])
        preview += f"\n... ({len(lines) - max_lines} more lines)"
    else:
        preview = output

    console.print(
        Panel(
            Text(preview.strip() or "(no output)", style="dim"),
            border_style="bright_black",
            padding=(0, 1),
        )
    )


def show_agent_response(content: str):
    """Render the agent's Markdown response with syntax-highlighted code blocks."""
    if not content:
        return
    console.print()
    console.print(
        Panel(
            Markdown(content),
            title="[bold green]Agent[/bold green]",
            title_align="left",
            border_style="green",
            padding=(0, 2),
        )
    )


def show_usage(usage: dict):
    """Display a compact token usage footer."""
    parts = [
        f"in: {usage.get('prompt_tokens', 0)}",
        f"out: {usage.get('completion_tokens', 0)}",
    ]
    if usage.get("reasoning_tokens"):
        parts.append(f"reasoning: {usage['reasoning_tokens']}")
    if usage.get("cached_tokens"):
        parts.append(f"cached: {usage['cached_tokens']}")

    console.print(Rule(" · ".join(parts), style="dim", align="right"))


def show_plan(plan):
    """Render the active plan as a clean table."""
    console.print()
    table = Table(title="Active Plan", border_style="cyan", header_style="bold cyan")
    table.add_column("ID", style="dim", width=4)
    table.add_column("Status", width=14)
    table.add_column("Step")
    table.add_column("Notes", style="dim")
    for step in plan.steps:
        status_style = {"pending": "yellow", "in_progress": "cyan", "done": "green"}[step.status]
        table.add_row(
            str(step.id),
            f"[{status_style}]{step.status}[/{status_style}]",
            step.title,
            step.notes or "",
        )
    console.print(table)


def show_info(message: str):
    console.print(f"[dim]{message}[/dim]")


def show_error(message: str):
    console.print(f"[bold red]Error:[/bold red] {message}")
