"""Build the free publication repository from explicit public assets."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import shutil
from refresh_public import package

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("core.js", "views.js", "research.js", "app.js", "workspace.js",
           "local-workspace.js", "local-documents.js", "public-site.js", "public-overview.js")
ASSETS = ("DM-Sans-LICENSE.txt", "dm-sans.woff2", "Lucide-LICENSE.txt", "lucide.min.js",
          "mark.svg", "tower.webp", "pdfjs/LICENSE", "pdfjs/NOTICE.txt",
          "pdfjs/pdf.min.mjs", "pdfjs/pdf.worker.min.mjs")

def build(destination):
    destination.mkdir(parents=True, exist_ok=False)
    site = destination / "site"
    def copy(source, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for name in (*SCRIPTS, "styles.css", "public.css"):
        copy(ROOT / "static" / name, site / "static" / name)
    for asset in ASSETS:
        copy(ROOT / "static" / "assets" / asset, site / "static" / "assets" / asset)
    html = (ROOT / "static/index.html").read_text(encoding="utf-8").replace('"/static/', '"./static/')
    insert = '\n    '.join(f'<script defer src="./static/{name}"></script>' for name in
                            ("local-workspace.js", "local-documents.js", "public-overview.js", "public-site.js"))
    html = html.replace('<script defer src="./static/app.js"></script>', insert + '\n    <script defer src="./static/app.js"></script>')
    html = html.replace('</head>', '<link rel="stylesheet" href="./static/public.css" />\n  </head>')
    (site / "index.html").write_text(html, encoding="utf-8")
    source = json.loads((ROOT / "data/open-issues.json").read_text(encoding="utf-8"))
    baseline = package(source, "open-history", datetime.fromisoformat(source["asOf"]))
    (site / "data").mkdir()
    (site / "data/market.json").write_text(json.dumps(baseline, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    copy(ROOT / "pages/publish.yml", destination / ".github/workflows/publish.yml")
    for name in ("feed.py", "public_feed.py"):
        copy(ROOT / name, destination / "tools" / name)
    copy(ROOT / "pages/refresh_public.py", destination / "tools/refresh_public.py")
    copy(ROOT / "pages/README.md", destination / "README.md")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory for the publishable repository")
    build(parser.parse_args().destination)
