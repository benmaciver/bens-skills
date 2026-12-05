# Artifact & Documentation Location Conventions

When generating, saving, or updating repository-level documentation, plans, skills, or rule artifacts, always store them inside the project's root `.cursor/` directory.

---

## Folder Hierarchy & Placement

All repository artifacts must be nested inside their designated subfolder under `.cursor/`:

| Artifact Type | Path | Examples / Purpose |
| :--- | :--- | :--- |
| **Implementation Plans** | `.cursor/plans/` | Architectural plans, roadmaps, implementation plans |
| **Specs** | `.cursor/specs/` | Feature specifications |
| **Tickets** | `.cursor/tickets/` | Tracer-bullet implementation tickets |
| **Cursor Skills** | `.cursor/skills/` | Skill definitions, operational guides, domain knowledge |
| **System Rules** | `.cursor/rules/` | Project rules, code style guidelines, constraints |
| **Context & Notes** | `.cursor/context/` | Background research, legacy notes, reference materials |

---

## Directory Creation Rule

- **Automatic Directory Creation:** If any required directory along the target path (e.g., `.cursor/plans/` or `.cursor/skills/`) does not exist when creating or saving an artifact, **create the necessary directory structure immediately before writing the file**.
- Do not create repository-level documentation files in the root folder or outside `.cursor/` unless explicitly instructed.