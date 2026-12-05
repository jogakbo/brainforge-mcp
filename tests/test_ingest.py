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


# Feature: brainforge-phase2, Property 4: ingest CONTEXT.md 규칙 반영
# ──────────────────────────────────────────────────────────────────────
"""Property-based test: ingest() 가이드에 CONTEXT.md 인제스트 규칙이 포함되는지 검증한다.

**Validates: Requirements 4.4**

For any valid CONTEXT.md ingest rules section,
ingest() guide must include those rules.
"""

# ── Strategies for Property 4 ──────────────────────────────

# Generate a single ingest rule line like "- 규칙: 내용"
_rule_line_strategy = st.text(
    alphabet=st.characters(
        whitelist_categories=("L", "N", "Zs", "P"),
        min_codepoint=32,
    ),
    min_size=3,
    max_size=60,
).filter(lambda t: t.strip() != "" and "---" not in t and "##" not in t)

# Generate a block of 1-5 ingest rule lines
_ingest_rules_strategy = st.lists(
    _rule_line_strategy, min_size=1, max_size=5
).map(lambda lines: "\n".join(f"- {line.strip()}" for line in lines))


def _build_context_md_with_rules(ingest_rules: str) -> str:
    """Build a CONTEXT.md that contains the given ingest rules section."""
    return (
        "# 나의 세컨드 브레인 컨텍스트\n\n"
        "## 나는 누구인가\n"
        "- 이름: 테스트\n"
        "- 분야: AI\n\n"
        "## 위키 운영 규칙\n"
        "- 언어: 한국어\n\n"
        "## 인제스트 규칙\n"
        f"{ingest_rules}\n\n"
        "## 인과 관계 표기\n"
        "> [!causal] 인과 관계\n\n"
        "## 아웃풋 설정\n"
        "- 블로그 프레임워크: Jekyll\n"
    )


# ── Property Test 4 ────────────────────────────────────────


@given(ingest_rules=_ingest_rules_strategy)
@settings(max_examples=100)
def test_ingest_guide_includes_context_md_rules(tmp_path_factory, ingest_rules):
    """Property 4: ingest() 가이드에 CONTEXT.md 인제스트 규칙이 포함되어야 한다.

    **Validates: Requirements 4.4**
    """
    vault = tmp_path_factory.mktemp("vault")

    # 1. Create CONTEXT.md with generated ingest rules
    context_md = _build_context_md_with_rules(ingest_rules)
    (vault / "CONTEXT.md").write_text(context_md, encoding="utf-8")

    # 2. Create wiki/ directory with minimal index.md and empty log.md
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )
    (wiki_dir / "log.md").write_text(
        "---\ntitle: 위키 로그\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# 위키 로그\n",
        encoding="utf-8",
    )

    # 3. Create a single un-ingested raw file
    raw_dir = vault / "raw" / "articles"
    raw_dir.mkdir(parents=True)
    (raw_dir / "test-article.md").write_text(
        "---\ntitle: Test Article\ntype: article\ntags: test\n---\n\nSome test content.\n",
        encoding="utf-8",
    )

    # 4. Set global state, call ingest(), verify rules are included
    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = vault / "wiki"
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest()

        # Should not be "no new files"
        assert "인제스트할 새 파일이 없습니다" not in result, (
            "Expected ingest guide but got 'no new files' message."
        )

        # The guide must contain the "적용할 인제스트 규칙" section
        assert "적용할 인제스트 규칙" in result, (
            f"Guide missing '적용할 인제스트 규칙' section.\n"
            f"Guide output:\n{result[:500]}"
        )

        # Each generated rule line must appear in the guide
        for line in ingest_rules.splitlines():
            stripped = line.strip()
            if stripped:
                assert stripped in result, (
                    f"Ingest rule line not found in guide: {stripped!r}\n"
                    f"Full rules:\n{ingest_rules}\n"
                    f"Guide output:\n{result[:800]}"
                )
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph


# Feature: brainforge-phase2, Property 5: ingest 단일 파일 모드 격리
# ──────────────────────────────────────────────────────────────────────
"""Property-based test: ingest(file_path=P) 호출 시 가이드가 오직 파일 P만 포함하는지 검증한다.

**Validates: Requirements 4.6**

When multiple un-ingested files exist and ingest(file_path=P) is called,
the guide must contain ONLY file P.
"""


@st.composite
def _multiple_raw_with_target(draw):
    """Generate (raw_paths: list[str], target_path: str) where target ∈ raw_paths and len >= 2."""
    raw_paths = draw(
        st.lists(_raw_path_strategy, min_size=2, max_size=5, unique=True)
    )
    target = draw(st.sampled_from(raw_paths))
    return raw_paths, target


@given(data=_multiple_raw_with_target())
@settings(max_examples=100)
def test_ingest_single_file_mode_isolation(tmp_path_factory, data):
    """Property 5: 여러 미인제스트 파일이 있을 때 ingest(file_path=P)는 오직 P만 가이드에 포함해야 한다.

    **Validates: Requirements 4.6**
    """
    raw_paths, target_path = data

    vault = tmp_path_factory.mktemp("vault")

    # 1. Create wiki/ directory with minimal index.md and empty log.md
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )
    (wiki_dir / "log.md").write_text(
        "---\ntitle: 위키 로그\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# 위키 로그\n",
        encoding="utf-8",
    )

    # 2. Create ALL raw files (all un-ingested since log.md is empty)
    for raw_path in raw_paths:
        full = vault / raw_path
        full.parent.mkdir(parents=True, exist_ok=True)
        slug = Path(raw_path).stem
        full.write_text(_minimal_frontmatter(slug), encoding="utf-8")

    # 3. Set global state and call ingest(file_path=target_path)
    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = vault / "wiki"
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest(file_path=target_path)

        # 4. The guide MUST contain the target file as a section header
        assert f"## 📄 {target_path}" in result, (
            f"Target file '{target_path}' should appear as a guide section.\n"
            f"raw_paths={raw_paths}\n"
            f"Guide output:\n{result[:500]}"
        )

        # 5. Other files must NOT appear as guide section headers
        other_paths = [p for p in raw_paths if p != target_path]
        for other_path in other_paths:
            assert f"## 📄 {other_path}" not in result, (
                f"Non-target file '{other_path}' should NOT appear as a guide section "
                f"when ingest(file_path='{target_path}') is called.\n"
                f"raw_paths={raw_paths}\n"
                f"Guide output:\n{result[:500]}"
            )
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph


