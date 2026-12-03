# Repository guidelines

Use English for public repository content. This repository owns development setup, the editor workspace and project coordination. Each component has its own Git history, instructions, CI and release cycle.

Read the component's AGENTS.md before changing it. Check status and run verification from each affected root. Make contract changes in the owning repository and verify them against consumers. See the [architecture and contracts](README.md).

Keep statements, generated financial reports, credentials and the optional shared handoff index private. Use synthetic fixtures in tests.

For initial setup or a partial installation, follow the [development setup skill](.agents/skills/reconciliation-dev-setup/SKILL.md). Use the component test and quality tasks from the editor workspace when working on a child.
