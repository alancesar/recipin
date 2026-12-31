# CI/CD and deployment

| Workflow | Runs on | What it does |
|---|---|---|
| `ci.yml` | pull requests, and inside `cd.yml` | Lint, types and tests (SQLite and Postgres), frontend build, and the Docker images started on Postgres |
| `cd.yml` | pushes to `main`, tags `v*` | Runs CI, then pushes `ghcr.io/<owner>/recipin-{backend,frontend}` tagged `latest` (on `main`), `sha-<short>` and, on a `v*` tag, `X.Y.Z` / `X.Y`. On `main` it then deploys to the VPS over SSH |

The deploy runs `docker compose pull` and `up -d` in `VPS_PATH`, a directory on
the server with the production `compose.yml` and `.env`. Those two live only
there, not in this repository. Each deploy sets `IMAGE_TAG=sha-<short>`; to roll
back, run the same compose by hand with an older `IMAGE_TAG`.

Secrets, in the repository's `production` environment:

| Secret | Value |
|---|---|
| `VPS_HOST`, `VPS_USER` | The server, and a user that can run Docker |
| `VPS_SSH_KEY` | That user's private key |
| `VPS_PATH` | Directory with `compose.yml` and `.env` |
| `VPS_PORT` | SSH port (optional, default 22) |
| `GHCR_USER`, `GHCR_TOKEN` | Only while the packages are private: a token with `read:packages` |
