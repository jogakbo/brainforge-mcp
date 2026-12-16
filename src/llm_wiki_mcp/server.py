"""brainforge-mcp MCP 서버 — 지식 그래프 기반 위키 탐색 도구."""

from __future__ import annotations

import argparse
import json
import re
import sys
from builtins import range as builtins_range
from collections import deque
from pathlib import Path

from llm_wiki_mcp.templates import (
    CONTEXT_MD,
    ARTICLE_CLIPPER,
    RESEARCH_CLIPPER,
    YOUTUBE_CLIPPER,
)

from fastmcp import FastMCP

import sys as _sys
from pathlib import Path as _Path
# 패키지 미설치 시 src/ 경로를 sys.path에 추가
_src = str(_Path(__file__).resolve().parent.parent)
if _src not in _sys.path:
    _sys.path.insert(0, _src)

try:
    from . import __version__
    from .graph import WikiGraph, parse_frontmatter
    from .context import ContextParser
except ImportError:
    from llm_wiki_mcp import __version__
    from llm_wiki_mcp.graph import WikiGraph, parse_frontmatter
    from llm_wiki_mcp.context import ContextParser

# ── 전역 상태 ──────────────────────────────────────────────

_graph: WikiGraph | None = None
_wiki_dir: Path | None = None
_graph_path: Path | None = None

mcp = FastMCP(name="brainforge", version=__version__)


_graph_sig: tuple[int, float] | None = None


def _wiki_sig() -> tuple[int, float]:
    """(페이지 수, 가장 최근 수정 시각). 위키가 바뀌었는지 보는 값."""
    files = list(Path(_wiki_dir).rglob("*.md"))
    return len(files), max((f.stat().st_mtime for f in files), default=0.0)


def _get_graph() -> WikiGraph:
    """그래프를 돌려준다. 위키가 바뀌었으면 메모리에서 다시 만든다(0.2).

    graph.json 은 `rebuild_graph` 만 쓴다. 다른 도구는 읽기 전용이다.
    저장된 graph.json 이 위키보다 오래됐으면 쓰지 않고 새로 만든다.
    """
    global _graph, _graph_sig
    sig = _wiki_sig()
    if _graph is None or sig != _graph_sig:
        _graph = WikiGraph(_wiki_dir)
        if (_graph_sig is None and _graph_path and _graph_path.exists()
                and _graph_path.stat().st_mtime >= sig[1]):
            _graph.load(_graph_path)
        else:
            _graph.build()
        _graph_sig = sig
    return _graph


def _percentile_rank(value: int, all_values: list[int]) -> int:
    if not all_values:
        return 0
    count_below = sum(1 for v in all_values if v < value)
    return round(count_below / len(all_values) * 100)


def _relation_meaning(relation: str) -> str:
    meanings = {
        "가능하게 함": "존재/작동을 가능하게 하는 핵심 기반",
        "성능 향상": "성능을 높이는 보강 요인",
        "성능 저하": "성능을 낮추는 제약 요인",
        "기반이 됨": "이론적/기술적 토대",
        "발전시킴": "확장·발전의 원동력",
        "대체함": "기존 방식을 대체하는 새로운 접근",
        "포함함": "상위 개념으로서 포함하는 관계",
        "적용됨": "실제 적용되는 대상",
    }
    return meanings.get(relation, f"'{relation}' 관계")


