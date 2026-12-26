import os
import subprocess

from skills import SKILLS
from planning import plan


def bash(command: str, workdir: str | None = None) -> str:
    """Run a Windows cmd.exe command and return its combined stdout and stderr."""
    try:
        result = subprocess.run(
            command, shell=True, cwd=workdir, capture_output=True, text=True, timeout=60
        )
        return (result.stdout + result.stderr) or "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: command timed out after 60 seconds."
    except Exception as e:
        return f"Error running command: {e}"


def read_file(path: str) -> str:
    """Read a file and return its contents."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Error reading file '{path}': {e}"


def write_file(path: str, content: str) -> str:
    """Create or overwrite a file with the given content."""
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote {len(content)} characters to '{path}'."
    except Exception as e:
        return f"Error writing file '{path}': {e}"


def edit_file(path: str, old_string: str, new_string: str) -> str:
    """Replace an exact unique substring in a file."""
    try:
        with open(path, encoding="utf-8") as f:
            content = f.read()

        count = content.count(old_string)
        if count == 0:
            return f"Error: old_string not found in '{path}'. Read the file first to match exact text."
        if count > 1:
            return f"Error: old_string matched {count} times in '{path}'. Provide more surrounding context so it matches once."

        updated = content.replace(old_string, new_string, 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(updated)
        return f"Successfully edited '{path}'."
    except Exception as e:
        return f"Error editing file '{path}': {e}"

def read_skill(name: str) -> str:
    """Open a skill and return its full instructions."""
    if name not in SKILLS:
        return f"No skill named '{name}'."
    return SKILLS[name]["path"].read_text(encoding="utf-8")

def write_plan(steps):
    """Create or replace the active plan with ordered steps."""
    try:
        plan.write_plan(steps)
        return f"Plan written with {len(plan.steps)} steps. Saved to PLAN.md."
    except Exception as e:
        return f"Error writing plan: {e}"


def update_plan(step_id, status, notes=None):
    """Update a plan step's status (pending / in_progress / done)."""
    try:
        plan.update_plan(step_id, status, notes)
        return f"Plan updated: step {step_id} is now {status}. Saved to PLAN.md."
    except Exception as e:
        return f"Error updating plan: {e}"


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a Windows cmd.exe command (not Linux/bash) and return its combined stdout and stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The Windows cmd.exe command to run",
                    }
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file and return its contents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to read",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create a new file or completely overwrite an existing file with new content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to create or overwrite",
                    },
                    "content": {
                        "type": "string",
                        "description": "Full text content to write to the file",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Make a targeted edit to an existing file by replacing one exact unique block of text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file to edit",
                    },
                    "old_string": {
                        "type": "string",
                        "description": "Exact existing text to replace (must appear only once in the file)",
                    },
                    "new_string": {
                        "type": "string",
                        "description": "Replacement text",
                    },
                },
                "required": ["path", "old_string", "new_string"],
            },
        },
    },
    {
        "type":"function",
        "function": {
            "name": "read_skill",
            "description": "Open a skill and return its full instructions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Name of the skill to read",
                    }
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_plan",
            "description": "Create or replace the active plan with ordered steps.",
            "parameters": {
                "type": "object",
                "properties": {
                    "steps": {
                        "type": "array",
                        "description": "Ordered list of plan steps.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {
                                    "type": "string",
                                    "description": "Short step title.",
                                },
                                "status": {
                                    "type": "string",
                                    "description": "Step status: pending / in_progress / done (default pending).",
                                },
                                "notes": {
                                    "type": "string",
                                    "description": "Optional notes attached to the step.",
                                },
                            },
                            "required": ["title"],
                        },
                    }
                },
                "required": ["steps"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_plan",
            "description": "Update a plan step's status (pending / in_progress / done).",
            "parameters": {
                "type": "object",
                "properties": {
                    "step_id": {
                        "type": "integer",
                        "description": "The step id to update.",
                    },
                    "status": {
                        "type": "string",
                        "description": "New status: pending / in_progress / done.",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Optional notes to attach to the step.",
                    },
                },
                "required": ["step_id", "status"],
            },
        },
    },
]

TOOLS = {
    "bash": bash,
    "read_file": read_file,
    "write_file": write_file,
    "edit_file": edit_file,
    "read_skill": read_skill,
    "write_plan": write_plan,
    "update_plan": update_plan,
}