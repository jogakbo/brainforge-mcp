"""자료 종류(source_kind) 판정 — 2026-12-10, research/kb-source-kind-design-20261209.md.

references/ 문서 하나가 **무슨 종류의 자료인가**(논문·책·기사·블로그·커뮤니티·영상/SNS·
공식 문서·코드)를 계산한다. 폴더를 나누지 않고 값 하나로 둔다 — 링크·그래프·kb_eval
기준선을 흔들지 않기 위해서다. 기존 1,023건의 frontmatter 는 고치지 않는다(계산으로 충분).

정하는 순서:
  1. frontmatter `source_kind:` 가 적혀 있으면 그것 (사람이 정한 것이 이긴다)
  2. 출처(sources[].type)에 book → book, paper → paper
     (커뮤니티 글로 알게 된 논문도 원 출처가 논문이면 paper)
  3. 출처 주소의 도메인 표(HOSTS)
  4. 출처 type 이 blog 면 blog
  5. 못 정하면 None → wiki_lint 가 "source_kind 를 적어 주세요" 경고

새 자료를 위키화할 때는 `source_kind:` 를 직접 적는다(SCHEMA.md).
"""
from __future__ import annotations

import re

KINDS = ("paper", "book", "news", "blog", "community", "media", "docs", "code")
KIND_LABEL = {"paper": "논문", "book": "책", "news": "기사", "blog": "블로그",
              "community": "커뮤니티", "media": "영상·SNS", "docs": "공식 문서",
              "code": "코드·모델"}

# 도메인 조각 → 종류. 위에서부터 처음 맞는 것. 새 출처가 늘면 여기에 더한다.
HOSTS: list[tuple[str, tuple[str, ...]]] = [
    ("media", ("youtube.com", "youtu.be", "instagram.com", "tiktok.com", "x.com",
               "twitter.com", "threads.net", "podcasts.apple.com", "spotify.com")),
    ("community", ("arca.live", "news.hada.io", "reddit.com", "dcinside.com",
                   "clien.net", "news.ycombinator.com", "discord.com")),
    ("news", ("aitimes.com", "aitimes.kr", "nvidianews.nvidia.com", "ainews.leverageai.com.au",
              "aicrier.com", "zdnet", "etnews.com", "hankyung.com", "chosun.com",
              "reuters.com", "theverge.com", "techcrunch.com", "bloter.net")),
    ("code", ("github.com", "huggingface.co", "gitlab.com", "pypi.org", "ollama.com")),
    ("docs", ("docs.", "readthedocs.io", "cmascenter.org", "epa.gov", "mmm.ucar.edu")),
    ("paper", ("arxiv.org", "doi.org", "nature.com", "annualreviews.org", "openreview.net",
               "aclanthology.org", "ieeexplore.ieee.org", "sciencedirect.com", "springer.com",
               "proceedings.mlr.press", "neurips.cc")),
    ("book", ("deeplearningbook.org",)),
    ("blog", ("substack.com", "dev.to", "medium.com", "yozm.wishket.com", "orcarouter.ai",
              "radixark.com", "potluria.com", "aicassindra.com", "labs.scale.com",
              "allenai.org", "alfw.ai", "velog.io", "tistory.com", "blog.")),
]
_HOST = re.compile(r"https?://(?:www\.)?([^/\s\"']+)", re.I)


def _sources(fm: dict) -> list[tuple[str, str]]:
    """[(type, url)] — 출처 목록. 문자열 출처는 (str, str)."""
    out = []
    raw = fm.get("sources") or []
    if isinstance(raw, (str, dict)):
        raw = [raw]
    for s in raw:
        if isinstance(s, dict):
            out.append((str(s.get("type") or "").strip().lower(),
                        str(s.get("url") or s.get("identifier") or "").strip()))
        elif s:
            out.append(("", str(s)))
    if fm.get("url"):
        out.append(("", str(fm["url"])))
    return out


def classify(fm: dict) -> tuple[str | None, str]:
    """(종류 또는 None, 근거). 근거는 사람이 읽는 짧은 말."""
    given = str(fm.get("source_kind") or "").strip().lower()
    if given:
        if given in KINDS:
            return given, "frontmatter source_kind"
        return None, f"source_kind '{given}' 는 {', '.join(KINDS)} 가 아님"
    srcs = _sources(fm)
    types = [t for t, _ in srcs]
    if "book" in types:
        return "book", "출처 type: book"
    if "paper" in types:
        return "paper", "출처 type: paper"
    ident = str(fm.get("identifier") or "")
    if re.match(r"(?i)arxiv:|10\.\d{4,}/", ident):
        return "paper", "identifier"
    for _t, url in srcs:
        m = _HOST.search(url)
        if not m:
            continue
        host = m.group(1).lower()
        for kind, parts in HOSTS:
            if any(p in host for p in parts):
                return kind, f"출처 도메인 {host}"
    if "blog" in types:
        return "blog", "출처 type: blog"
    return None, "출처 type·도메인으로 못 정함"