# ── 도구: explain_node ─────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def explain_node(query: str) -> str:
    """노드의 상세 정보와 연결 관계를 조회한다.
    노드 이름이나 ID의 일부를 입력하면 해당 노드의 카테고리, 파일 경로,
    태그, 나가는/들어오는 엣지 목록을 반환한다.

    Args:
        query: 검색할 노드 이름 또는 ID (부분 매칭 지원)
    """
    g = _get_graph()
    nid = g.resolve(query)
    if not nid:
        return f"노드를 찾을 수 없습니다: {query}"

    node = g.nodes[nid]
    degree = g.degree_map()
    all_degrees = list(degree.values())
    node_degree = degree.get(nid, 0)
    pct = _percentile_rank(node_degree, all_degrees)

    outgoing = [l for l in g.links if l["source"] == nid]
    incoming = [l for l in g.links if l["target"] == nid]
    causal_out = [l for l in outgoing if l["type"] == "causal"]
    causal_in = [l for l in incoming if l["type"] == "causal"]

    cat_dist: dict[str, int] = {}
    for l in outgoing + incoming:
        other = l["target"] if l["source"] == nid else l["source"]
        cat = g.nodes.get(other, {}).get("category", "unresolved")
        cat_dist[cat] = cat_dist.get(cat, 0) + 1
    top_cat = sorted(cat_dist.items(), key=lambda x: x[1], reverse=True)

    if node_degree == 0:
        role = "고립 노드 — 다른 개념과 연결이 없음"
    elif pct >= 80:
        role = f"핵심 허브 — 연결도 상위 {100 - pct}%, 위키의 중심 개념"
    elif pct >= 50:
        role = f"중간 연결자 — 연결도 상위 {100 - pct}%, 여러 개념을 잇는 역할"
    else:
        role = f"말단 노드 — 연결도 하위 {100 - pct}%, 특정 소스에 종속"

    if causal_out and causal_in:
        causal_role = f"매개자 — 원인 역할 {len(causal_out)}개, 결과 역할 {len(causal_in)}개"
    elif causal_out:
        causal_role = f"기반 기술 — 다른 {len(causal_out)}개 개념을 가능하게 함"
    elif causal_in:
        causal_role = f"파생 결과 — {len(causal_in)}개 개념으로부터 영향받음"
    else:
        causal_role = "인과 관계 미등록 — 인과 callout 추가 권장"

    lines = [
        f"## {node['label']}",
        f"카테고리: {node.get('category', '')} | 태그: {node.get('tags', '')}",
        f"파일: {node.get('file', 'N/A')}",
        "", "### 위치 분석",
        f"- 연결도: {node_degree} (상위 {100 - pct}%) → {role}",
        f"- 인과 역할: {causal_role}",
    ]
    if top_cat:
        lines.append(f"- 최다 연결 카테고리: {', '.join(f'{c}({n})' for c, n in top_cat[:3])}")

    if causal_out or causal_in:
        lines.append("\n### 인과 요약")
        for l in causal_out:
            tgt = g.nodes.get(l["target"], {}).get("label", l["target"])
            lines.append(f"- {node['label']} →({l.get('relation', '?')})→ {tgt}")
        for l in causal_in:
            src = g.nodes.get(l["source"], {}).get("label", l["source"])
            lines.append(f"- {src} →({l.get('relation', '?')})→ {node['label']}")

    lines.append("\n### 연결 맥락")
    for cat_name in ["concepts", "sources", "entities", "syntheses", "unresolved"]:
        cat_links = []
        for l in outgoing + incoming:
            other = l["target"] if l["source"] == nid else l["source"]
            other_node = g.nodes.get(other, {})
            if other_node.get("category", "unresolved") == cat_name:
                cat_links.append(other_node.get("label", other))
        if cat_links:
            unique = list(dict.fromkeys(cat_links))
            lines.append(f"- {cat_name}: {', '.join(unique[:8])}")

    suggestions = []
    unresolved_neighbors = [
        g.nodes.get(l["target"], {}).get("label", l["target"])
        for l in outgoing if g.nodes.get(l["target"], {}).get("category") == "unresolved"
    ]
    if unresolved_neighbors:
        suggestions.append(f"미해결 연결 {len(unresolved_neighbors)}개 → 페이지 생성 권장: {', '.join(unresolved_neighbors[:5])}")
    if not causal_out and not causal_in:
        suggestions.append("인과 관계 callout이 없음 → 관련 소스에서 인과 관계 추출 권장")
    if node_degree <= 2:
        suggestions.append("연결이 적음 → 관련 concepts/entities 페이지와 위키링크 추가 권장")
    if suggestions:
        lines.append("\n### 성장 제안")
        for s in suggestions:
            lines.append(f"- {s}")

    return "\n".join(lines)


# ── 도구: find_path ────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def find_path(start: str, end: str) -> str:
    """두 노드 사이의 최단 경로를 BFS로 탐색한다.

    Args:
        start: 시작 노드 이름 또는 ID
        end: 도착 노드 이름 또는 ID
    """
    g = _get_graph()
    start_id = g.resolve(start)
    end_id = g.resolve(end)
    if not start_id:
        return f"시작 노드를 찾을 수 없습니다: {start}"
    if not end_id:
        return f"도착 노드를 찾을 수 없습니다: {end}"
    if start_id == end_id:
        return f"동일한 노드입니다: {g.nodes.get(start_id, {}).get('label', start_id)}"

    adj: dict[str, list[dict]] = {}
    for l in g.links:
        adj.setdefault(l["source"], []).append(l)
        adj.setdefault(l["target"], []).append(
            {**l, "source": l["target"], "target": l["source"], "_reverse": True}
        )

    visited = {start_id}
    queue = deque([(start_id, [(start_id, None)])])
    while queue:
        current, path = queue.popleft()
        if current == end_id:
            sl = g.nodes.get(start_id, {}).get("label", start_id)
            el = g.nodes.get(end_id, {}).get("label", end_id)
            hops = len(path) - 1
            if hops == 1: strength = "직접 연결 — 강한 관계"
            elif hops == 2: strength = "1단계 매개 — 중간 개념을 통해 연결"
            elif hops <= 4: strength = f"{hops-1}단계 매개 — 간접적 관계"
            else: strength = f"{hops-1}단계 매개 — 매우 먼 관계"
            has_causal = any(e and e.get("type") == "causal" for _, e in path)
            lines = [f"## {sl} ↔ {el}", f"거리: {hops}홉 | {strength}"]
            if has_causal:
                lines.append("⚡ 경로에 인과 관계 포함 — 논리적 연결이 존재")
            lines.append("\n### 경로")
            for nid, edge in path:
                n = g.nodes.get(nid, {})
                label = n.get("label", nid)
                cat = n.get("category", "")
                if edge:
                    rel = edge.get("relation", edge["type"])
                    d = "←" if edge.get("_reverse") else "→"
                    icon = "🔗" if edge["type"] == "wikilink" else "⚡"
                    lines.append(f"  {d} {icon} [{rel}] {label} ({cat})")
                else:
                    lines.append(f"  ● {label} ({cat})")
            intermediates = [g.nodes.get(nid, {}).get("label", nid) for nid, _ in path[1:-1]]
            if intermediates:
                lines.append(f"\n### 매개 노드 해석")
                lines.append(f"- {sl}과 {el}은 {'→'.join(intermediates)}을(를) 통해 연결됨")
            return "\n".join(lines)
        for link in adj.get(current, []):
            neighbor = link["target"]
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, path + [(neighbor, link)]))

    sl = g.nodes.get(start_id, {}).get("label", start_id)
    el = g.nodes.get(end_id, {}).get("label", end_id)
    return f"## {sl} ↔ {el}\n경로 없음 — 두 개념이 현재 위키에서 연결되지 않음"


