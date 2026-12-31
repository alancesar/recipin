# Contributing

Bug reports, ideas and pull requests are welcome. For a larger change, please
[open an issue](https://github.com/alancesar/recipin/issues) first so we can
agree on the direction.

If a site imports badly, include the recipe's link in the issue.

## Setup

You need [uv](https://docs.astral.sh/uv/) and Node.js 24. The
[README](README.md#development) shows how to start both parts.

## Checks

CI runs these on every pull request, with the backend tests on SQLite and on
Postgres:

```sh
cd backend
uv run ruff check && uv run ruff format --check
uv run mypy src
uv run pytest

cd frontend
npm run lint
npm run build
```

[The backend's README](backend/README.md#tests-and-checks) shows how to run the
tests on Postgres and how to add a recipe page to them.

## Conventions

- **English everywhere except the interface.** Code, comments, docs and commit
  messages are in English. What people see on screen is in Brazilian Portuguese,
  including `aria-label`s, the API's error messages and the frontend's routes.
- **Queries run on both databases.** What differs between SQLite and Postgres
  goes in `backend/src/recipes/engine.py`.
- **Credit the recipes.** A recipe used in tests gets a row in
  ["Recipes used in tests"](README.md#recipes-used-in-tests), in the same change.
- **One commit per logical change.**

By contributing, you agree that your work is licensed under the
[MIT License](LICENSE).
