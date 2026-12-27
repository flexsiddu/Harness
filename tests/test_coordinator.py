"""Unit tests for the coordinator (read-only parallel sub-agents)."""

import pytest
from harness.coordinator import (
    run_subagent,
    run_parallel_tasks,
    SUBAGENT_TOOL_NAMES,
    SUBAGENT_TOOL_SCHEMAS,
    MAX_STEPS,
)


class _FakeMessage:
    """Minimal mock of an OpenAI ChatCompletionMessage with model_dump."""

    def __init__(self, content, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []

    def model_dump(self, exclude_none=True):
        return {"content": self.content, "tool_calls": self.tool_calls}


class TestCoordinatorConstants:
    def test_subagent_tool_names_read_only(self):
        assert "read_file" in SUBAGENT_TOOL_NAMES
        assert "read_skill" in SUBAGENT_TOOL_NAMES
        assert "bash" in SUBAGENT_TOOL_NAMES
        assert "write_file" not in SUBAGENT_TOOL_NAMES
        assert "edit_file" not in SUBAGENT_TOOL_NAMES
        assert "delegate_tasks" not in SUBAGENT_TOOL_NAMES

    def test_subagent_schemas_match_tool_names(self):
        schema_names = {s["function"]["name"] for s in SUBAGENT_TOOL_SCHEMAS}
        assert schema_names == SUBAGENT_TOOL_NAMES

    def test_max_steps_positive(self):
        assert MAX_STEPS > 0


class TestRunParallelTasksValidation:
    def test_requires_list(self):
        with pytest.raises(TypeError):
            run_parallel_tasks("not a list")

    def test_requires_list_not_dict(self):
        with pytest.raises(TypeError):
            run_parallel_tasks({"not": "a list"})


class TestRunSubagentMocked:
    """Test run_subagent with a mocked LLM that returns immediately."""

    def test_run_subagent_returns_answer(self, monkeypatch):
        from harness import coordinator as coord

        def fake_call_llm(messages, use_tools=True, tools=None):
            return _FakeMessage("sub-agent final answer"), {}

        monkeypatch.setattr(coord, "call_llm", fake_call_llm)
        result = run_subagent("explore the codebase")
        assert result == "sub-agent final answer"

    def test_run_subagent_respects_max_steps(self, monkeypatch):
        from harness import coordinator as coord

        call_count = []
        def fake_call_llm(messages, use_tools=True, tools=None):
            call_count.append(1)
            return _FakeMessage("still thinking"), {}

        monkeypatch.setattr(coord, "call_llm", fake_call_llm)
        result = run_subagent("explore")
        assert len(call_count) <= MAX_STEPS

    def test_run_subagent_handles_tool_calls(self, monkeypatch):
        from harness import coordinator as coord

        def fake_call_llm(messages, use_tools=True, tools=None):
            return _FakeMessage(content=None, tool_calls=[]), {}

        monkeypatch.setattr(coord, "call_llm", fake_call_llm)
        result = run_subagent("explore")
        assert result == "" or "sub-agent stopped" in result
