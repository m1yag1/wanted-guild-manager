from pathlib import Path

import attrs
import pytest
from litestar.testing import AsyncTestClient

from wgm.lib.settings import Settings
from wgm.server.app import create_app


@pytest.mark.anyio
async def test_serves_the_built_page(settings: Settings, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<div id=root></div>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    app = create_app(attrs.evolve(settings, web_dir=tmp_path))

    async with AsyncTestClient(app) as client:
        page = await client.get("/builder/")
        script = await client.get("/builder/assets/app.js")

    assert page.status_code == 200
    assert page.text == "<div id=root></div>"
    assert script.text == "console.log(1)"


@pytest.mark.anyio
async def test_no_page_until_it_is_built(settings: Settings, tmp_path: Path) -> None:
    app = create_app(attrs.evolve(settings, web_dir=tmp_path / "missing"))

    async with AsyncTestClient(app) as client:
        page = await client.get("/builder/")

    assert page.status_code == 404
