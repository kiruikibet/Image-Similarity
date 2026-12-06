# Contributing — Branching & Commit Conventions

**Project:** Image Similarity — AI-Powered Image Similarity and Cross-Platform Fraud Detection System for E-Commerce Security  
**Applies from:** Project-plan Day 1 (see `docs/project-plan.md`)

## Branching model

A lightweight Git flow suited to a solo final-year project with CI:

| Branch | Purpose | Lifetime |
|---|---|---|
| `main` | Always-buildable trunk. Every commit on `main` should pass CI. Tags mark milestone gates (`gate-1` … `gate-5`) and releases (`v1.0.0`). | Permanent |
| `documentation` | Documentation and specification work (`docs/`, `README.md`, `.gitignore`, `CONTRIBUTING.md` only). | Permanent |
| `implementation/dayN-<slug>` | One branch per project-plan day or cohesive task, e.g. `implementation/day1-skeleton`, `implementation/day9-submission-api`. Merged into `main` when its acceptance criteria pass. | Per task |

**Rules**

1. Branch off the latest relevant base: implementation work branches off `main` (which absorbs `documentation` merges).
2. Never commit directly to `main` — work on a branch, verify CI, then merge.
3. `documentation` merges into `main` whenever specifications change; implementation branches rebase or merge from `main` before their own merge.
4. A branch is merged only when the day's acceptance criteria from `docs/project-plan.md` pass.
5. Tag `gate-N` on `main` at each milestone-gate completion (Day 10, 20, 30, 40, 50).

## Commit message convention

Format: `area: short imperative summary` (max ~72 characters, lowercase area).

| Area | Used for |
|---|---|
| `dayN:` | Work completing project-plan day N (e.g. `day1: project skeleton, editorconfig, ci workflow`) |
| `docs:` | Documentation changes outside a numbered day |
| `feat:` | Feature work spanning multiple days |
| `fix:` | Bug fixes |
| `test:` | Test additions/changes |
| `chore:` | Tooling, CI, dependency updates |

Body (optional, blank line after subject) explains *what and why*, references the plan day or requirement ID where relevant, e.g. `Refs FR-24 (one-year image deletion), docs/requirements-traceability.md`.

## Commit standards

- One logical change per commit; do not mix documentation rewrites with code.
- Never commit secrets (`.env` is git-ignored; only `.env.example` with names and no values is tracked).
- Never commit model weights (`*.pt`, `*.safetensors`, `backend/fraud_engine/model_weights/` are git-ignored), FAISS binaries (`*.bin`), evaluation datasets (`evaluation/datasets/raw/`), or build outputs.
- Commits must not break `ruff check backend/` once backend code exists (CI enforces this).
