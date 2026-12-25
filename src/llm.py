import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(
  base_url = "https://integrate.api.nvidia.com/v1",
  api_key = os.environ["NVIDIA_API_KEY"]
)

user_input = input("Enter your prompt: ")

SYSTEM_PROMPT = """
You are a coding agent. Your job is to code. Always code.
"""

response = client.chat.completions.create(
    model="nvidia/nemotron-3.5-super-vl-120b-a12b",
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input}
    ]
)

output = response.choices[0].message.content

completion_details = response.usage.completion_tokens_details
prompt_details = response.usage.prompt_tokens_details

usage = {
    "prompt_tokens": response.usage.prompt_tokens,
    "completion_tokens": response.usage.completion_tokens,
    "resoning_tokens": getattr(completion_details, "reasoning_tokens", None),
    "cache_tokens": getattr(completion_details, "cache_tokens", None),
}

print("\nAgent: ", output, "\n")
print(usage)