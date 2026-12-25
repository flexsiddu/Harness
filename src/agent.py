import json

from llm import SYSTEM_PROMPT, call_llm
from tools import TOOLS

user_input = input("Enter your prompt: ")

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": user_input},
]

while True:
    message, usage = call_llm(messages)
    messages.append(message.model_dump(exclude_none=True))

    if message.content:
        print("\nAgent: ", message.content, "\n")

    if not message.tool_calls:
        break

    for tool_calls in message.tool_calls:
        args = json.loads(tool_calls.function.arguments)
        tool_output = TOOLS[tool_calls.function.name](**args)
        print("Tool: ", tool_calls.function.name, args)
        print(tool_output, "\n")

        messages.append({
            "role": "tool",
            "tool_call_id": tool_calls.id,
            "content": tool_output,
        })

    print(usage)