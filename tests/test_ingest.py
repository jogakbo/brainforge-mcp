# Feature: brainforge-phase2, Property 2: ingest 미인제스트 파일 선별
"""Property-based test: ingest()가 정확히 R \\ L (미인제스트 파일)을 반환하는지 검증한다.

**Validates: Requirements 4.1, 4.2**

For any raw/ file set R and log.md recorded path set L,
ingest() returns exactly R \\ L (set difference).
"""

from __future__ import annotations

import re
from pathlib import Path

from hypothesis import given, settings, assume
from hypothesis import strategies as st

import llm_wiki_mcp.server as server
from llm_wiki_mcp.server import ingest


# ── Strategies ─────────────────────────────────────────────

# Generate valid markdown file names (alphanumeric + hyphens, no collisions)
_slug_strategy = st.from_regex(r"[a-z][a-z0-9\-]{1,20}", fullmatch=True)

# Subdirectories under raw/
_raw_subdirs = ["articles", "papers", "transcripts", "notes"]

# Generate a raw file relative path like "raw/articles/my-file.md"
_raw_path_strategy = st.builds(
    lambda subdir, slug: f"raw/{subdir}/{slug}.md",
    st.sampled_from(_raw_subdirs),
    _slug_strategy,
)


def _minimal_frontmatter(title: str) -> str:
    """Create minimal valid frontmatter for a raw file."""
    return f"---\ntitle: {title}\ntype: article\ntags: test\n---\n\nSome content about {title}.\n"


def _build_log_md(ingested_paths: set[str]) -> str:
    """Build a log.md that references the given raw paths."""
    lines = [
        "---",
        "title: 위키 로그",
        "created: 2025-01-01",
        "updated: 2025-01-01",
        "---",
        "",
        "# 위키 로그",
        "",
    ]
    for p in sorted(ingested_paths):
        slug = Path(p).stem
        lines.append(f"## [2025-01-01] ingest | {slug} 인제스트")
        lines.append("")
        lines.append(f"- 원본: {p}")
        lines.append(f"- 생성: wiki/sources/{slug}.md")
        lines.append("")
    return "\n".join(lines)


# Strategy: generate a set of unique raw paths, then pick a subset as "ingested"
@st.composite
def _raw_and_ingested(draw):
    """Generate (all_raw_paths: set[str], ingested_paths: set[str]) where ingested ⊆ all_raw."""
    raw_paths = draw(
        st.lists(_raw_path_strategy, min_size=1, max_size=10, unique=True)
    )
    raw_set = set(raw_paths)
    # Pick a subset (possibly empty) as already ingested
    ingested = draw(
        st.lists(st.sampled_from(raw_paths), max_size=len(raw_paths), unique=True)
    )
    return raw_set, set(ingested)


# ── Property Test ──────────────────────────────────────────


@given(data=_raw_and_ingested())
@settings(max_examples=100)
def test_ingest_returns_exactly_set_difference(tmp_path_factory, data):
    """Property 2: ingest()가 반환하는 미인제스트 파일 집합은 정확히 R \\ L이어야 한다.

    **Validates: Requirements 4.1, 4.2**
    """
    all_raw, ingested = data

    vault = tmp_path_factory.mktemp("vault")

    # 1. Create wiki/ directory with minimal index.md
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )

    # 2. Create raw/ files with minimal frontmatter
    for raw_path in all_raw:
        full = vault / raw_path
        full.parent.mkdir(parents=True, exist_ok=True)
        slug = Path(raw_path).stem
        full.write_text(_minimal_frontmatter(slug), encoding="utf-8")

    # 3. Create log.md with ingested paths
    log_md = _build_log_md(ingested)
    (wiki_dir / "log.md").write_text(log_md, encoding="utf-8")

    # 4. Set global state for ingest()
    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = vault / "wiki"
        server._graph_path = vault / "graph.json"
        server._graph = None  # force rebuild

        result = ingest()

        # 5. Compute expected set difference
        expected_new = all_raw - ingested

        if not expected_new:
            # No new files → should return "no new files" message
            assert "인제스트할 새 파일이 없습니다" in result
        else:
            # Each file in R \ L should be mentioned in the guide
            for raw_path in expected_new:
                assert raw_path in result, (
                    f"Expected un-ingested file '{raw_path}' to be in guide, "
                    f"but it was not found.\n"
                    f"R={all_raw}, L={ingested}, R\\L={expected_new}"
                )

            # Each file in L should NOT be mentioned as a guide target
            # (log.md itself may contain the path, but the guide header uses 📄)
            for raw_path in ingested:
                # The guide sections start with "## 📄 {path}" for each file
                assert f"## 📄 {raw_path}" not in result, (
                    f"Ingested file '{raw_path}' should NOT appear as a guide section, "
                    f"but it was found.\n"
                    f"R={all_raw}, L={ingested}, R\\L={expected_new}"
                )
    finally:
        # Restore global state
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph


