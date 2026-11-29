"""Serves the built static builder page from `web/` at /builder."""

from pathlib import Path

from litestar.datastructures import CacheControlHeader
from litestar.router import Router
from litestar.static_files import create_static_files_router

PATH = "/builder"
DEMO = "/demo"
"""The same page on sample data, with no sign-in, to try and share."""

RECHECK = CacheControlHeader(no_cache=True)
"""For the page itself: browsers ask again each time, so a deploy shows at once."""

KEEP = CacheControlHeader(public=True, max_age=31_536_000, immutable=True)
"""For its files under assets/: their names change whenever their content does."""


def builder_pages(web_dir: Path) -> list[Router]:
    """Routers for the built page, or nothing when it hasn't been built.

    `npm --prefix web run build` writes the page into `web_dir`. Deploys build
    it into the wheel; a plain checkout may not have it.
    """
    if not (web_dir / "index.html").is_file():
        return []
    return [
        create_static_files_router(
            path=f"{PATH}/assets",
            directories=[web_dir / "assets"],
            cache_control=KEEP,
            name="builder-assets",
        ),
        create_static_files_router(
            path=PATH,
            directories=[web_dir],
            html_mode=True,
            cache_control=RECHECK,
            name="builder",
        ),
        create_static_files_router(
            path=DEMO,
            directories=[web_dir],
            html_mode=True,
            cache_control=RECHECK,
            name="builder-demo",
        ),
    ]
