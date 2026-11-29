"""The builder page's example data matches what the API sends.

The page's FakeApi and its tests use web/src/api/examples/*.json. If the API's
shapes change, these fail until the examples (and the page's types) follow.
"""

import json
from pathlib import Path

import msgspec

from wgm.domain.builder.schemas import BoardOut, Camel

EXAMPLES = Path(__file__).parents[4] / "web" / "src" / "api" / "examples"


class Published(Camel):
    message_url: str


def _round_trip[T](name: str, kind: type[T]) -> tuple[object, object]:
    raw = (EXAMPLES / name).read_bytes()
    decoded = msgspec.json.decode(raw, type=kind, strict=True)
    return json.loads(raw), json.loads(msgspec.json.encode(decoded))


def test_the_example_board_is_exactly_what_the_api_sends() -> None:
    example, as_the_api_sends_it = _round_trip("board.json", BoardOut)

    assert as_the_api_sends_it == example  # no missing, extra or renamed fields


def test_the_example_publish_result_has_the_message_link() -> None:
    example, as_the_api_sends_it = _round_trip("publish.json", Published)

    assert as_the_api_sends_it == example
