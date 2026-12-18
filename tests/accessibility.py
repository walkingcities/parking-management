"""Optional axe-core checks, confined to the generated tour and local test server."""

import os
from pathlib import Path
from urllib.parse import urlsplit

CODE = os.getenv("AXE_SCRIPT")
visited = set()
problems = []


def audit(page):
    if not CODE:
        return
    source = urlsplit(page.url)
    if source.scheme != "file" and source.hostname != "127.0.0.1":
        raise ValueError("Only test the local project.")
    key = (
        page.title(),
        page.locator("h1:visible").first.inner_text(),
        page.viewport_size["width"] < 600,
    )
    if key in visited:
        return
    visited.add(key)
    page.evaluate("() => {\n" + Path(CODE).read_text() + "\n}")
    result = page.evaluate("""async () => {
        const scan = await window.axe.run(document, {runOnly: {type:"tag",
            values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});
        return scan.violations.map(v => [v.id, v.nodes.slice(0,3).map(node=>node.target)]);
    }""")
    if result:
        problems.append((key, result))
        print("Accessibility issue", key, result, flush=True)


def finish_checks():
    if CODE:
        print(f"Checked {len(visited)} distinct screen layouts for automated accessibility issues.")
        if problems:
            raise AssertionError(f"{len(problems)} layouts had issues. See the logged rule IDs.")