# ── 도구: causal_chain ─────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def causal_chain(query: str) -> str:
    """특정 노드와 관련된 모든 인과 관계를 조회한다.

    Args:
        query: 검색할 노드 이름 또는 ID
    """
    g = _get_graph()
    nid = g.resolve(query)
    if not nid:
        return f"노드를 찾을 수 없습니다: {query}"

    causal = [l for l in g.links if l["type"] == "causal"]
    upstream = [l for l in causal if l["target"] == nid]
    downstream = [l for l in causal if l["source"] == nid]
    label = g.nodes.get(nid, {}).get("label", nid)

    if not upstream and not downstream:
        return (f"## {label}의 인과 관계\n\n인과 관계가 등록되지 않음.\n"
                f"→ 관련 소스에서 `> [!causal]` callout 추가 권장")

    lines = [f"## {label}의 인과 네트워크\n"]
    if upstream:
        lines.append("### 상류 (이 개념을 가능하게 한 것)")
        for l in upstream:
            src = g.nodes.get(l["source"], {}).get("label", l["source"])
            rel = l.get("relation", "?")
            lines.append(f"- {src} →({rel})→ {label}")
            lines.append(f"  해석: {src}이(가) {label}의 {_relation_meaning(rel)}")
    else:
        lines.append("### 상류\n- 없음 → 기반 개념 추적으로 인과 체인 확장 가능")

    lines.append("")
    if downstream:
        lines.append("### 하류 (이 개념이 영향을 준 것)")
        for l in downstream:
            tgt = g.nodes.get(l["target"], {}).get("label", l["target"])
            rel = l.get("relation", "?")
            lines.append(f"- {label} →({rel})→ {tgt}")
            lines.append(f"  해석: {label}이(가) {tgt}의 {_relation_meaning(rel)}")
    else:
        lines.append("### 하류\n- 없음 → 후속 개념/기술 추적으로 확장 가능")

    total = len(upstream) + len(downstream)
    lines.append(f"\n### 인과 깊이: {total}단계")
    if total <= 2: lines.append("- 얕은 인과 체인 → 상류/하류 확장 권장")
    elif total <= 5: lines.append("- 적절한 인과 체인 → 핵심 논리 흐름 형성됨")
    else: lines.append("- 풍부한 인과 체인 → 논리 추론 가능")
    return "\n".join(lines)


# ── 도구: graph_summary ────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def graph_summary() -> str:
    """현재 위키 그래프의 전체 요약 통계를 반환한다."""
    g = _get_graph()
    degree = g.degree_map()
    categories: dict[str, int] = {}
    for n in g.nodes.values():
        cat = n.get("category", "unknown")
        categories[cat] = categories.get(cat, 0) + 1

    hubs = sorted(degree.items(), key=lambda x: x[1], reverse=True)[:5]
    unresolved = sorted(
        [(nid, degree.get(nid, 0)) for nid, n in g.nodes.items() if n.get("category") == "unresolved"],
        key=lambda x: x[1], reverse=True,
    )
    causal_count = sum(1 for l in g.links if l["type"] == "causal")
    total_nodes = len(g.nodes)
    total_edges = len(g.links)
    resolved = total_nodes - len(unresolved)
    density = round(total_edges / total_nodes, 2) if total_nodes else 0
    causal_ratio = round(causal_count / total_edges * 100, 1) if total_edges else 0
    unresolved_ratio = round(len(unresolved) / total_nodes * 100, 1) if total_nodes else 0

    if resolved < 20: scale = "초기 단계"
    elif resolved < 50: scale = "성장 단계"
    elif resolved < 100: scale = "확장 단계"
    else: scale = "성숙 단계"

    lines = [
        "## 위키 건강 리포트\n",
        f"### 규모: {scale}",
        f"- 실제 페이지: {resolved}개 (concepts {categories.get('concepts',0)}, sources {categories.get('sources',0)}, entities {categories.get('entities',0)}, syntheses {categories.get('syntheses',0)})",
        f"- 총 엣지: {total_edges} (밀도: {density} 엣지/노드)",
    ]
    if density >= 4.0: lines.append("  → 높은 밀도")
    elif density >= 2.5: lines.append("  → 양호한 밀도")
    else: lines.append("  → 낮은 밀도 — 위키링크 추가 권장")

    lines.append("\n### 강점")
    if hubs:
        hub_strs = [f"{g.nodes[nid].get('label', nid)}({deg})" for nid, deg in hubs[:3]]
        lines.append(f"- 허브: {', '.join(hub_strs)}")
    if causal_count:
        lines.append(f"- 인과 관계 {causal_count}개 존재")

    lines.append("\n### 약점")
    if unresolved_ratio > 25:
        lines.append(f"- 미해결 노드 {len(unresolved)}개 ({unresolved_ratio}%)")
    if causal_ratio < 5:
        lines.append(f"- 인과 비율 {causal_ratio}% — callout 추가 권장")
    if not categories.get("syntheses"):
        lines.append("- syntheses/ 0개 — 질의 결과 저장 시작 권장")

    lines.append("\n### 다음 행동")
    if unresolved:
        lines.append(f"1. 미해결 페이지 생성: {', '.join(f'{nid}({d})' for nid,d in unresolved[:5])}")
    return "\n".join(lines)


