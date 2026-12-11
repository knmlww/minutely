# 양식 선택 · 녹음 종류 판별 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 양식 docx 없이 녹음만으로 txt 정리본을 만들고, 녹음 종류(회의 · 발표 · 대화)를 알아서 정해 그에 맞는 구성으로 쓴다.

**Architecture:** 판별과 글쓰기는 Claude 가 커맨드 절차(`claude/commands/minutely.md`)를 따라 한다. 파이썬은 판별 근거 하나(클로바 화자별 발화 비율)만 더 내고, 빈 문서 안내 문구를 고친다. 나머지는 문서다.

**Tech Stack:** Python 3.10+ 표준 라이브러리, Claude Code 슬래시 커맨드(마크다운)

**Spec:** `docs/superpowers/specs/2026-12-11-optional-template-and-recording-type-design.md`

## Global Constraints

- 종류는 셋 : `회의` / `발표` / `대화`
- txt 이름 : `<녹음 이름>_회의록.txt` / `<녹음 이름>_발표정리.txt` / `<녹음 이름>_대화정리.txt`, 녹음과 같은 폴더, 있으면 `-2`, `-3` … 을 붙인다(덮어쓰지 않음)
- 발표 쪽 문턱 : 한 화자가 글자 수 기준 70% 넘게 말함(내용과 함께 본다)
- 모르는 값은 `확인 필요`. "지어내지 않는다" 원칙 그대로
- 새 의존성 없음. 화자 구분 라이브러리(pyannote 등)를 넣지 않는다
- 한글이 든 `.ps1` 은 UTF-8 BOM(이번에는 `.ps1` 을 고치지 않는다)
- 코드를 고친 뒤 `py tests\test_selfcheck.py` (PATH 의 `python` 이 Store 연결용이면 `py`)
- 특정 회사 · 고객 · 양식에 맞춘 값을 넣지 않는다

## Review Focus

1. 클로바 발화가 whisper 구간 밖에만 있음(구간만 받아쓴 경우) → 대조 결과가 죽지 않고 `화자 0명` 으로 나온다 — Task 1 `test_speaker_share_edges`
2. 화자가 한 명뿐인 전사(강연) → `100%` 로 나온다 — Task 1 `test_speaker_share_edges`
3. 문장부호뿐인 발화(`...`) → 글자 수 0, 0 으로 나누다 죽지 않는다 — Task 1 `test_speaker_share_edges`
4. 같은 이름의 txt 가 이미 있음 → 덮어쓰지 않고 `-2` 를 붙인다 — Task 2 커맨드 절차, 확인 단계에서 읽어 본다
5. 인자로 받은 `.txt` 가 클로바 전사문인지 요약인지 → `참석자 1 00:14` 꼴 줄이 있으면 전사문, 없으면 요약 — Task 2 커맨드 절차

---

### Task 1: 화자별 발화 비율

**Files:**
- Modify: `src/minutely/compare.py` (`build` 의 `화자별 발화 수` 줄, 새 함수)
- Modify: `src/minutely/docx_form.py:256` (빈 문서 안내 문구)
- Test: `tests/test_selfcheck.py`

**Interfaces:**
- Produces: `compare.speaker_share(utts: list[dict]) -> list[tuple[str, int, float]]` — `(화자, 발화 수, 글자 비율 0~1)`, 비율 큰 차례. 글자 수는 `squash(text)` 길이. 전체 글자가 0 이면 비율은 모두 `0.0`.
- Produces: `compare.build` 결과 머리 한 줄 `화자 N명 · 발화 비율(글자 수) : 참석자 1 80% (2회), 참석자 2 20% (1회)` — 기존 `화자별 발화 수 :` 줄을 바꾼다. 비율은 반올림한 정수 %.

- [ ] **Step 1: 실패하는 시험 쓰기** — `tests/test_selfcheck.py`

```python
# test_compare 안, 기존 build 확인 뒤에
assert compare.speaker_share(utts) == [("참석자 1", 2, 0.8), ("참석자 2", 1, 0.2)]
assert "화자 2명 · 발화 비율(글자 수) : 참석자 1 80% (2회), 참석자 2 20% (1회)" in text

def test_speaker_share_edges():
    assert compare.speaker_share([]) == []
    assert compare.speaker_share([{"speaker": "참석자 1", "start": 0, "text": "혼자 말합니다"}]) == [("참석자 1", 1, 1.0)]
    assert compare.speaker_share([{"speaker": "A", "start": 0, "text": "..."}]) == [("A", 1, 0.0)]
    whisper = {"meta": {"start": 0, "end": 60, "model": "small", "recorded_at": None}, "segments": []}
    assert "화자 0명" in compare.build(whisper, [], [{"speaker": "A", "start": 600, "text": "구간 밖"}])
```

`test_fill_blank_page` 에 `assert "녹음 종류" in form.report()` 를 더한다. `__main__` 차례에 `test_speaker_share_edges()` 를 넣는다.

- [ ] **Step 2: 시험이 실패하는지 보기**

Run: `py tests\test_selfcheck.py`
Expected: `AttributeError: module 'minutely.compare' has no attribute 'speaker_share'`

- [ ] **Step 3: `speaker_share` 를 만들고 `build` 머리 줄을 바꾼다.** `Counter` 대신 화자별 (발화 수, 글자 수) 를 모아 비율을 낸다. 비율은 `round(x, 2)`.

- [ ] **Step 4: 빈 문서 안내 문구를 바꾼다** — `※ 표도 글자도 없는 빈 문서입니다. 녹음 종류(회의 · 발표 · 대화)에 맞는 기본 구성으로 작성하세요.`

