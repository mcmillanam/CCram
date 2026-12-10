import asyncio
import json

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

import harness
import observability


def make_tool_call(call_id, name, args):
    """Create a simulated model tool request."""

    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(
            name=name,
            arguments=json.dumps(args)
        )
    )


async def test_rejection_persistence():

    # Simulate the model requesting two sensitive tools.
    first_message = SimpleNamespace(
        content=None,
        tool_calls=[
            make_tool_call(
                "test_call_1",
                "save_memory",
                {"fact": "Test memory"}
            ),
            make_tool_call(
                "test_call_2",
                "write_file",
                {
                    "filename": "blocked_test.txt",
                    "content": "test"
                }
            )
        ]
    )

    # Simulate the model's final response.
    final_message = SimpleNamespace(
        content="The requested actions were not performed.",
        tool_calls=[]
    )

    # Create two simulated API responses.
    responses = [
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=first_message,
                    finish_reason="tool_calls"
                )
            ]
        ),
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=final_message,
                    finish_reason="stop"
                )
            ]
        )
    ]

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            send_async=AsyncMock(side_effect=responses)
        )
    )

    fake_tool = AsyncMock(return_value="Unexpected execution")

    # Store test traces in a temporary directory.
    with TemporaryDirectory() as directory:

        trace_dir = Path(directory)

        with (
            patch.object(harness, "client", fake_client),
            patch.object(harness, "call_tool", fake_tool),
            patch.object(harness, "messages", []),
            patch.object(harness, "SESSION_RUN_IDS", set()),
            patch.object(harness, "SIMULATE_MODEL_TIMEOUT", False),
            patch.object(harness, "SIMULATE_TOOL_TIMEOUT", False),
            patch.object(observability, "TRACE_DIR", trace_dir),
            patch("builtins.input", return_value="n") as approval
        ):

            await harness.run_agent(
                "Perform two sensitive test actions."
            )

            # Neither sensitive tool should execute.
            fake_tool.assert_not_awaited()

            # Only one approval request should occur.
            assert approval.call_count == 1

            # Read the generated trace.
            trace_file = next(trace_dir.glob("run_*.jsonl"))

            events = [
                json.loads(line)
                for line in trace_file.read_text(
                    encoding="utf-8"
                ).splitlines()
            ]

            summary = next(
                event for event in events
                if event["event"] == "run_completed"
            )

            assert summary["approvals_requested"] == 1
            assert summary["approvals_granted"] == 0
            assert summary["approvals_rejected"] == 1
            assert summary["tools_blocked"] == 1

            assert any(
                event["event"] == "tool_blocked"
                and event["tool"] == "write_file"
                for event in events
            )

            assert not any(
                event["event"] == "tool_completed"
                for event in events
            )

    print("\nPASS: Rejection persistence verified.")
    print("PASS: No sensitive tools executed.")
    print("PASS: No additional approval requested.")
    print("PASS: Security block recorded in trace.")


if __name__ == "__main__":
    asyncio.run(test_rejection_persistence())