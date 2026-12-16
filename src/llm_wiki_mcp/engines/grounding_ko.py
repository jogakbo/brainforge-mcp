"""Optional Korean rules for grounding checks (stems, particles, plan-vs-fact predicates).

Copied verbatim from Jogakbo studio `kb_gate.py`, which is the source of truth; the block between
the BEGIN/END marks must stay identical (tests/test_v03_grounding.py checks it when the studio
checkout is present). Only used when the source text is mostly Korean.
"""
from __future__ import annotations

import re

COMMON_LATIN = ("AI API GPU CPU CLI LLM PC OS URL JSON HTML PDF GitHub YouTube Python Docker Linux macOS "
                "Windows MIT Apache README SDK")

# ---- BEGIN copied from jogakbo/studio kb_gate.py ----
NAME = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9.+#_\-]*[A-Za-z0-9+#]")
NAME_KO = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9.\-]*((?:\s[가-힣]{2,}){1,2})")
PARTICLE = r"(?:은|는|이|가|을|를|의|에|에서|와|과|로|으로|도|만|이다|이며|으로서)$"
KO_COMMON = {"데스크톱", "개인정보", "게이트", "요금제", "토크나이저", "사전학습", "참고거리", "대신", "기반", "통해", "사용", "위한", "대한", "관련", "같은", "등", "및", "또는", "그리고", "버전",
             "모델", "방식", "기능", "지원", "환경", "설치", "실행", "형식", "파일", "라이브러리", "저장소",
             "프로젝트", "도구", "서버", "코드", "데이터", "결과", "이상", "이하", "정도", "연동", "호환", "역할",
             "항목", "메뉴", "설정", "화면", "기기"}
# 영문 이름 뒤에 붙어도 이름의 일부가 아닌 흔한 명사("LAB 채널", "GPT 모델", "OPCT 영상")
KO_GENERIC = {"채널", "영상", "동영상", "쇼츠", "게시물", "게시글", "글", "페이지", "문서", "사이트", "홈페이지",
              "블로그", "논문", "회사", "기업", "팀", "계정", "서비스", "제품", "앱", "플랫폼", "커뮤니티", "시리즈",
              "강의", "튜토리얼", "발표", "뉴스", "기사", "저자", "개발자", "사용자", "연구", "소개", "리뷰", "후기",
              "공식", "버전", "업데이트", "출시", "공개", "예제", "데모", "논의", "방법", "사례"}
KO_VERB_END = re.compile(r"(?:다|고|며|서|게|하는|되는|있는|없는|하던|된|한|할|하여|해서|하면|했던|처럼|보다|"
                         r"다고|라고|는지|였는지|었는지|어야|아야|해야|해진|어진|했다고|된다고|ㄴ지)$")


# ── 한글 대조(12-15, connect-tycoon 실측: '프리텐다드'·'경영 성과를 보장하지 않는' 이 수치·영문 대조를 통과) ──
# 협업 표기: 원문의 'A × B' 는 둘이 함께 만든 근거로 본다
COLLAB = {"협업", "공동", "합작", "제휴", "파트너", "파트너십", "공동개발", "함께", "협력"}
COLLAB_RE = re.compile(r"[×✕]|\s[xX]\s")
KO_ENDING = re.compile(r"(?:으로서|으로써|에서는|에서도|에게서|이라는|라는|이다|이며|이고|하며|하고|하는|하여|해서|하면|"
                       r"했다|한다|된다|되는|되어|적인|적으로|들의|들은|들이|들을|으로|에서|에게|까지|부터|처럼|보다|"
                       r"과의|와의|은|는|이|가|을|를|의|에|와|과|로|도|만|들|한|된|할|적)$")
