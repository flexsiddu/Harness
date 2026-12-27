"""Unit tests for the token-budgeted memory manager."""

import pytest
from harness.memory import MemoryManager


class TestMemoryManagerInit:
    def test_default_values(self):
        m = MemoryManager("system prompt")
        assert m.system_prompt == "system prompt"
        assert m.max_tokens == 60000
        assert m.compaction_threshold == 48000
        assert m.recent_turns == 6
        assert m.summary is None
        assert m.messages == []
        assert m.total_tokens == 0

    def test_custom_values(self):
        m = MemoryManager("sys", max_tokens=1000, ratio=0.5, recent_turns=3)
        assert m.max_tokens == 1000
        assert m.compaction_threshold == 500
        assert m.recent_turns == 3


class TestBuildInitialMessages:
    def test_creates_system_message(self):
        m = MemoryManager("You are a helpful agent.")
        messages = m.build_initial_messages()
        assert len(messages) == 1
        assert messages[0]["role"] == "system"
        assert "You are a helpful agent." in messages[0]["content"]
        assert m.messages is messages  # same list object


class TestAddAndRecordUsage:
    def test_add_appends_message(self):
        m = MemoryManager("sys")
        m.build_initial_messages()
        m.add({"role": "user", "content": "hello"})
        assert len(m.messages) == 2
        assert m.messages[1] == {"role": "user", "content": "hello"}

    def test_record_usage_updates_tokens(self):
        m = MemoryManager("sys")
        m.record_usage({"prompt_tokens": 5000, "completion_tokens": 200})
        assert m.total_tokens == 5000

    def test_record_usage_handles_none(self):
        m = MemoryManager("sys")
        m.record_usage({"prompt_tokens": None, "completion_tokens": 0})
        assert m.total_tokens == 0


class TestShouldCompact:
    def test_below_threshold(self):
        m = MemoryManager("sys")
        m.total_tokens = 1000
        assert m.should_compact() is False

    def test_at_threshold(self):
        m = MemoryManager("sys")
        m.total_tokens = m.compaction_threshold
        assert m.should_compact() is True

    def test_above_threshold(self):
        m = MemoryManager("sys")
        m.total_tokens = m.compaction_threshold + 1
        assert m.should_compact() is True


class TestGroupTurns:
    def test_groups_by_user_messages(self):
        m = MemoryManager("sys")
        m.messages = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "turn 1 user"},
            {"role": "assistant", "content": "turn 1 assistant"},
            {"role": "user", "content": "turn 2 user"},
            {"role": "assistant", "content": "turn 2 assistant"},
        ]
        turns = m._group_turns()
        assert len(turns) == 2
        assert turns[0][0]["role"] == "user"
        assert turns[0][0]["content"] == "turn 1 user"
        assert turns[1][0]["role"] == "user"
        assert turns[1][0]["content"] == "turn 2 user"

    def test_keeps_tool_messages_with_preceding_assistant(self):
        m = MemoryManager("sys")
        m.messages = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "run bash"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "bash"}}]},
            {"role": "tool", "tool_call_id": "1", "content": "output"},
        ]
        turns = m._group_turns()
        assert len(turns) == 1
        assert len(turns[0]) == 3  # user + assistant + tool


class TestCompact:
    def test_no_compaction_when_few_turns(self, monkeypatch):
        m = MemoryManager("sys")
        m.build_initial_messages()
        m.add({"role": "user", "content": "hello"})
        m.add({"role": "assistant", "content": "hi there"})

        called = []
        def fake_call_llm(msgs, use_tools=True):
            called.append(True)
            class Msg:
                content = "summary"
            return Msg(), {}

        result = m.compact(fake_call_llm)
        assert result is False
        assert len(called) == 0

    def test_compact_summarizes_and_keeps_recent(self, monkeypatch):
        m = MemoryManager("sys", recent_turns=1)
        m.build_initial_messages()

        # Add 3 turns (more than recent_turns=1)
        for i in range(3):
            m.add({"role": "user", "content": f"user turn {i}"})
            m.add({"role": "assistant", "content": f"assistant turn {i}"})

        called = []
        def fake_call_llm(msgs, use_tools=True):
            called.append(True)
            class Msg:
                content = "older turns summarized"
            return Msg(), {}

        result = m.compact(fake_call_llm)
        assert result is True
        assert len(called) == 1
        assert m.summary == "older turns summarized"

        # System message should contain the summary
        sys_content = m.messages[0]["content"]
        assert "older turns summarized" in sys_content

        # Only recent turns (1 turn = 2 messages) should remain after system
        assert len(m.messages) == 3  # system + 1 user + 1 assistant

    def test_compact_resets_total_tokens(self, monkeypatch):
        m = MemoryManager("sys", recent_turns=1)
        m.build_initial_messages()
        m.total_tokens = 50000

        m.add({"role": "user", "content": "turn 1"})
        m.add({"role": "assistant", "content": "resp 1"})
        m.add({"role": "user", "content": "turn 2"})
        m.add({"role": "assistant", "content": "resp 2"})

        def fake_call_llm(msgs, use_tools=True):
            class Msg:
                content = "summary"
            return Msg(), {}

        m.compact(fake_call_llm)
        assert m.total_tokens == 0
