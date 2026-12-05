import argparse
import shutil
from html import escape
from pathlib import Path

from app.mail.copy import MESSAGES
from app.mail.templates import render_mail


def build_previews(output: Path) -> None:
    assets = Path(__file__).resolve().parents[1] / "frontend/public/mail"
    local_assets = output / "assets/mail"
    local_assets.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        filename = f"zorka-{theme}-v1.png"
        shutil.copyfile(assets / filename, local_assets / filename)

    sections = []
    for locale, messages in MESSAGES.items():
        links = []
        for kind, copy in messages.items():
            filename = f"{locale}-{kind}.html"
            letter = render_mail(kind, locale, link="#preview", asset_base="./assets", preview=True)
            (output / filename).write_text(letter.html, encoding="utf-8")
            links.append(f'<li><a href="{filename}">{escape(copy.title)}</a></li>')
        sections.append(f'<section lang="{locale}"><h2>{locale.upper()}</h2><ul>{"".join(links)}</ul></section>')

    gallery = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Янка · письма</title>
<style>
  body {{ margin:36px auto;padding:0 20px;max-width:740px;font:16px/1.5 Arial,sans-serif;color:#181818;background:#f2f2f0; }}
  section {{ border:1px solid #dededb;border-radius:16px;background:#fff;margin:16px 0;padding:16px 24px; }}
  h2 {{ font-size:14px;letter-spacing:.08em;margin:0; }} ul {{ margin:10px 0 0;padding-left:22px; }}
  li {{ margin:6px 0; }} a {{ color:inherit;text-underline-offset:3px; }}
  @media (prefers-color-scheme:dark) {{
    body {{ background:#121212;color:#fafafa; }} section {{ background:#171717;border-color:#373737; }}
  }}
</style></head>
<body><h1>Письма Янки</h1><p>Локальные превью. Кнопки в письмах демонстрационные.</p>
{''.join(sections)}</body></html>"""
    (output / "index.html").write_text(gallery, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate the local Yanka mail gallery.")
    parser.add_argument("--output", type=Path, default=Path("backups/mail-preview"))
    build_previews(parser.parse_args().output)
