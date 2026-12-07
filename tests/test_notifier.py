import pytest
import requests

from src.models import JobPosting
from src.notifier import NotificationError, TelegramNotifier, format_message
from tests.conftest import FakeResponse, FakeSession

TOKEN = "123456:SECRET-TOKEN"


def job(**kw):
    base = dict(company_key="airbus", company="Airbus", job_id="JR1", title="Data Scientist",
                locations=("Madrid",), url="https://ag.wd3.myworkdayjobs.com/Airbus/job/X_JR1",
                posted_date="2026-12-05", country="Spain")
    base.update(kw)
    return JobPosting(**base)


def test_message_format_matches_spec():
    msg = format_message(job())
    assert msg.startswith("🚀 <b>Nueva oferta de empleo</b>")
    assert "🏢 Empresa: Airbus" in msg
    assert "💼 Puesto: Data Scientist" in msg
    assert "📍 Ubicación: Madrid, Spain" in msg
    assert "📅 Publicación: 05/12/2026" in msg
    assert '🔗 <a href="https://ag.wd3.myworkdayjobs.com/Airbus/job/X_JR1">Ver oferta</a>' in msg


def test_message_escapes_html_and_truncates_locations():
    msg = format_message(job(title="Data <Engineer> & AI", locations=("A", "B", "C", "D", "E"), posted_date=None))
    assert "Data &lt;Engineer&gt; &amp; AI" in msg
    assert "A, B, C (+2)" in msg
    assert "Publicación: no disponible" in msg


def test_send_ok():
    session = FakeSession(lambda m, u, b: FakeResponse(200, {"ok": True}))
    TelegramNotifier(TOKEN, "42", session=session).send(job())
    method, url, body = session.calls[0]
    assert url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert body["chat_id"] == "42" and body["parse_mode"] == "HTML"


def test_rate_limit_is_retried_once():
    responses = iter([FakeResponse(429, {"ok": False, "parameters": {"retry_after": 3}}),
                      FakeResponse(200, {"ok": True})])
    waits = []
    session = FakeSession(lambda m, u, b: next(responses))
    TelegramNotifier(TOKEN, "42", session=session, sleep=waits.append).send(job())
    assert waits == [3.0]


def test_api_error_raises_without_token():
    session = FakeSession(lambda m, u, b: FakeResponse(400, {"ok": False, "description": "Bad Request: chat not found"}))
    with pytest.raises(NotificationError, match="chat not found") as err:
        TelegramNotifier(TOKEN, "42", session=session).send(job())
    assert TOKEN not in str(err.value)


def test_network_error_message_is_redacted():
    def boom(m, u, b):
        raise requests.ConnectionError(f"Max retries exceeded with url: {u}")

    with pytest.raises(NotificationError) as err:
        TelegramNotifier(TOKEN, "42", session=FakeSession(boom)).send(job())
    assert TOKEN not in str(err.value)
    assert "***" in str(err.value)


def test_from_env_requires_both_variables(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    with pytest.raises(NotificationError):
        TelegramNotifier.from_env()
