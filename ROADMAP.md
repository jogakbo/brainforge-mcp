# brainforge-mcp Roadmap

## 비전

brainforge-mcp 하나만 설치하면, 누구나 Karpathy의 LLM Wiki 패턴 기반 개인 지식 베이스를 갖출 수 있는 시스템.

```
사용자가 할 일: MCP 클라이언트 설정 + 원본 파일 넣기
brainforge-mcp가 할 일: 나머지 전부
```

---

## Phase 1: 핵심 그래프 도구 ✅ 완료

| 도구 | 상태 | 설명 |
|------|------|------|
| `explain_node` | ✅ | 노드 프로파일 — 위치 분석, 인과 역할, 성장 제안 |
| `find_path` | ✅ | 두 개념 간 최단 경로 — 연결 강도, 매개 노드 해석 |
| `causal_chain` | ✅ | 인과 네트워크 — 상류/하류, 관계 자연어 해석 |
| `graph_summary` | ✅ | 위키 건강 리포트 — 규모, 밀도, 행동 제안 |
| `rebuild_graph` | ✅ | 그래프 재빌드 |
| `init` | ✅ | 볼트 초기화 (폴더 구조 + 템플릿) |
| PyPI 배포 | ✅ | `uvx brainforge-mcp`로 설치 가능 |

---

## 0.2 상태 (2026-12-05)

| 항목 | 상태 |
|---|---|
| `ingest` (2-1) | ✅ 0.2 — 미처리 raw 파일과 작성 안내 |
| `query` (2-2) | ✅ `search_wiki` + `read_page` + `cite_check` 로 대체 (읽을 목록 → 본문 → 인용 확인, 출처 줄 위치) |
| `lint` (2-3) | ✅ `lint_wiki` |
| `output` (2-4) | 미착수 |
| CONTEXT.md · Clipper 템플릿 (2-5) | ✅ `init` 이 만든다 |
| `suggest_links` (3) | ✅ 0.2 |
| 위키 변경 자동 반영 | ✅ 0.2 |
| 영어 인과 관계어 | 예정 |

## 0.3 계획 (2026-12-16)

방향: 에이전트가 위키를 **근거로** 답하고, 그 인용·근거가 맞는지 **기계가** 확인한다(틀린 것을 센다).

| 항목 | 상태 |
|---|---|
| 엔진 동기화 — 정본은 조각보 knowledge-base `scripts/` | 진행: 따옴표 날짜(KB f506217), 허브 단독 링크 제안 거절(KB D36) 반영. `tests/test_v03_engine_sync.py` 가 옮긴 동작을 고정 |
| 허브 개념 | 그래프에서 가장 많이 연결된 개념 5개 + 사용자 지정(`--hubs`, `LINK_REVIEW_HUBS`). `suggest_links` 는 허브만 있는 후보를 내지 않음 |
| 자료 종류(source_kind)·줄 단위 출처 꼬리표 〔kind:…〕 검사 | ✅ 0.3.1 — `wiki-lint.json` 의 `"source_kind": true`·`"line_kind": true` 로 켜는 선택 검사(기본 끔) |
| `verify_answer` — 답의 인용 줄과 문장을 대조 | 완료(Unreleased) — 수치·이름·'없음' 주장 |
| `check_page` — 문서 한 장의 수치·이름을 출처와 대조 | 완료(Unreleased) — engines/grounding(+선택 grounding_ko) |
| `read_page` 에 줄마다 출처 종류(kind) | 일부 — 페이지 source_kind 를 read_page 머리줄·search_wiki 에 표시. 줄 단위 〔kind:…〕 꼬리표는 lint 선택 검사(0.3.1); read_page 줄별 표시는 아직 |

## Phase 2: 워크플로우 도구 (원래 계획)

### 2-1. `ingest` — 원본 → 위키 인제스트

**MCP 도구가 하는 일:**
- raw/ 스캔 → log.md와 대조 → 미인제스트 파일 탐지
- 원본 파일 읽기 → 핵심 주장, 엔티티, 개념 추출
- 위키 페이지 생성 가이드 (구조화된 JSON/마크다운) 반환

**LLM이 하는 일:**
- MCP가 반환한 가이드를 보고 실제 위키 페이지 파일 생성
- 위키링크, 인과 관계 callout 삽입
- index.md, log.md 갱신

**구현 계획:**
```python
@mcp.tool
def ingest(file_path: str) -> str:
    """raw/ 파일을 읽고 위키 페이지 생성 가이드를 반환한다."""
    # 1. 파일 읽기
    # 2. frontmatter 파싱
    # 3. 기존 위키와 중복 확인
    # 4. 생성해야 할 페이지 목록 + 템플릿 반환
```

### 2-2. `query` — 위키 기반 질의응답

**MCP 도구가 하는 일:**
- 질문 키워드로 index.md + graph.json 탐색
- 관련 위키 페이지 내용 수집
- 인과 관계 체인 추적
- 답변에 필요한 소스 자료를 구조화하여 반환

