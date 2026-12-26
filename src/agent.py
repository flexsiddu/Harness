import json
from llm import SYSTEM_PROMPT, call_llm
from tools import TOOLS
from permission import PermissionPolicy, PermissionDecision
import ui

MODEL_NAME = "nvidia/nemotron-3.5-super-vl-120b-a12b"


def main():
    ui.show_banner(MODEL_NAME)

    permission = PermissionPolicy()

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    while True:
        user_input = ui.get_user_input()

        if user_input.lower() in ("exit", "quit"):
            ui.show_info("Goodbye.")
            break

        if user_input.lower() == "/clear":
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            ui.show_info("Conversation history cleared.")
            continue

        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})

        while True:
            with ui.thinking("Thinking..."):
                message, usage = call_llm(messages)

            messages.append(message.model_dump(exclude_none=True))

            if message.content:
                ui.show_agent_response(message.content)

            if not message.tool_calls:
                ui.show_usage(usage)
                break

            for tool_call in message.tool_calls:
                name = tool_call.function.name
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
                                with ui.thinking(f"Running {name}..."):
                                    tool_output = TOOLS[name](**args)
                            except TypeError as e:
                                tool_output = f"Error calling '{name}': {e}. Check the tool schema."
                            except Exception as e:
                                tool_output = f"Error running '{name}': {e}"
                    ui.show_tool_output(tool_output)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_output,
                })

            ui.show_usage(usage)


if __name__ == "__main__":
    main()