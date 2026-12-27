# Harness

A coding agent built on Windows (cmd.exe) with permission tiers, memory
compaction, planning, and read-only parallel sub-agent coordination.

## Features

| Feature | Description |
|---------|-------------|
| **Permission tiers** | Risk-based tool gating (`self-approve` / `needs-human`) with Windows cmd.exe destructive-command detection (`del`, `rm`, `rmdir`, `powershell`, `>`, etc.). |
| **Human-in-the-loop** | `y` / `n` / `a` (always-per-session) approval prompts before risky file writes and destructive commands. |
| **Memory compaction** | Token-budgeted sliding window with in-window summarization. Older turns are summarized into the system message in place, preserving prefix KV caching. |
| **Planning** | Ordered plan steps (`pending` / `in_progress` / `done`) persisted to `PLAN.md`. |
| **Parallel sub-agents** | `delegate_tasks` fans out independent read-only exploration to parallel sub-agents via `ThreadPoolExecutor` (read-only tools only, no human prompts). |

## Directory Tree

```
Harness/
├── pyproject.toml
├── README.md
├── .env.example
├── src/
│   └── harness/
│       ├── __init__.py
│       ├── agent.py          # main CLI loop & entry point
│       ├── llm.py            # OpenAI SDK client wrapper
│       ├── tools.py          # all tools + TOOL_SCHEMAS in one place
│       ├── permission.py     # risk tiers & Windows cmd.exe guards
│       ├── memory.py         # token-budgeted compaction
│       ├── planning.py       # PLAN.md state
│       ├── coordinator.py    # read-only parallel sub-agents
│       ├── skills.py         # SKILL.md progressive discovery
│       └── ui/
│           ├── __init__.py
│           └── console.py    # Rich UI components
└── tests/
    ├── test_permission.py
    ├── test_memory.py
    └── test_coordinator.py
```

## Setup

### Prerequisites

- Python 3.12+
- An NVIDIA API key (for the `integrate.api.nvidia.com` endpoint)

### Installation

```bash
# Clone the repo
cd Harness

# Create and activate a virtual environment
python -m venv env
.\env\Scripts\activate

# Install the package
pip install -e .

# Copy the example env file and add your API key
copy .env.example .env
# Edit .env and set NVIDIA_API_KEY=your-key-here
```

### Running

```bash
# Via the console script
harness

# Or directly
python -m harness.agent
```

## Benchmarks

| Metric | How to Measure It | What It Proves |
|--------|-------------------|----------------|
| **Prefix Cache Hit Rate** | Average `cached_tokens` / `prompt_tokens` across a 5-turn coding session (already hit 57% on a single audit turn). | Your prompt structure and in-place compaction actually preserve KV caching. |
| **Parallel Sub-Agent Speedup** | Time auditing 3 files sequentially vs. via `delegate_tasks` (ThreadPoolExecutor). | Quantifies the wall-clock latency win of your coordinator (e.g., ~2.3x faster). |
| **Compaction Token Savings** | Log `prompt_tokens` right before vs. right after `MemoryManager.compact()` fires. | Proves your sliding-window summarizer cuts context size without losing task state. |
| **Offline Safety & Unit Tests** | Run `pytest` across `permission`, `memory`, and `coordinator` (15/15 passing). | Proves destructive Windows commands are blocked and tool-call pairs are never broken. |

## Running Tests

```bash
pytest
```

Expected: 15/15 tests passing across `test_permission.py`, `test_memory.py`, and `test_coordinator.py`.

## Tools

All tools are defined exclusively in `src/harness/tools.py` and registered in both `TOOLS` (callable dict) and `TOOL_SCHEMAS` (OpenAI function-calling schemas):

- `bash` — run a Windows cmd.exe command
- `read_file` — read a file's contents
- `write_file` — create/overwrite a file (needs human approval)
- `edit_file` — targeted text replacement (needs human approval)
- `read_skill` — read a skill's instructions
- `write_plan` — create/replace the active plan
- `update_plan` — update a plan step's status
- `delegate_tasks` — fan out parallel read-only sub-agents
- `run_subagents` — alias for `delegate_tasks`