# ── 도구: rebuild_graph ────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False})
def rebuild_graph() -> str:
    """위키 마크다운을 파싱하여 그래프를 재빌드한다."""
    global _graph, _graph_sig
    _graph = WikiGraph(_wiki_dir)
    _graph.build()
    _graph_sig = _wiki_sig()
    if _graph_path:
        meta = _graph.save(_graph_path)
        return (f"그래프 재빌드 완료: {meta['total_nodes']}노드, "
                f"{meta['total_edges']}엣지 (위키링크 {meta['wikilink_edges']}, "
                f"인과 {meta['causal_edges']})")
    return "그래프 재빌드 완료 (메모리만, 파일 저장 안 함)"


# ── 상수: ingest 로그 파싱 ─────────────────────────────────

LOG_PATH_RE = re.compile(r"(raw/\S+\.md)")

# ── 키워드 추출 유틸리티 ───────────────────────────────────

STOPWORDS_KO: set[str] = {
    "은", "는", "이", "가", "을", "를", "의", "에", "에서",
    "로", "으로", "와", "과", "도", "만", "까지", "부터",
    "에게", "한테", "께",
}

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)

# 불용어를 토큰 끝에서 제거하기 위한 패턴 (긴 것부터 매칭)
_STOPWORD_SUFFIX_RE = re.compile(
    r"(" + "|".join(sorted(STOPWORDS_KO, key=len, reverse=True)) + r")$"
)


def extract_keywords(text: str) -> list[str]:
    """텍스트에서 키워드를 추출한다.

    간단한 토큰화(공백+구두점 분리) 후 한국어 불용어를 제거하고
    영어 단어는 소문자로 변환한다. 외부 NLP 라이브러리 의존 없음.

    Args:
        text: 키워드를 추출할 원본 텍스트

    Returns:
        중복 제거된 키워드 리스트
    """
    # 구두점을 공백으로 치환하여 토큰 분리
    cleaned = _PUNCT_RE.sub(" ", text)
    tokens = cleaned.split()

    seen: set[str] = set()
    keywords: list[str] = []
    for token in tokens:
        # 토큰 끝에 붙은 한국어 불용어(조사) 제거
        stripped = _STOPWORD_SUFFIX_RE.sub("", token)
        # 토큰 자체가 불용어이면 건너뜀
        if not stripped or token in STOPWORDS_KO:
            continue
        # 영어 단어는 소문자화
        normalized = stripped.lower() if stripped.isascii() else stripped
        if not normalized:
            continue
        if normalized not in seen:
            seen.add(normalized)
            keywords.append(normalized)
    return keywords


# ── 도구: ingest ───────────────────────────────────────────

@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def ingest(file_path: str | None = None) -> str:
    """raw/ 디렉터리의 미인제스트 파일을 탐지하고 위키 페이지 생성 가이드를 반환한다.

    Args:
        file_path: 특정 파일 경로 (None이면 전체 스캔)
    """
    vault_root = _wiki_dir.parent
    raw_dir = vault_root / "raw"

    if not raw_dir.exists():
        return "❌ raw/ 디렉터리를 찾을 수 없습니다. `init` 명령으로 볼트를 초기화하세요."

    # ── raw/ 파일 수집 ──
    if file_path is not None:
        target = vault_root / file_path
        if not target.exists():
            return f"❌ 파일을 찾을 수 없습니다: {file_path}"
        raw_files = [target]
    else:
        raw_files = sorted(raw_dir.rglob("*.md"))

    # ── log.md 파싱 → 이미 인제스트된 경로 집합 ──
    log_path = vault_root / "wiki" / "log.md"
    ingested: set[str] = set()
    if log_path.exists():
        try:
            log_text = log_path.read_text(encoding="utf-8")
            ingested = set(LOG_PATH_RE.findall(log_text))
        except (OSError, UnicodeDecodeError):
            pass

    # ── 미인제스트 파일 선별 (R \ L) ──
    new_files = []
    for f in raw_files:
        rel = str(f.relative_to(vault_root))
        # 경로 구분자 통일 (Windows 호환)
        rel = rel.replace("\\", "/")
        if rel not in ingested:
            new_files.append(f)

    if not new_files:
        return "✅ 인제스트할 새 파일이 없습니다."

    # ── ContextParser로 인제스트 규칙 로드 ──
    ctx = ContextParser(vault_root)
    ingest_rules = ctx.get_ingest_rules()

    # ── 각 파일에 대해 구조화된 가이드 생성 ──
    guides: list[str] = []
    for f in new_files:
        try:
            content = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            guides.append(f"⚠ 파일 읽기 실패: {f.relative_to(vault_root)}")
            continue

        fm = parse_frontmatter(content)
        # frontmatter 이후 본문 추출
        body = re.sub(r"^---\s*\n.*?\n---\s*\n?", "", content, count=1, flags=re.DOTALL).strip()
        rel_path = str(f.relative_to(vault_root)).replace("\\", "/")
        title = fm.get("title", f.stem)
        file_type = fm.get("type", "article")
        tags = fm.get("tags", "")

        guide = _build_ingest_guide(
            rel_path=rel_path,
            title=title,
            file_type=file_type,
            tags=tags,
            body=body,
            frontmatter=fm,
            ingest_rules=ingest_rules,
        )
        guides.append(guide)

    header = f"# 인제스트 가이드\n\n미인제스트 파일 {len(new_files)}개를 발견했습니다.\n"
    return header + "\n---\n\n".join(guides)


