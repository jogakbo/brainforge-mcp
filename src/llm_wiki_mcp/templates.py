"""템플릿 상수 모듈.

CONTEXT.md 템플릿과 Obsidian Web Clipper JSON 템플릿을 정의한다.
server.py의 가독성을 위해 긴 문자열/딕셔너리 상수를 분리.
"""

# ── CONTEXT.md 템플릿 ──────────────────────────────────────

CONTEXT_MD: str = """\
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: {이름}
- 분야: {관심 분야}
- 목표: {이 위키로 달성하고 싶은 것}

## 위키 운영 규칙
- 언어: 한국어 (기술 용어는 영어 병기)
- 톤: 간결하고 핵심 중심
- 핵심 우선: Kernel(핵심)을 먼저, 세부사항은 그 다음

## 인제스트 규칙
- 모든 wiki 페이지에 YAML frontmatter 포함 (title, created, updated, tags, sources)
- 위키링크 [[페이지명]]으로 페이지 간 연결 유지
- 새 정보가 기존 내용과 모순되면 `> [!warning] 모순 발견`으로 표기
- 인과 관계는 `> [!causal]` callout으로 명시

## 인과 관계 표기
> [!causal] 인과 관계
> [[원인]] →(관계 동사)→ [[결과]]
> 신뢰도: 높음|중간|낮음 | 출처: [[소스 페이지]]

허용 관계 유형:
- →(가능하게 함)→, →(성능 향상)→, →(성능 저하)→
- →(기반이 됨)→, →(발전시킴)→, →(대체함)→
- →(포함함)→, →(적용됨)→

## 아웃풋 설정
- 블로그 프레임워크: Jekyll / Hugo / 없음
- 블로그 URL: {GitHub Pages URL 등}
- 포스트 카테고리: 공부, 포트폴리오, 개인
"""

# ── Obsidian Web Clipper 템플릿 ────────────────────────────

_NOTE_CONTENT_FORMAT: str = (
    "## 핵심 요약\n\n"
    "> 클리핑 후 직접 작성하거나 비워두세요.\n\n"
    "---\n\n"
    "## 원문\n\n"
    "{{content}}"
)

_NOTE_NAME_FORMAT: str = '{{date|date:"YYYY-MM-DD"}}_{{title|slice:0,80}}'

_BASE_PROPERTIES: list[dict[str, str]] = [
    {"name": "title", "value": "{{title}}", "type": "text"},
    {"name": "source", "value": "{{url}}", "type": "text"},
    {"name": "created", "value": "{{date}}", "type": "date"},
]


ARTICLE_CLIPPER: dict = {
    "schemaVersion": "0.1.0",
    "name": "Article",
    "behavior": "create",
    "noteContentFormat": _NOTE_CONTENT_FORMAT,
    "properties": [
        *_BASE_PROPERTIES,
        {"name": "type", "value": "article", "type": "text"},
        {"name": "tags", "value": "clippings", "type": "multitext"},
        {"name": "status", "value": "inbox", "type": "text"},
    ],
    "noteNameFormat": _NOTE_NAME_FORMAT,
    "path": "raw/articles",
}

RESEARCH_CLIPPER: dict = {
    "schemaVersion": "0.1.0",
    "name": "Research Paper",
    "behavior": "create",
    "noteContentFormat": _NOTE_CONTENT_FORMAT,
    "properties": [
        *_BASE_PROPERTIES,
        {"name": "type", "value": "paper", "type": "text"},
        {"name": "tags", "value": "clippings", "type": "multitext"},
        {"name": "status", "value": "inbox", "type": "text"},
        {"name": "authors", "value": "", "type": "text"},
    ],
    "noteNameFormat": _NOTE_NAME_FORMAT,
    "path": "raw/papers",
}

YOUTUBE_CLIPPER: dict = {
    "schemaVersion": "0.1.0",
    "name": "YouTube",
    "behavior": "create",
    "noteContentFormat": _NOTE_CONTENT_FORMAT,
    "properties": [
        *_BASE_PROPERTIES,
        {"name": "type", "value": "youtube", "type": "text"},
        {"name": "tags", "value": "clippings", "type": "multitext"},
        {"name": "status", "value": "inbox", "type": "text"},
        {"name": "channel", "value": "", "type": "text"},
    ],
    "noteNameFormat": _NOTE_NAME_FORMAT,
    "path": "raw/transcripts",
}
