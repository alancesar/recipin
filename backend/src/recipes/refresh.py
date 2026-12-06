"""Downloads the saved recipes again and stores the new page and JSON.

For when a site changed its page. After a parser fix, ``recipes-reparse`` is
enough: it parses the stored pages again without network access.

    uv run recipes-refresh                  # all of them
    uv run recipes-refresh 3 7              # only the given ids
    uv run recipes-refresh --missing-html   # only recipes saved before pages were stored

If a page can't be downloaded or has no recipe anymore, the recipe keeps what it has.
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import db, scraper


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="recipes-refresh", description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*", type=int, help="recipe ids (default: all)")
    parser.add_argument("--missing-html", action="store_true", help="only recipes without a stored page")
    args = parser.parse_args(argv)
    db.init_db()
    conn = db.connect()
    failures = 0
    try:
        for source in db.all_sources(conn):
            if (args.ids and source.id not in args.ids) or (args.missing_html and source.has_html):
                continue
            try:
                data, html = scraper.scrape(source.url)
            except scraper.ScrapeError as exc:
                failures += 1
                print(f"#{source.id} failed: {exc}", file=sys.stderr)
                continue
            db.update_recipe(conn, source.id, data, html)
            print(f"#{source.id} updated: {data['title']}")
    finally:
        conn.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
