from dataclasses import dataclass
from html import escape
from urllib.parse import parse_qs, urlsplit

from app.mail.copy import BRAND, MESSAGES, Locale, MailKind

ACTION_MODES = {"verify": "verifyEmail", "reset": "resetPassword", "change_email": "verifyAndChangeEmail"}


@dataclass(frozen=True)
class RenderedMail:
    subject: str
    text: str
    html: str


def https_url(value: str):
    url = urlsplit(value)
    if (
        url.scheme != "https" or not url.hostname or url.username is not None
        or url.password is not None or url.port not in (None, 443) or url.fragment
        or any(ord(char) <= 32 or char in '\\"<>' for char in value)
    ):
        raise ValueError("Invalid mail URL")
    return url


def validate_firebase_link(link: str, kind: MailKind, *, action_host: str, continue_url: str) -> None:
    url = https_url(link)
    options = parse_qs(url.query, keep_blank_values=True, max_num_fields=16)
    if (
        url.netloc != action_host or url.path != "/__/auth/action"
        or kind not in ACTION_MODES or options.get("mode") != [ACTION_MODES[kind]]
        or options.get("continueUrl") != [continue_url]
        or any(len(options.get(key, [])) != 1 or not options[key][0] for key in ("oobCode", "apiKey"))
    ):
        raise ValueError("Unexpected Firebase mail link")


def render_mail(
    kind: MailKind, locale: Locale, *, link: str, asset_base: str, preview: bool = False,
) -> RenderedMail:
    if not preview:
        https_url(link)
        assets = https_url(asset_base)
        if assets.path not in ("", "/") or assets.query:
            raise ValueError("Mail assets require an HTTPS origin")
    elif link != "#preview":
        raise ValueError("Preview links must be inert")

    copy = MESSAGES[locale][kind]
    subtitle, signature = BRAND[locale]
    light_logo = escape(f"{asset_base.rstrip('/')}/mail/zorka-light-v1.png", quote=True)
    dark_logo = escape(f"{asset_base.rstrip('/')}/mail/zorka-dark-v1.png", quote=True)
    action = escape(link, quote=True)
    note = (
        f'<p class="muted" style="margin:22px 0 0;color:#50545a;font-size:13px;line-height:1.55;">'
        f'{escape(copy.note)}</p>' if copy.note else ""
    )
    plaintext = "\n\n".join(filter(None, (copy.title, copy.body, f"{copy.button}\n{link}", copy.note, signature)))
    markup = f"""<!doctype html>
<html lang="{locale}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">
<title>{escape(copy.title)}</title>
<style>
  :root {{ color-scheme:light dark; supported-color-schemes:light dark; }}
  @media only screen and (max-width:480px) {{ .gutter {{ padding:14px 10px !important; }}
    .content {{ padding:27px 22px !important; }} .title {{ font-size:26px !important; }} }}
  @media (prefers-color-scheme:dark) {{
    .canvas {{ background:#121212 !important; }}
    .card {{ background:#171717 !important; border-color:#373737 !important; }}
    .ink {{ color:#fafafa !important; }} .muted {{ color:#c3c6cb !important; }}
    .rule {{ border-color:#373737 !important; }}
    .logo-light {{ display:none !important; }}
    .logo-dark {{ display:block !important; max-height:72px !important; overflow:visible !important; }}
    .button {{ border-color:#777777 !important; color:#ffffff !important; background:#080808 !important; }}
  }}
  [data-ogsc] .canvas {{ background:#121212 !important; }}
  [data-ogsc] .card {{ background:#171717 !important; border-color:#373737 !important; }}
  [data-ogsc] .ink {{ color:#fafafa !important; }}
  [data-ogsc] .muted {{ color:#c3c6cb !important; }}
</style></head>
<body class="canvas" style="margin:0;padding:0;background:#f2f2f0;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="canvas" bgcolor="#f2f2f0">
<tr><td class="gutter" align="center" style="padding:38px 16px;">
<!--[if mso]><table role="presentation" width="560" align="center"><tr><td><![endif]-->
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="card"
       bgcolor="#ffffff" style="max-width:560px;background:#ffffff;border:1px solid #e4e4e0;border-radius:20px;">
<tr><td class="content" style="padding:36px 36px 30px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr><td align="center" class="rule" style="padding:0 0 26px;border-bottom:1px solid #e5e5e1;">
      <img class="logo-light" src="{light_logo}" width="72" height="72" alt="Янка"
           style="width:72px;height:72px;display:block;margin:auto;border:0;border-radius:12px;color:#171717;">
      <!--[if !mso]><!--><img class="logo-dark" src="{dark_logo}" width="72" height="72" alt="Янка"
           style="width:72px;height:72px;display:none;max-height:0;overflow:hidden;mso-hide:all;margin:auto;border:0;border-radius:12px;color:#ffffff;"><!--<![endif]-->
      <p class="ink" style="margin:10px 0 3px;color:#171717;font-size:23px;line-height:1.2;font-weight:700;">Янка</p>
      <p class="muted" style="margin:0;color:#50545a;font-size:13px;line-height:1.5;">{escape(subtitle)}</p>
    </td></tr>
  </table>
  <h1 class="ink title" style="margin:27px 0 12px;color:#171717;font-size:32px;line-height:1.18;font-weight:700;letter-spacing:-.4px;">{escape(copy.title)}</h1>
  <p class="ink" style="margin:0 0 24px;color:#202225;font-size:16px;line-height:1.55;">{escape(copy.body)}</p>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr><td class="button" align="center" bgcolor="#111111" style="border:1px solid #111111;border-radius:12px;background:#111111;">
      <a class="button" href="{action}" style="display:block;padding:15px 16px;color:#ffffff;background:#111111;border-radius:12px;font-size:15px;font-weight:700;line-height:20px;text-decoration:none;mso-padding-alt:0;">
        <!--[if mso]><i style="mso-font-width:150%;mso-text-raise:20pt" hidden>&emsp;</i><![endif]-->
        <span style="mso-text-raise:10pt;">{escape(copy.button)}</span>
        <!--[if mso]><i style="mso-font-width:150%" hidden>&emsp;&#8203;</i><![endif]-->
      </a>
    </td></tr>
  </table>
  {note}
  <p class="rule muted" style="margin:27px 0 0;padding-top:19px;border-top:1px solid #e5e5e1;color:#50545a;font-size:13px;line-height:1.5;">{escape(signature)}</p>
</td></tr></table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table>
</body></html>"""
    return RenderedMail(copy.title, plaintext, markup)
