import json
import os
from openai import OpenAI
from dotenv import load_dotenv
from tools import TOOLS, TOOL_SCHEMAS

load_dotenv()

client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=os.environ["NVIDIA_API_KEY"],
)

user_input = input("Enter your prompt: ")

SYSTEM_PROMPT = """
You are a coding agent running on Windows (cmd.exe). Your job is to code. Always code.
Use the bash tool to inspect files.
Answer back to the user once exploration is done.
"""

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": user_input},
]

while True:
    response = client.chat.completions.create(
        model="nvidia/nemotron-3.5-super-vl-120b-a12b",
        messages=messages,
        tools=TOOL_SCHEMAS,
    )

    message = response.choices[0].message
    messages.append(message)  # Save the assistant's response (including any tool_calls)

    # If no tool calls, we have the final answer
    if not message.tool_calls:
        print("\nAgent:", message.content)
        break

    # Execute each requested tool call and feed the result back
    for tool_call in message.tool_calls:
        if tool_call.function.name == "bash":
            args = json.loads(tool_call.function.arguments)
            cmd = args["command"]
            tool_output = TOOLS["bash"](cmd)

            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": tool_output or "(no output)",
            })