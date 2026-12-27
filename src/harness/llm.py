"""OpenAI SDK client wrapper for the Harness agent.

Provides a configured OpenAI client (pointed at the NVIDIA API endpoint)
and a ``call_llm`` helper that returns the assistant message plus a usage
dict with prompt/completion/reasoning/cached token counts.
"""

import json
import os
from dotenv import load_dotenv

# Load .env before importing local modules so SKILL_DIR (and NVIDIA_API_KEY)
# are available when skills.py / tools.py are imported at module load time.
load_dotenv()

from openai import OpenAI
from .tools import TOOLS, TOOL_SCHEMAS
from .skills import skills_prompt

client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=os.environ["NVIDIA_API_KEY"],
)

SYSTEM_PROMPT = f"""
You are a coding agent running on Windows (cmd.exe). Your job is to code. Always code.
Use read_file, edit_file, and write_file for file operations, and bash (cmd.exe) for running scripts, tests, or listing directories.
Always read a file before editing it. Answer back to the user once done.

Your current working directory is: {os.getcwd()}

You have skills available. Each one is a set of instructions for a task.
If a skill matches what the user wants, call read_skill first and follow it.

Coordinator tool (read-only fan-out):
- delegate_tasks(tasks): fan out independent read-only codebase exploration
  tasks to parallel read-only sub-agents. Each sub-agent can read files,
  read skills, and run safe read-only bash commands, but cannot write, edit,
  or delete anything and cannot ask for human approval. Use it to explore
  multiple areas of the codebase at once. All write_file / edit_file /
  destructive bash calls stay sequential on this main thread.

{skills_prompt()}

"""

def call_llm(messages, use_tools=True, tools=None):

    kwargs = {
        "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "messages": messages,
    }
    if use_tools:
        kwargs["tools"] = tools if tools is not None else TOOL_SCHEMAS

    response = client.chat.completions.create(**kwargs)

    message = response.choices[0].message
    completion_details = response.usage.completion_tokens_details
    prompt_details = response.usage.prompt_tokens_details

    usage = {
        "prompt_tokens": response.usage.prompt_tokens,
        "completion_tokens": response.usage.completion_tokens,
        "reasoning_tokens": getattr(completion_details, "reasoning_tokens", None),
        "cached_tokens": getattr(prompt_details, "cached_tokens", None),
    }
    return message, usage

if __name__ == "__main__":
    user_input = input("Enter your prompt: ")

    message, usage = call_llm([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input},
    ])

    print("\nAgent: ", message.content, "\n")

    if message.tool_calls:
        tool_call = message.tool_calls[0]
        args = json.loads(tool_call.function.arguments)
        result = TOOLS[tool_call.function.name](**args)
        print("Tool: ", tool_call.function.name, args)
        print(result, "\n")

    print(usage)
