import sys
sys.stdout.reconfigure(encoding='utf-8')
import json
import os

from openrouter import OpenRouter
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(env_path)
api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    raise ValueError("OPENROUTER_API_KEY not found in environment variables.")

client = OpenRouter(api_key=api_key)
MODEL = "google/gemini-3.5-flash-lite"

WORKSPACE = Path(__file__).parent / "workspace"

# -----------TOOLS--------

def list_files() -> str:
    """List the files in the workspace folder."""
    return "\n".join(p.name for p in WORKSPACE.iterdir()) or "(empty)"

def read_file(filename: str) -> str:
    """Read the content of a file in the workspace folder."""
    path = WORKSPACE / filename
    if not path.is_file():
        return f"error: no file named {filename} in workspace"
    return path.read_text(encoding='utf-8')

TOOLS = {"list_files": list_files, "read_file": read_file}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List the files in the user's workspace folder.",
            "parameters": {
                "type": "object", 
                "properties": {}
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read one file from the user's workspace folder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string"}},
                "required": ["filename"]
            }
        }
    }
]

def chat(user_message: str) -> str:
    messages = [
        {"role": "system", "content": "You are a very helpful assistant that is helping a college student gather their assignments and create a study plan."},
        {"role": "user", "content": user_message},
    ]

    response = client.chat.send(
        model=MODEL,
        messages=messages,
        tools=TOOL_SCHEMAS
    )
    message = response.choices[0].message

    if not message.tool_calls:
        return message.content or ""

    messages.append(message)
    for call in message.tool_calls:
        args = json.loads(call.function.arguments or "{}")
        print(f" [tool] {call.function.name}({args})")
        result = TOOLS[call.function.name](**args)
        messages.append(
            {"role": "tool", "tool_call_id": call.id, "content": result}
        )

    final = client.chat.send(model=MODEL, messages=messages)
    return final.choices[0].message.content

if __name__ == "__main__":
    print(f"Coach Cram ({MODEL}) is ready to help you with your assignments and study plan! - ctrl+c to quit")
    try:
        while True:
            question = input("\nYou: ")
            print("\nCoach Cram: ", chat(question))
    except (EOFError, KeyboardInterrupt):
        print("\nGoodbye!")