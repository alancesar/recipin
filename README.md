# ReciPin

Save recipes from any site by pasting the link. ReciPin downloads the page, keeps
only what matters (ingredients, steps, times, yield and photo) and files the
recipe in your library, searchable by title, category, author and site.

The "pin" is as in bookmarking. The interface is in Brazilian Portuguese.

![Library](docs/library.png)

## Features

- **Import from a link:** uses [recipe-scrapers](https://github.com/hhursev/recipe-scrapers)
  and the page's JSON-LD, so it works with hundreds of sites (TudoGostoso,
  Panelinha, BBC Good Food, Bon Appétit...).
- **Sections:** ingredients and steps keep their groups ("Massa", "Cobertura").
- **Search and filters:** by title (ignoring accents and case), category, author
  and site.
- **Cooking mode:** check ingredients off as you set them aside. The state is
  kept per recipe in the browser.
- **Responsive:** a drawer and tabs on mobile, a dialog and two columns on desktop.

![Recipe](docs/recipe.png)

## Stack

| Part | Tech |
|---|---|
| [`backend/`](backend/README.md) | Python, FastAPI, SQLite or Postgres (recipes stored as JSON documents), `uv` |
| [`frontend/`](frontend/README.md) | Vite, React, TypeScript, Tailwind v4, TanStack Query, react-router |
| Design | [Paper](https://app.paper.design/file/01M94FC7MP1AJQ7F9CXGKXETM4/p-3-0), the source of the design tokens |

## Running locally

Requires [uv](https://docs.astral.sh/uv/) and Node.js 24.

```sh
cd backend && uv run recipes     # API on http://127.0.0.1:8000 (docs at /docs)
cd frontend && npm install && npm run dev   # app on http://localhost:5173
```

The frontend proxies `/api` to the backend. Point it elsewhere with
`API_PROXY_TARGET`.

## Running with Docker

```sh
docker compose up --build        # app on http://localhost:8080
```

Two containers: `web` (nginx) serves the frontend build and proxies `/api` to
`api` (the FastAPI backend), so everything runs on one port. Only `web` is
published; change its port with `RECIPES_PORT=3000 docker compose up`.

The `recipes-data` volume is mounted at `/data` in `api`, and the SQLite
database lives at `/data/db/recipes.db` inside it (an existing
`/data/recipes.db` from older setups is moved there on startup). It survives
`docker compose down` and image rebuilds; only `docker compose down -v` deletes
the volume.

### Local or with login

By default the app has a single local user and no login: it only asks for a name
the first time you open it. To give each person
their own library, with login through an OpenID Connect provider such as
[Pocket ID](https://pocket-id.org), put these in a `.env` file next to
`compose.yaml` ([details](backend/README.md#users-and-login)):

```sh
RECIPES_OIDC_ISSUER=https://id.example.com
RECIPES_OIDC_CLIENT_ID=...
RECIPES_OIDC_CLIENT_SECRET=...
RECIPES_PUBLIC_URL=https://recipes.example.com
```

### Opening it to the internet

Turn login on first: without it, anyone who finds the address uses the library.
Then put a reverse proxy with HTTPS (Caddy, Traefik, nginx...) in front of
`web`, and let only the proxy reach it by publishing the port on this machine
alone. With Caddy on the same machine, in `.env`:

```sh
RECIPES_PORT=127.0.0.1:8080
RECIPES_PUBLIC_URL=https://recipes.example.com
```

and in the `Caddyfile`, which also gets the certificate:

```
recipes.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

The `https` in `RECIPES_PUBLIC_URL` makes the cookies `Secure`. The proxy must
send `X-Forwarded-For` and `X-Forwarded-Proto` (Caddy and Traefik do): `web`
limits login attempts per visitor address with the first and turns on HSTS with
the second.

### SQLite or Postgres

The data lives in SQLite unless you choose Postgres. To run one next to the app,
set its password and add the second Compose file, both in `.env`:

```sh
COMPOSE_FILE=compose.yaml:compose.postgres.yaml
POSTGRES_PASSWORD=...
```

To use a Postgres you already have, set only
`RECIPES_DATABASE_URL=postgresql://user:password@host/database`. Choosing
Postgres starts with an empty library: recipes saved in SQLite stay there.

The maintenance commands run inside the `api` container:

```sh
docker compose exec api recipes-reparse
docker compose exec api recipes-refresh --missing-html
```

To back up and restore the SQLite database directory in the volume:

```sh
# Back up /data/db from the recipes-data volume
docker compose stop api
docker compose run --rm --no-deps -T api tar -czf - -C /data db > recipes-backup.tar.gz
docker compose start api

# Restore into the volume (also works on a fresh setup)
docker compose stop api
docker compose run --rm --no-deps -T api sh -c 'rm -rf /data/db && tar -xzf - -C /data' < recipes-backup.tar.gz
docker compose up -d
```

## Observability

Telemetry is **opt-in** and targets a server-side LGTM + OpenTelemetry Collector
stack (**Loki**, **Grafana**, **Tempo**, **Prometheus/Mimir**). The backend
exports logs, traces and metrics over **OTLP/HTTP** with basic auth. Without
credentials, nothing is exported and the API only logs to stdout.

- Enable it by setting `OTEL_EXPORTER_OTLP_ENDPOINT` plus
  `OTEL_USER`/`OTEL_PASSWORD` (or `OTEL_EXPORTER_OTLP_HEADERS`); see
  [.env.example](.env.example). Code: `backend/src/recipes/telemetry.py`.
- `OTEL_SERVICE_NAME` defaults to `recipin` and `OTEL_TRACES_SAMPLER_ARG`
  defaults to `1` (keep every trace).
- Traces cover HTTP requests (excluding `/api/health`), database queries
  (SQLite and Postgres) and outbound HTTP calls (recipe scraping and OIDC).
  Logs written during a request automatically carry `trace_id`/`span_id` so
  Grafana links Loki log lines straight to Tempo traces.
- The LGTM + Collector stack lives only on the server; this repository versions
  only Grafana's datasource and dashboard provisioning under
  [observability/grafana/provisioning/](observability/grafana/provisioning/).

## CI/CD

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

## Tests and checks

```sh
cd backend && uv run pytest      # on SQLite; see its README to run on Postgres
cd frontend && npm run build && npm run lint
```

They also run on every pull request and push to `main` (GitHub Actions).

### Recipes used in tests

The backend tests use these recipes, as published by their sites. All rights
belong to their authors.

| Recipe | Site | Used as |
|---|---|---|
| [Bolo de cenoura](https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html) | TudoGostoso | Stored page (`backend/tests/pages/`) and the sample recipe of the API tests |
| [Drinque de sidra com flor de laranja](https://panelinha.com.br/receita/drinque-de-sidra-com-flor-de-laranja) | Panelinha | Stored page (`backend/tests/pages/`), also the JSON-LD of the section tests |
| [Panqueca de carne moída](https://www.tudogostoso.com.br/receita/760-panqueca-de-carne-moida.html) | TudoGostoso | Stored page (`backend/tests/pages/`) |
| [Panceta crocante na air fryer](https://receitas.globo.com/receitas-da-tv/mais-voce/panceta-crocante-na-air-fryer.ghtml) | Receitas Globo (Mais Você) | Stored page (`backend/tests/pages/`) |
| [Torta doce de abóbora](https://anamariabraga.globo.com/receita/torta-doce-de-abobora/) | Ana Maria Braga | Stored page (`backend/tests/pages/`) |
