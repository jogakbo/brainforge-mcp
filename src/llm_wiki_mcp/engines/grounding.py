"""Grounding checks: does a wiki page (or an answer) say only what its sources say?

No model calls. Language-independent checks: numbers, Latin-script names, URLs, cited line
ranges (with a +/-2 line window), plan-vs-fact. When the source is mostly Korean the optional
rules in `grounding_ko` add content-word and predicate checks.
Ported from Jogakbo studio `kb_gate.py` (the source of truth).
"""
from __future__ import annotations

import re
from pathlib import Path

try:
    from . import grounding_ko as ko
except ImportError:          # engines/ is on sys.path in the server
    import grounding_ko as ko

NAME = ko.NAME
COMMON = set(ko.COMMON_LATIN.lower().split())
NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\d])")
URL = re.compile(r"https?://[^\s)\]>\"'`|]+")
WIKILINK = re.compile(r"\[\[[^\]]*\]\]")
CITE = re.compile(r"\s*\(((?:raw|원문|source)\s*L\d+(?:\s*,\s*(?:raw|원문|source)?\s*L\d+)*)\)", re.I)
WARN = re.compile(r"\s*⚠\([^)]*\)+")
SKIP_SECTIONS = re.compile(r"^#{1,4}\s*(sources?|references|related|see also|출처|확인 범위|관련|참고)", re.I)
SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+(?=\S)")
FUTURE_SRC = re.compile(r"\b(planned|roadmap|future work|coming soon|todo|will be added|next release)\b|"
                        r"다음으로|예정|계획|로드맵|준비 중|하나씩", re.I)
FUTURE_SAID = re.compile(r"\b(plan|planned|will|roadmap|future|upcoming)\b|계획|예정|목표|다음|앞으로|로드맵", re.I)
WINDOW = 2
# Repository metadata rows (GitHub API: stars, forks, license, dates, description) are not in the
# README copy, so they are not checked — same rule as studio kb_gate (META_ROW + META_LINE).
META_ROW = re.compile(r"^(설명|별|라이선스|만든 날|주 언어|description|stars?|forks?|license|created|"
                      r"last commit|language)\s*:", re.I)
META_LINE = ko.META_LINE


def numbers(text: str) -> set[str]:
    out = set()
    for m in NUM.finditer(text):
        v = m.group(0).replace(",", "")
        if v.isdigit() and len(v) == 1:
            continue                      # single digits ("3 steps") are too common to check
        out.add(v.rstrip("0").rstrip(".") if "." in v else v)
    return out


def names(text: str) -> list[str]:
    """Latin-script names. In Korean text every Latin word is a name; in English text only words that
    look like names: capitalised (not sentence-initial), acronyms, or with digits/inner capitals."""
    text = WIKILINK.sub(" ", text)
    ko_text = korean(text)
    out = []
    for m in NAME.finditer(text):
        n = m.group(0)
        if len(n) < 3 or n.lower() in COMMON:
            continue
        if not ko_text:
            initial = not text[:m.start()].strip() or text[:m.start()].rstrip()[-1:] in ".!?:"
            shaped = any(c.isdigit() for c in n) or any(c.isupper() for c in n[1:])
            if not (shaped or (n[0].isupper() and not initial)):
                continue
        out.append(n)
    return out


def korean(text: str) -> bool:
    h = len(re.findall(r"[가-힣]", text[:30000]))
    return h > 0.3 * max(1, len(re.findall(r"[A-Za-z가-힣]", text[:30000])))