def _build_ingest_guide(
    *,
    rel_path: str,
    title: str,
    file_type: str,
    tags: str,
    body: str,
    frontmatter: dict,
    ingest_rules: str,
) -> str:
    """단일 raw 파일에 대한 구조화된 인제스트 가이드를 생성한다."""
    # 본문 요약 (첫 200자)
    summary = body[:200].strip()
    if len(body) > 200:
        summary += "…"

    slug = title.lower().replace(" ", "-")

    # 카테고리별 생성 페이지 제안
    source_page = f"wiki/sources/{slug}.md"
    concept_pages = f"wiki/concepts/ (본문에서 추출한 핵심 개념별 페이지)"
    entity_pages = f"wiki/entities/ (본문에서 추출한 인물·조직·모델별 페이지)"

    from datetime import date as d
    today = d.today().isoformat()

    lines = [
        f"## 📄 {rel_path}",
        "",
        "### 원본 내용 요약",
        f"- 제목: {title}",
        f"- 유형: {file_type}",
        f"- 태그: {tags}",
        f"- 내용 미리보기: {summary}",
        "",
        "### 생성할 wiki 페이지 목록",
        f"- **sources/**: `{source_page}` — 원본 요약 페이지",
        f"- **concepts/**: {concept_pages}",
        f"- **entities/**: {entity_pages}",
        "",
        "### frontmatter 템플릿",
        "```yaml",
        "---",
        f"title: {title}",
        f"created: {today}",
        f"updated: {today}",
        f"tags: [{tags}]",
        f"sources:",
        f"  - \"[[{rel_path}]]\"",
        "---",
        "```",
        "",
        "### causal callout 가이드",
        "본문에서 인과 관계를 발견하면 다음 형식으로 삽입하세요:",
        "```markdown",
        "> [!causal] 인과 관계",
        "> [[원인 개념]] →(관계 동사)→ [[결과 개념]]",
        "> 신뢰도: 높음|중간|낮음 | 출처: [[소스 페이지]]",
        "```",
        "",
        "### index/log 갱신 지침",
        f"1. `wiki/index.md`에 생성한 페이지를 해당 카테고리 섹션에 추가",
        f"2. `wiki/log.md`에 다음 항목을 append:",
        "```markdown",
        f"## [{today}] ingest | {title} 인제스트",
        "",
        f"- 원본: {rel_path}",
        f"- 생성: {source_page}, (추가 생성 페이지 나열)",
        "```",
        "",
        "### 적용할 인제스트 규칙",
        ingest_rules,
    ]

    return "\n".join(lines)


# ── v0.2 tools (English output; engines from mengro-agent-skills) ─────────

try:
    from . import engines as _engines  # noqa: F401  (puts engines/ on sys.path)
except ImportError:
    from llm_wiki_mcp import engines as _engines  # noqa: F401
import graph_query as _gq  # noqa: E402
import link_review as _lr  # noqa: E402
import wiki_graph as _wg  # noqa: E402
import wiki_lint as _wl  # noqa: E402
import grounding as _gr  # noqa: E402

