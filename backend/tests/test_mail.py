import re
import smtplib
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from app.api.routes import mail as route
from app.core.auth import AuthenticatedUser, ChatRateLimiter, verify_firebase_id_token
from app.core.config import settings
from app.mail import delivery
from app.mail.copy import MESSAGES
from app.mail.templates import render_mail, validate_firebase_link
from app.main import app
from fastapi.testclient import TestClient

ORIGIN = "https://yanka.example"
HOST = "project.firebaseapp.com"
CONTINUE = ORIGIN + "/login"


def action_link(mode="verifyEmail", **overrides):
    fields = {"mode": mode, "oobCode": "CODE_FOR_TEST_ONLY", "apiKey": "public", "continueUrl": CONTINUE}
    return f"https://{HOST}/__/auth/action?" + urlencode(fields | overrides)


@pytest.mark.parametrize(("locale", "kind"), [(lang, kind) for lang, items in MESSAGES.items() for kind in items])
def test_email_layout_and_localization(locale, kind):
    mail = render_mail(kind, locale, link=action_link(), asset_base=ORIGIN)
    assert mail.subject == MESSAGES[locale][kind].title
    assert mail.subject in mail.text
    assert f'<html lang="{locale}">' in mail.html
    assert f'{ORIGIN}/mail/zorka-light-v1.png' in mail.html
    assert f'{ORIGIN}/mail/zorka-dark-v1.png' in mail.html
    assert 'alt="Янка"' in mail.html
    assert 'role="presentation"' in mail.html and 'prefers-color-scheme:dark' in mail.html
    assert '&amp;oobCode=' in mail.html
    assert not re.search(r'<script|\son[a-z]+=', mail.html, re.IGNORECASE)


@pytest.mark.parametrize("change", [
    lambda url: url.replace("https:", "http:"),
    lambda url: url.replace(HOST, HOST + ".evil.example"),
    lambda url: url.replace("/__/auth/action", "/other"),
    lambda url: url + "&mode=verifyEmail",
    lambda url: url + "&oobCode=another",
    lambda _: action_link(continueUrl="https://evil.example/login"),
    lambda _: action_link(mode="resetPassword"),
])
def test_mail_rejects_unexpected_firebase_links(change):
    with pytest.raises(ValueError):
        validate_firebase_link(change(action_link()), "verify", action_host=HOST, continue_url=CONTINUE)


def test_actions_keep_firebase_codes_and_use_correct_recipients(monkeypatch):
    monkeypatch.setattr(settings, "mail_public_origin", ORIGIN)
    monkeypatch.setattr(settings, "mail_action_host", HOST)
    monkeypatch.setattr(delivery, "firebase_app", lambda: "firebase-stub")
    monkeypatch.setattr(delivery.auth, "get_user", lambda uid, *, app: SimpleNamespace(
        email="verified-recipient@example.com", email_verified=False, disabled=False))
    calls = []

    def generate(email, options, *, app, mode):
        assert options.url == CONTINUE and options.handle_code_in_app is False
        assert app == "firebase-stub"
        calls.append(email)
        return action_link(mode)

    monkeypatch.setattr(delivery.auth, "generate_email_verification_link",
                        lambda *a, **kw: generate(*a, **kw, mode="verifyEmail"))
    monkeypatch.setattr(delivery.auth, "generate_password_reset_link",
                        lambda *a, **kw: generate(*a, **kw, mode="resetPassword"))
    sent = []
    monkeypatch.setattr(delivery, "send_smtp", lambda email, letter: sent.append((email, letter)))
    delivery.deliver_action("verify", "authenticated-uid", "ru")
    delivery.deliver_action("reset", "reset@example.com", "be")
    assert calls == [email for email, _ in sent] == ["verified-recipient@example.com", "reset@example.com"]
    assert "lang=ru" in sent[0][1].text and "lang=be" in sent[1][1].text
    assert all("oobCode=CODE_FOR_TEST_ONLY" in letter.text for _, letter in sent)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(route, "_short", ChatRateLimiter(10, 900))
    monkeypatch.setattr(route, "_daily", ChatRateLimiter(120, 86400))
    monkeypatch.setattr(route, "_active", 0)
    monkeypatch.setattr(route, "configured", lambda: True)
    yield TestClient(app)


