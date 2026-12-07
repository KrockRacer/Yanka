"""Extract the six pinned Belarusian Wikipedia revisions used in the local benchmark."""

import argparse
import html
import json
import re
from pathlib import Path

REVISIONS = {
    "Грунвальдская бітва": (18333, 5252968),
    "Люблінская унія": (18556, 5280676),
    "Максім Багдановіч": (14341, 5212946),
    "Францыск Скарына": (14647, 5252771),
    "Якуб Колас": (16726, 5131521),
    "Янка Купала": (15553, 5229838),
}


def extract(html_text: str, page: int, revision: int) -> list[str]:
    if not re.search(rf'"wgArticleId":{page}(?!\d)', html_text) or not re.search(
        rf'"wgRevisionId":{revision}(?!\d)', html_text,
    ):
        raise ValueError(f"Wikipedia revision {revision} does not match the saved HTML")
    body = html_text[html_text.index("mw-parser-output"):]
    paragraphs = []
    for value in re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", body, re.DOTALL | re.IGNORECASE):
        value = re.sub(r"<sup\b[^>]*>.*?</sup>", "", value, flags=re.DOTALL | re.IGNORECASE)
        value = " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())
        if len(value) >= 45:
            paragraphs.append(value)
    if len(paragraphs) < 3:
        raise ValueError(f"Wikipedia revision {revision} lacks the expected lead paragraphs")
    return paragraphs[:3]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_dir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    snapshots = {}
    for title, (page, revision) in REVISIONS.items():
        path = args.html_dir / ("wiki12-" + title.replace(" ", "_") + ".html")
        snapshots[title] = {
            "page": page, "revision": revision,
            "paragraphs": extract(path.read_text(encoding="utf-8"), page, revision),
        }
    args.output.write_text(json.dumps(snapshots, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