# brainforge's own vault layout (`init`): pages carry title/tags/sources but no `type`.
_BRAINFORGE_LINT = {
    "curated": {"source": "sources", "concept": "concepts", "entity": "entities",
                "synthesis": "syntheses", "comparison": "comparisons", "query": "queries",
                "reference": "references"},
    "required_keys": {"*": ["title", "tags", "sources"]},
    "source_roots": [".", ".."],
    "dangling_wikilinks": "warn",  # unwritten pages are growth suggestions here
    "index_sections": ["sources", "concepts", "entities", "syntheses"],
}


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def search_wiki(query: str, hops: int = 1, limit: int = 8) -> str:
    """Find which wiki pages to read for a question. Returns a ranked READING LIST
    (path, score, why), not page bodies: read only the top 2-4 paths, then answer
    from them and cite them. Matches slugs/titles/tags/aliases, expands along
    [[wikilinks]], `related:` and `sources:`; falls back to page bodies when nothing
    matches. Works in any language (Korean particles handled)."""
    g = _wg.build(_wiki_dir)
    res = _gq.cmd_search(g, _Args(query=query, hops=max(0, hops), limit=max(1, limit), fulltext=False))
    for r in res.get("results") or []:
        k = _kind(r.get("path", ""))
        if k:
            r["title"] = f"{r['title']}  [kind: {k}]"
    return _gq.render("search", res)


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def lint_wiki() -> str:
    """Integrity check of the wiki after edits: invalid/duplicate YAML frontmatter,
    broken [[wikilinks]] and links, missing sources, arXiv IDs corrupted by YAML
    floats, index drift, glossary contradictions, foreign-script leakage.
    Read-only. Fix every [E] in the pages, then call again until it says PASS.
    A `wiki-lint.json` in the vault overrides the default layout."""
    root = Path(_wiki_dir).resolve()
    cfg_file = root / "wiki-lint.json"
    cfg = _wl.load_config(cfg_file if cfg_file.exists() else None)
    if not cfg_file.exists():
        for k, v in _BRAINFORGE_LINT.items():
            cfg[k] = v
    return _wl.render_markdown(_wl.Linter(root, cfg).run())


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def suggest_links(n: int = 3) -> str:
    """Source/reference pages that are not linked to any concept yet, with
    candidate concepts whose names appear in them. Candidates are word matches,
    not judgments: read the page, keep only concepts it is really about, then
    propose the `related:` change to the user and edit only after they approve."""
    root = Path(_wiki_dir).resolve()
    r = _lr.Review(root, root.parent / ".brainforge-link-ledger.json",
                   ["source", "reference", "article"], ["concept", "entity", "synthesis", "comparison"])
    linked = _wg.linked_to(r.g, r.targets)
    rows = []
    for slug, m in r.g["nodes"].items():
        if slug in linked or m["type"] not in r.types:
            continue
        text = (root / m["path"]).read_text(encoding="utf-8", errors="replace")
        cands = r.candidates(_wg.split_frontmatter(text)[1] + " " + m["title"])
        # Hub-only candidates narrow nothing; list specific concepts first and drop a lone hub.
        cands = sorted(cands, key=lambda c: c in r.hubs)
        if r.is_hub_only(cands):
            cands = []
        rows.append((len(cands), slug, m, cands))
    if not rows:
        return "Every source/reference page is linked to at least one concept."
    rows.sort(key=lambda x: (-x[0], x[1]))
    out = [f"{len(rows)} page(s) not linked to any concept. Top {min(n, len(rows))}:", ""]
    for _, slug, m, cands in rows[:max(1, n)]:
        out.append(f"- {m['path']}  ({m['title']})")
        out.append(f"  candidates: {', '.join(cands) if cands else '(none: choose from the concept list or skip)'}")
    out += ["", "Read each page before proposing links. Ask the user before writing `related:`.",
            f"Hub concepts ({', '.join(sorted(r.hubs)) or 'none'}) are never suggested alone: "
            "prefer the most specific concept the page is really about."]
    return "\n".join(out)


# ── v0.2: read and cite (same shape as Jogakbo's jogakbo-kb) ─────────────

_RANGE_RE = re.compile(r"^L(\d+)-L(\d+)$")


def _page(path: str) -> tuple[Path, str] | None:
    """위키 안의 페이지만 연다. (파일, 위키 기준 경로)."""
    root = Path(_wiki_dir).resolve()
    rel = (path or "").strip().replace("\\", "/").removeprefix("wiki/")
    if rel and not rel.endswith(".md"):
        rel += ".md"
    f = (root / rel).resolve()
    if root not in f.parents or not f.is_file():
        return None
    return f, f.relative_to(root).as_posix()


def _body_start(lines: list[str]) -> int:
    """머리말(---) 다음 줄 번호(1부터). 머리말이 없으면 1."""
    if lines and lines[0].strip() == "---":
        for i, x in enumerate(lines[1:], 2):
            if x.strip() == "---":
                return i + 1
    return 1


