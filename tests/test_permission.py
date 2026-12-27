"""Unit tests for the permission policy (risk tiers + destructive guards)."""

import pytest
from harness.permission import (
    PermissionPolicy,
    PermissionDecision,
    DESTRUCTIVE_PATTERNS,
)


class TestPermissionDecision:
    def test_self_approve_constant(self):
        assert PermissionDecision.SELF_APPROVE == "self-approve"

    def test_needs_human_constant(self):
        assert PermissionDecision.NEEDS_HUMAN == "needs-human"


class TestDestructivePatterns:
    def test_patterns_are_non_empty(self):
        assert len(DESTRUCTIVE_PATTERNS) > 0

    def test_is_destructive_windows_del(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("del foo.txt") is True
        assert policy.is_destructive("DEL FOO.TXT") is True

    def test_is_destructive_unix_rm(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("rm -rf /tmp/foo") is True

    def test_is_destructive_rmdir(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("rmdir old_dir") is True

    def test_is_destructive_rd(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("rd /s /q dir") is True

    def test_is_destructive_erase(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("erase file.tmp") is True

    def test_is_destructive_move(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("move old new") is True

    def test_is_destructive_powershell(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("powershell -command ...") is True

    def test_is_destructive_output_redirection(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("echo hi > out.txt") is True
        assert policy.is_destructive("echo hi >> out.txt") is True

    def test_is_destructive_safe_commands(self):
        policy = PermissionPolicy()
        assert policy.is_destructive("dir") is False
        assert policy.is_destructive("type file.txt") is False
        assert policy.is_destructive("findstr pattern file.txt") is False
        assert policy.is_destructive("") is False
        assert policy.is_destructive("echo hello world") is False


class TestPermissionPolicyTier:
    def test_read_only_tools_self_approve(self):
        policy = PermissionPolicy()
        assert policy.tier("read_file", {}) == PermissionDecision.SELF_APPROVE
        assert policy.tier("read_skill", {"name": "some-skill"}) == PermissionDecision.SELF_APPROVE

    def test_write_file_needs_human(self):
        policy = PermissionPolicy()
        assert policy.tier("write_file", {"path": "x.txt", "content": "hi"}) == PermissionDecision.NEEDS_HUMAN

    def test_edit_file_needs_human(self):
        policy = PermissionPolicy()
        assert policy.tier("edit_file", {"path": "x.txt", "old_string": "a", "new_string": "b"}) == PermissionDecision.NEEDS_HUMAN

    def test_bash_destructive_always_needs_human(self):
        policy = PermissionPolicy()
        # Even if bash was "always" approved, destructive commands still need human.
        policy.mark_always("bash")
        assert policy.tier("bash", {"command": "del secrets.txt"}) == PermissionDecision.NEEDS_HUMAN

    def test_bash_non_destructive_needs_human_by_default(self):
        policy = PermissionPolicy()
        assert policy.tier("bash", {"command": "dir"}) == PermissionDecision.NEEDS_HUMAN

    def test_bash_non_destructive_self_approve_after_always(self):
        policy = PermissionPolicy()
        policy.mark_always("bash")
        assert policy.tier("bash", {"command": "dir"}) == PermissionDecision.SELF_APPROVE

    def test_delegate_tasks_self_approve(self):
        policy = PermissionPolicy()
        assert policy.tier("delegate_tasks", {"tasks": ["task 1"]}) == PermissionDecision.SELF_APPROVE

    def test_unknown_tool_needs_human(self):
        policy = PermissionPolicy()
        assert policy.tier("unknown_tool", {}) == PermissionDecision.NEEDS_HUMAN


class TestMarkAlways:
    def test_mark_always_caches_approval(self):
        policy = PermissionPolicy()
        policy.mark_always("write_file")
        assert policy.tier("write_file", {"path": "x.txt", "content": "hi"}) == PermissionDecision.SELF_APPROVE

    def test_clear_always_resets_cache(self):
        policy = PermissionPolicy()
        policy.mark_always("bash")
        policy.clear_always()
        assert policy.tier("bash", {"command": "dir"}) == PermissionDecision.NEEDS_HUMAN

    def test_clear_always_does_not_affect_destructive_bash(self):
        policy = PermissionPolicy()
        policy.mark_always("bash")
        policy.clear_always()
        assert policy.tier("bash", {"command": "del foo.txt"}) == PermissionDecision.NEEDS_HUMAN
