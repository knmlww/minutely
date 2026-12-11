# minutely 설치
#
#   1) 파이썬 패키지 설치 (pip install -e .)
#   2) 슬래시 커맨드 /minutely 를 ~/.claude/commands/ 로 복사 (파이썬 경로를 채워 넣는다)
#   3) 받아쓰기 모델 미리 받기 (기본 small)
#
# 옵션
#   -Python <경로>      쓸 파이썬. 기본 python. PATH 의 python 이 스토어 연결용 가짜면 실제 python.exe 경로를 준다
#   -SkipPipInstall     1단계 건너뛰기
#   -SkipPrefetch       3단계 건너뛰기 (첫 사용 때 받는다)
#   -PrefetchModel X    미리 받을 모델 (tiny/base/small/medium/large-v3/large-v3-turbo). 기본 small
#   -CommandsDir <폴더> 커맨드를 둘 폴더. 기본 ~/.claude/commands
#
# 이 파일은 UTF-8(BOM 있음)로 저장한다. BOM 이 없으면 Windows PowerShell 5.1 이 한글을 잘못 읽는다.

[CmdletBinding()]
param(
    [string]$Python = "python",
    [switch]$SkipPipInstall,
    [switch]$SkipPrefetch,
    [string]$PrefetchModel = "small",
    [string]$CommandsDir = (Join-Path $env:USERPROFILE ".claude\commands")
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$srcDir = Join-Path $repoRoot "claude\commands"

# 파이썬 확인 : 3.10 이상이고 실제로 실행되는지
$pyExe = $null
try { $pyExe = & $Python -c "import sys; assert sys.version_info >= (3, 10); print(sys.executable)" } catch { }
if (-not $pyExe -or $LASTEXITCODE -ne 0) {
    throw "파이썬 3.10 이상을 실행하지 못했습니다: '$Python'. python.org 에서 설치하거나 -Python 'C:\...\python.exe' 로 실제 경로를 알려 주세요."
}
Write-Host "파이썬: $pyExe"

# 모델 내려받기가 Windows 에서 멈추는 경우를 피한다
$env:HF_HUB_DISABLE_XET = "1"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"

# 1) 패키지 설치
if (-not $SkipPipInstall) {
    Write-Host "[1/3] 패키지 설치: pip install -e $repoRoot"
    & $pyExe -m pip install -e $repoRoot
    if ($LASTEXITCODE -ne 0) { throw "pip install 실패 (exit $LASTEXITCODE)" }
}
else {
    Write-Host "[1/3] 패키지 설치 건너뜀"
}

# 2) 슬래시 커맨드 복사
Write-Host "[2/3] 슬래시 커맨드 복사: $srcDir -> $CommandsDir"
New-Item -ItemType Directory -Force $CommandsDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
foreach ($f in Get-ChildItem -Path $srcDir -Filter "*.md" -File) {
    $dst = Join-Path $CommandsDir $f.Name
    if (Test-Path $dst) {
        Copy-Item $dst "$dst.bak" -Force
        Write-Host "  - 기존 파일 백업: $dst.bak"
    }
    $text = [IO.File]::ReadAllText($f.FullName, $utf8).Replace("{{PYTHON}}", $pyExe)
    [IO.File]::WriteAllText($dst, $text, $utf8)
    Write-Host "  - 복사: $($f.Name)"
}

# 예전 이름(/회의록작성)으로 설치된 커맨드가 있으면 .bak 으로 치워 둔다. 두 커맨드가 함께 보이지 않게.
$legacy = Join-Path $CommandsDir "회의록작성.md"
if (Test-Path $legacy) {
    Move-Item $legacy "$legacy.bak" -Force
    Write-Host "  - 예전 커맨드 /회의록작성 을 치움: $legacy.bak"
}

# 3) 모델 미리 받기
if (-not $SkipPrefetch) {
    Write-Host "[3/3] 받아쓰기 모델 '$PrefetchModel' 미리 받기 (처음이면 몇 분 걸립니다)"
    & $pyExe -m minutely --prefetch $PrefetchModel
    if ($LASTEXITCODE -ne 0) { Write-Warning "모델 받기 실패 (exit $LASTEXITCODE) — 첫 사용 때 다시 받습니다." }
}
else {
    Write-Host "[3/3] 모델 미리 받기 건너뜀"
}

Write-Host ""
Write-Host "설치 완료. Claude Code 를 새로 열고 /minutely 를 입력하세요."
