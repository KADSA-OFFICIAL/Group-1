#!/usr/bin/env python3
"""자동 업데이트 패치를 굽는다 (#880).

데스크톱 빌드의 Updater(scripts/game/updater.gd)가 시작할 때
  https://github.com/KADSA-OFFICIAL/Group-1/releases/latest/download/manifest.json
을 읽고, 새 버전이면 같은 릴리스의 patch-<플랫폼>.pck를 받아 다음 실행부터 덮어 쓴다.
이 도구가 그 파일(patch-windows.pck + manifest.json)을 만든다.

**맥은 기본으로 굽지 않는다**(#898 — 맥은 지원하지 않는다, #889). 매니페스트에 맥 항목이
없으면 맥 v1.0.1의 Updater는 "이 플랫폼(macos)의 파일이 없다"로 받지 않고 기반 버전으로
돈다. 맥 지원을 되살리면 --macos로 예전처럼 맥 pck도 굽는다.

  python3 tools/make_update.py --min-base 1.1.0                 # build/update/v<버전>/에 굽기
  python3 tools/make_update.py --min-base 1.1.0 --notes "..." --publish   # GitHub Release까지

순서
  1. project.godot의 config/version을 올린다(이번 릴리스 버전). 커밋한다.
  2. 이 도구를 돌린다. 버전은 config/version에서 읽는다.
  3. --publish(또는 끝에 찍히는 gh 명령)로 태그 v<버전> 릴리스를 만든다. 그 순간부터
     켜는 게임이 받아 간다.

--min-base (필수): 이 패치를 얹어도 되는 가장 오래된 zip 버전.
  pck로는 project.godot(입력 맵·autoload·창 설정)과 엔진 자체, 그리고 updater.gd를
  못 바꾼다 — 게임이 그것들을 패치보다 먼저 읽기 때문이다. 그런 변경이 있으면 새 zip을
  itch.io에 올리고 --min-base를 그 버전으로 올린다. 그보다 오래된 zip을 돌리는 사람은
  "새로 받아 주세요" 안내만 본다.
  안전장치: 태그 v<min_base>가 있으면 그때와 지금의 project.godot을(config/version 줄은
  빼고) 비교해 다르면 멈춘다. 그래도 괜찮은 변경이면(예: 웹 전용 설정) --allow-project-change.

**자동 업데이트는 Updater가 들어 있는 zip부터 된다.** 그보다 앞의 zip(v1.0.0)에는
확인하는 코드가 없으므로, 첫 Updater 버전은 반드시 새 zip으로 내야 한다.

필요: Godot 4.6 실행 파일(GODOT 환경 변수, 없으면 흔한 자리를 찾는다), gh(--publish).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT_ROOT = os.path.join(ROOT, "build", "update")
REPO = "KADSA-OFFICIAL/Group-1"

# 매니페스트 열쇠 → (내보내기 프리셋 이름, 파일 이름). 열쇠는 updater.gd의 platform_key()와 같다.
PLATFORMS = {
    "windows": ("Windows Desktop", "patch-windows.pck"),
}
# --macos를 줄 때만 더한다(#898). 프리셋·updater.gd의 맥 판정은 되살릴 때를 위해 남아 있다.
MACOS_PLATFORM = ("macOS", "patch-macos.pck")
# updater.gd의 MAX_PATCH_BYTES와 같다.
MAX_PATCH_BYTES = 128 * 1024 * 1024

GODOT_CANDIDATES = [
    "~/Downloads/Godot.app/Contents/MacOS/Godot",
    "~/Downloads/Godot_mono.app/Contents/MacOS/Godot",
    "/Applications/Godot.app/Contents/MacOS/Godot",
    "/Applications/Godot_mono.app/Contents/MacOS/Godot",
]

VERSION_RE = re.compile(r"^\d+(\.\d+)*$")


def die(msg: str) -> None:
    print(f"make_update: {msg}", file=sys.stderr)
    sys.exit(1)


def vkey(v: str) -> tuple[int, ...]:
    parts = [int(p) for p in v.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, **kw)


def project_version(text: str) -> str:
    m = re.search(r'^config/version="([^"]*)"', text, re.M)
    if not m:
        die("project.godot에 config/version이 없다")
    return m.group(1)


def strip_version(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if not ln.startswith("config/version=")]


def find_godot() -> str:
    env = os.environ.get("GODOT")
    if env:
        return env
    for c in GODOT_CANDIDATES:
        p = os.path.expanduser(c)
        if os.path.isfile(p):
            return p
    p = shutil.which("godot")
    if p:
        return p
    die("Godot 실행 파일을 못 찾았다 — GODOT=/경로/Godot 로 알려 줄 것")
    return ""


def godot_minor(godot: str) -> str:
    out = run([godot, "--version"]).stdout.strip().splitlines()
    m = re.match(r"^(\d+)\.(\d+)", out[-1] if out else "")
    if not m:
        die(f"Godot 버전을 못 읽었다: {out}")
    return f"{m.group(1)}.{m.group(2)}"


def check_project_unchanged(min_base: str, allow: bool) -> None:
    tag = f"v{min_base}"
    if run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"]).returncode != 0:
        print(f"  경고: 태그 {tag}가 없어 project.godot 비교를 건너뛴다 — 그 zip을 낸 커밋에"
              f" `git tag {tag} <커밋>`을 달아 두면 다음부터 검사한다.")
        return
    old = run(["git", "show", f"{tag}:project.godot"])
    if old.returncode != 0:
        die(f"{tag}의 project.godot을 못 읽었다")
    with open(os.path.join(ROOT, "project.godot"), encoding="utf-8") as f:
        now = f.read()
    a, b = strip_version(old.stdout), strip_version(now)
    if a == b:
        print(f"  project.godot: {tag}와 같다(버전 줄 제외)")
        return
    import difflib
    diff = "\n".join(difflib.unified_diff(a, b, tag, "지금", lineterm="", n=0))
    if allow:
        print(f"  경고: project.godot이 {tag}와 다르지만 --allow-project-change로 진행한다:\n{diff}")
        return
    die(f"project.godot이 {tag} 뒤로 바뀌었다 — 이 변경은 패치로 전해지지 않는다.\n{diff}\n"
        f"새 zip을 내고 --min-base를 올리거나, 패치 없이도 괜찮은 변경이면 --allow-project-change.")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min-base", required=True, help="패치를 얹을 수 있는 가장 오래된 zip 버전")
    ap.add_argument("--notes", default="", help="릴리스 설명(매니페스트·릴리스 본문)")
    ap.add_argument("--page", default="", help="새 zip이 필요할 때 안내할 페이지(itch.io 주소)")
    ap.add_argument("--allow-project-change", action="store_true")
    ap.add_argument("--allow-dirty", action="store_true", help="커밋 안 된 변경이 있어도 굽는다(시험용)")
    ap.add_argument("--publish", action="store_true", help="gh release create까지 한다")
    ap.add_argument("--macos", action="store_true",
                    help="맥 패치(patch-macos.pck)도 굽는다 — 맥은 미지원이라 기본은 끔(#898)")
    args = ap.parse_args()

    with open(os.path.join(ROOT, "project.godot"), encoding="utf-8") as f:
        version = project_version(f.read())
    min_base = args.min_base.removeprefix("v")
    for name, v in (("config/version", version), ("--min-base", min_base)):
        if not VERSION_RE.match(v):
            die(f"{name} 값이 버전 형식이 아니다: {v!r}")
    if vkey(min_base) >= vkey(version):
        die(f"--min-base({min_base})는 이번 버전({version})보다 낮아야 한다 — "
            f"같으면 받을 사람이 없다. config/version을 먼저 올릴 것.")

    dirty = run(["git", "status", "--porcelain"]).stdout.strip()
    if dirty and not args.allow_dirty:
        die("커밋 안 된 변경이 있다 — 릴리스는 커밋된 상태에서 굽는다(시험이면 --allow-dirty).\n" + dirty)
    if args.publish and args.allow_dirty and dirty:
        die("--publish는 커밋 안 된 변경과 같이 못 쓴다")

    print(f"v{version} 패치 (min_base {min_base})")
    check_project_unchanged(min_base, args.allow_project_change)

    godot = find_godot()
    engine = godot_minor(godot)
    out_dir = os.path.join(OUT_ROOT, f"v{version}")
    os.makedirs(out_dir, exist_ok=True)

    files: dict[str, dict] = {}
    platforms = dict(PLATFORMS)
    if args.macos:
        platforms["macos"] = MACOS_PLATFORM
    for key, (preset, fname) in platforms.items():
        dst = os.path.join(out_dir, fname)
        if os.path.exists(dst):
            os.remove(dst)
        print(f"  {preset} → {os.path.relpath(dst, ROOT)}")
        r = run([godot, "--headless", "--path", ".", "--export-pack", preset, dst], timeout=1800)
        if r.returncode != 0 or not os.path.isfile(dst):
            die(f"{preset} 내보내기 실패\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
        size = os.path.getsize(dst)
        if size > MAX_PATCH_BYTES:
            die(f"{fname}이 {size}바이트로 updater.gd의 한도를 넘는다")
        files[key] = {"name": fname, "size": size, "sha256": sha256(dst)}
        print(f"    {size / 1e6:.1f}MB sha256 {files[key]['sha256'][:12]}…")

    manifest = {
        "version": version,
        "min_base": min_base,
        "godot": engine,
        "commit": run(["git", "rev-parse", "HEAD"]).stdout.strip(),
        "notes": args.notes,
        "page": args.page,
        "files": files,
    }
    mpath = os.path.join(out_dir, "manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"  manifest → {os.path.relpath(mpath, ROOT)}")

    assets = [mpath] + [os.path.join(out_dir, f["name"]) for f in files.values()]
    cmd = ["gh", "release", "create", f"v{version}", "--repo", REPO, "--target", manifest["commit"],
           "--title", f"v{version}", "--notes", args.notes or f"v{version} 업데이트"] + assets
    if args.publish:
        r = subprocess.run(cmd, cwd=ROOT)
        if r.returncode != 0:
            die("gh release create 실패")
        print(f"발행했다 — 지금부터 v{min_base} 이상 데스크톱 빌드가 v{version}을 받아 간다.")
    else:
        rel = [os.path.relpath(a, ROOT) if a in assets else a for a in cmd]
        print("\n발행하려면 (태그가 커밋된 HEAD에 붙는다 — 먼저 푸시할 것):")
        print("  " + " ".join(f'"{x}"' if " " in x else x for x in rel))


if __name__ == "__main__":
    main()
