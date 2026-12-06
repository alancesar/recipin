# Receitas

App para guardar receitas a partir do link do site original. Monorepo com duas partes:

- `backend/`: FastAPI + SQLite (Python, `uv`). Importa receitas com recipe-scrapers e guarda o JSON da receita mais colunas derivadas para busca (`categories`, `title_search`, `author`, `site`), migradas automaticamente ao iniciar. Detalhes em `backend/README.md`.
- `frontend/`: Vite + React + TypeScript + Tailwind v4, TanStack Query e react-router. O Vite faz proxy de `/api` para o backend (`API_PROXY_TARGET`, padrão `http://127.0.0.1:8000`).

## Comandos

```bash
cd backend && uv run receitas          # API em :8000
cd backend && uv run pytest            # testes
cd backend && uv run receitas-refresh  # baixa de novo as receitas salvas (aceita ids)
cd frontend && npm run dev             # app em :5173
cd frontend && npm run build && npm run lint
```

## Design

O design fica no Paper, no arquivo "Receitas — App": https://app.paper.design/file/01M94FC7MP1AJQ7F9CXGKXETM4/p-3-0

- Páginas: "Design system" (tokens), "Mobile" (artboards 01–06) e "Desktop" (artboards D1–D4).
- Os tokens de `frontend/src/index.css` (`@theme`) vêm do Paper. Leia valores com `get_jsx`/`get_computed_styles`, nunca de screenshot.
- **Toda mudança visual no frontend deve ser refletida no Paper.** Ao criar ou alterar uma tela, componente, estado ou texto visível, atualize os artboards correspondentes (desktop e mobile) ou crie um artboard novo seguindo a numeração. Confira o resultado com screenshot.

## Convenções

- Textos da interface, mensagens de commit e documentação em português.
- Um commit por mudança lógica.
- Parâmetros de URL do frontend em português (`categoria`, `autor`, `site`, `q`); a API usa os nomes em inglês.
