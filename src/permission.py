"""Permission policy: risk tiers and destructive-pattern detection for tools.

The agent runs on Windows cmd.exe.  This module decides, per tool call,
whether the action may proceed without human input (self-approve) or must
pause for a y/n/a approval.  ``a`` (always) is scoped per tool and can
never bypass destructive ``bash`` checks.
"""

import re

# Patterns that mark a bash command as destructive on both Unix and
# Windows cmd.exe.  Checked case-insensitively against the raw command
# string before execution.
DESTRUCTIVE_PATTERNS = [
    r"\bdel\b",        # Windows delete
    r"\berase\b",      # Windows erase
    r"\brmdir\b",      # Windows rmdir / Unix rmdir
    r"\brd\b",         # Windows rd
    r"\brm\b",         # Unix rm
    r"\bmove\b",       # Windows move (can overwrite / destroy)
    r"\bpowershell\b", # Windows PowerShell escape hatch
    r">\s*>?",         # output redirection > and >>
]


class PermissionDecision:
    SELF_APPROVE = "self-approve"
    NEEDS_HUMAN = "needs-human"


class PermissionPolicy:
    """Risk-tier policy for the agent's tools.

    - read_file / read_skill: always self-approve (read-only).
    - write_file / edit_file: needs human y/n/a approval; 'always' can
      cache a per-tool yes for the session.
    - bash: non-destructive commands need human y/n/a (with per-tool
      'always' caching); destructive commands always need human and can
      never be bypassed by 'always'.
    """

    READ_ONLY_TOOLS = frozenset({"read_file", "read_skill"})
    NEEDS_HUMAN_TOOLS = frozenset({"write_file", "edit_file"})

    def __init__(self):
        # Per-tool "always" approvals granted by the user this session.
        self._always_approved: set[str] = set()

    def tier(self, tool_name: str, args: dict) -> str:
        """Return SELF_APPROVE or NEEDS_HUMAN for the given tool call.

        Destructive bash commands always return NEEDS_HUMAN and can never
        be bypassed by a prior 'always' approval.
        """
        # Destructive bash is always gated, regardless of 'always' scope.
        if tool_name == "bash":
            command = (args or {}).get("command", "")
            if self.is_destructive(command):
                return PermissionDecision.NEEDS_HUMAN
            # Non-destructive bash: honours per-tool 'always'.
            if tool_name in self._always_approved:
                return PermissionDecision.SELF_APPROVE
            return PermissionDecision.NEEDS_HUMAN

        # write_file / edit_file: gated by y/n/a, but 'always' can cache yes.
        if tool_name in self.NEEDS_HUMAN_TOOLS:
            if tool_name in self._always_approved:
                return PermissionDecision.SELF_APPROVE
            return PermissionDecision.NEEDS_HUMAN

        # Read-only tools: always self-approve.
        if tool_name in self.READ_ONLY_TOOLS:
            return PermissionDecision.SELF_APPROVE

        # delegate_tasks only fans out read-only sub-agents and performs no
        # writes itself, so it is self-approve on the coordinator thread.
        if tool_name == "delegate_tasks":
            return PermissionDecision.SELF_APPROVE

        # Unknown / future tools default to needs-human.
        return PermissionDecision.NEEDS_HUMAN

    def mark_always(self, tool_name: str) -> None:
        """Record a per-tool 'always' approval from the user."""
        self._always_approved.add(tool_name)

    def clear_always(self) -> None:
        """Clear all per-tool 'always' approvals (e.g. session reset)."""
        self._always_approved.clear()

    def is_destructive(self, command: str) -> bool:
        """True if a bash command matches a destructive pattern and must be blocked."""
        if not command:
            return False
        lowered = command.lower()
        for pattern in DESTRUCTIVE_PATTERNS:
            if re.search(pattern, lowered):
                return True
        return False
