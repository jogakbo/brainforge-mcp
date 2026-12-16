"""줄 단위 출처 종류(line kind) — 2026-12-10, research/truthful-core-design-20261210.md §3-4.

문서 단위 `source_kind` 만으로는 "논문 문서 안에 섞인 커뮤니티 수치"를 못 가린다
(예: PocketRL 논문 문서의 '게시글 제목은 7.3시간'). 그래서 줄마다 종류를 계산한다.

표시 규칙(SCHEMA.md 「줄 단위 출처 표시」):
  - 줄 끝 꼬리표  `〔kind:community〕`  또는  `〔kind:community 아카라이브 게시글 제목〕`
    (종류 뒤 빈칸 하나 + 80자 이내 짧은 메모). 꼬리표는 **줄 맨 끝**에만 둔다.
    표의 행은 마지막 칸 안, 닫는 `|` 바로 앞에 둔다(`| … | AICrier 〔kind:news〕 |`).
  - 소제목 줄 끝에 달면 그 구역 전체(같거나 더 높은 단계의 다음 소제목 전까지)에 적용.
  - 한 줄에 두 종류가 섞이면 줄을 나눈다(하위 글머리로). 꼬리표는 줄 전체의 종류다.

줄의 종류를 정하는 순서(위가 이긴다):
  1. 그 줄의 꼬리표                     kind_from="line"
  2. 감싸는 소제목의 꼬리표(가장 가까운 것) kind_from="section"
  3. frontmatter sources 항목 안의 줄 → 그 출처 하나의 종류  kind_from="source"
  4. 문서 종류(source_kind.classify)     kind_from="doc"
  5. 못 정함(개념·비교 문서 등)          kind="", kind_from="none"

검색·검증기(studio kb_api, bridge/truth_verify)는 `line_kinds()` 를 부른다.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

try:                                    # 위키 scripts/ 안에서 돌 때
    import source_kind
except ImportError:                     # 스튜디오(kb_api)가 파일로 불러올 때 — sys.path 를 더럽히지 않는다
    _spec = importlib.util.spec_from_file_location(
        "kb_source_kind", Path(__file__).resolve().with_name("source_kind.py"))
    source_kind = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(source_kind)

KINDS = source_kind.KINDS
TAG_RE = re.compile(r"\s*〔kind:([a-z]+)(?:\s+([^〕]{1,80}))?〕\s*(\|?)\s*$")
ANY_TAG_RE = re.compile(r"〔kind:[^〕]*〕")
HEAD_RE = re.compile(r"^(#{1,6})\s")
FENCE_RE = re.compile(r"^\s*(```|~~~)")

# 꼬리표 없이 논문·코드·공식 문서 안에 남은 섞인 수치를 찾는 단서(lint 경고용, 추정).
CUES = {
    "community": ("게시글", "게시물", "아카라이브", "레딧 글", "reddit 글", "댓글에서", "댓글:",
                  "커뮤니티 실측", "커뮤니티 주장", "GeekNews", "긱뉴스", "작성자 실측",
                  "사용자 실측"),
    "news": ("2차 기사", "2차 보도", "기사 기준", "보도는", "보도 기준"),
    "media": ("쇼츠 설명", "쇼츠는 이", "영상에서", "영상의 소개", "유튜브 설명"),
}
# 날짜·이슈 번호·arXiv 번호는 '수치'로 보지 않는다.
_NOT_NUM = re.compile(r"\d{4}-\d{2}(?:-\d{2})?|#\d+|\d{4}\.\d{4,5}|https?://\S+|`[^`]*`")
_NUM = re.compile(r"\d")
_AUTO_A, _AUTO_B = "<!-- auto:links", "<!-- /auto:links"


def strip_tag(line: str) -> str:
    return TAG_RE.sub(lambda m: " |" if m.group(3) else "", line)


def parse_tag(line: str) -> tuple[str, str] | None:
    """줄 끝 꼬리표 → (종류, 메모). 없으면 None. 종류 검사는 하지 않는다(lint 몫)."""
    m = TAG_RE.search(line)
    return (m.group(1), (m.group(2) or "").strip()) if m else None


def _fm_end(lines: list[str]) -> int:
    """frontmatter 닫는 줄의 다음 줄 번호(0부터). 없으면 0."""
    if lines and lines[0].strip() == "---":
        for i, x in enumerate(lines[1:], 1):
            if x.strip() == "---":
                return i + 1
    return 0


def _source_line_kinds(lines: list[str], end: int, fm: dict) -> dict[int, str]:
    """frontmatter `sources:` 의 k 번째 항목 줄들 → 그 출처 하나로 계산한 종류."""
    raw = fm.get("sources") if isinstance(fm, dict) else None
    if not isinstance(raw, list):
        return {}
    start = next((i for i in range(1, end) if lines[i].startswith("sources:")), None)
    if start is None:
        return {}
    block = []
    for i in range(start + 1, end - 1):
        if lines[i] and not lines[i][0].isspace() and not lines[i].startswith("-"):
            break
        block.append(i)
    items = [i for i in block if re.match(r"^\s*- ", lines[i])]
    if not items:
        return {}
    indent = min(len(lines[i]) - len(lines[i].lstrip()) for i in items)
    items = [i for i in items if len(lines[i]) - len(lines[i].lstrip()) == indent]
    out: dict[int, str] = {}
    for k, a in enumerate(items):
        if k >= len(raw):
            break
        b = items[k + 1] if k + 1 < len(items) else (block[-1] + 1)
        sk, _ = source_kind.classify({"sources": [raw[k]]})
        if sk:
            for i in range(a, b):
                out[i] = sk
    return out


def doc_kind(fm: dict, path: str = "") -> str:
    """문서 종류. 개념·비교·개체 문서는 '' (여러 출처를 묶은 글이다 — 섞인 줄은 꼬리표로 밝힌다).
    raw/ 원문: papers=paper, transcripts=media, 그 밖은 source_url 도메인으로."""
    rel = (path or "").replace("\\", "/")
    if rel.startswith("raw/papers/"):
        return "paper"
    if rel.startswith("raw/transcripts/"):
        return "media"
    if not isinstance(fm, dict):
        return ""
    if rel.startswith("raw/"):
        k, _ = source_kind.classify({"url": fm.get("source_url") or ""})
        return k or ""
    if rel and not rel.startswith("references/"):
        return ""
    k, _ = source_kind.classify(fm)
    return k or ""


def line_kinds(text: str, path: str = "", fm: dict | None = None) -> list[dict]:
    """줄마다 {kind, kind_from, note}. 목록 순서 = 줄 순서(0부터, 줄 번호는 +1)."""
    lines = text.splitlines()
    end = _fm_end(lines)
    if fm is None:
        fm = {}
        if end:
            try:
                import yaml
                fm = yaml.safe_load("\n".join(lines[1:end - 1])) or {}
            except Exception:  # noqa: BLE001 — 머리말이 깨져도 본문 꼬리표는 읽는다
                fm = {}
    base = doc_kind(fm, path)
    src = _source_line_kinds(lines, end, fm) if end else {}
    out: list[dict] = []
    sect: list[tuple[int, str, str]] = []          # (단계, 종류, 메모)
    fenced = False
    for i, line in enumerate(lines):
        if i < end:
            k = src.get(i) or base
            out.append({"kind": k, "kind_from": "source" if i in src else ("doc" if k else "none"),
                        "note": ""})
            continue
        if FENCE_RE.match(line):
            fenced = not fenced
        tag = None if fenced else parse_tag(line)
        if tag and tag[0] not in KINDS:      # 잘못된 종류는 없는 셈 친다(lint 가 오류로 잡는다)
            tag = None
        h = None if fenced else HEAD_RE.match(line)
        if h:
            lvl = len(h.group(1))
            sect = [s for s in sect if s[0] < lvl]
            if tag:
                sect.append((lvl, tag[0], tag[1]))
        if tag:
            out.append({"kind": tag[0], "kind_from": "section" if h else "line", "note": tag[1]})
        elif sect:
            out.append({"kind": sect[-1][1], "kind_from": "section", "note": sect[-1][2]})
        else:
            out.append({"kind": base, "kind_from": "doc" if base else "none", "note": ""})
    return out


def check(text: str, path: str = "", fm: dict | None = None) -> tuple[list[str], list[str]]:
    """lint 용: (오류, 경고). 오류=꼬리표 형식, 경고=꼬리표 없는 섞인 수치로 보이는 줄."""
    errors: list[str] = []
    warns: list[str] = []
    lines = text.splitlines()
    end = _fm_end(lines)
    fenced = False
    for i in range(end, len(lines)):
        line = lines[i]
        if FENCE_RE.match(line):
            fenced = not fenced
            continue
        if fenced or "〔kind:" not in line:
            continue
        tags = ANY_TAG_RE.findall(line)
        t = parse_tag(line)
        if not t or len(tags) > 1:
            errors.append(f"L{i + 1} 줄 출처 꼬리표는 줄 맨 끝에 하나만 — `〔kind:종류〕` 또는 `〔kind:종류 메모〕`")
        elif t[0] not in KINDS:
            errors.append(f"L{i + 1} 줄 출처 종류 '{t[0]}' 는 {'|'.join(KINDS)} 가 아님")
    base = doc_kind(fm if fm is not None else {}, path) if fm is not None else ""
    if base:
        kinds = line_kinds(text, path, fm)
        auto = False
        for i in range(end, len(lines)):
            if lines[i].startswith(_AUTO_A):
                auto = True
            elif lines[i].startswith(_AUTO_B):
                auto = False
            # 「확인 범위」 줄은 문서 전체의 출처를 밝히는 메타 줄이다 — 경고하지 않는다.
            if auto or kinds[i]["kind"] != base or "확인 범위" in lines[i]:
                continue
            if not _NUM.search(_NOT_NUM.sub("", strip_tag(lines[i]))):
                continue
            low = lines[i].lower()
            hit = next((c for k, ws in CUES.items() if k != base for c in ws if c.lower() in low), None)
            if hit:
                warns.append(f"L{i + 1} '{hit}' 가 든 수치 줄이 문서 종류({base})로 읽힘 — "
                             f"다른 출처면 줄 끝에 〔kind:…〕, 아니면 무시")
    return errors, warns
