"""클로바노트 전사문과 whisper 전사를 시간대별로 나란히 놓는다.

    python -m minutely.compare <녹음.whisper.json> <클로바 전사문.txt> --out 대조.txt [--window 60] [--threshold 0.5]

화자 · 시각은 클로바 것을 쓰고, 낱말은 두 전사를 견줘 정하기 위한 자료다.
두 전사가 많이 어긋나거나 whisper 가 스스로 믿지 못한 시간대에는 [확인 필요 후보] 를 붙인다.
"""

import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from .transcribe import fmt_time

# 클로바노트 내보내기 : "참석자 1 00:14" 한 줄 뒤에 발화가 온다(1시간이 넘으면 1:02:03)
HEAD = re.compile(r"^(?P<spk>\S.*?)\s+(?P<t>(?:\d{1,2}:)?\d{1,2}:\d{2})\s*$")


def to_sec(t):
    sec = 0
    for part in t.split(":"):
        sec = sec * 60 + int(part)
    return sec


def parse_clova(text):
    """(머리글 줄들, [{speaker, start, text}])"""
    header, utts, cur = [], [], None
    for line in text.lstrip("﻿").splitlines():
        line = line.strip()
        m = HEAD.match(line)
        if m:
            cur = {"speaker": m.group("spk"), "start": to_sec(m.group("t")), "text": ""}
            utts.append(cur)
        elif cur is None:
            if line:
                header.append(line)
        elif line:
            cur["text"] = (cur["text"] + " " + line).strip()
    return header, [u for u in utts if u["text"]]


def squash(s):
    return re.sub(r"[\W_]+", "", s)


def similarity(a, b):
    a, b = squash(a), squash(b)
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def speaker_share(utts):
    """[(화자, 발화 수, 글자 비율 0~1)] 비율 큰 차례. 한 사람이 대부분을 말하면 발표 쪽이라는 근거가 된다.
    발화 수 대신 글자 수로 재는 것은 긴 독백을 드러내기 위해서다."""
    count, chars = Counter(), Counter()
    for u in utts:
        count[u["speaker"]] += 1
        chars[u["speaker"]] += len(squash(u["text"]))
    total = sum(chars.values())
    share = [(s, count[s], round(chars[s] / total, 2) if total else 0.0) for s in count]
    return sorted(share, key=lambda x: -x[2])


def share_line(utts):
    share = speaker_share(utts)
    return f"화자 {len(share)}명 · 발화 비율(글자 수) : " + ", ".join(f"{s} {r:.0%} ({n}회)" for s, n, r in share)


def build(whisper, header, utts, window=60, threshold=0.5):
    meta, segs = whisper["meta"], whisper["segments"]
    start, end = meta.get("start", 0), meta.get("end", max([s["end"] for s in segs], default=0))
    every = utts
    utts = [u for u in utts if start <= u["start"] < end]  # whisper 가 일부 구간만 받아썼으면 그 구간만 견준다
    hours = end >= 3600
    out = ["# 전사 대조 (클로바노트 ↔ whisper)", ""]
    out += ["클로바 머리글 : " + " | ".join(header), f"whisper : {meta.get('model')} / 녹음 시각 {meta.get('recorded_at')}"]
    out.append(share_line(utts))
    if len(utts) < len(every):  # 구간만 받아썼으면 녹음 종류를 정할 수 있게 클로바 전체의 비율도 적는다
        out.append("클로바 전체 : " + share_line(every))
    out.append("")
    flagged = []
    # ponytail: 시간 창을 고정 길이로 자른다. 창 경계에 걸친 문장은 양쪽에 나뉘어 일치도가 조금 낮게 나온다.
    #           더 촘촘한 대조가 필요하면 --window 를 줄이거나 낱말 단위 정렬로 바꾼다.
    w = int(start // window) * window
    while w < end:
        cu = [u for u in utts if w <= u["start"] < w + window]
        ws = [s for s in segs if w <= s["start"] < w + window]
        if cu or ws:
            ct, wt = " ".join(u["text"] for u in cu), " ".join(s["text"] for s in ws)
            ratio = similarity(ct, wt)
            why = []
            if ratio < threshold:
                why.append("두 전사가 많이 다름")
            if any(s["shaky"] for s in ws):
                why.append("whisper 가 믿지 못한 문장 있음")
            if not cu or not ws:
                why.append("한쪽에만 있음")
            label = f"{fmt_time(w, hours)} ~ {fmt_time(w + window, hours)}"
            out.append(f"## {label}   일치도 {ratio:.2f}" + (f"   [확인 필요 후보: {', '.join(why)}]" if why else ""))
            out += ["[클로바]"] + [f"  {u['speaker']} {fmt_time(u['start'], hours)}  {u['text']}" for u in cu]
            out += ["[whisper]"] + [f"  {fmt_time(s['start'], hours)}  {'(?) ' if s['shaky'] else ''}{s['text']}" for s in ws]
            out.append("")
            if why:
                flagged.append(f"  {label}  일치도 {ratio:.2f}  {', '.join(why)}")
        w += window
    out += [f"## 확인 필요 후보 {len(flagged)}곳"] + flagged
    return "\n".join(out) + "\n"


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="minutely.compare", description="클로바 전사문과 whisper 전사 대조")
    ap.add_argument("whisper_json")
    ap.add_argument("clova_txt")
    ap.add_argument("--out", required=True, help="결과를 쓸 UTF-8 파일")
    ap.add_argument("--window", type=int, default=60, help="견줄 시간 창(초)")
    ap.add_argument("--threshold", type=float, default=0.5, help="일치도가 이보다 낮으면 확인 필요 후보")
    args = ap.parse_args(argv)

    try:
        whisper = json.loads(Path(args.whisper_json).read_text(encoding="utf-8"))
        header, utts = parse_clova(Path(args.clova_txt).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as e:
        raise SystemExit(f"오류: 파일을 읽지 못했습니다: {e}")
    if not utts:
        raise SystemExit("오류: 클로바 전사문에서 '화자 시각' 줄을 찾지 못했습니다. 형식이 다르면 파일을 직접 읽어 참고하세요.")
    Path(args.out).write_text(build(whisper, header, utts, args.window, args.threshold), encoding="utf-8")
    print(f"written {args.out}")


if __name__ == "__main__":
    main()
