#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
"""List the page ids and section anchors of the database cluster groups documentation.

The AWS documentation publishes each page under the id of its top-level <chapter> or <section> element, as
<id>.html. A <section> nested inside a page is an anchor on that page, as <page>.html#<id>.

Usage:
  python3 evals/docs_page_ids.py --live > evals/docs_page_ids.txt
  python3 evals/docs_page_ids.py DOCS_XML [DOCS_XML ...] > evals/docs_page_ids.txt

--live reads the published guide: the page ids from its toc-contents.json that start with databaseclustergroups,
and the section anchors (ids with that prefix) from each live page. Each DOCS_XML is a DocBook XML file or a
directory of them. The output has one line per page id, then one <page>#<anchor> line per nested section.
test_deterministic_checks.py reads only the output file.
"""
from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

ID = re.compile(r"<(chapter|section)\b[^>]*?\bid=\"([^\"]+)\"")
GUIDE = "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/"
PREFIX = "databaseclustergroups"


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as r:  # nosec B310: fixed https documentation URL
        return r.read().decode("utf-8")


def live():
    """Return (pages, anchors) from the published guide."""
    pages = set(re.findall(r"\"(" + PREFIX + r"[\w.-]*)\.html", fetch(GUIDE + "toc-contents.json")))
    anchors = set()
    for page in pages:
        for a in re.findall(r"\bid=\"(" + PREFIX + r"[\w.-]*)\"", fetch(GUIDE + page + ".html")):
            if a != page:
                anchors.add(f"{page}#{a}")
    return pages, anchors


def ids_in(text: str):
    """Return (page id, nested section ids) for one DocBook file, or None if it has no chapter or section id."""
    found = [m.group(2) for m in ID.finditer(text)]
    if not found:
        return None
    return found[0], found[1:]


def main(argv) -> int:
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if argv == ["--live"]:
        pages, anchors = live()
        for line in sorted(pages) + sorted(anchors):
            print(line)
        return 0
    files = []
    for a in argv:
        p = Path(a)
        files += sorted(p.rglob("*.xml")) if p.is_dir() else [p]
    pages, anchors = set(), set()
    for f in files:
        got = ids_in(f.read_text(encoding="utf-8"))
        if got:
            page, nested = got
            pages.add(page)
            anchors.update(f"{page}#{n}" for n in nested)
    for line in sorted(pages) + sorted(anchors):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
