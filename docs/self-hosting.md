# Self-hosting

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

## Local or with login

By default the app has a single local user and no login: it only asks for a name
the first time you open it. To give each person
their own library, with login through an OpenID Connect provider such as
[Pocket ID](https://pocket-id.org), put these in a `.env` file next to
`compose.yaml` ([details](../backend/README.md#users-and-login)):

```sh
RECIPES_OIDC_ISSUER=https://id.example.com
RECIPES_OIDC_CLIENT_ID=...
RECIPES_OIDC_CLIENT_SECRET=...
RECIPES_PUBLIC_URL=https://recipes.example.com
```

## Opening it to the internet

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

## SQLite or Postgres

The data lives in SQLite unless you choose Postgres. To run one next to the app,
set its password and add the second Compose file, both in `.env`:

```sh
COMPOSE_FILE=compose.yaml:compose.postgres.yaml
POSTGRES_PASSWORD=...
```

To use a Postgres you already have, set only
`RECIPES_DATABASE_URL=postgresql://user:password@host/database`. Choosing
Postgres starts with an empty library: recipes saved in SQLite stay there.

## Maintenance and backups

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
