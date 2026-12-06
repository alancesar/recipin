# receitas

API REST (FastAPI) que importa receitas a partir de uma URL, usando
[recipe-scrapers](https://github.com/hhursev/recipe-scrapers), e as guarda em
SQLite como documentos JSON.

## Rodando

Os comandos abaixo rodam a partir do diretório `backend/`.

```sh
cd backend
uv run receitas            # http://127.0.0.1:8000 — docs em /docs
```

Variáveis de ambiente:

- `RECEITAS_DB`: caminho do banco SQLite (padrão `receitas.db`)
- `HOST` / `PORT`: endereço do servidor (padrão `127.0.0.1:8000`)
- `RECEITAS_CORS_ORIGINS`: origens permitidas, separadas por vírgula (padrão `*`)

## Endpoints

| Método | Rota | Uso |
|---|---|---|
| `GET` | `/recipes` | Biblioteca: `{count, items}`, mais recentes primeiro. Filtros combináveis: `?category=`, `?author=`, `?site=` (slugs) e `?q=<trecho do título>`. `?limit=` limita os itens (o `count` continua sendo o total) |
| `POST` | `/recipes` | Importa `{ "url": "..." }`. `201` nova, `200` se já existia |
| `GET` | `/recipes/{id}` | Receita completa, com ingredientes e preparo agrupados |
| `GET` | `/categories` | Categorias em uso: `[{name, slug, count}]` |
| `GET` | `/authors` | Autores: `[{name, slug, count}]` |
| `GET` | `/sites` | Sites de origem: `[{name, slug, count}]` |
| `GET` | `/health` | Healthcheck |

Erros do `POST /recipes` vêm como `{"detail": {"code", "message"}}`:

- `422 recipe_not_found`: a página não tem uma receita reconhecível
- `502 fetch_failed`: não foi possível baixar a página

```sh
curl -X POST localhost:8000/recipes -H 'content-type: application/json' \
  -d '{"url":"https://www.tudogostoso.com.br/receita/23-bolo-de-cenoura.html"}'
curl localhost:8000/recipes
curl localhost:8000/recipes/1
```

## Banco

Tabela `recipes(id, source_url UNIQUE, data JSON, created_at, ...)`. O JSON
completo do scraper fica em `data`; os agrupamentos da tela são derivados na
leitura.

As demais colunas são derivadas de `data` e normalizadas para busca
(`DERIVED_COLUMNS` em `db.py`). São regravadas a cada insert/update e, em bancos
antigos, criadas e preenchidas ao iniciar a API:

- `categories`: JSON `[{name, slug}]`. As categorias vêm do `recipeCategory` do
  JSON-LD ou da string `category` do recipe-scrapers (que junta listas com
  vírgula), sem repetições. O slug é sem acentos e com hífens (`paes-salgados`).
- `title_search`: título sem acentos e em minúsculas. O `LIKE` do SQLite só
  ignora caixa em ASCII, então a busca `?q=` compara essa coluna com o termo
  normalizado do mesmo jeito (`pao` encontra "Pão de queijo").
- `author`: JSON `{name, slug}` de quem publicou (no TudoGostoso, a pessoa; no
  Panelinha, a própria marca). Nomes em CAIXA ALTA viram "Nome Próprio".
- `site`: JSON `{name, slug}`. O nome vem de `site_name` sem slogan
  ("Panelinha - Receitas que funcionam" → "Panelinha") e o slug vem do domínio
  (`panelinha-com-br`), que é estável.

```sh
sqlite3 receitas.db "select id, json_extract(data, '$.title') from recipes"
```

## Reprocessar receitas salvas

Depois de melhorias no scraper, baixe de novo as receitas já guardadas:

```sh
uv run receitas-refresh        # todas
uv run receitas-refresh 3 7    # só alguns ids
```

## Testes

```sh
uv run pytest
```