KO_PLAIN = KO_COMMON | KO_GENERIC | COLLAB | {
    "기반", "제공", "구성", "포함", "이용", "가능", "필요", "통한", "위해", "대해", "관한", "여러", "다양", "주요", "핵심",
    "내용", "설명", "정보", "목적", "용도", "대상", "경우", "부분", "전체", "각각", "직접", "자동", "수동", "간단", "쉽게",
    "빠르게", "새로운", "기존", "현재", "최신", "실제", "일반", "기본", "추가", "변경", "관리", "작업", "처리", "생성", "작성",
    "시작", "종료", "확인", "선택", "입력", "출력", "저장", "실행", "동작", "구현", "개발", "운영", "사용자", "사람", "시간",
    "사용할", "사용하는", "있다", "없다", "있는", "없는", "합니다", "입니다", "됩니다", "있습니다", "없습니다", "이러한",
    "그러나", "하지만", "따라서", "또한", "그리고", "스스로", "스스", "오픈소스", "소프트웨어", "프로그램", "시스템", "모듈", "인터페이스",
    "라이선스", "저장소", "언어", "설명", "주소", "링크", "문서", "버전", "프로젝트", "에이전트", "운영체제", "모델",
    "데이터", "서버", "클라이언트", "브라우저", "플랫폼", "서비스", "도구", "기능", "방식", "학습", "인공지능", "사용"}
# 요약에 쓰지 않는 메타(GitHub 별·포크·라이선스·날짜) — 핵심 내용의 GitHub 정보 줄에 있다
META_LINE = re.compile(r"별[은이]?\s*:?\s*\d|포크[는가]?\s*:?\s*\d|\d+\s*개의?\s*(?:별|포크|스타)|스타\s*\d|라이선스|마지막 커밋|"
                       r"만든 날|주 언어|stars?\b|forks?\b", re.I)
# 이름 뒤에 와도 이름의 일부가 아닌 동작 명사('Hugging Face 공유', 'GitHub 배포')
KO_ACTION = {"공유", "연구", "배포", "업로드", "다운로드", "분석", "연동", "학습", "실행", "설치", "검색", "변환",
             "공개", "저장", "호출", "평가", "실험", "적용", "활용", "통합", "기여", "참여", "운영", "제작"}
# 단정·부정 구: 원문에 같은 말이 없으면 근거 없는 단정이다
ASSERT_WORDS = ("보장", "유일", "최초", "최고", "최대", "최소", "반드시", "절대", "전혀", "완벽", "무조건", "공식")
NEG_RE = re.compile(r"([가-힣]{2,})(?:하|되)?지\s*(?:않|못)")


# 서술 꼬리(존댓말·연결형): '게임입니다'→게임, '개발했습니다'→개발, '배포되며'→배포, '돕습니다'→(버림)
KO_PRED = re.compile(r"(?:이었습니다|였습니다|하였습니다|되었습니다|했습니다|됐습니다|입니다|합니다|됩니다|습니다|"
                     r"있으며|있습니다|하였다|되었다|이었다|였다|했으며|되었으며|어졌으며|졌으며|어졌다|졌다|됐으며|됐다|됐|시킨다|시킨|시키는|시켜|"
                     r"으며|하며|되며|하고|되고|해요|이에요|예요|이다|다)$")


def _ko_stem(w: str) -> str:
    w2 = KO_PRED.sub("", w)
    if w2 != w:
        if len(w2) < 2:
            return ""            # 서술어뿐(돕습니다·중입니다) — 내용어가 아니다
        w = w2
    for _ in range(2):
        w2 = KO_ENDING.sub("", w)
        if w2 == w or len(w2) < 2:
            break
        w = w2
    return w


def _in_source(w: str, evidence: str) -> bool:
    return w in evidence or (len(w) >= 3 and w[:-1] in evidence)


