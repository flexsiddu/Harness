"""Token-budgeted conversation memory with in-window summarization.

Tracks real token usage from ``response.usage.prompt_tokens`` (no character
heuristic, no ``tiktoken``). When total tokens cross ~80% of ``MAX_TOKENS``,
the oldest non-system turns are summarized via a single ``call_llm`` call made
without tools and folded into the system message *in place* (replacing any
prior summary) so prefix caching stays intact between compactions.

The most recent ``RECENT_TURNS`` turns are always kept verbatim. Assistant
``tool_calls`` messages are never sliced away from their ``tool`` response
messages: compaction only runs at clean turn boundaries (right before an LLM
call, when the history ends in a user or tool message) and only summarizes
complete older turns, so a pending assistant tool call is always paired with
its responses.
"""

from .llm import call_llm

MAX_TOKENS = 60000
COMPACTION_RATIO = 0.80
RECENT_TURNS = 6

SUMMARY_SECTION = "\n\n## Conversation Summary\n"


class MemoryManager:
    """Sliding-window memory that owns the conversation ``messages`` list."""

    def __init__(self, system_prompt, max_tokens=MAX_TOKENS,
                 ratio=COMPACTION_RATIO, recent_turns=RECENT_TURNS):
        self.system_prompt = system_prompt
        self.max_tokens = max_tokens
        self.compaction_threshold = int(max_tokens * ratio)
        self.recent_turns = recent_turns
        self.summary = None  # consolidated summary folded into the system prompt
        self.messages = []   # full conversation history, system message at index 0
        self.total_tokens = 0  # real prompt_tokens from the last LLM response

    def build_initial_messages(self):
        """Create the initial history and return the shared list object."""
        self.messages = [{"role": "system", "content": self._system_content()}]
        return self.messages

    def _system_content(self):
        content = self.system_prompt
        if self.summary:
            content += SUMMARY_SECTION + self.summary
        return content

    def add(self, message):
        """Append a message to the owned history (same list the agent uses)."""
        self.messages.append(message)

    def record_usage(self, usage):
        """Update the real token count from the last LLM response."""
        self.total_tokens = int(usage.get("prompt_tokens", 0) or 0)

    def should_compact(self):
        """True when total tokens have crossed the compaction threshold."""
        return self.total_tokens >= self.compaction_threshold

    def compact(self, call_llm):
        """Summarize older turns into the system prompt, keeping recent turns verbatim.

        Returns True if a compaction happened, False otherwise.
        """
        turns = self._group_turns()
        if len(turns) <= self.recent_turns:
            return False  # nothing old enough to summarize

        older = [m for t in turns[:-self.recent_turns] for m in t]
        kept = [m for t in turns[-self.recent_turns:] for m in t]

        summary_text = self._summarize(older, call_llm)
        self.summary = summary_text

        # Mutate the list in place so the agent's reference stays valid and the
        # system message stays at index 0 (prefix caching intact).
        self.messages[:] = [{"role": "system", "content": self._system_content()}] + kept
        self.total_tokens = 0  # the next LLM call reports the real count
        return True

    def _group_turns(self):
        """Split non-system messages into turns, each starting at a user message.

        A turn is complete when its assistant tool_calls are paired with their
        tool responses; only complete older turns are ever summarized.
        """
        turns = []
        current = []
        for message in self.messages[1:]:  # skip the system message
            if message.get("role") == "user" and current:
                turns.append(current)
                current = []
            current.append(message)
        if current:
            turns.append(current)
        return turns

    def _summarize(self, older, call_llm):
        instruction = (
            "You are summarizing an earlier portion of a coding-agent conversation. "
            "Produce a compact consolidated summary that preserves: key decisions, "
            "file paths created or modified, APIs or interfaces discovered, pending "
            "tasks, and any user constraints. Do not summarize the most recent turns. "
            "Write a single summary block suitable for folding back into the system "
            "prompt. Keep the summary concise and under 250 words."
        )
        summary_messages = [
            {"role": "system", "content": instruction},
            {"role": "user", "content": "Summarize these older conversation turns:\n\n"
                                        + self._format_messages(older)},
        ]
        message, _usage = call_llm(summary_messages, use_tools=False)
        return message.content or ""

    @staticmethod
    def _format_messages(messages):
        parts = []
        for m in messages:
            role = m.get("role", "unknown")
            content = m.get("content", "")
            if role == "assistant" and m.get("tool_calls"):
                calls = ", ".join(tc.function.name for tc in m["tool_calls"])
                parts.append(f"[assistant called tools: {calls}]")
            elif role == "tool":
                parts.append(f"[tool result {m.get('tool_call_id')}: {content}]")
            else:
                parts.append(f"[{role}] {content}")
        return "\n\n".join(parts)
