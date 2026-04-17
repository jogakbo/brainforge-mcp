"""CONTEXT.md 파싱 유틸리티.

Vault 루트의 CONTEXT.md를 `## ` 헤더 기준으로 섹션 분리하여
딕셔너리로 반환한다. 파일이 없거나 섹션이 비어 있으면 기본값을 사용한다.
"""

from __future__ import annotations

import re
from pathlib import Path

# ── 섹션 헤더 → 딕셔너리 키 매핑 ──────────────────────────

_HEADER_KEY_MAP: dict[str, str] = {
    "나는 누구인가": "identity",
    "위키 운영 규칙": "wiki_rules",
    "인제스트 규칙": "ingest_rules",
    "인과 관계 표기": "causal_notation",
    "아웃풋 설정": "output_settings",
}

_SECTION_RE = re.compile(r"^## (.+)$", re.MULTILINE)

# ── 기본값 ─────────────────────────────────────────────────

_DEFAULT_INGEST_RULES: str = (
    "- 모든 wiki 페이지에 YAML frontmatter 포함 (title, created, updated, tags, sources)\n"
    "- 위키링크 [[페이지명]]으로 페이지 간 연결 유지"
)

_DEFAULT_OUTPUT_SETTINGS: str = ""


# ── ContextParser ──────────────────────────────────────────


class ContextParser:
    """CONTEXT.md 파싱 유틸리티."""

    def __init__(self, vault_root: Path) -> None:
        self.vault_root = vault_root
        self.context_path = vault_root / "CONTEXT.md"

    def exists(self) -> bool:
        """CONTEXT.md 존재 여부."""
        return self.context_path.exists()

    def parse(self) -> dict[str, str]:
        """CONTEXT.md를 섹션별로 파싱하여 반환.

        Returns:
            {"identity": "...", "wiki_rules": "...", "ingest_rules": "...",
             "causal_notation": "...", "output_settings": "..."}
        """
        result: dict[str, str] = {key: "" for key in _HEADER_KEY_MAP.values()}

        if not self.exists():
            return result

        try:
            text = self.context_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return result

        # 섹션 경계를 찾아 (header_text, start_pos) 쌍 수집
        matches = list(_SECTION_RE.finditer(text))

        for i, match in enumerate(matches):
            header_text = match.group(1).strip()
            key = _HEADER_KEY_MAP.get(header_text)
            if key is None:
                continue

            body_start = match.end()
            body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            body = text[body_start:body_end].strip()
            result[key] = body

        return result

    def get_ingest_rules(self) -> str:
        """인제스트 규칙 섹션 반환. 없으면 기본값."""
        sections = self.parse()
        value = sections.get("ingest_rules", "").strip()
        return value if value else _DEFAULT_INGEST_RULES

    def get_output_settings(self) -> str:
        """아웃풋 설정 섹션 반환. 없으면 기본값."""
        sections = self.parse()
        value = sections.get("output_settings", "").strip()
        return value if value else _DEFAULT_OUTPUT_SETTINGS