# Feature: brainforge-phase2, Property 3: ingest 가이드 필수 섹션 포함
# ──────────────────────────────────────────────────────────────────────
"""Property-based test: ingest()가 반환하는 가이드에 5개 필수 섹션이 모두 포함되는지 검증한다.

**Validates: Requirements 4.3**

For any valid raw .md file with frontmatter and body,
ingest() guide must contain all 5 required sections:
원본 내용 요약, 생성할 wiki 페이지 목록, frontmatter 템플릿,
causal callout 가이드, index/log 갱신 지침.
"""

# ── Strategies for Property 3 ──────────────────────────────

_title_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "Zs"), min_codepoint=65),
    min_size=2,
    max_size=40,
).filter(lambda t: t.strip() != "")

_type_strategy = st.sampled_from(["article", "paper", "youtube", "note", "transcript"])

_tag_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N"), min_codepoint=65),
    min_size=1,
    max_size=15,
)

_tags_strategy = st.lists(_tag_strategy, min_size=1, max_size=4).map(lambda ts: ", ".join(ts))

_body_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "Zs", "P"), min_codepoint=32),
    min_size=10,
    max_size=300,
).filter(lambda b: b.strip() != "")


def _build_raw_md(title: str, file_type: str, tags: str, body: str) -> str:
    """Create a valid raw .md file with frontmatter and body."""
    return f"---\ntitle: {title}\ntype: {file_type}\ntags: {tags}\n---\n\n{body}\n"


REQUIRED_SECTIONS = [
    "원본 내용 요약",
    "생성할 wiki 페이지 목록",
    "frontmatter 템플릿",
    "causal callout 가이드",
    "index/log 갱신 지침",
]


# ── Property Test 3 ────────────────────────────────────────


@given(
    title=_title_strategy,
    file_type=_type_strategy,
    tags=_tags_strategy,
    body=_body_strategy,
)
@settings(max_examples=100)
def test_ingest_guide_contains_all_required_sections(
    tmp_path_factory, title, file_type, tags, body
):
    """Property 3: ingest()가 반환하는 가이드에 5개 필수 섹션이 모두 포함되어야 한다.

    **Validates: Requirements 4.3**
    """
    vault = tmp_path_factory.mktemp("vault")

    # 1. Create wiki/ directory with minimal index.md
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )

    # 2. Create empty log.md (so the file is un-ingested)
    (wiki_dir / "log.md").write_text(
        "---\ntitle: 위키 로그\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# 위키 로그\n",
        encoding="utf-8",
    )

    # 3. Create a single raw file with generated content
    raw_dir = vault / "raw" / "articles"
    raw_dir.mkdir(parents=True)
    raw_file = raw_dir / "test-file.md"
    raw_file.write_text(
        _build_raw_md(title, file_type, tags, body),
        encoding="utf-8",
    )

    # 4. Set global state, call ingest(), verify sections
    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = vault / "wiki"
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest()

        # The result should NOT be the "no new files" message
        assert "인제스트할 새 파일이 없습니다" not in result, (
            f"Expected ingest guide but got 'no new files' message.\n"
            f"title={title!r}, type={file_type!r}, tags={tags!r}"
        )

        # 5. Verify all 5 required section headers are present
        for section in REQUIRED_SECTIONS:
            assert section in result, (
                f"Required section '{section}' not found in ingest guide.\n"
                f"title={title!r}, type={file_type!r}, tags={tags!r}\n"
                f"Guide output:\n{result[:500]}"
            )
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph
