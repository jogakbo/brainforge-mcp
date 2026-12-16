"""0.3: check_page, verify_answer, kind in read_page/search_wiki, sync with Jogakbo studio kb_gate."""
import asyncio
import os
import shutil
from pathlib import Path

import pytest
from fastmcp import Client

from llm_wiki_mcp import server
from llm_wiki_mcp.engines import grounding, grounding_ko

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "wiki"

RAW = """---
title: Omega v1
---

# Omega v1

Omega is a framework for long-running agents. It keeps state across 48 hour sessions.
In our benchmark Omega completes 71.2% of tasks, compared with 55.0% for the baseline.
Omega runs on a single RTX 4090 and is released under the Apache-2.0 license.

## Next

- Planned: support for multi-node clusters in a future release.
""" + "\n".join(f"Detail line {i}: the scheduler checkpoints every step to disk." for i in range(60))

PAGE = """---
title: Omega v1
source_kind: blog
tags: [agent]
sources:
  - path: raw/omega.md
---

# Omega v1

- Omega is a framework for long-running agents.
- It completes 71.2% of tasks versus 55.0% for the baseline. (raw L10)
- It completes 83.4% of tasks on Kubernetes.
- Omega supports multi-node clusters.
"""


@pytest.fixture()
def wiki(tmp_path):
    dst = tmp_path / "wiki"
    shutil.copytree(EXAMPLE, dst)
    (dst / "raw").mkdir(exist_ok=True)
    (dst / "raw" / "omega.md").write_text(RAW, encoding="utf-8")
    (dst / "references").mkdir(exist_ok=True)
    (dst / "references" / "omega.md").write_text(PAGE, encoding="utf-8")
    server._graph = None
    server._graph_sig = None
    server._wiki_dir, server._graph_path = dst, None
    return dst


def call(name, **kw):
    async def go():
        async with Client(server.mcp) as c:
            return (await c.call_tool(name, kw)).content[0].text
    return asyncio.run(go())


def test_check_page_flags_unbacked_sentences(wiki):
    out = call("check_page", path="references/omega.md")
    assert "sources read: omega.md" in out
    assert "number not in source: 83.4" in out
    assert "name not in source: Kubernetes" in out
    assert "is a plan" in out                         # "supports multi-node clusters" was only planned
    assert "71.2" not in out.split("flag(s):")[1].split("83.4")[0]   # the cited, correct line is not flagged


def test_check_page_missing_source(wiki):
    (wiki / "references" / "x.md").write_text("---\ntitle: X\nsources:\n  - path: raw/none.md\n---\n\nX is 42.\n",
                                              encoding="utf-8")
    out = call("check_page", path="references/x.md")
    assert "no source copy (sources: raw/none.md)" in out
    assert "L0" not in out


def test_check_page_skips_repo_metadata_and_dedups(wiki):
    """GitHub API rows (stars/forks/dates/description) are not in the README copy; a trailing
    "(raw L12) ⚠(...)" belongs to the sentence before it, not a sentence of its own."""
    page = PAGE.replace("- Omega supports multi-node clusters.",
                        "- 별: 27,545 · 포크: 2,402\n- 만든 날: 2023-02-11 · 마지막 커밋: 2026-11-12\n"
                        "- Stars: 912 · Forks: 33\n- 별은 13개, 포크는 28개이다.\n"
                        "- Omega supports multi-node clusters. (raw L15) ⚠(plan)")
    (wiki / "references" / "omega.md").write_text(page, encoding="utf-8")
    out = call("check_page", path="references/omega.md")
    for v in ("27545", "2402", "2023", "912", "13", "28"):
        assert f"number not in source: {v}" not in out, out
    assert out.count("is a plan") == 1, out


def test_verify_answer(wiki):
    ok = call("verify_answer", answer="Omega completes 71.2% of tasks.", paths=["references/omega.md"])
    assert ok.startswith("PASS")
    bad = call("verify_answer", answer="Omega completes 90.1% of tasks. There is no GPU requirement for Omega.",
               paths=["references/omega.md"])
    assert "number not in source: 90.1" in bad
    assert "absence claim" in bad


def test_kind_shown(wiki):
    assert "kind: blog" in call("read_page", path="references/omega.md").splitlines()[0]
    out = call("search_wiki", query="Omega")
    assert "[kind: blog]" in out


def test_new_tools_are_read_only():
    async def go():
        async with Client(server.mcp) as c:
            return {t.name: t.annotations.readOnlyHint for t in await c.list_tools()}
    ro = asyncio.run(go())
    assert ro["check_page"] is True and ro["verify_answer"] is True


def test_korean_rules_optional():
    src = "합성 시뮬레이터 위의 교육용 모형입니다.\n" * 80
    assert grounding.check_sentence("교육용 모형이다.", src, src.splitlines()) == []
    assert any("프리텐다드" in w for w in grounding.check_sentence("프리텐다드 기반 모형이다.", src, src.splitlines()))


STUDIO = Path(os.environ.get("JOGAKBO_STUDIO", "../studio")) / "kb_gate.py"


@pytest.mark.skipif(not STUDIO.exists(), reason="Jogakbo studio checkout not present")
def test_korean_block_matches_studio_kb_gate():
    """grounding_ko copies a block of studio kb_gate.py verbatim (the source of truth)."""
    mine = Path(grounding_ko.__file__).read_text(encoding="utf-8")
    block = mine.split("# ---- BEGIN copied from jogakbo/studio kb_gate.py ----\n", 1)[1].split("# ---- END copied ----", 1)[0]
    gate = STUDIO.read_text(encoding="utf-8")
    a, b, c = gate.index("NAME = re.compile"), gate.index("def raw_offset"), gate.index("def check_lines")
    want = (gate[a:b] + gate[b:c][gate[b:c].index("\n\n\n") + 3:]).rstrip() + "\n"
    assert block == want, "re-run the copy from studio kb_gate.py (see grounding_ko docstring)"


def test_auto_blocks_and_comments_are_not_claims():
    body = (
        "Model X reaches 91.2 on Bench.\n"
        "<!-- auto:papers — refresh_links.py rewrites this daily. -->\n"
        "- [[some-paper]] scored 77.7 on Other\n"
        "<!-- /auto:papers -->\n"
        "<!-- a note for editors, 12345 -->\n"
        "Model Y reaches 50.5 on Bench.\n"
    )
    got = [t for _, t in grounding.claims(body)]
    assert any("91.2" in t for t in got) and any("50.5" in t for t in got)
    assert not any("77.7" in t or "auto" in t or "12345" in t for t in got)
