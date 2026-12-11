# minutely — Claude Code 용 기술 문서

> 이 문서는 이 저장소에서 일하는 Claude Code 가 읽는 문서다. 사람이 보는 소개는 [README.md](README.md), 사용 안내는 [docs/GUIDE.md](docs/GUIDE.md) 에 있다. 동작 · 옵션 · 형식이 바뀌면 이 문서부터 고치고, 사람이 보는 두 문서에 영향이 있으면 함께 고친다.

## 이 저장소에서 일할 때

- **슬래시 커맨드 이름은 `/minutely`** 다. 정의는 [`claude/commands/minutely.md`](claude/commands/minutely.md) 이고, 설치 때 `{{PYTHON}}` 자리에 파이썬 전체 경로가 채워져 `~\.claude\commands\` 로 복사된다. 커맨드 절차를 바꾸면 이 문서의 "하는 일" 표도 맞춘다.
- 예전 이름 `/회의록작성` 은 더 쓰지 않는다. `scripts/install.ps1` 에 남은 `회의록작성` 은 예전 설치를 `.bak` 으로 치우는 코드라 지우지 않는다.
- **한글이 들어간 `.ps1` 은 UTF-8(BOM 있음)** 으로 저장한다(지금은 `scripts/install.ps1`). BOM 이 빠지면 Windows PowerShell 5.1 이 한글을 깨뜨린다. `src/minutely/render.ps1` 은 ASCII 만 쓰므로 BOM 이 없다. 한글을 넣게 되면 BOM 을 붙인다.
- 한글이 섞인 출력은 콘솔 대신 `--out` / `--report` 파일로 받아 읽는다.
- 코드를 고친 뒤에는 `python tests\test_selfcheck.py` 를 돌린다(PATH 의 `python` 이 Store 연결용이면 `py`).
- 특정 회사 · 고객 · 양식에 맞춘 값을 코드나 문서에 넣지 않는다. 이 도구는 어떤 양식에도 쓰는 범용 도구다.

## 개요

회의 녹음을 받아써서 **어떤 회의록 양식(docx)이든** 그 양식에 맞춰 채워 주는 도구. faster-whisper 받아쓰기, docx 양식 분석 · 채우기, 클로바 전사문 대조를 파이썬 명령으로 제공하고, Claude Code 슬래시 커맨드 `/minutely` 가 이를 엮어 회의록 한 편을 끝까지 만든다.

- 특정 회사 · 특정 양식에 묶여 있지 않다. 양식은 도구 안에 없고, 쓸 때마다 **양식 docx 를 먼저** 받는다(지난 회의록, 빈 양식, 빈 문서 모두 된다).
- 각 단계는 Claude Code 없이도 명령 하나씩 따로 쓸 수 있다([명령을 따로 쓰기](#명령을-따로-쓰기)).
- 클로바노트에서 내보낸 **전사문 · AI 요약이 있으면** 함께 받아 참고한다. 없어도 끝까지 동작한다.
- 자료에 없는 값(참석자 이름, 시각, 담당자 등)은 지어내지 않고 `확인 필요` 로 적는다.
- 양식과 기존 회의록은 덮어쓰지 않는다. 늘 새 파일로 만든다.

## 하는 일

| 단계 | 내용 |
|---|---|
| 1. 입력 | 회의록 양식 docx(필수) → 녹음 파일(필수) → 클로바 전사문 · 요약(선택) → 고유명사 · 알고 있는 사실(선택) |
| 2. 양식 분석 | docx 에서 자리 주소(표 · 행 · 셀, 표 밖 문단)와 문단 서식 유형을 뽑는다. 어느 자리에 무엇을 넣을지는 Claude 가 정하고, 못 정하면 묻는다 |
| 3. 받아쓰기 | faster-whisper. 고유명사를 힌트로 준다 |
| 4. 대조 | 클로바 전사문이 있으면 1분 단위로 나란히 놓고 어긋나는 시간대를 표시한다. 화자 · 시각은 클로바, 낱말은 견줘서 정한다 |
| 5. 작성 | 양식의 문단 서식을 복제해 채운다. 양식이 지난 회의록이면 그 작성 방식(번호 체계, 끝맺음, 빈 줄)을 따른다 |
| 6. 확인 | 만든 docx 를 쪽별 그림으로 바꿔 살펴보고, 사용자가 고칠 항목을 보고한다 |

양식에 본문 형식이 없으면(빈 양식 · 빈 문서) **회의 내용 정리 → 추후 협의사항 → 상대의 요구사항** 차례로 쓴다.

## 요구 사항

- Windows 10 / 11 (설치 스크립트와 모양 확인이 PowerShell 을 쓴다. 파이썬 부분은 운영체제를 가리지 않는다)
- Python 3.10 이상
- Claude Code
- (선택) Microsoft Word — 만든 문서의 모양 확인에 쓴다. 없으면 그 단계만 건너뛴다
- (선택) NVIDIA GPU + CUDA — 있으면 자동으로 쓴다
- ffmpeg 는 필요 없다

디스크 : 파이썬 패키지 약 300MB, 모델 `small` 약 0.5GB (`large-v3-turbo` 는 약 1.6GB).

## 설치

이 폴더를 내려받은 뒤 PowerShell 에서 한 줄:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

차례로 다음을 한다.

1. **패키지 설치** — `python -m pip install -e .` (이 폴더를 가리키는 설치라 폴더를 지우거나 옮기면 다시 설치해야 한다)
2. **슬래시 커맨드 복사** — `claude\commands\minutely.md` → `~\.claude\commands\`. 이때 쓸 파이썬의 전체 경로를 커맨드 안에 적어 넣는다. 같은 이름의 파일이 있으면 `.bak` 으로 남긴다. 예전 이름 `회의록작성.md` 가 있으면 `회의록작성.md.bak` 으로 치운다
3. **모델 미리 받기** — `small` 을 Hugging Face 기본 캐시(`~\.cache\huggingface\hub`)에 받는다

| 옵션 | 뜻 |
|---|---|
| `-Python <경로>` | 쓸 파이썬. PATH 의 `python` 이 Microsoft Store 연결용 가짜일 때 실제 `python.exe` 경로를 준다 |
| `-SkipPipInstall` | 1단계 건너뛰기 |
| `-SkipPrefetch` | 3단계 건너뛰기 (첫 사용 때 받는다) |
| `-PrefetchModel large-v3-turbo` | 미리 받을 모델 바꾸기 |
| `-CommandsDir <폴더>` | 커맨드를 둘 폴더 바꾸기 |

설치 뒤 Claude Code 를 새로 열면 `/minutely` 가 보인다.

> 예전 이름 `/회의록작성` 으로 쓰던 사람은 설치 스크립트를 다시 돌리면 된다. 하는 일은 같고 이름만 바뀌었다.

지울 때 : `python -m pip uninstall minutely`, `~\.claude\commands\minutely.md` 삭제, 모델은 `~\.cache\huggingface\hub\models--Systran--faster-whisper-small` 삭제.

## 사용법

### 슬래시 커맨드

```
/minutely
/minutely "C:\문서\회의록_양식.docx" "C:\녹음\회의.m4a" "C:\녹음\회의.txt"
```

인자 없이 불러도 된다. 양식을 먼저 묻고, 그다음 녹음과 선택 자료를 한 번에 묻는다. 절차 전체는 [`claude/commands/minutely.md`](claude/commands/minutely.md) 에 있다.

끝나면 나오는 것:

- 회의록 docx — 양식과 같은 폴더에 새 이름으로
- `<녹음 이름>.whisper.txt` · `.whisper.json` — 받아쓴 글. 녹음과 같은 폴더
- 보고 — `확인 필요` 로 적은 값, 뜻을 알 수 없었던 시간대, 표기가 갈린 고유명사

### 명령을 따로 쓰기

```powershell
# 받아쓰기
python -m minutely "회의.m4a" --hotwords "가나상사, 재고현황 화면"
python -m minutely "회의.m4a" --recommend            # 길이 · 추천 모델 · 예상 시간만
python -m minutely "회의.m4a" --start 600 --end 900  # 10분 ~ 15분 구간만

