#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT = Path(__file__).parent
DEFAULT_PLAN = ROOT / "content" / "plans" / "plan.md"
DEFAULT_PROFILE = ROOT / "config" / "agent_profile.md"
DEFAULT_PROGRESS = ROOT / "data" / "progress.json"
MCP_SERVER = ROOT / "mcp_server.py"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(ts: datetime) -> str:
    return ts.isoformat()


def from_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def parse_frequency_hours(profile_text: str) -> int:
    for line in profile_text.splitlines():
        line_lower = line.lower().strip()
        if line_lower.startswith("frequency:"):
            raw = line.split(":", 1)[1].strip().lower()
            if raw.endswith("h"):
                raw = raw[:-1]
            try:
                return max(1, int(raw))
            except ValueError:
                pass
    return 24


class MCPClient:
    def __init__(self, plan_path: Path, profile_path: Path, progress_path: Path) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, str(MCP_SERVER), str(plan_path), str(profile_path), str(progress_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self._next_id = 1

    def call(self, method: str, params: Dict[str, Any]) -> Any:
        if self.proc.stdin is None or self.proc.stdout is None:
            raise RuntimeError("MCP process streams are unavailable.")

        request = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": method,
            "params": params,
        }
        self._next_id += 1
        self.proc.stdin.write(json.dumps(request) + "\n")
        self.proc.stdin.flush()

        line = self.proc.stdout.readline()
        if not line:
            err = ""
            if self.proc.stderr:
                err = self.proc.stderr.read()
            raise RuntimeError(f"MCP server terminated unexpectedly. stderr: {err}")

        response = json.loads(line)
        if "error" in response:
            raise RuntimeError(f"MCP error: {response['error']}")
        return response.get("result")

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=2)


def build_checkin_message(profile_text: str, due_units: List[Dict[str, Any]]) -> str:
    tone = "Supportive and direct"
    for line in profile_text.splitlines():
        line_lower = line.lower().strip()
        if line_lower.startswith("tone:"):
            tone = line.split(":", 1)[1].strip()
            break

    if not due_units:
        return (
            f"[{tone}] You are doing well. No scheduled prompt is due now. "
            "Would you still like a short reflection question for today?"
        )

    unit = due_units[0]
    action = unit["next_action"] or "Pick one meaningful action from your unit."
    question = unit["next_question"] or "What was one meaningful step you took today?"
    reflection = unit["reflection"][:160].strip()

    return textwrap.dedent(
        f"""
        [{tone}] Gentle check-in:
        - Focus unit: {unit["title"]}
        - Reflection anchor: {reflection}
        - Question for you: {question}
        - Suggested action now: {action}
        """
    ).strip()


def cmd_checkin(client: MCPClient, profile_text: str, frequency_hours: int) -> None:
    due = client.call("tools/call", {"name": "get_due_prompts", "arguments": {"now": to_iso(utc_now())}})
    message = build_checkin_message(profile_text, due)
    print(message)
    next_time = utc_now() + timedelta(hours=frequency_hours)
    client.call(
        "tools/call",
        {
            "name": "set_next_checkin",
            "arguments": {"next_checkin_at": to_iso(next_time)},
        },
    )
    print(f"\nNext check-in scheduled for: {to_iso(next_time)}")


def cmd_units(client: MCPClient) -> None:
    units = client.call("tools/call", {"name": "get_plan_units", "arguments": {}})
    for unit in units:
        print(f"- {unit['id']}: {unit['title']}")


def cmd_complete(client: MCPClient, unit_id: str, action_index: int, notes: Optional[str]) -> None:
    result = client.call(
        "tools/call",
        {
            "name": "record_progress",
            "arguments": {
                "unit_id": unit_id,
                "kind": "action",
                "item_index": action_index,
                "text": notes or "",
                "at": to_iso(utc_now()),
            },
        },
    )
    print(result["message"])


def cmd_answer(client: MCPClient, unit_id: str, question_index: int, answer: str) -> None:
    result = client.call(
        "tools/call",
        {
            "name": "record_progress",
            "arguments": {
                "unit_id": unit_id,
                "kind": "answer",
                "item_index": question_index,
                "text": answer,
                "at": to_iso(utc_now()),
            },
        },
    )
    print(result["message"])


def cmd_summary(client: MCPClient) -> None:
    summary = client.call("tools/call", {"name": "get_progress_summary", "arguments": {}})
    print(summary["text"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Personal development agent demo using MCP.")
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--progress", type=Path, default=DEFAULT_PROGRESS)

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("units", help="List parsed plan units.")
    sub.add_parser("check-in", help="Run one proactive check-in message.")

    complete = sub.add_parser("complete-action", help="Mark a recommended action as completed.")
    complete.add_argument("--unit", required=True, help="Unit id (e.g., unit-1).")
    complete.add_argument("--action-index", type=int, required=True, help="0-based action index.")
    complete.add_argument("--notes", default="", help="Optional notes about action completion.")

    answer = sub.add_parser("answer-question", help="Store an answer to a reflection question.")
    answer.add_argument("--unit", required=True, help="Unit id (e.g., unit-1).")
    answer.add_argument("--question-index", type=int, required=True, help="0-based question index.")
    answer.add_argument("--text", required=True, help="Your answer text.")

    sub.add_parser("summary", help="Show progress summary.")

    args = parser.parse_args()
    profile_text = args.profile.read_text(encoding="utf-8")
    frequency_hours = parse_frequency_hours(profile_text)

    client = MCPClient(args.plan, args.profile, args.progress)
    try:
        if args.command == "units":
            cmd_units(client)
        elif args.command == "check-in":
            cmd_checkin(client, profile_text, frequency_hours)
        elif args.command == "complete-action":
            cmd_complete(client, args.unit, args.action_index, args.notes)
        elif args.command == "answer-question":
            cmd_answer(client, args.unit, args.question_index, args.text)
        elif args.command == "summary":
            cmd_summary(client)
    finally:
        client.close()


if __name__ == "__main__":
    main()
