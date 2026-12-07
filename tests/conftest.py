"""Shared test helpers. Tests never touch the network."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, status_code: int = 200, payload=None, reason: str = "", text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.reason = reason
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    """Minimal stand-in for requests.Session driven by a handler function."""

    def __init__(self, handler):
        self.handler = handler
        self.headers: dict = {}
        self.calls: list[tuple[str, str, dict | None]] = []

    def request(self, method, url, json=None, timeout=None):
        self.calls.append((method, url, json))
        return self.handler(method, url, json)

    def post(self, url, json=None, timeout=None):
        return self.request("POST", url, json=json, timeout=timeout)


@pytest.fixture
def airbus_capture():
    return load_fixture("airbus_capture.json")


@pytest.fixture
def other_details():
    return load_fixture("details_other_tenants.json")