def _kind(rel: str) -> str:
    """The page's `source_kind` (paper, blog, docs, ...) if its frontmatter has one."""
    try:
        f = Path(_wiki_dir).resolve() / rel
        fm = _gr.split_frontmatter(f.read_text(encoding="utf-8", errors="replace")[:4000])[0]
    except OSError:
        return ""
    m = re.search(r"^source_kind:\s*[\"']?([\w-]+)", fm, re.M)
    return m.group(1) if m else ""


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def read_page(path: str, range: str = "", max_chars: int = 8000) -> str:  # noqa: A002
    """Read one wiki page. `path` is as search_wiki returns it (e.g. concepts/lora.md).
    Without `range` the YAML frontmatter is skipped. The first line is
    `source: <path> L<a>-L<b>`: cite exactly that range, never narrower line
    numbers you guessed. `range` looks like "L10-L40". Long pages are cut at a
    whole line and the last line says which range to read next."""
    got = _page(path)
    if not got:
        return f"Not found: {path}. Use a path returned by search_wiki."
    f, rel = got
    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    if range:
        m = _RANGE_RE.match(range.strip())
        if not m:
            return 'range must look like "L10-L40".'
        a, b = max(1, int(m.group(1))), min(len(lines), int(m.group(2)))
    else:
        a, b = _body_start(lines), len(lines)
    if a > b:
        return f"source: {rel} (no lines in that range; the page has {len(lines)} lines)"
    budget = min(max(200, int(max_chars)), 40000)
    out, used, end = [], 0, a - 1
    for i in builtins_range(a, b + 1):
        line = lines[i - 1]
        if out and used + len(line) + 1 > budget:
            break
        out.append(line)
        used += len(line) + 1
        end = i
    k = _kind(rel)
    text = (f"source: {rel} L{a}-L{end} (of {len(lines)} lines)" + (f"  kind: {k}" if k else "")
            + "\n\n" + "\n".join(out))
    if end < b:
        text += f'\n\n[truncated] continue with range="L{end + 1}-L{b}"'
    return text


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def cite_check(path: str, quote: str) -> str:
    """Check that a quote really appears in a wiki page and get its line range.
    Use it before quoting a page in an answer. Exact line match first; then a
    match that ignores spaces, punctuation and case across up to 4 lines.
    If it says NOT FOUND, do not use that quote."""
    got = _page(path)
    if not got:
        return f"Not found: {path}. Use a path returned by search_wiki."
    f, rel = got
    q = (quote or "").strip().strip("\"'“”‘’")
    nq = _norm(q)
    if len(nq) < 6:
        return "Quote is too short (need at least 6 letters or digits)."
    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    found = None
    for i, line in enumerate(lines):
        if q in line:
            found = ("exact", i, i)
            break
    if not found:
        keys = [_norm(x) for x in lines]
        for i in builtins_range(len(lines)):
            joined = ""
            for j in builtins_range(i, min(len(lines), i + 4)):
                joined += keys[j]
                if nq in joined:
                    found = ("normalized", i, j)
                    break
            if found:
                break
    if not found:
        return f"NOT FOUND in {rel}. Do not use this quote."
    kind, a, b = found
    ctx = "\n".join("> " + x for x in lines[max(0, a - 1):min(len(lines), b + 2)])
    return f"FOUND ({kind}): {rel} L{a + 1}-L{b + 1}\n\n{ctx}"


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def check_page(path: str) -> str:
    """Check one wiki page against the source copies listed in its `sources:` (path/file keys):
    numbers, names and URLs must appear in the source; sentences with a `(raw L12)` citation must
    match those lines (+/-2); a sentence that states a planned feature as fact is flagged. No model
    is called. Returns PASS or a list of flagged lines with reasons. Fix or remove each flagged
    sentence, then call again."""
    got = _page(path)
    if not got:
        return f"Not found: {path}. Use a path returned by search_wiki."
    f, rel = got
    text = f.read_text(encoding="utf-8", errors="replace")
    fm = _gr.split_frontmatter(text)[0]
    found, missing = _gr.resolve_sources(fm, f, Path(_wiki_dir).resolve())
    head = [f"check_page: {rel}", f"sources read: {', '.join(x.name for x in found) or 'none'}"]
    if not found:
        urls = re.findall(r"^\s*-?\s*url:\s*[\"']?([^\"'\n]+)", fm, re.M)
        return "\n".join(head + [f"no source copy (sources: {', '.join(urls) or ', '.join(missing) or 'none listed'})"
                                  " — nothing was checked. Save the source text under raw/ and list it as `path:`."])
    flags = _gr.check_page(text, [x.read_text(encoding="utf-8", errors="replace") for x in found])
    if missing:
        head.append(f"sources missing: {', '.join(missing)}")
    if not flags and not missing:
        return "\n".join(head + ["PASS — every checked sentence is backed by the sources."])
    head.append(f"{len(flags)} flag(s):")
    return "\n".join(head + [f"  L{x['line']}: {x['why']}" + (f" — \"{x['text'][:100]}\"" if x["text"] else "")
                             for x in flags])


@mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def verify_answer(answer: str, paths: list[str]) -> str:
    """Before sending an answer, check it against the wiki pages you read (`paths` as search_wiki
    returns them). Every number and name in the answer must appear in those pages, and a claim
    that something is absent ("there is no ...") must be stated by a page. No model is called.
    Returns PASS or the sentences that are not backed — rewrite or drop them."""
    pages = []
    for p in paths or []:
        got = _page(p)
        if got:
            pages.append((got[1], got[0].read_text(encoding="utf-8", errors="replace")))
    if not pages:
        return "No readable pages in `paths`. Use paths returned by search_wiki."
    out = _gr.verify_answer(answer or "", pages)
    if not out:
        return f"PASS — the answer is backed by {', '.join(r for r, _ in pages)}."
    lines = [f"{len(out)} sentence flag(s):"]
    for x in out:
        lines.append(f"  - {x['why']}: \"{x['text'][:140]}\"" + (f" (nearest: {x['nearest']})" if x["nearest"] else ""))
    return "\n".join(lines)