**LLM이 하는 일:**
- MCP가 반환한 소스를 종합하여 답변 생성
- 출처 인용 (`[[페이지명]]`)
- 가치 있는 답변은 syntheses/에 저장

**구현 계획:**
```python
@mcp.tool
def query(question: str) -> str:
    """위키 기반으로 질문에 답변할 소스를 수집한다."""
    # 1. 키워드 추출
    # 2. index.md에서 관련 페이지 탐색
    # 3. graph.json에서 연결 노드 확장
    # 4. 관련 페이지 내용 + 인과 관계 반환
```

### 2-3. `lint` — 위키 건강 점검

**MCP 도구가 하는 일:**
- 깨진 위키링크 탐지
- 고아 페이지 (인바운드 링크 없음) 탐지
- 미해결 노드 (참조되지만 페이지 없음) 목록
- frontmatter 필수 필드 누락 확인
- 인과 관계 순환/상충 탐지
- 수정 가이드 반환

**LLM이 하는 일:**
- 자동 수정 가능한 항목 실행 (index 누락 추가, frontmatter 보완)
- 사용자 판단 필요한 항목 보고

**구현 계획:**
```python
@mcp.tool
def lint() -> str:
    """위키 전체를 스캔하여 건강 점검 결과를 반환한다."""
    # 1. 모든 위키 페이지 스캔
    # 2. 위키링크 무결성 점검
    # 3. frontmatter 점검
    # 4. 인과 관계 점검
    # 5. 수정 가이드 반환
```

### 2-4. `output` — 위키 → 결과물 생성

**MCP 도구가 하는 일:**
- 요청된 주제의 관련 위키 페이지 수집
- 인과 관계 체인으로 논리 구조 파악
- 블로그/포트폴리오/발표자료 생성에 필요한 소스 + 구조 가이드 반환

**LLM이 하는 일:**
- 가이드를 보고 실제 마크다운 결과물 생성
- 위키링크를 일반 링크로 변환 (외부 공개용)

**구현 계획:**
```python
@mcp.tool
def output(topic: str, output_type: str = "blog") -> str:
    """위키 기반으로 결과물 생성 가이드를 반환한다."""
    # 1. 관련 위키 페이지 수집
    # 2. 인과 관계 체인 추적
    # 3. 유형별 구조 템플릿 적용
    # 4. 소스 + 구조 가이드 반환
```

---

## Phase 2-5: Context 템플릿 + Obsidian 통합

### CONTEXT.md 템플릿
`init` 시 생성. 사용자가 커스터마이징하면 ingest/query/output 시 LLM에게 컨텍스트로 제공.

```markdown
# 나의 세컨드 브레인 컨텍스트

## 나는 누구인가
- 이름: (이름)
- 분야: (관심 분야)
- 목표: (이 위키로 달성하고 싶은 것)

## 위키 운영 규칙
- 언어: 한국어 / English
- 톤: 간결 / 상세
- 핵심 우선: Kernel(핵심)을 먼저, 세부사항은 그 다음
- 위키링크: [[슬러그]] 형태로 통일 (대문자/공백 사용 금지)

## 인과 관계 컨벤션
- 허용 관계: 가능하게 함, 성능 향상, 기반이 됨, 발전시킴, ...
- 신뢰도: 높음/중간/낮음
```

### Obsidian Web Clipper 템플릿
`init` 시 `.templates/` 폴더에 생성. Obsidian Web Clipper에서 바로 사용 가능.

- `article-clipper.json` — 웹 기사 클리핑 → raw/articles/
- `research-clipper.json` — 논문 클리핑 → raw/papers/
- `youtube-clipper.json` — 유튜브 클리핑 → raw/transcripts/

---

## Phase 3: 고급 기능

| 도구 | 설명 |
|------|------|
| `search` | 키워드 기반 위키 전문 검색 |
| `suggest_links` | 고아 노드에 대한 연결 제안 |
| `cluster` | 관련 개념 클러스터 자동 탐지 (networkx) |
| `timeline` | 시간순 인제스트 이력 조회 |
| `diff_since` | 특정 날짜 이후 변경사항 요약 |
| `export_blog` | 위키 → Jekyll/Hugo 포스트 자동 변환 |

---

## 목표 UX

```bash
# 1. 설치 (한 줄)
uvx brainforge-mcp init ~/my-brain

# 2. MCP 등록 (한 줄)
# mcp.json에 추가

# 3. 원본 넣기
# Obsidian Web Clipper로 기사 클리핑 → raw/articles/에 자동 저장

# 4. 채팅에서 모든 것
"인제스트해줘"          → ingest 도구
"LoRA가 뭐야?"         → query 도구
"위키 정리해줘"         → lint 도구
"블로그 포스트 만들어줘" → output 도구
"위키 상태 어때?"       → graph_summary 도구
```
