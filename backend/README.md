# recipes

REST API (FastAPI) that imports recipes from a URL with
[recipe-scrapers](https://github.com/hhursev/recipe-scrapers) and stores them in
SQLite or Postgres: the original page, compressed, and the recipe parsed from it as a JSON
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
- `RECIPES_DATABASE_URL`: a Postgres database to use instead of SQLite, e.g.
  `postgresql://user:password@host/recipes`. The tables are created on startup.
  libpq's variables, such as `PGPASSWORD`, work too
- `HOST` / `PORT`: server address (default `127.0.0.1:8000`)
- `RECIPES_CORS_ORIGINS`: other sites whose pages may call the API, comma-separated
  (default none; the frontend shares the API's address and needs none)
- `RECIPES_OIDC_ISSUER`, `RECIPES_OIDC_CLIENT_ID`, `RECIPES_OIDC_CLIENT_SECRET` and
  `RECIPES_PUBLIC_URL`: login, see below
- `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_USER`, `OTEL_PASSWORD` (or
  `OTEL_EXPORTER_OTLP_HEADERS`), `OTEL_SERVICE_NAME` (default `recipin`),
  `OTEL_TRACES_SAMPLER_ARG` (default `1`): opt-in OpenTelemetry OTLP/HTTP export
  for logs, traces and metrics (disabled unless both endpoint and credentials
  are set)

## Users and login

The app runs in one of two modes:

- **Local** (default, no login settings): a single local user, created on
  startup, owns the library. Anyone who can reach the server uses it. The app
  asks for a name the first time it is opened; no account is involved.
- **With login:** people log in through an OpenID Connect provider such as
  [Pocket ID](https://pocket-id.org), and each one has their own library. There
  is no sign-up here: the provider decides who can log in, so restrict the
  client to the right groups there.

To turn login on, create a client in the provider with the callback URL
`<RECIPES_PUBLIC_URL>/api/auth/callback` and set:

| Variable | Value |
|---|---|
| `RECIPES_OIDC_ISSUER` | The provider's address, e.g. `https://id.example.com` |
| `RECIPES_OIDC_CLIENT_ID` | The client's id |
| `RECIPES_OIDC_CLIENT_SECRET` | The client's secret; leave it out for a public client (PKCE is always used) |
| `RECIPES_PUBLIC_URL` | The address people open the app at, e.g. `https://recipes.example.com`. With `https`, the cookies are `Secure` |

The server refuses to start with only part of them. The **first account to log
in** takes over the local user's library, so log in with yours before anyone
else. Sessions last 30 days; logging out ends the one here, not the provider's.
Name, email and photo (the `picture` claim) are updated on every login; the
browser loads the photo straight from the provider. A failed login goes to
`/entrar?erro=login`, with the reason in the log.

## Endpoints

| Method | Route | Use |
|---|---|---|
| `GET` | `/api/recipes` | Library: `{count, items}`, most recent first. Combinable filters: `?category=`, `?author=`, `?site=` (slugs) and `?q=<part of the title>`. `?limit=` caps the items (`count` is still the total) |
| `POST` | `/api/recipes` | Imports `{ "url": "..." }`. `201` if new in the user's library, `200` if it was already there. A URL someone else imported is reused, without downloading it. Saved under the page's canonical URL when it is on the same site, otherwise under the given URL |
| `GET` | `/api/recipes/{id}` | Full recipe, with grouped ingredients and instructions |
| `DELETE` | `/api/recipes/{id}` | Takes it out of the user's library (`204`). It stays in the catalog, so other people keep it and importing it again needs no download |
| `GET` | `/api/categories` | Categories in use: `[{name, slug, count}]` |
| `GET` | `/api/authors` | Authors: `[{name, slug, count}]` |
| `GET` | `/api/sites` | Source sites: `[{name, slug, count}]` |
| `GET` | `/api/auth/me` | Current user: `{id, name, email, picture, login_enabled}` |
| `PUT` | `/api/auth/me` | Names the local user: `{ "name": "..." }`. `409` with login on, where the name comes from the provider |
| `GET` | `/api/auth/login` | Redirects the browser to the provider |
| `GET` | `/api/auth/callback` | Where the provider sends the browser back |
| `POST` | `/api/auth/logout` | Ends the session (`204`) |
| `GET` | `/api/health` | Healthcheck |

With login on, everything but `/api/health` and the login routes answers `401
unauthenticated` without a session. Recipes, categories, authors and sites are
always the current user's; a recipe outside their library is a `404`.

`POST /api/recipes` errors come as `{"detail": {"code", "message"}}`. The
`message` is in Portuguese because the frontend shows it to the user:

- `422 recipe_not_found`: the page has no recognizable recipe
- `502 fetch_failed`: the page could not be downloaded (after two retries for
  connection errors and 429/5xx responses; the cause goes to the log)

Only pages on the public internet are downloaded: links that lead to a private
address (`localhost`, `192.168.x.x`, another container), directly or through a
redirect, fail with `fetch_failed`. So do pages over 10 MB.

If two requests save the same URL at the same time, the second one gets `200`
with the recipe the first one saved.

```sh
curl -X POST localhost:8000/api/recipes -H 'content-type: application/json' \
  -d '{"url":"https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"}'
curl localhost:8000/api/recipes
curl localhost:8000/api/recipes/1
```

## Database

Recipes are a catalog shared by everyone, one row per URL, in
`recipes(id, source_url UNIQUE, data JSON, html BLOB, created_at, ...)`. The
other tables:

- `users(id, issuer, subject, name, email, picture, created_at)`: `issuer` and `subject`
  identify the person at the provider, and are empty for the local user.
- `user_recipes(user_id, recipe_id, saved_at)`: each person's library. The API's
  `created_at` is this `saved_at`. Recipes from databases older than this table
  go to the local user on startup.
- `sessions(token_hash, user_id, expires_at)`: open sessions, by the SHA-256 of
  the cookie.

In `recipes`:

- `html`: the whole page the recipe came from, gzip-compressed (~60 KB per
  recipe). It is the source of truth: the whole page is kept, not only the
  JSON-LD, because some sites (Panelinha) split the ingredients into groups only
  in the HTML. Recipes saved before this column existed have it empty until
  `recipes-refresh --missing-html` runs.
- `data`: the scraper JSON, a cache of parsing `html` so reads don't parse
  pages. The groupings shown on screen are derived from it when reading.

In Postgres the JSON columns are `JSONB` and `html` is `BYTEA`; the tables are
otherwise the same. Queries are written once, in the SQL both databases share,
and `engine.py` holds what differs.

The remaining columns are derived from `data` and normalized for search
(`DERIVED_COLUMNS` in `db.py`). Every insert/update rewrites them, and in older
databases they are created and filled when the API starts:

- `categories`: JSON `[{name, slug}]`. Categories come from the JSON-LD
  `recipeCategory` or from recipe-scrapers' `category` string (which joins lists
  with commas), without duplicates. The slug has no accents and uses hyphens
  (`paes-salgados`).
- `title_search`: the title without accents, lowercased. `LIKE` treats case
  and accents differently in each database, so the `?q=` search compares this column with the term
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

This is about SQLite. For Postgres, use `pg_dump` and `pg_restore`.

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
| `auth.py` | Login, logout and current user routes |
| `deps.py` | FastAPI dependencies: database connection and current user |
| `oidc.py` | OpenID Connect protocol: redirect, code exchange, ID token checks |
| `presenters.py` | Stored JSON → API responses (ingredient and instruction groups) |
| `schemas.py` | Pydantic request/response models |
| `engine.py` | SQLite and Postgres connections: schema, transactions and dialect |
| `db.py` | Queries, migrations and derived columns |
| `scraper.py` | Download (with retries) and extraction; errors derive from `ScrapeError` |
| `public_http.py` | HTTP session that refuses private addresses |
| `normalize.py` | Categories, authors, sites, slugs and search text |
| `types.py` | Types shared by the modules above |
| `config.py` | Settings from environment variables |
| `telemetry.py` | Opt-in OpenTelemetry OTLP/HTTP setup (logs, traces, metrics) and logging |
| `refresh.py` | `recipes-refresh` CLI |
| `reparse.py` | `recipes-reparse` CLI |

## Tests and checks

```sh
uv run pytest               # tests, one file per module; fixtures in tests/conftest.py
uv run ruff check           # lint
uv run ruff format          # formatting
uv run mypy src             # type checking (strict)
```

To run the tests on Postgres, point them at a database they can **erase**:

```sh
docker run --rm -d -p 5432:5432 -e POSTGRES_USER=recipes -e POSTGRES_PASSWORD=recipes \
  -e POSTGRES_DB=recipes_test postgres:18-alpine
RECIPES_TEST_DATABASE_URL=postgresql://recipes:recipes@localhost:5432/recipes_test uv run pytest
```

CI runs all of them, with the tests on both databases.

`tests/pages/` holds real pages as the app stores them (`<name>.html.gz`), each
with the recipe it should parse into (`<name>.json`). To add one, copy a
recipe's `html` column and write its JSON; after an intended parser change,
rewrite the expected JSON with `RECIPES_UPDATE_PAGES=1 uv run pytest
tests/test_pages.py` and review the diff.
