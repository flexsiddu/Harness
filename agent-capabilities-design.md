# Harness Agent Capabilities — Design Doc

## Intent & why
Make Harness a safer, more capable coding agent that can:
1. Authorize its own low-risk actions (permission for self).
2. Pause for human approval before risky actions (human-in-the-loop).
3. Remember long conversations by summarizing when the context window fills (memory).
4. Run independent work in parallel via a coordinator + sub-agents (parallel agent workflows).
5. Plan work before executing it (planning).

All five stay within the existing CLI architecture — no web UI, no new major dependencies.

## Goals
1. **Permission for self** — agent decides on its own whether it may run a tool, based on risk tier; decision is logged into the conversation.
2. **Human input before certain actions** — a pre-tool approval gate (yes / no / always-for-session) for risky tools.
3. **Memory with context summarization** — when total tokens exceed a budget, oldest non-system turns are summarized via an LLM call and replaced by a summary message; recent turns stay verbatim.
4. **Parallel agent workflows** — a coordinator reads the plan, spawns independent sub-agents for plan steps that don't depend on each other, and aggregates their results back into the main loop.
5. **Planning** — before executing a multi-step task, the agent writes a plan (ordered steps, expected outcomes, tool needs) and checks steps off as it completes them.

## Non-goals
- Persistent vector-database memory (feature 3 is in-window summarization only).
- Real-time multi-user collaboration or a GUI/web interface.
- Fully autonomous operation with zero human oversight.
- Changing the existing tool set or skill-discovery mechanism.

## Anti-goals
- Agent deleting or overwriting files without any approval.
- Silent context loss when the window fills (everything older than the window must be summarized, not dropped).
- Independent tool calls blocking each other sequentially when they could run in parallel.
- Planning that produces a document but never drives execution.

## Constraints
- Windows cmd.exe, Python 3.12, existing deps only (`openai`, `rich`, `python-dotenv`, `pyyaml`).
- Remains a single-command CLI (`python agent.py`).
- Existing `TOOLS` / `TOOL_SCHEMAS` and skill system stay intact.
- No new external services or databases.

## Approaches selected

| Feature | Approach |
|---------|----------|
| 1. Permission for self | Risk-tiered tool registry: `read` auto-approves, `write` self-justifies + logs, `destructive` (e.g. `rm`, destructive `bash`) requires human |
| 2. Human input | Pre-tool hook in `agent.py` loop; pauses with `ui.get_user_input()` showing tool name + args; options: `y`/`n`/`a` (always this session) |
| 3. Memory | Token-budgeted sliding window + LLM summary injection; summaries accumulate as system messages |
| 4. Parallel agent workflows | **Coordinator + sub-agents**: coordinator owns the plan and message history, spawns sub-agents for independent plan steps, aggregates results back |
| 5. Planning | Inline plan artifact (plan steps live in message history and/or a `PLAN.md`), checked off during execution; feeds the approval layer |

## How the pieces fit together
- **Permission (1) + human gate (2)** share one approval layer. A `PermissionPolicy` assigns each tool a risk tier and returns `self-approve` / `needs-human`. The agent loop checks it before `TOOLS[name](**args)`.
- **Memory (3)** wraps the `messages` list in `agent.py`. A token counter triggers summarization of the oldest turns before they fall out of the window.
- **Planning (5)** produces the step list that the coordinator consumes. Each step names its tool(s), so the approval layer can pre-check them.
- **Parallel (4)** runs independent plan steps as sub-agents (separate `agent.py` invocations or threads with isolated message histories), then returns results to the coordinator, which merges them back into the main conversation.

## What's left to the builder
- Exact token-counting method (character heuristic vs. `tiktoken` if a dep is added).
- Exact risk-tier assignment per tool name / per argument pattern (e.g., `bash` with `rm` = destructive).
- Sub-agent communication mechanism (shared plan file on disk vs. in-process message queue).
- Plan artifact format (Markdown `PLAN.md` vs. structured blocks in message history).
- Summary prompt wording and what it must preserve (decisions, file paths, pending tasks).

## Files expected to change
- `src/agent.py` — main loop: approval hook, memory summarization, plan tracking, coordinator/sub-agent orchestration
- `src/tools.py` — risk tiers on tools, `PermissionPolicy`, possibly new coordinator tool schemas
- `src/ui.py` — approval prompt display, sub-agent status output
- `src/llm.py` — optional tokenizer / summary call helper
- New file: `src/permission.py` (or `src/approval.py`) — risk policy logic
- New file: `src/memory.py` (or in `agent.py`) — token budget + summarization
- New file: `src/planning.py` (or in `agent.py`) — plan artifact read/write
- New file: `src/coordinator.py` — sub-agent spawning and result aggregation
