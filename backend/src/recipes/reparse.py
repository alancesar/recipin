"""Parses the stored pages again and rewrites the recipe JSON, without network access.

Use it after parser fixes. ``recipes-refresh`` is for when a site changed its page.

    uv run recipes-reparse          # all of them
    uv run recipes-reparse 3 7      # only the given ids

Recipes saved before pages were stored are skipped; ``recipes-refresh
--missing-html`` downloads their pages. If a page no longer parses, the recipe
keeps its current JSON.
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import db, scraper


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="recipes-reparse", description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*", type=int, help="recipe ids (default: all)")
    args = parser.parse_args(argv)
    db.init_db()
    conn = db.connect()
    failures = 0
    try:
        for source in db.all_sources(conn):
            if args.ids and source.id not in args.ids:
                continue
            html = db.get_html(conn, source.id) if source.has_html else None
            if html is None:
                print(
                    f"#{source.id} skipped: no stored page (run recipes-refresh --missing-html)",
                    file=sys.stderr,
                )
                continue
            try:
                data = scraper.parse(html, source.url)
            except scraper.NotARecipeError as exc:
                failures += 1
                print(f"#{source.id} failed: {exc}", file=sys.stderr)
                continue
            db.update_recipe(conn, source.id, data)
            print(f"#{source.id} updated: {data['title']}")
    finally:
        conn.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