- [ ] **Step 5: 시험 통과 보기**

Run: `py tests\test_selfcheck.py`
Expected: `ok`

- [ ] **Step 6: 커밋** — `git add src tests docs/superpowers` · 메시지 `대조 결과에 화자별 발화 비율 추가`

### Task 2: 커맨드 절차

**Files:**
- Modify: `claude/commands/minutely.md` (전체 손질)

**Interfaces:**
- Consumes: Task 1 의 `compare.txt` 머리 줄 `화자 N명 · 발화 비율(글자 수) : …`

- [ ] **Step 1: 앞머리** — `description: 녹음을 받아써서 회의록 · 발표 정리 · 대화 정리를 만든다. 양식(docx)을 주면 그 양식에, 없으면 txt 로. 클로바노트 전사문 · 요약이 있으면 함께 참고한다.` / `argument-hint: "[녹음 파일] [양식.docx] [클로바 전사문.txt] [클로바 요약.txt]"`. 제목 · 첫 문단도 맞춘다. `{{PYTHON}}` 자리는 그대로 둔다.

- [ ] **Step 2: 반드시 지킬 것** — 1번 "양식이 먼저다" 를 "녹음이 먼저다. 양식은 선택" 으로. "원본을 덮어쓰지 않는다" 에 txt 도 넣는다.

- [ ] **Step 3: 1단계 입력** — 인자를 확장자로 가른다(`.docx` 양식, 소리 · 영상 파일 녹음, `.txt` 는 `참석자 1 00:14` 꼴 줄이 있으면 전사문 · 없으면 요약). 녹음이 없으면 녹음부터 묻고, 나머지(양식 · 클로바 · 고유명사 · 알고 있는 사실, 종류를 알면 종류)는 한 번에 묻는다.

- [ ] **Step 4: 2단계 양식 분석** — 양식이 있을 때만. 기본 구성 블록을 "종류별 기본 구성" 섹션(새로)으로 옮겨 참조한다.

- [ ] **Step 5: 새 단계 "종류 정하기"** (대조 뒤, 정리 전) — 스펙 "종류 판별" 내용 그대로: 세 종류의 뜻, 화자 비율 70% 문턱, 섞였을 때, 사용자가 말해 준 종류 우선, 한 줄로 알리고 묻지 않고 진행.

- [ ] **Step 6: 종류별 기본 구성** — 스펙의 세 구성을 그대로. 회의는 주제별로, 발표는 흐름 순서대로, 대화는 화제별로 묶는다. 양식이 있으면 양식 구성을 따르고 종류는 무엇을 뽑을지에만 쓴다. 양식과 종류가 안 맞으면 채우되 보고에 적는다.

- [ ] **Step 7: 결과 만들기를 두 갈래로** — 양식 있음: 지금의 채우기 · 모양 확인 단계 그대로. 양식 없음: 스펙 "txt 결과" 대로 Write 로 쓴다(이름 · 덮어쓰지 않기 · 끝의 `[확인할 것]` · 번호 `1.` → `1)` → `-`). 모양 확인은 건너뛴다.

- [ ] **Step 8: 보고** — 판단한 종류와 이유, 만든 파일 경로(docx 또는 txt)를 더한다.

- [ ] **Step 9: 읽어 보기** — 처음부터 끝까지 읽어 단계 번호가 이어지고, "양식이 필수" 로 읽히는 문장이 남지 않았는지 본다. `rg -n "필수|양식이 먼저" claude/commands/minutely.md` 결과에서 녹음만 필수로 나오면 통과.

- [ ] **Step 10: 커밋** — 메시지 `/minutely : 양식은 선택, 없으면 txt. 녹음 종류(회의 · 발표 · 대화)를 알아서 정함`

### Task 3: 문서

**Files:**
- Modify: `CLAUDE.md` (개요, 하는 일 표, 사용법 · 끝나면 나오는 것, 양식을 다루는 방식 끝 문단, 한계)
- Modify: `README.md` (제목 줄, 소개, 기능 칸, mermaid, 빠른 시작, 준비물 표)
- Modify: `docs/GUIDE.md` (머리말, 준비물 표, 진행 과정 mermaid · 표, 결과물, 더 잘 쓰는 법에 "녹음 종류" 절)
- Modify: `pyproject.toml` (`description`)

- [ ] **Step 1: CLAUDE.md** — 동작이 바뀐 곳을 먼저 고친다(이 문서가 기준이다). "하는 일" 표에 "종류 정하기" 행을 넣고 커맨드 단계와 맞춘다. "양식에 본문 형식이 없으면 …" 문단을 종류별 기본 구성으로 바꾼다. 한계에 "화자 비율은 클로바 전사문이 있을 때만, 없으면 내용으로만 판별" 을 넣는다.
- [ ] **Step 2: README · GUIDE** — 양식이 필수로 읽히는 곳을 모두 선택으로. 결과물 표에 txt 를 더한다. GUIDE 에 녹음 종류 절(세 종류, 구성, "틀리면 '발표로 다시' 라고 말하기")을 넣는다.
- [ ] **Step 3: pyproject** — `description = "녹음을 받아써서 회의록 · 발표 정리 · 대화 정리를 만드는 도구(docx 양식 또는 txt) + Claude Code 슬래시 커맨드 /minutely"`
- [ ] **Step 4: 확인** — `rg -n "양식.*\(필수\)|필수.*양식|양식이 먼저" CLAUDE.md README.md docs/GUIDE.md claude` 결과가 비어 있으면 통과. `py tests\test_selfcheck.py` → `ok`.
- [ ] **Step 5: 커밋** — 메시지 `문서 : 양식 선택 · txt 결과 · 녹음 종류`
