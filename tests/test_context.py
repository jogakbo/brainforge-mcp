"""ContextParser 단위 테스트.

**Validates: Requirements 1.2, 4.4**

CONTEXT.md 파싱, 섹션 누락 처리, 파일 미존재 처리, 기본값 반환 등을 검증한다.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from llm_wiki_mcp.context import ContextParser


# ── 테스트용 CONTEXT.md 전체 템플릿 ────────────────────────

FULL_CONTEXT_MD = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: 테스트
- 분야: AI
- 목표: 테스트

## 위키 운영 규칙
- 언어: 한국어

## 인제스트 규칙
- 모든 wiki 페이지에 YAML frontmatter 포함

## 인과 관계 표기
> [!causal] 인과 관계

## 아웃풋 설정
- 블로그 프레임워크: Jekyll
"""

# ── Fixtures ───────────────────────────────────────────────


@pytest.fixture()
def vault_with_context(tmp_path: Path) -> Path:
    """모든 섹션이 포함된 CONTEXT.md가 있는 Vault."""
    (tmp_path / "CONTEXT.md").write_text(FULL_CONTEXT_MD, encoding="utf-8")
    return tmp_path


@pytest.fixture()
def empty_vault(tmp_path: Path) -> Path:
    """CONTEXT.md가 없는 빈 Vault."""
    return tmp_path


# ── exists() 테스트 ────────────────────────────────────────


class TestExists:
    """exists()가 CONTEXT.md 존재 여부를 올바르게 반환하는지 검증."""

    def test_returns_true_when_file_exists(self, vault_with_context: Path):
        parser = ContextParser(vault_with_context)
        assert parser.exists() is True

    def test_returns_false_when_file_missing(self, empty_vault: Path):
        parser = ContextParser(empty_vault)
        assert parser.exists() is False


# ── parse() — 정상 파싱 ────────────────────────────────────


class TestParseFullContext:
    """모든 5개 섹션이 있는 CONTEXT.md 파싱 검증."""

    def test_returns_all_five_keys(self, vault_with_context: Path):
        result = ContextParser(vault_with_context).parse()
        expected_keys = {"identity", "wiki_rules", "ingest_rules", "causal_notation", "output_settings"}
        assert set(result.keys()) == expected_keys

    def test_identity_section_parsed(self, vault_with_context: Path):
        result = ContextParser(vault_with_context).parse()
        assert "이름: 테스트" in result["identity"]
        assert "분야: AI" in result["identity"]

    def test_wiki_rules_section_parsed(self, vault_with_context: Path):
        result = ContextParser(vault_with_context).parse()
        assert "언어: 한국어" in result["wiki_rules"]

    def test_ingest_rules_section_parsed(self, vault_with_context: Path):
        result = ContextParser(vault_with_context).parse()
        assert "YAML frontmatter" in result["ingest_rules"]

    def test_causal_notation_section_parsed(self, vault_with_context: Path):
        result = ContextParser(vault_with_context).parse()
        assert "[!causal]" in result["causal_notation"]

    def test_output_settings_section_parsed(self, vault_with_context: Path):
        result = ContextParser(vault_with_context).parse()
        assert "Jekyll" in result["output_settings"]


# ── parse() — 섹션 누락 처리 ──────────────────────────────


class TestParseMissingSections:
    """일부 섹션이 누락된 CONTEXT.md 파싱 검증."""

    def test_missing_output_settings(self, tmp_path: Path):
        """아웃풋 설정 섹션이 없으면 빈 문자열."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: 테스트

## 인제스트 규칙
- YAML frontmatter 포함
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        result = ContextParser(tmp_path).parse()
        assert result["output_settings"] == ""
        assert "테스트" in result["identity"]
        assert "frontmatter" in result["ingest_rules"]

    def test_missing_ingest_rules(self, tmp_path: Path):
        """인제스트 규칙 섹션이 없으면 빈 문자열."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: 테스트

## 아웃풋 설정
- 블로그 프레임워크: Hugo
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        result = ContextParser(tmp_path).parse()
        assert result["ingest_rules"] == ""
        assert "Hugo" in result["output_settings"]

    def test_only_identity_section(self, tmp_path: Path):
        """나는 누구인가 섹션만 있는 경우."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: 홍길동
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        result = ContextParser(tmp_path).parse()
        assert "홍길동" in result["identity"]
        assert result["wiki_rules"] == ""
        assert result["ingest_rules"] == ""
        assert result["causal_notation"] == ""
        assert result["output_settings"] == ""


# ── parse() — 파일 미존재 ─────────────────────────────────


class TestParseFileNotExisting:
    """CONTEXT.md가 없을 때 빈 기본값 반환 검증."""

    def test_returns_empty_defaults(self, empty_vault: Path):
        result = ContextParser(empty_vault).parse()
        expected_keys = {"identity", "wiki_rules", "ingest_rules", "causal_notation", "output_settings"}
        assert set(result.keys()) == expected_keys
        for key in expected_keys:
            assert result[key] == ""


# ── get_ingest_rules() ─────────────────────────────────────


class TestGetIngestRules:
    """get_ingest_rules() 기본값 및 정상 반환 검증."""

    def test_returns_section_content_when_present(self, vault_with_context: Path):
        rules = ContextParser(vault_with_context).get_ingest_rules()
        assert "YAML frontmatter" in rules

    def test_returns_default_when_file_missing(self, empty_vault: Path):
        rules = ContextParser(empty_vault).get_ingest_rules()
        # 기본값에는 frontmatter 관련 내용이 포함됨
        assert "frontmatter" in rules
        assert "위키링크" in rules

    def test_returns_default_when_section_empty(self, tmp_path: Path):
        """인제스트 규칙 섹션이 비어있으면 기본값 반환."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 인제스트 규칙

## 아웃풋 설정
- 블로그: Jekyll
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        rules = ContextParser(tmp_path).get_ingest_rules()
        assert "frontmatter" in rules
        assert "위키링크" in rules

    def test_returns_default_when_section_missing(self, tmp_path: Path):
        """인제스트 규칙 섹션 자체가 없으면 기본값 반환."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: 테스트
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        rules = ContextParser(tmp_path).get_ingest_rules()
        assert "frontmatter" in rules


# ── get_output_settings() ──────────────────────────────────


class TestGetOutputSettings:
    """get_output_settings() 기본값 및 정상 반환 검증."""

    def test_returns_section_content_when_present(self, vault_with_context: Path):
        settings = ContextParser(vault_with_context).get_output_settings()
        assert "Jekyll" in settings

    def test_returns_default_when_file_missing(self, empty_vault: Path):
        settings = ContextParser(empty_vault).get_output_settings()
        # 기본값은 빈 문자열
        assert settings == ""

    def test_returns_default_when_section_empty(self, tmp_path: Path):
        """아웃풋 설정 섹션이 비어있으면 기본값(빈 문자열) 반환."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 아웃풋 설정

## 나는 누구인가
- 이름: 테스트
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        settings = ContextParser(tmp_path).get_output_settings()
        assert settings == ""

    def test_returns_default_when_section_missing(self, tmp_path: Path):
        """아웃풋 설정 섹션 자체가 없으면 기본값(빈 문자열) 반환."""
        content = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: 테스트
"""
        (tmp_path / "CONTEXT.md").write_text(content, encoding="utf-8")
        settings = ContextParser(tmp_path).get_output_settings()
        assert settings == ""
