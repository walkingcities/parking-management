"""Bundle only reviewed, fictional screenshots into an offline release companion."""

import argparse
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGES = [
    "static/art/mark.svg",
    "static/art/courtyard.svg",
    *[
        f"docs/screens/{view}.png"
        for view in ("property", "permit", "patrol", "dashboard", "report")
    ],
]


def build(destination):
    text = (ROOT / "Start Here.html").read_text(encoding="utf-8")
    for name in IMAGES:
        assert f'"{name}"' in text
        content = base64.b64encode((ROOT / name).read_bytes()).decode("ascii")
        mime = "image/svg+xml" if name.endswith(".svg") else "image/png"
        text = text.replace(f'"{name}"', f'"data:{mime};base64,{content}"')
    destination.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