# ── Unit Tests: ingest 도구 ────────────────────────────────
# **Validates: Requirements 4.1, 4.5, 4.6, 4.7**


def test_ingest_raw_dir_not_found(tmp_path):
    """raw/ 디렉터리가 없으면 오류 메시지를 반환해야 한다.

    **Validates: Requirements 4.7**
    """
    vault = tmp_path / "vault"
    vault.mkdir()
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir()
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )

    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = wiki_dir
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest()

        assert "raw/ 디렉터리를 찾을 수 없습니다" in result
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph


def test_ingest_no_new_files(tmp_path):
    """모든 raw 파일이 이미 인제스트되었으면 '인제스트할 새 파일이 없습니다' 메시지를 반환해야 한다.

    **Validates: Requirements 4.5**
    """
    vault = tmp_path / "vault"
    vault.mkdir()

    # raw/ 파일 생성
    raw_dir = vault / "raw" / "articles"
    raw_dir.mkdir(parents=True)
    (raw_dir / "already-done.md").write_text(
        "---\ntitle: Already Done\ntype: article\ntags: test\n---\n\nContent.\n",
        encoding="utf-8",
    )

    # wiki/ + log.md에 해당 파일 기록
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )
    (wiki_dir / "log.md").write_text(
        "---\ntitle: 위키 로그\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# 위키 로그\n\n"
        "## [2025-01-01] ingest | already-done 인제스트\n\n"
        "- 원본: raw/articles/already-done.md\n"
        "- 생성: wiki/sources/already-done.md\n",
        encoding="utf-8",
    )

    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = wiki_dir
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest()

        assert "인제스트할 새 파일이 없습니다" in result
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph


def test_ingest_normal_guide_generation(tmp_path):
    """미인제스트 raw 파일 1개에 대해 구조화된 가이드를 생성해야 한다.

    **Validates: Requirements 4.1**
    """
    vault = tmp_path / "vault"
    vault.mkdir()

    # raw/ 파일 생성
    raw_dir = vault / "raw" / "articles"
    raw_dir.mkdir(parents=True)
    (raw_dir / "new-article.md").write_text(
        "---\ntitle: New Article\ntype: article\ntags: ai, ml\n---\n\n"
        "This is a new article about machine learning.\n",
        encoding="utf-8",
    )

    # wiki/ + 빈 log.md
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )
    (wiki_dir / "log.md").write_text(
        "---\ntitle: 위키 로그\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# 위키 로그\n",
        encoding="utf-8",
    )

    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = wiki_dir
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest()

        # 가이드 헤더에 파일 경로 포함
        assert "raw/articles/new-article.md" in result
        # 5개 필수 섹션 포함 확인
        assert "원본 내용 요약" in result
        assert "생성할 wiki 페이지 목록" in result
        assert "frontmatter 템플릿" in result
        assert "causal callout 가이드" in result
        assert "index/log 갱신 지침" in result
        # "인제스트할 새 파일이 없습니다" 메시지가 아님
        assert "인제스트할 새 파일이 없습니다" not in result
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph


def test_ingest_single_file_mode(tmp_path):
    """file_path 인자로 특정 파일만 인제스트 가이드를 생성해야 한다.

    **Validates: Requirements 4.6**
    """
    vault = tmp_path / "vault"
    vault.mkdir()

    # 여러 raw/ 파일 생성
    raw_dir = vault / "raw" / "articles"
    raw_dir.mkdir(parents=True)
    (raw_dir / "file-a.md").write_text(
        "---\ntitle: File A\ntype: article\ntags: test\n---\n\nContent A.\n",
        encoding="utf-8",
    )
    (raw_dir / "file-b.md").write_text(
        "---\ntitle: File B\ntype: article\ntags: test\n---\n\nContent B.\n",
        encoding="utf-8",
    )

    # wiki/ + 빈 log.md
    wiki_dir = vault / "wiki"
    wiki_dir.mkdir(parents=True)
    (wiki_dir / "index.md").write_text(
        "---\ntitle: 위키 인덱스\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# Index\n",
        encoding="utf-8",
    )
    (wiki_dir / "log.md").write_text(
        "---\ntitle: 위키 로그\ncreated: 2025-01-01\nupdated: 2025-01-01\n---\n\n# 위키 로그\n",
        encoding="utf-8",
    )

    old_wiki = server._wiki_dir
    old_graph_path = server._graph_path
    old_graph = server._graph
    try:
        server._wiki_dir = wiki_dir
        server._graph_path = vault / "graph.json"
        server._graph = None

        result = ingest(file_path="raw/articles/file-a.md")

        # 타겟 파일은 가이드에 포함
        assert "## 📄 raw/articles/file-a.md" in result
        # 다른 파일은 가이드 섹션에 미포함
        assert "## 📄 raw/articles/file-b.md" not in result
    finally:
        server._wiki_dir = old_wiki
        server._graph_path = old_graph_path
        server._graph = old_graph
