# recipes

REST API (FastAPI) that imports recipes from a URL with
[recipe-scrapers](https://github.com/hhursev/recipe-scrapers) and stores them in
SQLite: the original page, compressed, and the recipe parsed from it as a JSON
document.

## Running

Run the commands below from the `backend/` directory.

```sh
cd backend
uv run recipes            # http://127.0.0.1:8000, docs at /docs
```

Environment variables (read by `Settings` in `config.py`):

- `RECIPES_DB`: path to the SQLite database (default `recipes.db`; in Docker,
  `/data/db/recipes.db`). Missing parent directories are created on startup.
- `HOST` / `PORT`: server address (default `127.0.0.1:8000`)
- `RECIPES_CORS_ORIGINS`: allowed origins, comma-separated (default `*`)

## Endpoints

| Method | Route | Use |
|---|---|---|
| `GET` | `/api/recipes` | Library: `{count, items}`, most recent first. Combinable filters: `?category=`, `?author=`, `?site=` (slugs) and `?q=<part of the title>`. `?limit=` caps the items (`count` is still the total) |
| `POST` | `/api/recipes` | Imports `{ "url": "..." }`. `201` if new, `200` if it already existed. Saved under the page's canonical URL when it is on the same site, otherwise under the given URL |
| `GET` | `/api/recipes/{id}` | Full recipe, with grouped ingredients and instructions |
| `GET` | `/api/categories` | Categories in use: `[{name, slug, count}]` |
| `GET` | `/api/authors` | Authors: `[{name, slug, count}]` |
| `GET` | `/api/sites` | Source sites: `[{name, slug, count}]` |
| `GET` | `/api/health` | Healthcheck |

`POST /api/recipes` errors come as `{"detail": {"code", "message"}}`. The
`message` is in Portuguese because the frontend shows it to the user:

- `422 recipe_not_found`: the page has no recognizable recipe
- `502 fetch_failed`: the page could not be downloaded (after two retries for
  connection errors and 429/5xx responses; the cause goes to the log)

If two requests save the same URL at the same time, the second one gets `200`
with the recipe the first one saved.

```sh
curl -X POST localhost:8000/api/recipes -H 'content-type: application/json' \
  -d '{"url":"https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"}'
curl localhost:8000/api/recipes
curl localhost:8000/api/recipes/1
```

## Database

Table `recipes(id, source_url UNIQUE, data JSON, html BLOB, created_at, ...)`.

- `html`: the whole page the recipe came from, gzip-compressed (~60 KB per
  recipe). It is the source of truth: the whole page is kept, not only the
  JSON-LD, because some sites (Panelinha) split the ingredients into groups only
  in the HTML. Recipes saved before this column existed have it empty until
  `recipes-refresh --missing-html` runs.
- `data`: the scraper JSON, a cache of parsing `html` so reads don't parse
  pages. The groupings shown on screen are derived from it when reading.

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

### Docker volume, backup and restore

In Docker (`Dockerfile` + `compose.yaml`), the `recipes-data` volume is mounted
at `/data` and `RECIPES_DB` points to `/data/db/recipes.db`, keeping SQLite and
its journal/WAL sidecars in a dedicated directory owned by the `app` user (`UID
1000`). On startup, `init_db` creates `/data/db` if missing and moves an
existing `/data/recipes.db` (plus any `-journal`, `-wal` or `-shm` files) from
older setups into `/data/db/`. The database survives `docker compose down` and
rebuilds; only `docker compose down -v` removes the volume.

Run backups and restores through the `api` service so file ownership stays with
`app` and stale journal/WAL files are cleared on restore:

```sh
# Back up
docker compose stop api
docker compose run --rm --no-deps -T api tar -czf - -C /data db > recipes-backup.tar.gz
docker compose start api

# Restore (works on an existing or fresh volume)
docker compose stop api
docker compose run --rm --no-deps -T api sh -c 'rm -rf /data/db && tar -xzf - -C /data' < recipes-backup.tar.gz
docker compose up -d
```

## Reprocessing saved recipes

After parser fixes, parse the stored pages again. It needs no network access,
and it also works for recipes whose page is gone from the site:

```sh
uv run recipes-reparse        # all of them
uv run recipes-reparse 3 7    # only some ids
```

When a site changes its page, download it again; the new page replaces the
stored one:

```sh
uv run recipes-refresh                 # all of them
uv run recipes-refresh 3 7             # only some ids
uv run recipes-refresh --missing-html  # only recipes without a stored page
```

Both keep a recipe as it is when its page can't be downloaded or parsed, and
report it (exit code 1).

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
| `reparse.py` | `recipes-reparse` CLI |

## Tests and checks

```sh
uv run pytest               # tests, one file per module; fixtures in tests/conftest.py
uv run ruff check           # lint
uv run ruff format          # formatting
uv run mypy src             # type checking (strict)
```

CI runs all four.

`tests/pages/` holds real pages as the app stores them (`<name>.html.gz`), each
with the recipe it should parse into (`<name>.json`). To add one, copy a
recipe's `html` column and write its JSON; after an intended parser change,
rewrite the expected JSON with `RECIPES_UPDATE_PAGES=1 uv run pytest
tests/test_pages.py` and review the diff.