def _nojong(t: str) -> str:
    """한글 음절의 받침을 뗀다 — '만들'·'만든' 을 같은 어간으로 본다."""
    return "".join(chr(0xAC00 + (ord(c) - 0xAC00) // 28 * 28) if 0xAC00 <= ord(c) <= 0xD7A3 else c for c in t)


def _ko_near(w: str, ctx: str, ctx_nj: str | None = None) -> bool:
    """어간 비교(12-15): 낱말 그대로, 또는 앞부분(2자 이상, 긴 낱말은 끝 2자까지만 뗀다)이 받침을 떼고
    원문에 있으면 있음. '학습시킨다'↔'학습합니다', '만들어졌으며'↔'만든 날'."""
    if _in_source(w, ctx):
        return True
    nj = ctx_nj if ctx_nj is not None else _nojong(ctx)
    for n in range(len(w), max(2, len(w) - 2) - 1, -1):
        if _nojong(w[:n]) in nj:
            return True
    return False


# 숫자에 붙은 한글(13개의·28명·86점)은 단위다 — 낱말로 보지 않는다
KO_WORD = re.compile(r"(?<![0-9])[가-힣]+")


def ko_claims(ln: str, evidence: str) -> list[str]:
    """한글 내용어·단정 구 가운데 원문에 근거가 없는 것. 원문이 한국어일 때만 부른다.
    - 3자 이상 내용어(조사·어미 뗀 것, 흔한 말 제외)가 원문에 없으면: 4자 이상이면 그 말 하나로도 ⚠
      (음차처럼 뭉개진 말 '프리텐다드'), 3자짜리는 문장 내용어의 40% 이상이 없을 때만 ⚠(바꿔 말하기 오탐을 줄인다).
    - '보장·유일·최초…' 같은 단정어, 'X하지 않는' 의 X 는 원문에 같은 말이 있어야 한다."""
    words = [_ko_stem(w) for w in KO_WORD.findall(ln)]
    content = [w for w in words if len(w) >= 2 and w not in KO_PLAIN]
    ev_nj = _nojong(evidence)
    missing = [w for w in content if len(w) >= 3 and not _ko_near(w, evidence, ev_nj)]
    out = [w for w in missing if len(w) >= 4]
    if len(content) >= 3 and len(missing) / len(content) >= 0.4:
        out += [w for w in missing if len(w) == 3]
    # 문맥에서 떼어 온 드문 말: 원문에 한두 번만 나오는 4자 이상 말이면, 그 말이 나온 원문 줄(앞뒤 한 줄)에
    # 이 문장의 다른 내용어가 하나라도 있어야 한다. 12-15 '프리텐다드 산업별 시뮬레이터' — 원문에서 프리텐다드는
    # 글꼴 이름(라이선스 줄)이었다. 낱말은 있어도 다른 자리 말을 이어 붙인 문장이다.
    src_lines = evidence.splitlines()
    others = set(content)
    for w in dict.fromkeys(content):
        if len(w) < 4 or w in out or not (1 <= evidence.count(w) <= 2):
            continue
        if ev_nj.count(_nojong(w[:max(2, len(w) - 2)])) >= 3:
            continue          # 어간이 원문 곳곳에 나온다('학습시킨'↔'학습') — 드문 말이 아니다
        near = []
        for i, sl in enumerate(src_lines):
            if w in sl:
                near.append(" ".join(src_lines[max(0, i - 1):i + 2]))
        rest = [o for o in others if o != w and len(o) >= 2] + [n.lower() for n in NAME.findall(ln) if len(n) >= 3]
        if rest and near and not any(o in ctx.lower() for ctx in near for o in rest):
            out.append(f"{w}(원문에서는 다른 문맥)")
    for a in ASSERT_WORDS:
        if a in ln and a not in evidence:
            out.append(a)
    for m in NEG_RE.finditer(ln):
        stem = _ko_stem(m.group(1))
        if stem not in KO_PLAIN and not _ko_near(stem, evidence, ev_nj):
            out.append(f"{stem}…않음")
    return list(dict.fromkeys(out))


def _collab_ok(base: str, head: str, evidence: str) -> bool:
    """'A 협업' — 원문에 'A × B'(또는 'B × A')가 있으면 근거로 본다."""
    if base not in COLLAB or not COLLAB_RE.search(evidence):
        return False
    h = re.escape(head.split()[-1]) if head.split() else ""
    return bool(h) and re.search(rf"{h}.{{0,60}}(?:[×✕]|\s[xX]\s)|(?:[×✕]|\s[xX]\s).{{0,60}}{h}",
                                 evidence, re.I) is not None


CAP_SAID = re.compile(r"제공|지원|가능|기능|할 수 있|쓸 수 있")
CAP_SRC = re.compile(r"제공|지원|가능|기능|할 수|수 있|쓸 수|합니다|한다|된다|됩니다|씁니다|돌아|만듭|만든|"
                     r"provide|support|can |allow|enable", re.I)
FUTURE_SRC = re.compile(r"다음으로|다음 계획|예정|계획|할 수 있도록|목표|로드맵|준비 중|추가할|하나씩|TODO|"
                        r"coming soon|planned|roadmap|future work", re.I)
FUTURE_SAID = re.compile(r"계획|예정|목표|다음|앞으로|할 것|추진|로드맵|준비")


WINDOW = 2      # 근거 줄 앞뒤로 볼 줄 수


def cite_check(text: str, cited, src_lines: list[str], korean: bool = True, words_check: bool = True) -> list[str]:
    """모델이 댄 근거 줄과 문장을 맞춘다. ⓐ 줄이 있는가 ⓑ 문장의 내용어 대부분이 그 줄(앞뒤 한 줄)에 있는가
    ⓒ '제공·지원·가능' 이라 했는데 그 줄에 그런 말이 없는가, 원문 줄은 계획·예정인데 문장이 단정하는가."""
    nums = []
    for x in cited if isinstance(cited, list) else []:
        try:
            nums.append(int(str(x).strip().lstrip("Ll")))
        except ValueError:
            continue
    if not nums:
        return ["근거 줄 없음"]
    bad = [n for n in nums if not 1 <= n <= len(src_lines)]
    good = [n for n in nums if 1 <= n <= len(src_lines)]
    if not good:
        return [f"없는 줄 L{', L'.join(map(str, bad))}"]
    near, heads = [], []
    for n in good:
        near += src_lines[max(0, n - 1 - WINDOW):n + WINDOW]
        for j in range(n - 1, -1, -1):          # 그 줄이 든 절의 제목('## 다음 계획')
            if src_lines[j].lstrip().startswith("#"):
                heads.append(src_lines[j])
                break
    ctx = "\n".join(near)
    low = ctx.lower()
    out = []
    # 한글 낱말은 원문이 한국어일 때만 본다 — 영어 원문이면 한글은 모델의 번역어다
    words = [w for w in (_ko_stem(x) for x in KO_WORD.findall(text))
             if korean and len(w) >= 2 and w not in KO_PLAIN]
    words += [n for n in NAME.findall(text) if len(n) >= 3 and n.lower() not in COMMON_LATIN.lower().split()]
    missing = [w for w in dict.fromkeys(words)
               if not (w.lower() in low if re.match(r"[A-Za-z]", w) else _ko_near(w, ctx))]
    if words_check and words and len(missing) / len(set(words)) > 0.4:
        out.append(f"L{', L'.join(map(str, good))} 에 없음: {', '.join(missing[:4])}")
    if korean and CAP_SAID.search(text) and not CAP_SRC.search(ctx):   # 영어 원문이면 한국어 술어 대조는 못 한다
        out.append(f"L{good[0]} 에 '{CAP_SAID.search(text).group(0)}' 근거 없음")
    if FUTURE_SRC.search(ctx + "\n" + "\n".join(heads)) and not FUTURE_SAID.search(text):
        out.append(f"L{good[0]} 은 계획·예정인데 단정함")
    return out
# ---- END copied ----
