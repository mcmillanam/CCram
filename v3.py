from operator import call
import sys
sys.stdout.reconfigure(encoding='utf-8')
import json
import os
import asyncio
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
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

WORKSPACE = Path(__file__).resolve().parent / "workspace"

MCP_SERVERS = {
    "time": StdioServerParameters(command="uvx", args=["mcp-server-time"], env={"PYTHONIOENCODING": "utf-8"}),
    "fetch": StdioServerParameters(command="uvx", args=["mcp-server-fetch"], env={"PYTHONIOENCODING": "utf-8"}),
}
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

def write_file(filename: str, content: str) -> str:
    """Write or overwrite a file in the workspace folder."""
    (WORKSPACE / filename).write_text(content, encoding="utf-8")
    return f"wrote {filename} to workspace"

LOCAL_TOOLS = {"list_files": list_files, "read_file": read_file, "write_file": write_file}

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
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write or overwrite a file in the user's workspace folder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string"},
                    "content": {"type": "string"}
                },
                "required": ["filename", "content"]
            }
        }
    }
]

mcp_sessions: dict[str, ClientSession] = {}

async def connect_mcp(stack: AsyncExitStack) -> bool:
    """Launch each MCP server and register its tools."""

    for name, params in MCP_SERVERS.items():

        print(f"[mcp] Starting '{name}'...", flush=True)

        read, write = await stack.enter_async_context(
            stdio_client(params)
        )

        session = await stack.enter_async_context(
            ClientSession(read, write)
        )

        print(f"[mcp] Initializing '{name}'...", flush=True)

        try:
            async with asyncio.timeout(45):
                await session.initialize()

                print(f"[mcp] Discovering tools for '{name}'...")

                tools = (await session.list_tools()).tools

        except TimeoutError:
            print(f"[mcp] ERROR: '{name}' did not respond within 45 seconds.")
            return False

        for tool in tools:
            mcp_sessions[tool.name] = session

            TOOL_SCHEMAS.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.input_schema,
                },
            })

        print(f"[mcp] Connected '{name}': {[t.name for t in tools]}")

    return True

async def call_tool(name: str, args: dict) -> str:
    """Run a tool - ours directly, or an MCP server's over the protocol."""
    if name in LOCAL_TOOLS:
        return LOCAL_TOOLS[name](**args)
    result = await mcp_sessions[name].call_tool(name, args)
    return "\n".join(c.text for c in result.content if hasattr(c, "text"))

async def run_agent(user_message: str) -> str:
    messages = [
        {"role": "system", "content": "You are a very helpful assistant that is helping a college student gather their assignments and create a study plan."},
        {"role": "user", "content": user_message},
    ]
    while True:
        response = await client.chat.send_async(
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
            result = await call_tool(call.function.name, args)
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": result}
            )

async def main():
    async with AsyncExitStack() as stack:
        await connect_mcp(stack)
        print(f"\nCoach Cram ({MODEL}) is ready to help you with your assignments and study plan! - ctrl+c to quit")
        try:
            while True:
                question = await asyncio.to_thread(input, "\nYou: ")
                print("\nCoach Cram:", await run_agent(question))
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")

if __name__ == "__main__":
    asyncio.run(main())