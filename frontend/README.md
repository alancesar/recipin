# ReciPin frontend

Vite + React + TypeScript + Tailwind v4, with TanStack Query for data and
react-router for routes. The interface text is in Brazilian Portuguese.

```sh
npm install
npm run dev     # http://localhost:5173
npm run build   # type check and production build
npm run lint    # oxlint
```

The dev server proxies `/api` to the backend, `http://127.0.0.1:8000` by
default. Set `API_PROXY_TARGET` to use another address.

## Layout

- `src/api/`: API client and types (mirroring `backend/src/recipes/schemas.py`).
- `src/pages/`: library (`/`), all recipes (`/receitas`), recipe (`/receitas/:id`),
  account (`/conta`), login (`/entrar`), welcome (names the local user) and the
  error state. `App.tsx` decides between login, welcome and the app from
  `/api/auth/me`.
- `src/components/`: shared UI (header, add recipe dialog/drawer, image, badges).
- `src/lib/`: formatting helpers and hooks.
- `src/index.css`: the Tailwind `@theme` tokens, taken from the Paper file.

Routes and URL parameters (`categoria`, `autor`, `site`, `q`) are in Portuguese
because they are part of the interface; the API uses the English names.
