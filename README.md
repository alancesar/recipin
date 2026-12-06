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
| [`backend/`](backend/README.md) | Python, FastAPI, SQLite (recipes stored as JSON documents), `uv` |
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

## Tests and checks

```sh
cd backend && uv run pytest
cd frontend && npm run build && npm run lint
```

They also run on every push and pull request (GitHub Actions).
