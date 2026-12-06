"""Baixa de novo as receitas salvas e atualiza o JSON guardado.

Útil depois de melhorias no scraper (ex.: seções de ingredientes e preparo):

    uv run receitas-refresh          # todas
    uv run receitas-refresh 3 7      # só os ids informados
"""

from __future__ import annotations

import sys

from . import db, scraper


def main(argv: list[str] | None = None) -> int:
    ids = {int(a) for a in (sys.argv[1:] if argv is None else argv)}
    db.init_db()
    conn = db.connect()
    failures = 0
    try:
        for recipe_id, url in db.all_sources(conn):
            if ids and recipe_id not in ids:
                continue
            try:
                data = scraper.scrape(url)
            except (scraper.FetchError, scraper.NotARecipeError) as exc:
                failures += 1
                print(f"#{recipe_id} falhou: {exc}", file=sys.stderr)
                continue
            db.update_recipe(conn, recipe_id, data)
            print(f"#{recipe_id} atualizada: {data['title']}")
    finally:
        conn.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
