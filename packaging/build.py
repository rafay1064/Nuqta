"""Turn Nuqta into an app for the computer this runs on.

    python packaging/build.py

Windows gives  dist/Nuqta-Setup.exe  (needs Inno Setup) and  dist/Nuqta-windows.zip
macOS gives    dist/Nuqta.dmg
Linux gives    dist/Nuqta-linux.tar.gz

An app can only be built on its own system: a Windows app on Windows, a Mac app on a Mac.
.github/workflows/build.yml does all three on GitHub's computers.
"""

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APP = DIST / "Nuqta"


def run(*command: object, cwd: Path = ROOT) -> None:
    print("\n>", *command, flush=True)
    subprocess.run([str(c) for c in command], cwd=cwd, check=True)


def interface() -> None:
    """Build the screens again when Node.js is here. The repository already holds a finished copy."""
    npm = shutil.which("npm")
    if npm:
        if not (ROOT / "frontend/node_modules").exists():
            run(npm, "ci", cwd=ROOT / "frontend")
        run(npm, "run", "build", cwd=ROOT / "frontend")
    elif not (ROOT / "nuqta/web/index.html").exists():
        sys.exit("nuqta/web is missing. Install Node.js from https://nodejs.org and run this again.")


def windows() -> Path:
    archive = Path(shutil.make_archive(str(DIST / "Nuqta-windows"), "zip", DIST, "Nuqta"))
    places = [shutil.which("iscc"), *(Path(os.environ.get(v, "")) / "Inno Setup 6/ISCC.exe" for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"))]
    iscc = next((p for p in places if p and Path(p).is_file()), None)
    if not iscc:
        print("\nInno Setup is not installed, so there is a zip but no installer. Get it from https://jrsoftware.org/isdl.php")
        return archive
    run(iscc, ROOT / "packaging/windows.iss")
    return DIST / "Nuqta-Setup.exe"


def mac() -> Path:
    stage, image = ROOT / "build/dmg", DIST / "Nuqta.dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    run("cp", "-R", DIST / "Nuqta.app", stage)  # cp keeps the links inside the app; shutil would not
    (stage / "Applications").symlink_to("/Applications")
    image.unlink(missing_ok=True)
    run("hdiutil", "create", "-volname", "Nuqta", "-srcfolder", stage, "-format", "UDZO", image)
    return image


def linux() -> Path:
    shutil.copy(ROOT / "packaging/logo.png", APP / "nuqta.png")
    shutil.copy(ROOT / "packaging/install-linux.sh", APP / "install.sh")
    return Path(shutil.make_archive(str(DIST / "Nuqta-linux"), "gztar", DIST, "Nuqta"))


def main() -> None:
    interface()
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", ROOT / "packaging/nuqta.spec")
    program = {"Windows": APP / "Nuqta.exe", "Darwin": DIST / "Nuqta.app/Contents/MacOS/Nuqta"}.get(platform.system(), APP / "Nuqta")
    run(sys.executable, ROOT / "packaging/check.py", program)
    made = {"Windows": windows, "Darwin": mac}.get(platform.system(), linux)()
    print(f"\nReady: {made} ({made.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
