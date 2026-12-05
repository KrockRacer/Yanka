import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from firebase_admin import auth

from app.core.auth import firebase_app
from app.core.config import settings
from app.mail.copy import Locale, MailKind
from app.mail.templates import RenderedMail, https_url, render_mail, validate_firebase_link


def configured() -> bool:
    if not all((
        settings.mail_enabled, settings.firebase_project_id, settings.rate_limit_salt,
        settings.mail_action_host, settings.mail_smtp_host, settings.mail_from,
        settings.mail_smtp_user, settings.mail_smtp_password.get_secret_value(),
    )) or settings.mail_smtp_port not in (465, 587):
        return False
    try:
        origin = https_url(settings.mail_public_origin)
        return origin.path in ("", "/") and not origin.query
    except ValueError:
        return False


def localize_firebase_link(link: str, locale: Locale) -> str:
    parts = urlsplit(link)
    query = [(key, value) for key, value in parse_qsl(parts.query) if key != "lang"]
    query.append(("lang", locale))
    return urlunsplit(parts._replace(query=urlencode(query)))


def send_smtp(recipient: str, letter: RenderedMail) -> None:
    message = EmailMessage()
    message["From"] = formataddr(("Янка", settings.mail_from))
    message["To"] = recipient
    message["Subject"] = letter.subject
    message.set_content(letter.text)
    message.add_alternative(letter.html, subtype="html")

    tls = ssl.create_default_context()
    port = settings.mail_smtp_port
    smtp = (
        smtplib.SMTP_SSL(settings.mail_smtp_host, port, timeout=8, context=tls)
        if port == 465 else smtplib.SMTP(settings.mail_smtp_host, port, timeout=8)
    )
    with smtp:
        if port == 587:
            smtp.starttls(context=tls)
        smtp.login(settings.mail_smtp_user, settings.mail_smtp_password.get_secret_value())
        smtp.send_message(message)


def deliver_action(kind: MailKind, target: str, locale: Locale) -> None:
    app = firebase_app()
    origin = settings.mail_public_origin.rstrip("/")
    continue_url = f"{origin}/login"
    code = auth.ActionCodeSettings(url=continue_url, handle_code_in_app=False)
    if kind == "verify":
        user = auth.get_user(target, app=app)
        if user.disabled or user.email_verified or not user.email:
            return
        recipient = user.email
        link = auth.generate_email_verification_link(recipient, code, app=app)
    elif kind == "reset":
        recipient = target
        link = auth.generate_password_reset_link(recipient, code, app=app)
    else:
        raise ValueError("Unsupported mail action")
    validate_firebase_link(link, kind, action_host=settings.mail_action_host, continue_url=continue_url)
    link = localize_firebase_link(link, locale)
    send_smtp(recipient, render_mail(kind, locale, link=link, asset_base=origin))
