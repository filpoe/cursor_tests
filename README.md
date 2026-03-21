# AI Agent + MCP Demo (Personal Development Coach)

This is a simple local app that demonstrates:
- an **agent host** (`app.py`)
- an **MCP-style tool server** (`mcp_server.py`)
- a **development plan file** (`content/plans/plan.md`)
- an **agent personality/behavior file** (`config/agent_profile.md`)
- local **progress tracking** (`data/progress.json`)
- cloud-ready container setup (`Dockerfile`, `.devcontainer/devcontainer.json`)

The host talks to the server over JSON-RPC through stdio, mirroring the MCP pattern where agents call tools to read plan data, schedule check-ins, and record progress.

## Project vision

This project turns a static personal development plan into an active coaching loop:
- the user reflects
- the user takes one meaningful step
- the agent follows up with encouragement and accountability

The goal is sustainable growth through small, repeated actions with respectful support.

For the full big picture and principles:
- `docs/VISION.md`
- `docs/AGENT_BEHAVIOR.md`

## How it works

1. `app.py` starts `mcp_server.py` as a subprocess.
2. `app.py` sends tool calls like:
   - `get_due_prompts`
   - `record_progress`
   - `get_progress_summary`
3. `mcp_server.py` loads and parses `content/plans/plan.md`, reads `config/agent_profile.md`, and saves user progress to `data/progress.json`.
4. The agent uses the profile (tone/frequency) to produce check-ins and reminders.

## Plan format

Use markdown units like this:

```md
## Unit title
### Reflection
Short text...
### Questions
- Question 1
- Question 2
### Actions
- Action 1
- Action 2
```

Each `##` section becomes a unit.

## Run

```bash
python3 app.py units
python3 app.py check-in
python3 app.py answer-question --unit unit-1 --question-index 0 --text "My answer..."
python3 app.py complete-action --unit unit-1 --action-index 0 --notes "Sent message to Alex."
python3 app.py summary
```

Or with Make:

```bash
make units
make check-in
make summary
make answer UNIT=unit-1 Q=0 TEXT="My answer..."
make complete UNIT=unit-1 A=0 NOTES="Sent message to Alex."
```

## One-click cloud run (Codespaces / Dev Container)

This repo includes:
- `Dockerfile`
- `.devcontainer/devcontainer.json`

Steps:
1. Open the project in GitHub Codespaces (or in a VS Code/Cursor dev container).
2. Let the container build automatically.
3. Run:

```bash
python3 app.py units
python3 app.py check-in
python3 app.py summary
```

## Proactive engagement

`Frequency` in `config/agent_profile.md` controls when a check-in becomes due (in hours, e.g. `24h`).

To make it proactive in practice, run `python3 app.py check-in` on a schedule:
- macOS `launchd`
- cron
- or any job scheduler

## Extending to more files

- Add more plan files and combine them in `mcp_server.py`.
- Add a richer profile schema (preferred hours, max message length, motivational style).
- Replace template messaging with an LLM call while still routing plan/progress access through MCP tools.

## Why this illustrates MCP

The agent logic does not directly manipulate plan/progress internals. It asks the MCP tool server for capabilities and data, which keeps data access structured and replaceable.
