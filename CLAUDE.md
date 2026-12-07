# Routecast — working agreement

## Git rules (set by the project owner — non-negotiable)
- **Never run `git commit`, `git push`, `git merge`, `git rebase`, `git tag`, or anything that creates or rewrites commits.**
- When a unit of work is ready, stop and tell the owner it is ready for review, listing the changed files and a suggested commit message. The owner reviews and commits.
- Read-only git commands (`status`, `diff`, `log`) and `git add -N`/unstaged inspection are fine. Do not stage files unless asked.

## Project
- Plan and domain rules: `docs/PLAN.md` (single source of truth; §3 = risk rules).
- Backend: `backend/` — Django + DRF, hexagonal layout (`domain/` is pure Python, no Django imports).
- Frontend: `frontend/` — React + TypeScript + Vite + MapLibre.
- Secrets live in `backend/.env` (git-ignored). Never print or echo API keys.

## Commands
- Backend tests: `cd backend && uv run pytest`
- Backend lint/types: `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports`
- Frontend: `cd frontend && npm run lint && npm run typecheck && npm test`
- Database: `docker compose up -d db` (Postgres on host port 5433)
