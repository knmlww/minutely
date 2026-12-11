"""녹음 파일을 faster-whisper 로 받아쓴다.

    python -m minutely <녹음> [--model auto] [--hotwords "낱말, 낱말"] [--start 0 --end 300]
    python -m minutely <녹음> --recommend     길이 · 추천 모델 · 예상 시간만 JSON 으로 출력
    python -m minutely --prefetch small        모델만 미리 받기

결과 : <out-base>.txt ([mm:ss ~ mm:ss] 문장, 믿기 어려운 구간은 (?) 표시) 와 <out-base>.json (구간 + 메타).
ffmpeg 는 쓰지 않는다. 녹음은 PyAV 로 직접 풀어 배열로 넘긴다.
"""

import argparse
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

SR = 16000

# 처리 시간 ÷ 녹음 길이 어림값(예상 시간 안내용).
# CPU 의 small · large-v3-turbo 는 노트북(Core Ultra 7 155H)에서 5분 구간을 이어서 받아쓰며 잰 값이고,
# 나머지는 그 비율로 늘린 값이다. GPU 값은 재 보지 못한 어림값이다. PC 에 따라 크게 달라진다.
CPU_RTF = {"tiny": 0.35, "base": 0.6, "small": 1.3, "medium": 2.8, "large-v3": 6.0, "large-v3-turbo": 3.2}
GPU_RTF = {"tiny": 0.04, "base": 0.06, "small": 0.12, "medium": 0.22, "large-v3": 0.35, "large-v3-turbo": 0.15}


def fmt_time(sec, hours=False):
    sec = int(sec)
    if hours or sec >= 3600:
        return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"
    return f"{sec // 60:02d}:{sec % 60:02d}"


def probe(path):
    """녹음 길이(초)와 파일에 적힌 녹음 시각. 전체를 풀지 않고 머리만 읽는다."""
    import av

    with av.open(str(path), mode="r") as container:
        duration = (container.duration or 0) / 1_000_000
        created = container.metadata.get("creation_time")
    recorded = None
    if created:
        try:  # 보통 UTC 로 적혀 있다 → 이 PC 의 시간대로 바꾼다
            recorded = datetime.datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone().isoformat("T", "seconds")
        except ValueError:
            recorded = created
    return duration, recorded


def decode_16k_mono(path):
    """녹음을 16kHz 모노 float32 배열로 푼다.

    faster-whisper 1.2.1 에 파일 경로를 넘기면 PyAV 19 에서 없어진 인자(metadata_errors) 때문에 죽는다.
    그래서 직접 풀어 배열을 넘긴다. 영상 파일도 소리 줄기만 읽는다."""
    import av
    import numpy as np

    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=SR)
    chunks = []
    with av.open(str(path), mode="r") as container:
        for frame in container.decode(audio=0):
            chunks.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(frame))
        chunks.extend(f.to_ndarray().reshape(-1) for f in resampler.resample(None))  # 남은 것 비우기
    if not chunks:
        raise SystemExit("녹음에서 소리를 읽지 못했습니다.")
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def pick_device(device="auto", compute_type="auto"):
    """CUDA 가 잡히면 cuda + float16, 아니면 cpu + int8."""
    if device == "auto":
        try:
            import ctranslate2

            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            device = "cpu"
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"
    return device, compute_type


def recommend(duration_sec, device):
    """녹음 길이와 장치로 모델을 고르고 예상 시간을 낸다. GPU 는 정확도, CPU 는 속도 우선."""
    minutes = duration_sec / 60
    if device == "cuda":
        model, reason = "large-v3", "GPU 가 있어 가장 정확한 모델"
    elif minutes >= 180:
        model, reason = "base", "CPU 에서 3시간 이상 녹음 — 처리 시간을 줄이려고 작은 모델"
    else:
        model, reason = "small", "CPU 에서 속도와 정확도의 균형"
    table = GPU_RTF if device == "cuda" else CPU_RTF
    return {
        "duration_minutes": round(minutes, 1),
        "device": device,
        "recommended_model": model,
        "estimated_minutes": round(minutes * table[model] + 1),  # +1 : 녹음 풀기 · 모델 읽기
        "reason": reason,
        # 사용자가 빠르기와 정확도 사이에서 고를 수 있게 모델별 예상 시간(분)을 함께 낸다
        "estimated_minutes_by_model": {m: round(minutes * r + 1) for m, r in table.items()},
    }


