<div align="center">

# 🎙️ minutely

### 녹음 → **회의록 · 발표 정리 · 대화 정리**

녹음 파일만 주면 받아쓰고, 회의인지 발표인지 대화인지 알아보고, 정리해 줍니다.<br>
양식(docx)을 주면 **내 양식 그대로** 채우고, 없으면 txt 로 만들어요. Claude Code 에서 `/minutely` 한 줄이면 됩니다.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Claude Code](https://img.shields.io/badge/Claude%20Code-%2Fminutely-D97757?logo=anthropic&logoColor=white)
![faster-whisper](https://img.shields.io/badge/STT-faster--whisper-4B8BBE)
![docx](https://img.shields.io/badge/%EC%96%91%EC%8B%9D-.docx-2B579A?logo=microsoftword&logoColor=white)

[**빠른 시작**](#-빠른-시작) · [**사용 가이드**](docs/GUIDE.md) · [**기술 문서**](CLAUDE.md)

</div>

---

## ✨ 이런 걸 해요

<table>
<tr>
<td width="50%" valign="top">

### 📄 어떤 양식이든
회사마다 다른 회의록 양식을 그대로 씁니다. **지난 회의록**을 주면 칸 위치는 물론 번호 매기는 법, 문장 끝맺음, 빈 줄까지 따라 써요.

</td>
<td width="50%" valign="top">

### 🔒 녹음은 내 PC 에서
받아쓰기는 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 로 **내 컴퓨터 안에서** 돌아요. 녹음 파일을 어디에도 올리지 않습니다.

</td>
</tr>
<tr>
<td valign="top">

### 🚫 지어내지 않아요
녹음에 없는 참석자 이름, 시각, 담당자는 추측하지 않고 `확인 필요` 로 남겨 두고, 끝나면 확인할 목록을 모아 알려 줘요.

</td>
<td valign="top">

### 🗒️ 클로바노트와 함께
클로바노트 전사문이 있으면 1분 단위로 나란히 견줘서 **화자 · 시각 · 낱말**을 더 정확하게 잡아요. 없어도 끝까지 동작합니다.

</td>
</tr>
<tr>
<td valign="top">

### 🛡️ 원본은 그대로
양식과 지난 회의록은 절대 덮어쓰지 않아요. 언제나 **새 파일**로 만듭니다.

</td>
<td valign="top">

### 👀 모양까지 확인
만든 문서를 쪽별 그림으로 바꿔 표가 깨지거나 번호가 겹친 곳이 없는지 스스로 살펴봅니다. *(Word 가 있을 때)*

</td>
</tr>
<tr>
<td valign="top">

### 🧭 회의 · 발표 · 대화를 알아서
녹음 내용과 (클로바가 있으면) 화자별 발화 비율을 보고 종류를 정해요. 회의는 주제별로, 발표는 흐름 순서대로, 대화는 화제별로 정리합니다.

</td>
<td valign="top">

### 📝 양식이 없어도
양식이 없으면 녹음 옆에 `회의.m4a` → `회의_회의록.txt` 처럼 txt 로 만들고, 끝에 **확인할 것**을 모아 둬요.

</td>
</tr>
</table>

---

## 🔄 어떻게 동작하나요

```mermaid
flowchart LR
    R["🎙️ 녹음 파일"] --> W
    T["📄 양식 .docx<br/>(선택)"] -.-> S
    C["🗒️ 클로바 전사문<br/>(선택)"] -.-> M
    S["🔍 양식 분석<br/>칸 · 서식 · 작성 방식"] -.-> F
    W["⌨️ 받아쓰기<br/>faster-whisper"] --> M
    M["⚖️ 대조<br/>화자별 발화 비율"] --> K
    K["🧭 종류 정하기<br/>회의 · 발표 · 대화"] --> F
    F["✍️ 정리 · 쓰기"] --> O["✅ 양식대로 .docx 또는 .txt<br/>+ 확인할 목록"]
```

---

## 🚀 빠른 시작

**1. 설치** — 이 저장소를 내려받고, 그 폴더의 PowerShell 에서:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

**2. 실행** — Claude Code 를 새로 열고:

```
/minutely
```

**3. 답하기** — minutely 가 녹음과 양식 · 클로바 자료를 한 번에 물어봐요. 녹음만 있으면 돼요. 없는 건 "없음" 이면 됩니다.

```
/minutely "C:\녹음\회의.m4a"
/minutely "C:\녹음\회의.m4a" "C:\문서\지난주_회의록.docx" "C:\녹음\회의.txt"
```

> [!TIP]
> 처음이라면 **[사용 가이드](docs/GUIDE.md)** 를 먼저 보세요. 준비물, 모델 고르는 법, 결과 확인하는 법을 차근차근 설명합니다.

---

## 📋 준비물

| | 필수 | 선택 |
|---|---|---|
| **환경** | Windows 10 / 11 · Python 3.10+ · Claude Code | Microsoft Word (모양 확인) · NVIDIA GPU (빠른 받아쓰기) |
| **입력** | 녹음 파일 (m4a, mp3, wav, mp4 …) | 양식 `.docx` · 클로바노트 전사문 · AI 요약 · 고유명사 · 참석자 등 아는 사실 |

ffmpeg 는 필요 없어요. 디스크는 약 1GB (기본 모델 기준) 를 씁니다.

---

## ⏱️ 얼마나 걸리나요

GPU 없는 노트북(Intel Core Ultra 7, RAM 16GB)에서 1시간 회의 기준 어림값이에요.

| 모델 | 걸리는 시간 | 이럴 때 |
|---|---|---|
| ⚡ `small` | 약 1시간 20분 | 클로바 전사문이 있을 때 |
| 🎯 `large-v3-turbo` | 3시간 남짓 | 클로바 전사문이 없을 때 (추천) |
| ✂️ 필요한 구간만 | 가장 빠름 | 클로바 전사문이 있는 긴 회의 |

받아쓰기는 뒤에서 돌아가니 그동안 PC 를 써도 됩니다. GPU 가 있으면 훨씬 빨라요.

---

## ⚠️ 알아 두세요

- 양식은 `.docx` 만 다뤄요. `.hwp` · `.doc` 는 docx 로 저장해서 쓰거나, 양식 없이 txt 로 받으세요.
- 받아쓴 글과 양식 내용은 회의록을 쓰기 위해 **Claude Code 대화에 올라갑니다.** 회사 보안 규정을 먼저 확인하세요.
- 화자 구분은 클로바노트 전사문이 있을 때만 돼요.
- 표 안의 표, 세로로 병합된 셀은 채우지 못해요.

---

## 📚 문서

| 문서 | 누가 · 무엇을 |
|---|---|
| 📘 [**docs/GUIDE.md**](docs/GUIDE.md) | **사용자** — 설치부터 첫 회의록, 팁, FAQ, 문제 해결까지 |
| 🤖 [**CLAUDE.md**](CLAUDE.md) | **Claude Code · 개발자** — 동작 방식, 명령과 옵션, `fill.json` 형식, 측정값, 한계 |
| ⚙️ [**claude/commands/minutely.md**](claude/commands/minutely.md) | `/minutely` 커맨드의 전체 절차 |

<details>
<summary><b>📁 폴더 구조</b></summary>

```
minutely/
├── README.md                     이 문서
├── CLAUDE.md                     Claude Code 용 기술 문서
├── docs/GUIDE.md                 사용자 가이드
├── claude/commands/minutely.md   슬래시 커맨드 /minutely
├── scripts/install.ps1           설치 스크립트
├── src/minutely/                 받아쓰기 · 양식 분석/채우기 · 대조 · 모양 확인
├── tests/test_selfcheck.py       자체 점검
└── pyproject.toml
```

</details>

---

<div align="center">
<sub>Built with <a href="https://github.com/SYSTRAN/faster-whisper">faster-whisper</a> and <a href="https://claude.com/claude-code">Claude Code</a></sub>
</div>
