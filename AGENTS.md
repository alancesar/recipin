# ReciPin

An app that saves recipes from the original site's link ("pin" as in bookmarking). Repository: https://github.com/alancesar/recipin (private). A monorepo in two parts:

- `backend/`: FastAPI + SQLite or Postgres (Python, `uv`), package `recipes`. Imports recipes with recipe-scrapers and stores the original page (gzip, the source of truth), the recipe JSON parsed from it and columns derived for search (`categories`, `title_search`, `author`, `site`), migrated automatically on startup. Recipes are a shared catalog and `user_recipes` holds each person's library; login is OpenID Connect (Pocket ID) when `RECIPES_OIDC_*` is set, otherwise there is a single local user. `RECIPES_DATABASE_URL` chooses Postgres; every query in `db.py` must run on both databases (differences go in `engine.py`). Details in `backend/README.md`.
- `frontend/`: Vite + React + TypeScript + Tailwind v4, TanStack Query and react-router. Vite proxies `/api` to the backend (`API_PROXY_TARGET`, default `http://127.0.0.1:8000`).
- Docker (`compose.yaml`): `api` (backend image) and `web` (nginx serving the frontend build and proxying `/api` to `api`, `frontend/nginx.conf`), one port (`RECIPES_PORT`, default 8080), SQLite in the `recipes-data` volume, or Postgres with `compose.postgres.yaml`.
- CI/CD (`.github/workflows/`): `ci.yml` checks pull requests; `cd.yml` runs on pushes to `main`, publishes the images on ghcr.io and deploys them to the VPS. The production `compose.yml` and `.env` live only on the VPS; when the containers need a new environment variable, tell Alan to add it there.

## Commands

```bash
cd backend && uv run recipes          # API on :8000
cd backend && uv run pytest           # tests on SQLite; RECIPES_TEST_DATABASE_URL=postgresql://... runs them on Postgres (erases that database)
cd backend && uv run ruff check && uv run ruff format --check && uv run mypy src  # lint, format, types
cd backend && uv run recipes-reparse  # parses the stored pages again, offline (accepts ids)
cd backend && uv run recipes-refresh  # downloads the saved recipes again (accepts ids, --missing-html)
cd frontend && npm run dev            # app on :5173
cd frontend && npm run build && npm run lint
docker compose up --build             # whole app on :8080
```

## Design

The design lives in Paper, in the file "ReciPin — App": https://app.paper.design/file/01M94FC7MP1AJQ7F9CXGKXETM4/p-3-0

- Pages: "Design system" (tokens), "Mobile" (artboards 01–30) and "Desktop" (artboards D1–D30). Artboards are numbered in the order of the user journey and laid out in one row per section (onboarding and login, empty library and adding a recipe, library, recipe, all recipes, account, invalid address). The same number is the same screen on both pages; mobile splits the recipe tabs into 15a/15b and 16a/16b, and a small variation of a screen may take its number plus "b" (01b, 04b, 29b).
- The tokens in `frontend/src/index.css` (`@theme`) come from Paper. Read values with `get_jsx`/`get_computed_styles`, never from a screenshot.
- The screens are built from Paper components (Button, Input, Navbar, PageHeader, RecipeRow...), shown on the "Design system" page in "Componentes (shadcn)" and "Componentes (ReciPin)". Use instances and their props (`layout` switches between mobile and desktop) instead of drawing copies. To change how a piece looks everywhere, edit the component, not its instances. When something new repeats across screens, make it a component and add it to that page.
- **Every visual change in the frontend must be reflected in Paper.** When creating or changing a screen, component, state or visible text, update the matching artboards (desktop and mobile) or create a new artboard in its section's row and renumber the artboards after it so the order still follows the journey. Check the result with a screenshot.

## Language

- **Everything is in English except the user interface.** Code (identifiers, comments, docstrings, test names, CLI output), documentation (READMEs, this file) and commit messages are written in English.
- **The interface stays in Portuguese:** text visible on screen, `aria-label`s, the API error `message`s the frontend shows, and the frontend's routes and URL parameters (`/receitas`, `categoria`, `autor`, `site`, `q`). The API itself uses English names (`category`, `author`...).
- Recipe data (titles, categories, sample JSON in tests) stays as the sites publish it.

## Conventions

- One commit per logical change.
- Every recipe used in tests (sample JSON, stored pages in `backend/tests/pages/`) must be credited in the "Recipes used in tests" table of the root `README.md`, with a link to the original, the site and how it is used. Add the row in the same change that adds the recipe.
