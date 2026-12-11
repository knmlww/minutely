"""만든 docx 를 쪽별 PNG 로 바꿔 눈으로 확인할 수 있게 한다(Windows + Word 가 있을 때만).

    python -m minutely.render <회의록.docx> <PNG 를 둘 폴더>

끝 코드 : 0 = 성공, 2 = Word 가 없거나 Windows 가 아님(확인 생략), 그 밖 = 실패.
"""

import shutil
import subprocess
import sys
from pathlib import Path

TIMEOUT = 300  # 초. 수십 쪽 문서도 보통 1분 안에 끝난다


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        raise SystemExit(__doc__)
    docx, out_dir = Path(args[0]).resolve(), Path(args[1]).resolve()
    ps = shutil.which("powershell.exe")  # WinRT 는 Windows PowerShell 5.1 에서만 바로 쓸 수 있다
    if sys.platform != "win32" or not ps:
        print("SKIP: Windows 가 아니어서 모양 확인을 건너뜁니다. 문서를 직접 열어 확인하세요.")
        raise SystemExit(2)
    out_dir.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).with_name("render.ps1")
    cmd = [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Docx", str(docx), "-OutDir", str(out_dir)]  # fmt: skip
    try:
        code = subprocess.run(cmd, stdin=subprocess.DEVNULL, timeout=TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        # 숨은 Word 가 문서를 잡은 채 남지 않게, 이번에 띄운 Word 만 끝낸다
        pid_file = out_dir / "word.pid"
        for pid in pid_file.read_text().split() if pid_file.exists() else []:
            subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
        print(f"FAIL: Word 가 {TIMEOUT}초 안에 끝나지 않아 멈췄습니다. 문서를 직접 열어 확인하세요.")
        raise SystemExit(1)
    if code == 2:
        print("SKIP: Word 가 없어 모양 확인을 건너뜁니다. 문서를 직접 열어 확인하세요.")
    elif code == 0:
        for png in sorted(out_dir.glob("page-*.png")):
            print(png)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
