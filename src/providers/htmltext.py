"""Small helpers shared by the HTML-based providers (stdlib only)."""

from __future__ import annotations

from collections.abc import Callable
from html.parser import HTMLParser


class TextCapture(HTMLParser):
    """HTMLParser that can collect the text of an element, nested tags included."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._tag: str | None = None
        self._depth = 0
        self._text: list[str] = []
        self._on_done: Callable[[str], None] | None = None

    def capture(self, tag: str, on_done: Callable[[str], None]) -> None:
        self._tag, self._depth, self._text, self._on_done = tag, 1, [], on_done

    @property
    def capturing(self) -> bool:
        return self._tag is not None

    def handle_starttag(self, tag, attrs):
        if self._tag == tag:
            self._depth += 1
        else:
            self.start(tag, dict(attrs))

    def handle_endtag(self, tag):
        if self._tag != tag:
            return
        self._depth -= 1
        if self._depth == 0:
            text = " ".join("".join(self._text).split())
            callback, self._tag, self._on_done = self._on_done, None, None
            callback(text)

    def handle_data(self, data):
        if self._tag is not None:
            self._text.append(data)

    def start(self, tag: str, attrs: dict) -> None:  # overridden
        pass
