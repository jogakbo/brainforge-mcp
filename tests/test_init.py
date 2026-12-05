# Feature: brainforge-phase2, Property 1: init 파일 보존
"""Property-based test: init_vault()이 기존 파일을 보존하는지 검증한다.

**Validates: Requirements 1.3, 2.6, 3.2**

For any existing files in a Vault (CONTEXT.md, .templates/*.json, wiki/*.md, etc.),
after running init_vault(), those files' contents must remain unchanged.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from llm_wiki_mcp.server import init_vault, INIT_STRUCTURE


# Strategy: generate arbitrary text content for pre-existing vault files.
# We use st.text() with a reasonable alphabet to avoid null bytes that could
# cause filesystem issues, and limit size for performance.
_file_content_strategy = st.text(
    alphabet=st.characters(
        whitelist_categories=("L", "N", "P", "Z", "S"),
        whitelist_characters="\n\t",
    ),
    min_size=1,
    max_size=500,
)

# The set of relative paths that init_vault() would create.
# We pick a representative subset covering all categories:
# CONTEXT.md, .templates/*.json, wiki/*.md, raw/**/.gitkeep, output/.gitkeep
_REPRESENTATIVE_FILES = [
    "CONTEXT.md",
    ".templates/article-clipper.json",
    ".templates/research-clipper.json",
    ".templates/youtube-clipper.json",
    "wiki/index.md",
    "wiki/log.md",
    "wiki/sources/.gitkeep",
    "wiki/concepts/.gitkeep",
    "wiki/entities/.gitkeep",
    "wiki/syntheses/.gitkeep",
    "raw/papers/.gitkeep",
    "raw/articles/.gitkeep",
    "output/.gitkeep",
]


@given(
    contents=st.fixed_dictionaries(
        {rel: _file_content_strategy for rel in _REPRESENTATIVE_FILES}
    )
)
@settings(max_examples=100)
def test_init_vault_preserves_existing_files(tmp_path_factory, contents: dict[str, str]):
    """Property 1: init_vault()은 이미 존재하는 파일의 내용을 변경하지 않아야 한다.

    **Validates: Requirements 1.3, 2.6, 3.2**
    """
    vault = tmp_path_factory.mktemp("vault")

    # 1. Write pre-existing files with random content
    for rel_path, content in contents.items():
        full = vault / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")

    # 2. Run init_vault() on the vault that already has files
    init_vault(str(vault))

    # 3. Assert every pre-existing file still has its original content
    for rel_path, original_content in contents.items():
        full = vault / rel_path
        assert full.exists(), f"File was deleted: {rel_path}"
        actual = full.read_text(encoding="utf-8")
        assert actual == original_content, (
            f"File was modified: {rel_path}\n"
            f"Expected (len={len(original_content)}): {original_content[:100]!r}...\n"
            f"Actual   (len={len(actual)}): {actual[:100]!r}..."
        )


# ── Unit Tests: init 확장 ──────────────────────────────────
# **Validates: Requirements 1.1, 1.3, 2.1, 2.5, 2.6, 3.1, 3.2**


class TestInitVaultCreatesFiles:
    """빈 디렉터리에서 init_vault() 실행 시 CONTEXT.md 및 .templates/*.json 생성 확인."""

    def test_creates_context_md(self, tmp_path):
        init_vault(str(tmp_path))
        assert (tmp_path / "CONTEXT.md").exists()

    def test_creates_article_clipper(self, tmp_path):
        init_vault(str(tmp_path))
        assert (tmp_path / ".templates" / "article-clipper.json").exists()

    def test_creates_research_clipper(self, tmp_path):
        init_vault(str(tmp_path))
        assert (tmp_path / ".templates" / "research-clipper.json").exists()

    def test_creates_youtube_clipper(self, tmp_path):
        init_vault(str(tmp_path))
        assert (tmp_path / ".templates" / "youtube-clipper.json").exists()


class TestInitVaultPreservesExisting:
    """이미 존재하는 파일이 덮어쓰이지 않는지 확인 (deterministic)."""

    def test_existing_context_md_not_overwritten(self, tmp_path):
        ctx = tmp_path / "CONTEXT.md"
        ctx.write_text("my custom context", encoding="utf-8")
        init_vault(str(tmp_path))
        assert ctx.read_text(encoding="utf-8") == "my custom context"

    def test_existing_clipper_json_not_overwritten(self, tmp_path):
        tpl_dir = tmp_path / ".templates"
        tpl_dir.mkdir(parents=True)
        clipper = tpl_dir / "article-clipper.json"
        clipper.write_text('{"custom": true}', encoding="utf-8")
        init_vault(str(tmp_path))
        assert clipper.read_text(encoding="utf-8") == '{"custom": true}'


class TestClipperJsonValidity:
    """생성된 클리퍼 JSON이 유효한 JSON이고 schemaVersion "0.1.0"인지 확인."""

    @pytest.fixture()
    def vault(self, tmp_path):
        init_vault(str(tmp_path))
        return tmp_path

    @pytest.mark.parametrize("filename", [
        "article-clipper.json",
        "research-clipper.json",
        "youtube-clipper.json",
    ])
    def test_clipper_is_valid_json_with_schema_version(self, vault, filename):
        path = vault / ".templates" / filename
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["schemaVersion"] == "0.1.0"


class TestContextMdSections:
    """CONTEXT.md에 기대하는 섹션 헤더가 모두 포함되어 있는지 확인."""

    EXPECTED_SECTIONS = [
        "나는 누구인가",
        "위키 운영 규칙",
        "인제스트 규칙",
        "인과 관계 표기",
        "아웃풋 설정",
    ]

    def test_context_md_contains_all_sections(self, tmp_path):
        init_vault(str(tmp_path))
        content = (tmp_path / "CONTEXT.md").read_text(encoding="utf-8")
        for section in self.EXPECTED_SECTIONS:
            assert f"## {section}" in content, f"Missing section: {section}"