def split_frontmatter(text: str) -> tuple[str, str, int]:
    """(frontmatter, body, line number where body starts)."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end >= 0:
            rest = text[end + 4:]
            nl = rest.find("\n")
            body = rest[nl + 1:] if nl >= 0 else ""
            return text[3:end], body, text[:len(text) - len(body)].count("\n") + 1
    return "", text, 1


def claims(body: str, start: int = 1) -> list[tuple[int, str]]:
    """Sentences worth checking: skips headings, quotes, code, table header rows, link-only lines
    and source/related sections. Table rows become one sentence.

    Generated blocks (``<!-- auto:NAME -->`` … ``<!-- /auto:NAME -->``, e.g. a daily
    script's paper list) and one-line HTML comments are not claims, so they are skipped."""
    out, skip, code, auto = [], False, False, False
    lines = body.splitlines()
    for i, ln in enumerate(lines):
        s = ln.strip()
        if re.match(r"<!--\s*auto:", s):
            auto = not re.search(r"<!--\s*/auto:", s)
            continue
        if re.match(r"<!--\s*/auto:", s):
            auto = False
            continue
        if auto or (s.startswith("<!--") and s.endswith("-->")):
            continue
        if s.startswith("```"):
            code = not code
            continue
        if code or not s:
            continue
        if s.startswith("#"):
            skip = bool(SKIP_SECTIONS.match(s))
            continue
        if skip or s.startswith(">") or re.fullmatch(r"\|?[\s:|-]+\|?", s):
            continue
        if s.startswith("|"):
            if i + 1 < len(lines) and re.fullmatch(r"\|?[\s:|-]+\|?", lines[i + 1].strip()):
                continue
            s = " · ".join(c.strip() for c in s.strip("|").split("|") if c.strip())
        s = re.sub(r"^[-*+]\s+|^\d+[.)]\s+", "", s)
        if not WIKILINK.sub("", s).strip(" ·,—-") or META_ROW.match(s):
            continue
        parts = []
        for part in SENT_SPLIT.split(s):
            if parts and not WARN.sub("", CITE.sub("", part)).strip():
                parts[-1] += " " + part          # a trailing "(raw L12) ⚠(...)" belongs to the sentence before
            else:
                parts.append(part)
        for part in parts:
            if len(re.sub(r"\W", "", part)) >= 6 and not META_LINE.search(part):
                out.append((start + i, part.strip()))
    return out


STOP = set("""this that with from have been were will than then they them their there which what when
where while also into onto only such some more most other over under about after before between each
does using used uses can could should would may might must very much many like just""".split())


def _tokens(s: str, use_ko: bool) -> set[str]:
    t = {n.lower() for n in NAME.findall(WIKILINK.sub(" ", s)) if len(n) >= 4 and n.lower() not in STOP}
    t |= {n.lower() for n in names(s)} | numbers(s)
    if use_ko:
        t |= {ko._ko_stem(w) for w in ko.KO_WORD.findall(s)} - ko.KO_PLAIN - {""}
    return {x for x in t if len(x) >= 2}


def best_line(text: str, src_lines: list[str], use_ko: bool) -> tuple[int, int]:
    want = _tokens(text, use_ko)
    best, score = 0, 0
    for i, ln in enumerate(src_lines, 1):
        got = len(want & _tokens(ln, use_ko)) if ln.strip() else 0
        if got > score:
            best, score = i, got
    return best, score


def check_sentence(text: str, evidence: str, src_lines: list[str], cites: list[int] | None = None,
                   use_ko: bool | None = None) -> list[str]:
    """Why this sentence is not backed by the source (empty list = backed)."""
    use_ko = korean(evidence) if use_ko is None else use_ko
    low = evidence.lower()
    ev_nums = numbers(evidence)
    whys = []
    for u in URL.findall(text):
        u = u.rstrip(".,;:")
        if u not in evidence:
            whys.append(f"URL not in source: {u}")
    plain = URL.sub(" ", text)
    whys += [f"number not in source: {n}" for n in sorted(numbers(plain) - ev_nums)]
    for n in dict.fromkeys(names(plain)):
        if not re.search(r"(?<![a-z0-9])" + re.escape(n.lower()) + r"(?![a-z0-9])", low):
            whys.append(f"name not in source: {n}")
    if use_ko and not whys:
        whys += [f"word not in source: {w}" for w in ko.ko_claims(plain, evidence)]
    if whys:
        return whys
    if cites:
        good = [n for n in cites if 1 <= n <= len(src_lines)]
        if not good:
            return [f"cited line does not exist: L{', L'.join(map(str, cites))}"]
        ctx = "\n".join(x for n in good for x in src_lines[max(0, n - 1 - WINDOW):n + WINDOW])
        want = _tokens(plain, use_ko)
        if want and not (want & _tokens(ctx, use_ko)):
            return [f"cited lines L{', L'.join(map(str, good))} do not contain this"]
        line = good[0]
    else:
        line, score = best_line(plain, src_lines, use_ko)
        if score == 0:
            return ["no supporting line found in source"] if _tokens(plain, use_ko) else []
        ctx = "\n".join(src_lines[max(0, line - 1 - WINDOW):line + WINDOW])
    head = next((src_lines[j] for j in range(line - 1, -1, -1) if src_lines[j].lstrip().startswith("#")), "")
    if FUTURE_SRC.search(ctx + "\n" + head) and not FUTURE_SAID.search(text):
        whys.append(f"source line L{line} is a plan; the sentence states it as fact")
    return whys


def check_page(page_text: str, raw_texts: list[str]) -> list[dict]:
    """Flags for one wiki page against its raw sources: [{line, text, why}]."""
    _, body, start = split_frontmatter(page_text)
    evidence = "\n".join(raw_texts)
    if not evidence.strip():
        return [{"line": 0, "text": "", "why": "no source copy to check against"}]
    src_lines = evidence.splitlines()
    use_ko = korean(evidence)
    flags = []
    size = len(re.sub(r"[#>*`\-|\s]+", "", evidence))
    if size < 1500:
        flags.append({"line": 0, "text": "", "why": f"source copy is short ({size} chars, maybe an abstract only)"})
    for no, sent in claims(body, start):
        m = CITE.search(sent)
        cites = [int(x) for x in re.findall(r"L(\d+)", m.group(1))] if m else None
        text = WARN.sub("", CITE.sub("", sent)).strip()
        if not text:
            continue
        for why in dict.fromkeys(check_sentence(text, evidence, src_lines, cites, use_ko)):
            flags.append({"line": no, "text": text[:160], "why": why})
    return flags


ABSENCE = re.compile(r"\b(no|none|not (?:mentioned|found|stated)|does not|doesn't|never|there is no)\b|"
                     r"없[다음어는습]|않[는다았]|언급되지|찾지 못", re.I)


def verify_answer(answer: str, pages: list[tuple[str, str]]) -> list[dict]:
    """Sentences of an answer not backed by the pages read: [{text, why, page}].
    Numbers and names must appear in a read page; a claim that something is absent passes only
    when a read page itself says so (a negation on a line sharing a word with the claim)."""
    evidence = "\n".join(t for _, t in pages)
    lines = evidence.splitlines()
    use_ko = korean(evidence)
    out = []
    for _, sent in claims(answer):
        text = WARN.sub("", CITE.sub("", sent)).strip()
        whys = [w for w in check_sentence(text, evidence, lines, None, use_ko)
                if not w.startswith("no supporting line") and "is a plan" not in w]
        if ABSENCE.search(text):
            want = _tokens(text, use_ko)
            backed = any(ABSENCE.search(ln) and (want & _tokens(ln, use_ko)) for ln in lines)
            if not backed:
                whys.append("absence claim: no read page says this is missing")
        n, score = best_line(text, lines, use_ko)
        page = ""
        if n:
            cut = 0
            for rel, t in pages:
                k = t.count("\n") + 1
                if n <= cut + k:
                    page = f"{rel} L{n - cut}"
                    break
                cut += k
        for w in dict.fromkeys(whys):
            out.append({"text": text[:200], "why": w, "nearest": page})
    return out


def resolve_sources(fm_text: str, page: Path, wiki_root: Path) -> tuple[list[Path], list[str]]:
    """Source copies named in `sources:` (path/file keys). Tried relative to the wiki and its parent."""
    found, missing = [], []
    for m in re.finditer(r"^\s*-?\s*(?:path|file):\s*[\"']?([^\"'\n]+?)[\"']?\s*$", fm_text, re.M):
        rel = m.group(1).strip()
        for base in (wiki_root, wiki_root.parent, page.parent):
            f = (base / rel).resolve()
            if f.is_file():
                found.append(f)
                break
        else:
            missing.append(rel)
    return found, missing
