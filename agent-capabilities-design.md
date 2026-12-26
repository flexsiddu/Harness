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
| 1. Permission for self | Risk-tiered tool registry: `read` auto-approves, `write`/`edit` self-justify + log and require human `y/n/a` approval, `destructive` (`rm`/`del`/`rmdir`, destructive `bash`) requires human; `PermissionPolicy` scans both Unix and Windows `cmd.exe` destructive patterns (`del`, `rmdir`, `rd`, `erase`, `move`, `powershell`, `>`, `>>`) |
| 2. Human input | Pre-tool hook in `agent.py` loop; pauses with `ui.get_user_input()` showing tool name + args; options: `y`/`n`/`a` (always this session); `write_file` and `edit_file` always pass through the `y/n/a` gate so no file is modified without approval |
| 3. Memory | Token-budgeted sliding window; real token counter from `response.usage.prompt_tokens` (no character heuristic); compaction triggers only when crossing ~80% of budget; summary folded into a single consolidated block (one `system` message replaced in place) so prefix caching stays intact between compactions |
| 4. Parallel agent workflows | **Coordinator + sub-agents**: coordinator owns the plan, message history, and the single Rich spinner; sub-agents run silently or emit plain thread-safe status lines (never `ui.thinking()`/`console.status()`); sub-agents restricted to read-only tools (`read_file`, `read_skill`, safe `bash`); all `write_file`/`edit_file`/destructive calls stay sequential on the coordinator thread |
| 5. Planning | Inline plan artifact (plan steps live in message history and/or a `PLAN.md`), checked off during execution; feeds the approval layer |

## How the pieces fit together
- **Permission (1) + human gate (2)** share one approval layer in `permission.py`. A `PermissionPolicy` assigns each tool a risk tier and returns `self-approve` / `needs-human`. It scans both Unix and Windows `cmd.exe` destructive patterns (`del`, `rmdir`, `rd`, `erase`, `move`, `powershell`, `>`, `>>`). `write_file` and `edit_file` are `needs-human` and go through the `y/n/a` gate. The agent loop checks the policy before `TOOLS[name](**args)`.
- **Memory (3)** wraps the `messages` list in `agent.py`. The real token counter reads `response.usage.prompt_tokens` from the last LLM response (no character heuristic). Compaction triggers only when total tokens cross ~80% of budget. The oldest non-system turns are summarized via one LLM call and folded into a single consolidated block that replaces the previous summary in place — never accumulating multiple mid-conversation `system` messages — so prefix caching stays intact between compactions.
- **Planning (5)** produces the step list that the coordinator consumes. Each step names its tool(s), so the approval layer can pre-check them.
- **Parallel (4)**: the coordinator holds the single Rich spinner and runs sequentially all `write_file`/`edit_file`/destructive calls. Independent plan steps run as read-only sub-agents (read-only tools only: `read_file`, `read_skill`, safe `bash`); sub-agents never call `ui.thinking()`/`console.status()` — they run silently or log plain thread-safe status lines — so concurrent threads never collide on Rich `Live` or on `stdin` for human approval. Results are aggregated back into the coordinator's conversation.

## What's left to the builder
- Token-counting method: `response.usage.prompt_tokens` from the last LLM response (decided; no `tiktoken` or character heuristic).
- Risk-tier assignment: `write_file`/`edit_file` = `needs-human` via `y/n/a`; destructive `bash` patterns scanned for both Unix and Windows `cmd.exe` (decided in `permission.py`).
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

## Phased Implementation Order

**Phase 1: `permission.py` + `ui.py` `y/n/a` approval hook**
- `PermissionPolicy` with risk tiers (`self-approve` / `needs-human`) and Windows-aware destructive-pattern detection (`del`, `rmdir`, `rd`, `erase`, `move`, `powershell`, `>`, `>>` alongside Unix `rm`, `rmdir`, etc.)
- `write_file` and `edit_file` classed as `needs-human`, routed through the `y/n/a` gate — no file is modified without approval
- `ui.py`: approval prompt showing tool name + args with `y`/`n`/`a` (yes / no / always-for-session), wired into the `agent.py` pre-tool hook

**Phase 2: `memory.py` + `planning.py`**
- `memory.py`: real token counter from `response.usage.prompt_tokens` (no character heuristic); compaction triggers only when crossing ~80% of budget; summary folded into a single consolidated block replaced in place, not accumulating mid-conversation `system` messages, so prefix caching stays intact between compactions
- `planning.py`: plan artifact read/write; steps checked off during execution; feeds the approval layer

**Phase 3: `coordinator.py` (read-only parallel sub-agents)**
- Coordinator owns the plan, message history, and the single Rich spinner
- Sub-agents restricted to read-only tools (`read_file`, `read_skill`, safe `bash`) — never `write_file`, `edit_file`, or destructive `bash`
- Sub-agents never call `ui.thinking()`/`console.status()`; they run silently or log plain thread-safe status lines while the coordinator holds the single spinner, avoiding Rich `LiveError` and `stdin` collisions
- All `write_file`/`edit_file`/destructive calls stay sequential on the main coordinator thread
