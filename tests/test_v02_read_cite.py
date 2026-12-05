"""0.2: read_page, cite_check, change detection, tool annotations."""
import asyncio
import os
import shutil
import time
from pathlib import Path

import pytest
from fastmcp import Client

from llm_wiki_mcp import server

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "wiki"


@pytest.fixture()
def wiki(tmp_path):
    dst = tmp_path / "wiki"
    shutil.copytree(EXAMPLE, dst)
    server._graph = None
    server._graph_sig = None
    server._wiki_dir, server._graph_path = dst, None
    return dst


def call(name, **kw):
    async def go():
        async with Client(server.mcp) as c:
            return (await c.call_tool(name, kw)).content[0].text
    return asyncio.run(go())


def test_annotations_mark_only_rebuild_as_writing():
    async def go():
        async with Client(server.mcp) as c:
            return {t.name: t.annotations.readOnlyHint for t in await c.list_tools()}
    ro = asyncio.run(go())
    assert ro.pop("rebuild_graph") is False
    assert {"read_page", "cite_check", "search_wiki"} <= set(ro)
    assert all(ro.values()), ro


def test_read_page_skips_frontmatter_and_gives_range(wiki):
    out = call("read_page", path="concepts/lora.md")
    head = out.splitlines()[0]
    assert head.startswith("source: concepts/lora.md L")
    a = int(head.split(" L")[1].split("-")[0])
    lines = (wiki / "concepts" / "lora.md").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---" and a > 1 and lines[a - 2] == "---"


def test_read_page_truncates_on_whole_lines(wiki):
    out = call("read_page", path="concepts/lora", max_chars=200)
    assert 'continue with range="L' in out


def test_read_page_range_and_outside_paths(wiki):
    assert call("read_page", path="concepts/lora.md", range="L1-L3").startswith("source: concepts/lora.md L1-L3")
    assert "range must look like" in call("read_page", path="concepts/lora.md", range="1-3")
    for bad in ("../../pyproject.toml", "../wiki/../../x.md", "nope.md"):
        assert call("read_page", path=bad).startswith("Not found")


def test_cite_check_found_and_not_found(wiki):
    lines = (wiki / "concepts" / "lora.md").read_text(encoding="utf-8").splitlines()
    i, line = next((i, x) for i, x in enumerate(lines) if len(x) > 30 and not x.startswith(("-", ">", "#")))
    out = call("cite_check", path="concepts/lora.md", quote=line[2:28])
    assert out.startswith(f"FOUND (exact): concepts/lora.md L{i + 1}-L{i + 1}")
    out = call("cite_check", path="concepts/lora.md", quote=line[2:28].upper().replace(" ", "  "))
    assert out.startswith("FOUND")
    assert call("cite_check", path="concepts/lora.md", quote="this sentence is not in the page").startswith("NOT FOUND")


def test_graph_follows_wiki_edits(wiki):
    before = call("graph_summary")
    page = wiki / "concepts" / "new-idea.md"
    page.write_text("---\ntitle: New Idea\ntags: [x]\nsources: []\n---\n\n# New Idea\n\n[[lora]] [[transformer]]\n",
                    encoding="utf-8")
    later = time.time() + 5
    os.utime(page, (later, later))
    after = call("graph_summary")
    assert before != after
    assert "new-idea" in call("explain_node", query="new-idea").lower()