# ── init 명령 ──────────────────────────────────────────────

INIT_STRUCTURE = {
    "raw/papers/.gitkeep": "",
    "raw/articles/.gitkeep": "",
    "raw/transcripts/.gitkeep": "",
    "raw/notes/.gitkeep": "",
    "raw/code/.gitkeep": "",
    "raw/assets/.gitkeep": "",
    "wiki/sources/.gitkeep": "",
    "wiki/concepts/.gitkeep": "",
    "wiki/entities/.gitkeep": "",
    "wiki/syntheses/.gitkeep": "",
    "wiki/index.md": """---
title: 위키 인덱스
created: {date}
updated: {date}
---

# 위키 인덱스

AI가 생성·유지하는 세컨드 브레인 위키.

## Sources (원본 요약)

## Concepts (개념)

## Entities (인물·조직·모델·도구)

## Syntheses (종합·분석)
""",
    "wiki/log.md": """---
title: 위키 로그
created: {date}
updated: {date}
---

# 위키 로그

시간순 작업 기록. Append-only.

## [{date}] init | 위키 초기화

- brainforge-mcp init으로 생성됨
""",
    "output/.gitkeep": "",
    "CONTEXT.md": CONTEXT_MD,
    ".templates/article-clipper.json": ARTICLE_CLIPPER,
    ".templates/research-clipper.json": RESEARCH_CLIPPER,
    ".templates/youtube-clipper.json": YOUTUBE_CLIPPER,
}


def init_vault(vault_path: str) -> None:
    """새 LLM Wiki 볼트를 초기화한다."""
    from datetime import date as d
    vault = Path(vault_path).resolve()
    today = d.today().isoformat()

    if vault.exists() and any(vault.iterdir()):
        print(f"⚠ {vault} 가 비어있지 않습니다. 기존 파일은 유지됩니다.")

    created = 0
    for rel_path, content in INIT_STRUCTURE.items():
        full = vault / rel_path
        if not full.exists():
            full.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, dict):
                text = json.dumps(content, ensure_ascii=False, indent=2)
            elif "{date}" in content:
                text = content.format(date=today)
            else:
                text = content
            full.write_text(text, encoding="utf-8")
            created += 1

    print(f"✅ LLM Wiki 볼트 초기화 완료: {vault}")
    print(f"   생성된 파일: {created}개")
    print(f"\n다음 단계:")
    print(f"  1. raw/ 폴더에 논문, 기사, 메모를 넣으세요")
    print(f"  2. CONTEXT.md를 열어 개인 설정을 편집하세요")
    print(f"  3. MCP 클라이언트에 등록:")
    print(f'     "brainforge": {{"command": "uvx", "args": ["brainforge-mcp", "--vault", {json.dumps(str(vault / "wiki"))}]}}')


# ── 엔트리포인트 ───────────────────────────────────────────

def resolve_paths(vault: str | None, graph: str | None) -> tuple[Path, Path]:
    """--vault/--graph 를 실제 경로로 푼다.

    - `~` 와 상대 경로를 푼다. MCP 클라이언트는 셸을 거치지 않아 `~` 를 풀어 주지 않는다.
    - `init` 으로 만든 볼트 루트를 주면 그 안의 `wiki/` 를 쓴다.
    - --vault 가 없으면 현재 폴더의 `wiki/` 를 쓰되, 없으면 오류로 멈춘다
      (MCP 클라이언트마다 작업 폴더가 달라 엉뚱한 곳을 조용히 읽지 않게).
    - graph.json 은 기본으로 위키 폴더의 부모(볼트 루트)에 둔다.
    """
    if vault:
        wiki = Path(vault).expanduser().resolve()
        if (wiki / "wiki").is_dir() and not (wiki / "index.md").exists():
            wiki = wiki / "wiki"
    else:
        wiki = Path("wiki").resolve()
        print(f"brainforge-mcp: --vault 가 없어 현재 폴더의 위키를 씁니다: {wiki}", file=sys.stderr)
    if not wiki.is_dir():
        raise SystemExit(
            f"brainforge-mcp: 위키 폴더가 없습니다: {wiki}\n"
            "  --vault 에 위키 폴더의 절대 경로를 주세요 (예: --vault /Users/me/my-brain/wiki).\n"
            "  새로 만들려면: brainforge-mcp init <폴더>")
    graph_path = Path(graph).expanduser().resolve() if graph else wiki.parent / "graph.json"
    return wiki, graph_path


def main():
    parser = argparse.ArgumentParser(prog="brainforge-mcp", description="brainforge MCP server")
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "init"])
    parser.add_argument("--vault", type=str, help="위키 볼트 경로")
    parser.add_argument("--graph", type=str, help="graph.json 저장 경로 (기본: 위키 폴더의 부모)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("path", nargs="?", help="init 시 볼트 경로")
    args = parser.parse_args()

    if args.command == "init":
        vault = args.path or args.vault or "."
        init_vault(str(Path(vault).expanduser()))
        return

    global _wiki_dir, _graph_path
    _wiki_dir, _graph_path = resolve_paths(args.vault, args.graph)
    mcp.run(show_banner=False)


if __name__ == "__main__":
    main()
