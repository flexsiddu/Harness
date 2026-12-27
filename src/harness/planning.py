"""Lightweight plan state: ordered steps with pending / in_progress / done status.

The plan lives in memory and is persisted to ``PLAN.md`` in the working
directory. ``write_plan`` creates/replaces the ordered step list;
``update_plan`` checks a step off (or moves it back). Used by the agent's
tool layer and surfaced in the UI whenever it changes.
"""

from pathlib import Path
import re

PLAN_PATH = Path("PLAN.md")
VALID_STATUSES = ("pending", "in_progress", "done")


class PlanStep:
    def __init__(self, step_id, title, status="pending", notes=""):
        self.id = int(step_id)
        self.title = title
        self.status = status
        self.notes = notes

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "notes": self.notes,
        }


class Plan:
    def __init__(self, path=PLAN_PATH):
        self.path = Path(path)
        self.steps = []
        self._next_id = 1
        self.load()

    def load(self):
        """Load the plan from PLAN.md if it exists."""
        self.steps = []
        self._next_id = 1
        if not self.path.exists():
            return
        try:
            text = self.path.read_text(encoding="utf-8")
        except Exception:
            return
        self._parse_markdown(text)

    def _parse_markdown(self, text):
        current_id = None
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^(\d+)\.\s*\[(pending|in_progress|done)\]\s*(.*)$", line)
            if m:
                step_id = int(m.group(1))
                title = m.group(3).strip()
                self.steps.append(PlanStep(step_id, title, m.group(2)))
                current_id = step_id
                self._next_id = max(self._next_id, step_id + 1)
                continue
            m = re.match(r"^- notes:\s*(.*)$", line, re.IGNORECASE)
            if m and current_id is not None:
                for step in self.steps:
                    if step.id == current_id:
                        step.notes = m.group(1).strip()
                        break

    def write_plan(self, steps):
        """Replace the plan with an ordered list of steps."""
        self.steps = []
        self._next_id = 1
        for idx, item in enumerate(steps, start=1):
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            status = item.get("status", "pending")
            if status not in VALID_STATUSES:
                status = "pending"
            notes = str(item.get("notes", "") or "")
            self.steps.append(PlanStep(idx, title, status, notes))
            self._next_id = idx + 1
        self.save()
        return list(self.steps)

    def update_plan(self, step_id, status, notes=None):
        """Update a single step's status (and optional notes)."""
        if status not in VALID_STATUSES:
            raise ValueError(
                f"invalid status '{status}'; expected one of {VALID_STATUSES}"
            )
        for step in self.steps:
            if step.id == int(step_id):
                step.status = status
                if notes is not None:
                    step.notes = str(notes)
                self.save()
                return step
        raise KeyError(f"no step with id {step_id}")

    def mark_in_progress(self, step_id):
        return self.update_plan(step_id, "in_progress")

    def mark_done(self, step_id):
        return self.update_plan(step_id, "done")

    def save(self):
        self.path.write_text(self.to_markdown(), encoding="utf-8")

    def to_markdown(self):
        lines = ["# Plan", ""]
        if not self.steps:
            lines.append("*No steps yet.*")
        else:
            for step in self.steps:
                lines.append(f"{step.id}. [{step.status}] {step.title}")
                if step.notes:
                    lines.append(f"   - notes: {step.notes}")
        lines.append("")
        return "\n".join(lines)

    def __repr__(self):
        return f"Plan(steps={len(self.steps)})"


plan = Plan()
