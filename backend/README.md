# recipes

REST API (FastAPI) that imports recipes from a URL with
[recipe-scrapers](https://github.com/hhursev/recipe-scrapers) and stores them in
SQLite as JSON documents.

## Running

Run the commands below from the `backend/` directory.

```sh
cd backend
uv run recipes            # http://127.0.0.1:8000, docs at /docs
```

Environment variables (read by `Settings` in `config.py`):

- `RECIPES_DB`: path to the SQLite database (default `recipes.db`)
- `HOST` / `PORT`: server address (default `127.0.0.1:8000`)
- `RECIPES_CORS_ORIGINS`: allowed origins, comma-separated (default `*`)

## Endpoints

| Method | Route | Use |
|---|---|---|
| `GET` | `/recipes` | Library: `{count, items}`, most recent first. Combinable filters: `?category=`, `?author=`, `?site=` (slugs) and `?q=<part of the title>`. `?limit=` caps the items (`count` is still the total) |
| `POST` | `/recipes` | Imports `{ "url": "..." }`. `201` if new, `200` if it already existed |
| `GET` | `/recipes/{id}` | Full recipe, with grouped ingredients and instructions |
| `GET` | `/categories` | Categories in use: `[{name, slug, count}]` |
| `GET` | `/authors` | Authors: `[{name, slug, count}]` |
| `GET` | `/sites` | Source sites: `[{name, slug, count}]` |
| `GET` | `/health` | Healthcheck |

`POST /recipes` errors come as `{"detail": {"code", "message"}}`. The
`message` is in Portuguese because the frontend shows it to the user:

- `422 recipe_not_found`: the page has no recognizable recipe
- `502 fetch_failed`: the page could not be downloaded (after two retries for
  connection errors and 429/5xx responses; the cause goes to the log)

If two requests save the same URL at the same time, the second one gets `200`
with the recipe the first one saved.

```sh
curl -X POST localhost:8000/recipes -H 'content-type: application/json' \
  -d '{"url":"https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"}'
curl localhost:8000/recipes
curl localhost:8000/recipes/1
```

## Database

Table `recipes(id, source_url UNIQUE, data JSON, created_at, ...)`. The full
scraper JSON goes in `data`; the groupings shown on screen are derived when
reading.

The other columns are derived from `data` and normalized for search
(`DERIVED_COLUMNS` in `db.py`). Every insert/update rewrites them, and in older
databases they are created and filled when the API starts:

- `categories`: JSON `[{name, slug}]`. Categories come from the JSON-LD
  `recipeCategory` or from recipe-scrapers' `category` string (which joins lists
  with commas), without duplicates. The slug has no accents and uses hyphens
  (`paes-salgados`).
- `title_search`: the title without accents, lowercased. SQLite's `LIKE` only
  ignores case for ASCII, so the `?q=` search compares this column with the term
  normalized the same way (`pao` finds "Pão de queijo").
- `author`: JSON `{name, slug}` of whoever published it (on TudoGostoso, the
  person; on Panelinha, the brand itself). ALL CAPS names become "Title Case".
- `site`: JSON `{name, slug}`. The name is `site_name` without its tagline
  ("Panelinha - Receitas que funcionam" → "Panelinha") and the slug comes from
  the domain (`panelinha-com-br`), which is stable.

```sh
sqlite3 recipes.db "select id, json_extract(data, '$.title') from recipes"
```

## Reprocessing saved recipes

After scraper improvements, download the stored recipes again:

```sh
uv run recipes-refresh        # all of them
uv run recipes-refresh 3 7    # only some ids
```

## Code layout

| Module | Role |
|---|---|
| `app.py` | FastAPI routes |
| `presenters.py` | Stored JSON → API responses (ingredient and instruction groups) |
| `schemas.py` | Pydantic request/response models |
| `db.py` | SQLite access, migrations and derived columns |
| `scraper.py` | Download (with retries) and extraction; errors derive from `ScrapeError` |
| `normalize.py` | Categories, authors, sites, slugs and search text |
| `types.py` | Types shared by the modules above |
| `config.py` | Settings from environment variables |
| `refresh.py` | `recipes-refresh` CLI |

## Tests and checks

```sh
uv run pytest               # tests, one file per module; fixtures in tests/conftest.py
uv run ruff check           # lint
uv run ruff format          # formatting
uv run mypy src             # type checking (strict)
```

CI runs all four.
