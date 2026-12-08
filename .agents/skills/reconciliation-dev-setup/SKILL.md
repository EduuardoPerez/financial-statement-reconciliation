---
name: reconciliation-dev-setup
description: Prepare, resume or diagnose the local development workspace for the financial statement reconciliation repositories.
---

# Reconciliation development setup

Run `./scripts/setup-dev.sh` from the parent checkout. Git and uv must be on PATH. The script clones missing components and syncs their locked development dependencies. Public clones and synthetic tests work without statement files or Sheets credentials.

For a partial installation, read the component summary and the first Git or uv error. For an unexpected destination, inspect its Git root and origin locally. Preserve local files and ask the owner to resolve a conflicting directory or remote before retrying. For a dependency failure, resolve the reported interpreter, network or lockfile problem in the affected component, then rerun the same script. Existing branches and commits are reused.

Verify all three components report ready. Open the printed workspace and use the component test tasks for a full test run when requested. Each component can also open independently as a Git root.

For statement processing configuration, use the processor's `financial-statement-processor/.agents/skills/configuration-assistant/SKILL.md` after setup.
