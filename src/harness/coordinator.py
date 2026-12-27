"""Coordinator: read-only parallel sub-agents for codebase exploration.

The coordinator owns the plan, message history, and the single Rich spinner.
Sub-agents run in worker threads with isolated message loops, a strict step
cap, and read-only tools only.  They never call ``ui.thinking()`` /
``console.status()`` and never prompt ``stdin``, so concurrent threads never
collide with the coordinator's Rich display or the human approval gate.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

from .llm import call_llm
from .tools import TOOLS, TOOL_SCHEMAS
from .permission import PermissionPolicy, PermissionDecision
from . import ui

# Read-only toolset exposed to sub-agents.  write_file / edit_file /
# write_plan / delegate_tasks are deliberately excluded: no writes and no
# recursion from sub-agents.
SUBAGENT_TOOL_NAMES = frozenset({"read_file", "read_skill", "bash"})

SUBAGENT_TOOL_SCHEMAS = [
    schema for schema in TOOL_SCHEMAS
    if schema["function"]["name"] in SUBAGENT_TOOL_NAMES
]

MAX_STEPS = 8

SUBAGENT_SYSTEM_PROMPT = f"""
You are a read-only codebase exploration sub-agent running inside the
Harness coordinator on Windows (cmd.exe). Current working directory:
{os.getcwd()}

You have read-only tools only:
- read_file(path): read a file and return its contents.
- read_skill(name): read a skill's instructions.
- bash(command): run a safe read-only cmd.exe command (dir, findstr, type,
  etc.). Destructive or risky commands are rejected automatically; you will
  receive an error string instead of a prompt.

Explore the codebase and answer the task concisely. You may not write, edit,
or delete files, and you may not ask a human for approval. When you have
enough information, give your final answer as plain text (no further tool
calls).
"""


def run_subagent(task: str) -> str:
    """Run one isolated read-only sub-agent on ``task``.

    The sub-agent gets a fresh ``messages`` list and is capped at ``MAX_STEPS``
    LLM iterations so it can never loop forever. Only read-only tools are
    available; anything requiring human approval is rejected with an error
    string instead of prompting stdin.

    Returns the sub-agent's final answer, not its intermediate tool traces.
    """
    messages = [
        {"role": "system", "content": SUBAGENT_SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    permission = PermissionPolicy()  # fresh per sub-agent: no shared "always" cache

    final_answer = ""
    for _ in range(MAX_STEPS):
        message, _usage = call_llm(
            messages, use_tools=True, tools=SUBAGENT_TOOL_SCHEMAS
        )
        assistant_msg = message.model_dump(exclude_none=True)
        messages.append(assistant_msg)

        if message.content:
            final_answer = message.content

        if not message.tool_calls:
            break

        tool_results = []
        for tool_call in message.tool_calls:
            name = tool_call.function.name
            try:
                args = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError as e:
                tool_results.append((tool_call.id, f"Error: invalid JSON arguments: {e}"))
                continue

            if name not in TOOLS or name not in SUBAGENT_TOOL_NAMES:
                tool_results.append((
                    tool_call.id,
                    f"Error: read-only sub-agents may not use tool '{name}'.",
                ))
                continue

            # Pre-tool gate: reject needs-human / destructive commands with an
            # error string instead of prompting stdin. Sub-agents get a fresh
            # policy with no 'always' cache and no human in the loop, so
            # anything NEEDS_HUMAN is blocked. Read-only bash commands
            # (dir, findstr, type, ...) are safe exploration, so they are
            # allowed; only destructive commands are rejected.
            decision = permission.tier(name, args)
            if name == "bash" and decision == PermissionDecision.NEEDS_HUMAN:
                command = str((args or {}).get("command", ""))
                if not permission.is_destructive(command):
                    decision = PermissionDecision.SELF_APPROVE

            if decision == PermissionDecision.NEEDS_HUMAN:
                tool_results.append((
                    tool_call.id,
                    f"Error: sub-agent rejected '{name}' — requires human "
                    f"approval, and read-only sub-agents cannot prompt for input.",
                ))
                continue

            try:
                output = TOOLS[name](**args)
            except TypeError as e:
                output = f"Error calling '{name}': {e}. Check the tool schema."
            except Exception as e:
                output = f"Error running '{name}': {e}"
            tool_results.append((tool_call.id, output))

        for tool_call_id, output in tool_results:
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call_id,
                "content": output,
            })

    return final_answer or (
        f"(sub-agent stopped after {MAX_STEPS} steps without a final answer.)"
    )


def run_parallel_tasks(tasks: list[str]) -> list[str]:
    """Run independent read-only sub-agents concurrently under one spinner.

    Uses ``ThreadPoolExecutor(max_workers=4)``. Returns one final answer per
    task, in the same order as ``tasks`` (not intermediate tool traces).
    """
    if isinstance(tasks, str) or not isinstance(tasks, list):
        raise TypeError("tasks must be a list of strings")

    results: list[str | None] = [None] * len(tasks)
    statuses: list[str] = ["pending"] * len(tasks)

    def _run(index: int, task: str) -> None:
        try:
            results[index] = run_subagent(task)
            statuses[index] = "done"
        except Exception as exc:  # defensive: one sub-agent must not kill the pool
            statuses[index] = "failed"
            results[index] = f"Error: sub-agent {index + 1} raised {exc}"

    # Single spinner held by the coordinator for the whole pool run.
    with ui.thinking(f"Running {len(tasks)} read-only sub-agent(s) in parallel..."):
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(_run, i, t) for i, t in enumerate(tasks)]
            for future in as_completed(futures):
                future.result()

    # Clean per-sub-agent status summary on the main thread once the spinner stops.
    ui.console.print()
    ui.console.print("[bold]Sub-agent summary:[/bold]")
    for index, task in enumerate(tasks, start=1):
        status = statuses[index - 1]
        status_style = "green" if status == "done" else "red"
        answer = results[index - 1] or ""
        preview = " ".join(answer.split())[:140]
        line = f"  [{status_style}]{status}[/{status_style}]  sub-agent {index}: {task}"
        ui.console.print(line)
        if preview:
            ui.console.print(f"      [dim]{preview}[/dim]")

    return [result or "" for result in results]
