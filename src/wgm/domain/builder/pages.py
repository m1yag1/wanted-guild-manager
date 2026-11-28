"""Serves the built static builder page from `web/` at /builder."""

from pathlib import Path

from litestar.router import Router
from litestar.static_files import create_static_files_router

PATH = "/builder"


def builder_pages(web_dir: Path) -> list[Router]:
    """A router for the built page, or nothing when it hasn't been built.

    `npm --prefix web run build` writes the page into `web_dir`. Deploys build
    it into the wheel; a plain checkout may not have it.
    """
    if not (web_dir / "index.html").is_file():
        return []
    return [
        create_static_files_router(
            path=PATH, directories=[web_dir], html_mode=True, name="builder"
        )
    ]
