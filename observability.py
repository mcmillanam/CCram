import json
import time
import uuid

from datetime import datetime, timezone
from pathlib import Path


TRACE_DIR = Path(__file__).resolve().parent / "traces"
TRACE_DIR.mkdir(exist_ok=True)


class Trace:

    def __init__(self, model: str):

        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%d_%H%M%S"
        )

        unique_id = uuid.uuid4().hex[:8]

        self.approvals_requested = 0
        self.approvals_granted = 0
        self.approvals_rejected = 0

        self.run_id = f"run_{timestamp}_{unique_id}"
        self.model = model

        self.trace_file = TRACE_DIR / f"{self.run_id}.jsonl"

        self.start_time = time.perf_counter()

        self.model_requests = 0
        self.model_responses = 0
        self.tool_calls = 0
        self.tool_failures = 0
        self.tools_blocked = 0

        self.input_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0
        self.total_cost = 0.0

        self.usage_records = 0
        self.cost_records = 0

        self.log("run_started", model=model)

    def log(self, event: str, **details):
        """Write an event to both trace files."""

        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "event": event,
            **details
        }

        line = json.dumps(record, default=str) + "\n"

        # Individual run trace
        with self.trace_file.open("a", encoding="utf-8") as f:
            f.write(line)

        # Combined trace containing all runs
        with (TRACE_DIR / "all_traces.jsonl").open(
            "a", encoding="utf-8"
        ) as f:
            f.write(line)

    def record_usage(self, response):
        """Record usage reported by OpenRouter."""

        self.model_responses += 1

        usage = getattr(response, "usage", None)

        input_tokens = getattr(usage, "prompt_tokens", None)
        output_tokens = getattr(usage, "completion_tokens", None)
        total_tokens = getattr(usage, "total_tokens", None)
        cost = getattr(usage, "cost", None)

        self.input_tokens += input_tokens or 0
        self.output_tokens += output_tokens or 0

        if total_tokens is not None:
            self.total_tokens += total_tokens
            self.usage_records += 1

        if cost is not None:
            self.total_cost += float(cost)
            self.cost_records += 1

        return {
            "generation_id": getattr(response, "id", None),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "cost_usd": float(cost) if cost is not None else None
        }

    def finish(self, status: str):
        """Record the final summary of the run."""

        duration_ms = round(
            (time.perf_counter() - self.start_time) * 1000,
            2
        )

        self.log(
            "run_completed",
            status=status,
            duration_ms=duration_ms,
            model_requests=self.model_requests,
            model_responses=self.model_responses,
            tool_calls=self.tool_calls,
            tool_failures=self.tool_failures,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            total_tokens=self.total_tokens,
            usage_records=self.usage_records,
            cost_records=self.cost_records,
            reported_cost_usd=self.total_cost,
            approvals_requested=self.approvals_requested,
            approvals_granted=self.approvals_granted,
            approvals_rejected=self.approvals_rejected,
            tools_blocked=self.tools_blocked,
        )

        print("\n--- Run Summary ---")
        print(f"Run ID: {self.run_id}")
        print(f"Status: {status}")
        print(f"Model requests: {self.model_requests}")
        print(f"Tool calls: {self.tool_calls}")
        print(f"Tool failures: {self.tool_failures}")
        print(f"Input tokens: {self.input_tokens}")
        print(f"Output tokens: {self.output_tokens}")
        print(f"Total reported tokens: {self.total_tokens}")

        if self.usage_records < self.model_requests:
            print("Warning: Some token usage records are missing.")

        if self.cost_records == self.model_requests and self.cost_records:
            print(f"Total cost: ${self.total_cost:.6f}")
        elif self.cost_records:
            print(f"Partial reported cost: ${self.total_cost:.6f}")
        else:
            print("Cost: Not reported by SDK")

        print(f"Duration: {duration_ms / 1000:.2f} seconds")
        print(f"Trace: {self.trace_file}")
        print(f"Approvals requested: {self.approvals_requested}")
        print(f"Approvals granted: {self.approvals_granted}")
        print(f"Approvals rejected: {self.approvals_rejected}")
        print(f"Tools blocked: {self.tools_blocked}")