def load_model(name, device, compute_type, threads):
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # Windows 에서 내려받기가 멈추는 경우를 피한다
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    from faster_whisper import WhisperModel

    return WhisperModel(name, device=device, compute_type=compute_type, cpu_threads=threads)


def is_shaky(seg):
    """whisper 가 스스로 믿지 못한 구간. ponytail: whisper 기본 문턱값 그대로, 오탐이 많으면 조정."""
    return seg.avg_logprob < -1.0 or seg.no_speech_prob > 0.6 or seg.compression_ratio > 2.4


def is_echo(text, hot):
    """힌트 낱말만 늘어놓은 문장인가. 알아듣지 못한 구간에서 whisper 가 힌트 목록을 그대로 뱉는 일이 있다."""
    rest = text
    for w in hot:
        rest = rest.replace(w, "")
    squash = lambda t: re.sub(r"[\W_]+", "", t)  # noqa: E731
    return bool(hot) and len(squash(rest)) < 0.3 * len(squash(text))


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="minutely", description="회의 녹음 받아쓰기")
    ap.add_argument("audio", nargs="?", help="녹음 또는 영상 파일(m4a, mp3, wav, mp4 등)")
    ap.add_argument("--model", default="auto", help="auto(기본) / tiny / base / small / medium / large-v3 / large-v3-turbo")
    ap.add_argument("--lang", default="ko", help="언어 코드. 자동 감지는 auto")
    ap.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    ap.add_argument("--compute-type", default="auto")
    ap.add_argument("--threads", type=int, default=0, help="CPU 스레드 수. 0 = 라이브러리 기본값")
    ap.add_argument("--batched", default="auto", choices=["auto", "on", "off"], help="묶음 처리. auto = GPU 에서만 켠다")
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--hotwords", default="", help="고유명사 힌트(쉼표로 구분)")
    ap.add_argument("--hotwords-file", help="고유명사 힌트 파일(한 줄에 하나, UTF-8)")
    ap.add_argument("--start", type=float, default=0, help="이 초부터")
    ap.add_argument("--end", type=float, help="이 초까지")
    ap.add_argument("--out-base", help="결과 파일 이름의 앞부분. 기본 <녹음 이름>.whisper")
    ap.add_argument("--overwrite", action="store_true", help="결과 파일이 이미 있어도 덮어쓴다")
    ap.add_argument("--recommend", action="store_true", help="받아쓰지 않고 추천 모델 · 예상 시간만 출력")
    ap.add_argument("--prefetch", metavar="MODEL", help="모델만 미리 받고 끝낸다")
    args = ap.parse_args(argv)

    device, compute_type = pick_device(args.device, args.compute_type)

    if args.prefetch:
        load_model(args.prefetch, device, compute_type, args.threads)
        print(f"모델 준비 완료: {args.prefetch}")
        return
    if not args.audio:
        ap.error("녹음 파일 경로가 필요합니다.")
    audio = Path(args.audio)
    if not audio.is_file():
        raise SystemExit(f"녹음 파일이 없습니다: {audio}")

    total, recorded = probe(audio)
    rec = recommend(total, device)
    rec["recorded_at"] = recorded
    if args.recommend:
        print(json.dumps(rec, ensure_ascii=False, indent=2))
        return
    model_name = rec["recommended_model"] if args.model == "auto" else args.model

    base = Path(args.out_base) if args.out_base else audio.with_name(audio.stem + ".whisper")
    txt_path, json_path = Path(f"{base}.txt"), Path(f"{base}.json")
    if not args.overwrite and (txt_path.exists() or json_path.exists()):
        raise SystemExit(f"결과 파일이 이미 있습니다: {txt_path} — 다시 만들려면 --overwrite, 다른 이름은 --out-base")

    hot = [w.strip() for w in args.hotwords.split(",")]
    if args.hotwords_file:
        hot += [w.strip() for w in Path(args.hotwords_file).read_text(encoding="utf-8-sig").splitlines()]
    hot = [w for w in hot if w]
    hotwords = ", ".join(hot) or None

    t0 = time.time()
    pcm = decode_16k_mono(audio)
    total = len(pcm) / SR
    start = max(0.0, args.start)
    end = min(total, args.end) if args.end else total
    if end <= start:
        raise SystemExit(f"구간이 비었습니다: {start} ~ {end} (녹음 길이 {total:.0f}초)")
    pcm = pcm[int(start * SR) : int(end * SR)]  # 구간은 배열을 잘라 넘긴다(전체를 넘기고 구간만 지정하면 느리다)
    print(f"녹음 풀기 {time.time() - t0:.0f}초, 받아쓸 길이 {fmt_time(end - start)}", flush=True)

    t1 = time.time()
    model = load_model(model_name, device, compute_type, args.threads)
    print(f"모델 {model_name} ({device}/{compute_type}) 읽기 {time.time() - t1:.0f}초", flush=True)

    kwargs = dict(
        language=None if args.lang == "auto" else args.lang,
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        condition_on_previous_text=False,  # 앞 문장에 끌려가 같은 말을 되풀이하는 것을 막는다
        hotwords=hotwords,
    )
    # 묶음 처리는 GPU 에서는 빠르지만, CPU 에서 재 보니 오히려 1.5배쯤 느렸다 → GPU 에서만 기본으로 켠다
    batched = args.batched == "on" or (args.batched == "auto" and device == "cuda")
    if not batched:
        run = model.transcribe
    else:
        from faster_whisper import BatchedInferencePipeline

        run = BatchedInferencePipeline(model=model).transcribe
        kwargs.update(batch_size=args.batch_size, without_timestamps=False)  # 문장 단위 시각을 받는다

    t2 = time.time()
    segments, info = run(pcm, **kwargs)
    hours = end >= 3600
    out, prev_text, next_report = [], None, 0.0
    with open(txt_path, "w", encoding="utf-8") as f:
        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            shaky = is_shaky(seg) or text == prev_text or is_echo(text, hot)  # 같은 문장이 연달아 나와도 의심
            prev_text = text
            s, e = start + seg.start, start + seg.end
            f.write(f"[{fmt_time(s, hours)} ~ {fmt_time(e, hours)}] {'(?) ' if shaky else ''}{text}\n")
            f.flush()
            out.append({"start": round(s, 2), "end": round(e, 2), "text": text, "shaky": shaky,
                        "avg_logprob": round(seg.avg_logprob, 3), "no_speech_prob": round(seg.no_speech_prob, 3)})  # fmt: skip
            if seg.end >= next_report:  # 1분 분량마다 진행 상황
                print(f"  {fmt_time(e, hours)} / {fmt_time(end, hours)}  (경과 {time.time() - t2:.0f}초)", flush=True)
                next_report = seg.end + 60

    elapsed = time.time() - t2
    meta = {
        "audio": str(audio),
        "recorded_at": recorded,
        "audio_seconds": round(total, 1),
        "start": start,
        "end": round(end, 1),
        "model": model_name,
        "device": device,
        "compute_type": compute_type,
        "batched": batched,
        "threads": args.threads,
        "hotwords": hotwords,
        "transcribe_seconds": round(elapsed, 1),
        "realtime_factor": round(elapsed / (end - start), 3),
        "segments": len(out),
        "shaky_segments": sum(s["shaky"] for s in out),
    }
    json_path.write_text(json.dumps({"meta": meta, "segments": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"txt": str(txt_path), "json": str(json_path), **meta}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
