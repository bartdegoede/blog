"""The sitemap lists only pages worth indexing, built with the real config."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    subprocess.run(
        ["hugo", "--quiet", "--destination", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return out


def paths(site):
    locs = re.findall(r"<loc>([^<]+)</loc>", (site / "sitemap.xml").read_text())
    return [loc.removeprefix("https://bart.degoe.de/") for loc in locs]


def is_noindex(page):
    return bool(re.search(r'<meta name="?robots"? content="noindex', page.read_text()))


def test_category_and_tag_pages_are_noindex_and_not_in_the_sitemap(site):
    assert [p for p in paths(site) if p.startswith(("categories/", "tags/"))] == []
    pages = [site / "tags/index.html", *site.glob("categories/**/index.html")]
    pages = [p for p in pages if "/page/" not in str(p)]
    assert len(pages) > 10
    assert [str(p) for p in pages if not is_noindex(p)] == []


def test_every_page_in_the_sitemap_can_be_indexed(site):
    listed = paths(site)
    assert "" in listed and "about/" in listed
    assert "building-a-full-text-search-engine-150-lines-of-code/" in listed
    assert [p for p in listed if is_noindex(site / p / "index.html")] == []
