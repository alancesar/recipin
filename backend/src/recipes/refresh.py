"""Downloads the saved recipes again and updates the stored JSON.

Useful after scraper improvements (e.g. ingredient and instruction sections):

    uv run recipes-refresh          # all of them
    uv run recipes-refresh 3 7      # only the given ids
"""

from __future__ import annotations

import logging
import sys

from . import db, scraper


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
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
            except scraper.ScrapeError as exc:
                failures += 1
                print(f"#{recipe_id} failed: {exc}", file=sys.stderr)
                continue
            db.update_recipe(conn, recipe_id, data)
            print(f"#{recipe_id} updated: {data['title']}")
    finally:
        conn.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
