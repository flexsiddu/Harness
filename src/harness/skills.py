from pathlib import Path
import os
import yaml

def _skill_dirs() -> list[Path]:
    """Read SKILL_DIR from the environment (comma-separated, optional)."""
    raw = os.getenv("SKILL_DIR", "")
    if not raw:
        return []
    return [Path(d.strip()) for d in raw.split(",") if d.strip()]

SKILL_DIRS = _skill_dirs()

def find_skills():
    """Map each skill name to its description and SKILL.md path."""
    found_skills = {}
    for directory in SKILL_DIRS:
        if not directory.exists():
            continue
        for path in sorted(directory.glob("**/SKILL.md")):
            _, frontmatter, _ = path.read_text(encoding="utf-8").split("---", 2)
            meta = yaml.safe_load(frontmatter)
            description = " ".join(meta["description"].split())
            found_skills[meta["name"]] = {"description": description, "path": path}
    return found_skills

SKILLS = find_skills()

def skills_prompt():
    return "\n".join(f"- {name}: {s['description']}" for name, s in SKILLS.items())
