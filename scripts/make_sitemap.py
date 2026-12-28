"""Write sitemap files and robots.txt into a staged site folder.

    python3 scripts/make_sitemap.py _site https://tennismenace.app

Sitemaps hold at most 50,000 URLs each, so player pages are split across
sitemap-1.xml, sitemap-2.xml, ... and listed in sitemap.xml (an index).
"""
import sys
from pathlib import Path
from xml.sax.saxutils import escape

PER_FILE = 45000
# Empty without a query (?st=..&t=..), so their bare addresses aren't pages. Google reaches the real ones by link.
NOT_PAGES = {"league.html", "team.html", "match.html", "playoff.html"}


def main(site: str, base: str) -> None:
    root = Path(site)
    base = base.rstrip("/")
    pages = sorted(p.relative_to(root).as_posix() for p in root.rglob("*.html"))
    pages = [p for p in pages if p not in NOT_PAGES]
    # The front page is served at "/", not "/index.html"
    urls = [f"{base}/" if p == "index.html" else f"{base}/{p}" for p in pages]
    chunks = [urls[i:i + PER_FILE] for i in range(0, len(urls), PER_FILE)]
    names = []
    for n, chunk in enumerate(chunks, 1):
        name = f"sitemap-{n}.xml"
        body = "".join(f"<url><loc>{escape(u)}</loc></url>\n" for u in chunk)
        (root / name).write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                 '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                 f"{body}</urlset>\n", encoding="utf-8")
        names.append(name)
    idx = "".join(f"<sitemap><loc>{base}/{n}</loc></sitemap>\n" for n in names)
    (root / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                      '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      f"{idx}</sitemapindex>\n", encoding="utf-8")
    (root / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n",
                                     encoding="utf-8")
    print(f"sitemap: {len(urls)} URLs in {len(names)} files")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
