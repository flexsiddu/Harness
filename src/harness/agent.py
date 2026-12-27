"""Main CLI loop and entry point for the Harness coding agent."""

import json

from .llm import SYSTEM_PROMPT, call_llm
from .tools import TOOLS
from .permission import PermissionPolicy, PermissionDecision
from .memory import MemoryManager
from .planning import plan
from . import ui

MODEL_NAME = "nvidia/nemotron-3.5-super-vl-120b-a12b"


def main():
    ui.show_banner(MODEL_NAME)

    permission = PermissionPolicy()
    memory = MemoryManager(SYSTEM_PROMPT)
    messages = memory.build_initial_messages()

    while True:
        user_input = ui.get_user_input()

        if user_input.lower() in ("exit", "quit"):
            ui.show_info("Goodbye.")
            break

        if user_input.lower() == "/clear":
            memory = MemoryManager(SYSTEM_PROMPT)
            messages = memory.build_initial_messages()
            ui.show_info("Conversation history cleared.")
            continue

        if not user_input:
            continue

        memory.add({"role": "user", "content": user_input})

        while True:
            # Compaction only runs at clean turn boundaries (history ends in a
            # user or tool message), so an assistant tool_calls message is never
            # sliced away from its tool responses.
            if memory.should_compact():
                ui.show_info("Conversation memory budget reached — compacting older turns...")
                memory.compact(call_llm)

            with ui.thinking("Thinking..."):
                message, usage = call_llm(messages)

            memory.record_usage(usage)
            assistant_msg = message.model_dump(exclude_none=True)
            memory.add(assistant_msg)

            if message.content:
                ui.show_agent_response(message.content)

            if not message.tool_calls:
                ui.show_usage(usage)
                break

            for tool_call in message.tool_calls:
                name = tool_call.function.name
                approved = False
                try:
                    args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError as e:
                    tool_output = f"Error: invalid JSON arguments: {e}"
                    ui.show_error(tool_output)
                else:
                    ui.show_tool_call(name, args)
                    if name not in TOOLS:
                        tool_output = f"Error: unknown tool '{name}'."
                    else:
                        # Pre-tool permission hook (Phase 1).
                        decision = permission.tier(name, args)
                        approved = True
                        if decision == PermissionDecision.NEEDS_HUMAN:
                            choice = ui.get_approval(name, args)
                            if choice == "n":
                                tool_output = f"Error: tool '{name}' was not approved by the user."
                                approved = False
                            elif choice == "a":
                                permission.mark_always(name)

                        if approved:
                            try:
                                if name == "delegate_tasks":
                                    # The coordinator owns its own spinner and
                                    # thread pool; do not nest another
                                    # console.status around it.
                                    tool_output = TOOLS[name](**args)
                                else:
                                    with ui.thinking(f"Running {name}..."):
                                        tool_output = TOOLS[name](**args)
                            except TypeError as e:
                                tool_output = f"Error calling '{name}': {e}. Check the tool schema."
                            except Exception as e:
                                tool_output = f"Error running '{name}': {e}"
                    ui.show_tool_output(tool_output)

                # Surface plan changes in the UI (Phase 2).
                if name in ("write_plan", "update_plan") and approved:
                    ui.show_plan(plan)

                memory.add({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_output,
                })

            ui.show_usage(usage)


if __name__ == "__main__":
    main()
