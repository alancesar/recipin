<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="frontend/public/logo-dark.svg">
  <img src="frontend/public/logo.svg" alt="ReciPin logo" width="112">
</picture>

# ReciPin

**Save recipes from any site by pasting the link.**<br>
Ingredients, steps and photo, without the blog story.

[![CD](https://github.com/alancesar/recipin/actions/workflows/cd.yml/badge.svg?branch=main)](https://github.com/alancesar/recipin/actions/workflows/cd.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-44572B)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-44572B)
![React 19](https://img.shields.io/badge/react-19-44572B)

[Quick start](#quick-start) · [Self-hosting](docs/self-hosting.md) · [API](backend/README.md) · [Contributing](CONTRIBUTING.md)

![The library, with the latest recipe featured](docs/images/library.png)

</div>

ReciPin is a self-hosted recipe library. Paste a link and it downloads the page,
keeps only what matters (ingredients, steps, times, yield and photo) and files
the recipe where you can find it again. The "pin" is as in bookmarking.

> [!NOTE]
> The interface is in Brazilian Portuguese. The code, the API and the docs are
> in English.

## Features

- **Import from a link.** [recipe-scrapers](https://github.com/hhursev/recipe-scrapers)
  and the page's JSON-LD cover hundreds of sites, such as TudoGostoso, Panelinha,
  BBC Good Food and Bon Appétit.
- **Search and filters.** Find recipes by title, ignoring accents and case, or
  by category, author and site.
- **Ingredient checklist.** Check ingredients off as you set them aside; the
  browser remembers where you stopped.
- **Sections kept.** Ingredients and steps stay in their groups, such as "Massa"
  and "Cobertura".
- **Just you, or everyone at home.** Run it with no login for one person, or
  connect an OpenID Connect provider such as [Pocket ID](https://pocket-id.org)
  and give each person their own library.
- **Your data stays yours.** SQLite by default, Postgres if you prefer. The
  original page is stored too, so a recipe survives the site that published it.

## Screenshots

| Paste the link | Cook from a clean page |
|---|---|
| ![The dialog for adding a recipe by its link](docs/images/import.png) | ![A recipe with ingredients checked off](docs/images/recipe.png) |

<div align="center">

![The library, a recipe and its ingredient checklist on a phone](docs/images/mobile.png)

</div>

## Quick start

With [Docker](https://docs.docker.com/get-docker/):

```sh
git clone https://github.com/alancesar/recipin.git
cd recipin
docker compose up --build
```

Open <http://localhost:8080>, choose a name and paste your first link. Recipes
are kept in a Docker volume.

To add login, use Postgres, open it to the internet or make backups, see
[Self-hosting](docs/self-hosting.md).

## Development

Requires [uv](https://docs.astral.sh/uv/) and Node.js 24. In two terminals:

```sh
cd backend && uv run recipes                # API on http://127.0.0.1:8000 (docs at /docs)
cd frontend && npm install && npm run dev   # app on http://localhost:5173
```

| Part | Tech |
|---|---|
| [`backend/`](backend/README.md) | Python, FastAPI, SQLite or Postgres, `uv` |
| [`frontend/`](frontend/README.md) | Vite, React, TypeScript, Tailwind v4, TanStack Query, react-router |

The frontend proxies `/api` to the backend; point it elsewhere with
`API_PROXY_TARGET`. Tests, checks and conventions are in
[CONTRIBUTING.md](CONTRIBUTING.md).

## Documentation

- [Self-hosting](docs/self-hosting.md): Docker, login, HTTPS, Postgres and backups
- [Backend](backend/README.md): settings, API endpoints, database and maintenance commands
- [Frontend](frontend/README.md): layout and scripts
- [Observability](docs/observability.md): opt-in OpenTelemetry logs, traces and metrics
- [CI/CD and deployment](docs/deployment.md): workflows, published images and the VPS deploy

## License

[MIT](LICENSE). It covers ReciPin's code, not the recipes below, which belong
to their authors.

## Credits

### Recipes used in tests

The backend tests use these recipes, as published by their sites. All rights
belong to their authors. The screenshots show them too, with illustrations drawn
for this README in place of the sites' photos.

| Recipe | Site | Used as |
|---|---|---|
| [Bolo de cenoura](https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html) | TudoGostoso | Stored page (`backend/tests/pages/`) and the sample recipe of the API tests |
| [Drinque de sidra com flor de laranja](https://panelinha.com.br/receita/drinque-de-sidra-com-flor-de-laranja) | Panelinha | Stored page (`backend/tests/pages/`), also the JSON-LD of the section tests |
| [Panqueca de carne moída](https://www.tudogostoso.com.br/receita/760-panqueca-de-carne-moida.html) | TudoGostoso | Stored page (`backend/tests/pages/`) |
| [Panceta crocante na air fryer](https://receitas.globo.com/receitas-da-tv/mais-voce/panceta-crocante-na-air-fryer.ghtml) | Receitas Globo (Mais Você) | Stored page (`backend/tests/pages/`) |
| [Torta doce de abóbora](https://anamariabraga.globo.com/receita/torta-doce-de-abobora/) | Ana Maria Braga | Stored page (`backend/tests/pages/`) |
