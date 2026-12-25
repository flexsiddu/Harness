from pathlib import Path
import yaml

SKILL_DIRS = [Path("C:/Coding Stuff/Dependancies/Skills")]

def find_skills():
    """Map each skill name to its description and SKILL.md path."""
    found_skills = {}
    for directory in SKILL_DIRS:
        for path in sorted(directory.glob("**/SKILL.md")):
            _, frontmatter, _ = path.read_text(encoding="utf-8").split("---", 2)
            meta = yaml.safe_load(frontmatter)
            description = " ".join(meta["description"].split())
            found_skills[meta["name"]] = {"description": description, "path": path}
    return found_skills

SKILLS = find_skills()

def skills_prompt():
    return "\n".join(f"- {name}: {s['description']}" for name, s in SKILLS.items())