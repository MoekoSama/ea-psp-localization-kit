# Project Instructions

Created: 2026-12-19. Project: ea-psp-localization-kit. Scope: this project only.

## Project startup

- Before changing project files or external state, read this file, `README.md`, `MEMORY.md`, and `ENGINEERING-GUIDELINES.md` when present. Treat lowercase equivalents as the same files.
- Project-specific rules here take precedence over global defaults. Keep project-specific commands, architecture, constraints, verification, and deployment guidance here.
- If `README.md` or `MEMORY.md` is missing, check `C:\Users\Dell\.codex\templates\` for a matching template. Create it with obvious project details filled in before implementation. Ask once for any required details that cannot be inferred.
- `MEMORY.md` records durable project context: decisions, tradeoffs, pitfalls, user corrections, useful references, and non-secret operational notes. Never store secret values. Do not duplicate facts obvious from the code.
- Record durable project learnings in `MEMORY.md` when relevant, and state in the completion report whether it changed.

## Project overview

- Purpose: PSP Chinese localization
- Tech stack: Python, NumPy, Pillow, fontTools
- Package manager: pip
- Main directories: tools, docs, examples, deliver, work

## Commands

- Setup: Use the Python environment described in README.md
- Verify: Read back ISO members and compare decoded text and glyphs offline
- Build/deploy: python -B tools/build_smoke_isos.py (smoke only)

## Engineering workflow

- For complex changes, define acceptance criteria, risks, constraints, tasks, and verification steps in the project's existing PRD, tech spec, API contract, or equivalent before implementation.
- Keep changes focused, follow existing patterns, preserve user changes, and prefer the simplest maintainable solution.
- Verify with relevant tests, type checks, lint, runtime checks, or artifact review when available. Report limitations clearly.