# 양식 분석 · 채우기
python -m minutely.docx_form inspect "양식.docx" --out form.txt
python -m minutely.docx_form fill "양식.docx" fill.json "새 회의록.docx" --report report.txt

# 클로바 전사문과 대조
python -m minutely.compare "회의.whisper.json" "회의.txt" --out compare.txt

# 쪽별 그림으로 (Word 필요)
python -m minutely.render "새 회의록.docx" png
```

받아쓰기 옵션:

| 옵션 | 기본 | 뜻 |
|---|---|---|
| `--model` | `auto` | `auto` 는 GPU 면 `large-v3`, CPU 면 `small`(3시간 넘는 녹음은 `base`). 그 밖에 `tiny` `medium` `large-v3-turbo` |
| `--hotwords` / `--hotwords-file` | 없음 | 고유명사 힌트. 사용자가 확실히 아는 낱말만 넣는다 |
| `--start` / `--end` | 전체 | 받아쓸 구간(초) |
| `--device` / `--compute-type` | `auto` | CUDA 가 잡히면 `cuda` + `float16`, 아니면 `cpu` + `int8` |
| `--batched` | `auto` | 묶음 처리. GPU 에서만 켠다(아래 "걸리는 시간" 참고) |
| `--threads` | `0` | CPU 스레드 수. 0 은 라이브러리 기본값 |
| `--lang` | `ko` | 언어. `auto` 는 자동 감지 |
| `--out-base` | `<녹음 이름>.whisper` | 결과 파일 이름의 앞부분 |
| `--overwrite` | 끔 | 결과 파일이 있어도 다시 만든다 |

## 양식을 다루는 방식

`inspect` 는 양식에서 두 가지를 뽑는다.

- **자리 주소** — `T1.R3.C2`(1번째 표 3행 2번째 셀), `B4`(표 밖 4번째 문단)
- **문단 유형** — `P1`, `P2` … 양식에 실제로 쓰인 서식 묶음(들여쓰기, 글머리표, 굵기, 글자 크기)

`fill` 은 `fill.json` 에 적힌 자리만 바꾸고 나머지는 양식 그대로 둔다.

```json
{
  "fill": {
    "T1.R3.C2": "2026년 3월 4일 14:00 ~ (끝난 시각 확인 필요)",
    "T1.R9.C1": [{"type": "P9", "text": "1. 첫 주제"}, {"type": "P10", "text": "1) 항목"}, ""]
  },
  "rows": [{"row": "T2.R2", "through": "T2.R4", "values": [["1", "견적 보내기", "확인 필요"]]}],
  "replace": [{"old": "2026-01-01", "new": "2026-03-04", "part": "word/header1.xml"}]
}
```

- `fill` — 그 자리의 문단을 새 문단으로 바꾼다. 문단마다 양식의 유형을 고른다
- `rows` — 줄 수가 회의마다 달라지는 표. 한 행을 본으로 삼아 값의 줄 수만큼 행을 만든다
- `replace` — 글자 한 군데만 바꾼다. 머리글의 날짜 같은 곳에 쓴다
- 빈 양식 · 빈 문서처럼 알맞은 유형이 없을 때는 `bold` · `indent` · `align` 으로 조금 바꿀 수 있다

## 걸리는 시간

아래는 노트북 한 대에서 잰 값이다(Intel Core Ultra 7 155H 16코어, RAM 16GB, GPU 없음, `int8`, 순차 처리).

| 무엇 | 걸린 시간 |
|---|---|
| 설치 — 패키지 | 약 2분 |
| 설치 — `small` 모델 받기 | 약 1분 15초 |
| 55분짜리 m4a 풀기 | 8 ~ 25초 |
| 모델 읽기 | `small` 2 ~ 6초, `large-v3-turbo` 9 ~ 18초 |
| **말이 많은 5분 받아쓰기 — `small`** | **397초** (녹음 길이의 1.3배) |
| **말이 많은 5분 받아쓰기 — `large-v3-turbo`** | **967초** (녹음 길이의 3.2배) |
| 말이 많은 1분만 따로 — `small` | 24 ~ 78초 (잴 때마다 다름) |
| 같은 1분, `small` 묶음 처리(`--batched on`) | 115 ~ 136초 |
| 2쪽 문서 모양 확인 | 13초 |

- 이 값으로 어림하면 **1시간 회의는 `small` 로 1시간 20분쯤, `large-v3-turbo` 로 3시간 남짓** 이다. 55분 녹음 전체를 처음부터 끝까지 돌려 잰 값은 아니다.
- 1분만 따로 재면 더 빠르게 나온다. 노트북은 오래 돌수록 느려졌고, 그래서 긴 녹음의 어림에는 5분 구간 값을 썼다. 데스크톱이나 GPU 가 있는 PC 는 이보다 빠를 것이다(재 보지 못했다).
- 받아쓰기는 백그라운드로 돌아가므로 그동안 PC 를 써도 된다. 다만 다른 무거운 일을 같이 하면 더 느려진다.
- 묶음 처리는 CPU 에서 순차 처리보다 느렸다. 그래서 GPU 에서만 기본으로 켠다.
- 정확도 : 같은 5분 구간에서 `small` 은 낱말을 많이 틀렸고 72문장 중 17문장에 `(?)` 가 붙었다. `large-v3-turbo` 는 뜻이 통하는 문장을 냈고 71문장 중 12문장에 `(?)` 가 붙었다. 클로바 전사문과의 1분 단위 일치도는 `small` 0.19 ~ 0.76, `large-v3-turbo` 0.60 ~ 0.80 이었다.
- `--recommend` 가 알려 주는 예상 시간은 이 표에서 나온 어림값이다.

## 한계

- **docx 만** 다룬다. `.doc` · `.hwp` 는 Word 에서 docx 로 저장해서 쓴다.
- 표 안에 또 표가 있는 셀, 세로로 병합되어 이어지는 셀은 채우지 못한다.
- 한 문단 안에 서식이 섞여 있어도(굵은 글자 + 보통 글자) 새로 쓴 문단은 한 가지 서식만 가진다. 그런 자리는 `replace` 로 글자만 바꾼다.
- 클로바노트 전사문은 `참석자 1 00:14` 줄 뒤에 발화가 오는 내보내기 형식만 읽는다. 다른 형식이면 대조 없이 파일을 그대로 읽어 참고한다.
- 대조는 1분 단위다. 문장이 경계에 걸치면 일치도가 조금 낮게 나온다.
- `small` 은 고유명사와 전문 용어를 자주 틀린다. 클로바 전사문이 없으면 `--model large-v3-turbo` 를 권한다.
- 화자 구분은 클로바 전사문이 있을 때만 된다.
- 받아쓰기는 PC 안에서 돈다. 다만 받아쓴 글과 양식의 내용은 Claude Code 대화에 올라간다.

## 문제 해결

| 증상 | 할 일 |
|---|---|
| 설치 때 "파이썬 3.10 이상을 실행하지 못했습니다" | `python` 이 Store 연결용 가짜일 수 있다. `-Python "C:\...\python.exe"` 로 실제 경로를 준다 |
| 모델 받기가 5분 넘게 멈춤 | 멈추고 `~\.cache\huggingface\hub\models--Systran--faster-whisper-<모델>` 을 지운 뒤 다시 한다 |
| 모양 확인이 "SKIP" 으로 끝남 | Word 가 없는 PC 다. 문서를 직접 열어 확인한다 |
| 콘솔의 한글이 깨짐 | 파일은 UTF-8 로 정상이다. `--out` · `--report` 로 받은 파일을 본다 |
| `결과 파일이 이미 있습니다` | 전에 받아쓴 결과가 있다. 그대로 쓰거나 `--overwrite` |

## 폴더 구조

```
minutely/
├── CLAUDE.md                       이 문서 (Claude Code 용 기술 문서)
├── README.md                       GitHub 첫 화면 소개
├── docs/GUIDE.md                   사용자 가이드
├── claude/commands/minutely.md     슬래시 커맨드 /minutely 정의 (절차 전체)
├── scripts/install.ps1             설치
├── src/minutely/
│   ├── transcribe.py               받아쓰기 (python -m minutely)
│   ├── docx_form.py                양식 분석 · 채우기
│   ├── compare.py                  클로바 전사문과 대조
│   ├── render.py · render.ps1      Word 로 PDF → 쪽별 PNG
│   └── __init__.py · __main__.py
├── tests/test_selfcheck.py         지어낸 양식으로 하는 자체 점검
└── pyproject.toml
```

## 자체 점검

```powershell
python tests\test_selfcheck.py
```

지어낸 양식(기본 정보 표, 줄이 늘어나는 표, 빈 문서)으로 채우기와 대조가 깨지지 않았는지 본다. 받아쓰기 엔진은 쓰지 않으므로 몇 초면 끝난다. 폴더를 인자로 주면 시험에 쓴 가상 양식과 결과 docx 를 그곳에 남긴다.
