#!/usr/bin/env python3
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_plan(text: str) -> List[Dict[str, Any]]:
    units: List[Dict[str, Any]] = []
    current: Dict[str, Any] = {}
    section = ""

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            if current:
                units.append(current)
            title = line[3:].strip()
            current = {
                "id": f"unit-{len(units) + 1}",
                "title": title,
                "reflection": "",
                "questions": [],
                "actions": [],
            }
            section = ""
        elif line.lower() == "### reflection":
            section = "reflection"
        elif line.lower() == "### questions":
            section = "questions"
        elif line.lower() == "### actions":
            section = "actions"
        elif current:
            if section == "reflection" and line:
                current["reflection"] += (line + " ")
            elif section in {"questions", "actions"} and line.startswith("- "):
                current[section].append(line[2:].strip())

    if current:
        units.append(current)

    for unit in units:
        unit["reflection"] = unit["reflection"].strip()
    return units


@dataclass
class Context:
    plan_path: Path
    profile_path: Path
    progress_path: Path


def load_progress(path: Path) -> Dict[str, Any]:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        initial = {
            "created_at": utc_now_iso(),
            "next_checkin_at": utc_now_iso(),
            "history": [],
        }
        path.write_text(json.dumps(initial, indent=2), encoding="utf-8")
        return initial
    return json.loads(path.read_text(encoding="utf-8"))


def save_progress(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def tool_get_plan_units(ctx: Context, _args: Dict[str, Any]) -> List[Dict[str, Any]]:
    units = parse_plan(ctx.plan_path.read_text(encoding="utf-8"))
    return units


def tool_get_agent_profile(ctx: Context, _args: Dict[str, Any]) -> Dict[str, Any]:
    return {"text": ctx.profile_path.read_text(encoding="utf-8")}


def _build_completion_map(history: List[Dict[str, Any]]) -> Dict[Tuple[str, str, int], int]:
    result: Dict[Tuple[str, str, int], int] = {}
    for item in history:
        key = (item["unit_id"], item["kind"], int(item["item_index"]))
        result[key] = result.get(key, 0) + 1
    return result


def tool_get_due_prompts(ctx: Context, args: Dict[str, Any]) -> List[Dict[str, Any]]:
    now = datetime.fromisoformat(args["now"])
    progress = load_progress(ctx.progress_path)
    next_checkin = datetime.fromisoformat(progress["next_checkin_at"])
    if now < next_checkin:
        return []

    units = parse_plan(ctx.plan_path.read_text(encoding="utf-8"))
    done = _build_completion_map(progress["history"])
    due_units = []
    for unit in units:
        next_q = None
        for idx, question in enumerate(unit["questions"]):
            if done.get((unit["id"], "answer", idx), 0) == 0:
                next_q = question
                break
        next_a = None
        for idx, action in enumerate(unit["actions"]):
            if done.get((unit["id"], "action", idx), 0) == 0:
                next_a = action
                break
        if next_q or next_a:
            due_units.append(
                {
                    "id": unit["id"],
                    "title": unit["title"],
                    "reflection": unit["reflection"],
                    "next_question": next_q,
                    "next_action": next_a,
                }
            )
    return due_units


def tool_set_next_checkin(ctx: Context, args: Dict[str, Any]) -> Dict[str, Any]:
    progress = load_progress(ctx.progress_path)
    progress["next_checkin_at"] = args["next_checkin_at"]
    save_progress(ctx.progress_path, progress)
    return {"ok": True}


def tool_record_progress(ctx: Context, args: Dict[str, Any]) -> Dict[str, Any]:
    progress = load_progress(ctx.progress_path)
    entry = {
        "unit_id": args["unit_id"],
        "kind": args["kind"],
        "item_index": int(args["item_index"]),
        "text": args["text"],
        "at": args["at"],
    }
    progress["history"].append(entry)
    save_progress(ctx.progress_path, progress)
    return {"message": f"Progress recorded for {entry['unit_id']} ({entry['kind']})."}


def tool_get_progress_summary(ctx: Context, _args: Dict[str, Any]) -> Dict[str, Any]:
    units = parse_plan(ctx.plan_path.read_text(encoding="utf-8"))
    progress = load_progress(ctx.progress_path)
    done = _build_completion_map(progress["history"])
    lines = ["Progress summary:"]
    total_actions = 0
    total_questions = 0
    done_actions = 0
    done_questions = 0

    for unit in units:
        actions = len(unit["actions"])
        questions = len(unit["questions"])
        total_actions += actions
        total_questions += questions

        ua_done = sum(1 for i in range(actions) if done.get((unit["id"], "action", i), 0) > 0)
        uq_done = sum(1 for i in range(questions) if done.get((unit["id"], "answer", i), 0) > 0)
        done_actions += ua_done
        done_questions += uq_done

        lines.append(f"- {unit['title']}: actions {ua_done}/{actions}, answers {uq_done}/{questions}")

    lines.append(
        f"Overall: actions {done_actions}/{total_actions}, answers {done_questions}/{total_questions}."
    )
    lines.append(f"Entries recorded: {len(progress['history'])}.")
    lines.append(f"Next check-in: {progress['next_checkin_at']}.")
    return {"text": "\n".join(lines)}


TOOL_REGISTRY = {
    "get_plan_units": tool_get_plan_units,
    "get_agent_profile": tool_get_agent_profile,
    "get_due_prompts": tool_get_due_prompts,
    "set_next_checkin": tool_set_next_checkin,
    "record_progress": tool_record_progress,
    "get_progress_summary": tool_get_progress_summary,
}


def handle_request(ctx: Context, request: Dict[str, Any]) -> Dict[str, Any]:
    method = request.get("method")
    req_id = request.get("id")
    if method != "tools/call":
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found"}}

    params = request.get("params", {})
    name = params.get("name")
    arguments = params.get("arguments", {})
    fn = TOOL_REGISTRY.get(name)
    if not fn:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown tool {name}"}}

    try:
        result = fn(ctx, arguments)
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("Usage: mcp_server.py <plan_path> <profile_path> <progress_path>")
    ctx = Context(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))

    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        response = handle_request(ctx, request)
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