def test_reset_is_rate_limited_and_opaque_even_when_delivery_fails(client, monkeypatch, caplog):
    calls = []

    def deliver(kind, email, locale):
        calls.append((kind, email, locale))
        if email == "missing@example.com":
            raise delivery.auth.UserNotFoundError("email not found")
        raise smtplib.SMTPException("private code CODE_FOR_TEST_ONLY")

    monkeypatch.setattr(route, "deliver_action", deliver)
    for email in ["known@example.com"] * 4 + ["missing@example.com", "invalid address"]:
        response = client.post("/api/v1/mail/reset", json={"email": email})
        assert response.status_code == 202 and not response.content
    assert calls.count(("reset", "known@example.com", "be")) == 3
    assert ("reset", "missing@example.com", "be") in calls
    assert "SMTPException" in caplog.text
    assert "CODE_FOR_TEST_ONLY" not in caplog.text and "known@example.com" not in caplog.text


def test_verification_requires_real_user(client, monkeypatch):
    assert client.post("/api/v1/mail/verify", json={}).status_code == 401
    monkeypatch.setitem(app.dependency_overrides, verify_firebase_id_token, lambda: AuthenticatedUser("guest", True))
    assert client.post("/api/v1/mail/verify", json={}).status_code == 403
    monkeypatch.setitem(app.dependency_overrides, verify_firebase_id_token, lambda: AuthenticatedUser("registered", False))
    sent = []
    monkeypatch.setattr(route, "deliver_action", lambda *args: sent.append(args))
    assert client.post("/api/v1/mail/verify", json={"locale": "en", "email": "someone@example.com"}).status_code == 202
    assert sent == [("verify", "registered", "en")]


def test_custom_mail_is_opt_in(client, monkeypatch):
    monkeypatch.setattr(route, "configured", lambda: False)
    assert client.post("/api/v1/mail/reset", json={"email": "someone@example.com"}).status_code == 503


def test_logo_files_are_png_and_match_dimensions():
    assets = Path(__file__).resolve().parents[2] / "frontend/public/mail"
    for theme in ("light", "dark"):
        data = (assets / f"zorka-{theme}-v1.png").read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert int.from_bytes(data[16:20], "big") == int.from_bytes(data[20:24], "big") == 144


@pytest.mark.parametrize("port", [465, 587])
def test_smtp_authenticates_after_tls_and_sends_both_formats(monkeypatch, port):
    from pydantic import SecretStr

    calls = []

    class SMTP:
        def __init__(self, host, port, *, timeout, context=None):
            assert (host, timeout) == ("smtp.example.com", 8)
            calls.append("tls" if context else "connect")

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def starttls(self, *, context):
            assert context is not None
            calls.append("tls")

        def login(self, user, password):
            assert (user, password) == ("mailer", "test-password")
            calls.append("login")

        def send_message(self, message):
            assert message["To"] == "recipient@example.com"
            assert message.get_content_type() == "multipart/alternative"
            assert [part.get_content_type() for part in message.iter_parts()] == ["text/plain", "text/html"]
            calls.append("send")

    monkeypatch.setattr(smtplib, "SMTP", SMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", SMTP)
    for key, value in {
        "mail_smtp_host": "smtp.example.com", "mail_smtp_port": port, "mail_smtp_user": "mailer",
        "mail_smtp_password": SecretStr("test-password"), "mail_from": "sender@example.com",
    }.items():
        monkeypatch.setattr(settings, key, value)
    delivery.send_smtp("recipient@example.com", render_mail("verify", "be", link=action_link(), asset_base=ORIGIN))
    assert calls[-3:] == ["tls", "login", "send"]
