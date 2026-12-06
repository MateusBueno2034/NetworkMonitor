"""Build the Windows x64 bundle and copy upstream license notices."""
import hashlib
import importlib.metadata as metadata
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "networkmonitor/assets/networkmonitor.ico"
DIST = ROOT / "dist"
BUNDLE = DIST / "NetworkMonitor"
LIBRARIES = (
    "customtkinter", "darkdetect", "psutil", "matplotlib", "contourpy", "cycler",
    "fonttools", "kiwisolver", "numpy", "packaging", "pillow", "pyparsing",
    "python-dateutil", "tzdata", "pyinstaller",
)


def make_icon() -> None:
    icon = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((8, 8, 248, 248), radius=54, fill="#15263b")
    draw.rounded_rectangle((22, 22, 234, 234), radius=43, outline="#294663", width=5)
    draw.line([(48, 139), (78, 139), (100, 82), (128, 174), (155, 115), (206, 115)],
              fill="#57a9ff", width=13, joint="curve")
    for x, y in ((48, 139), (206, 115)):
        draw.ellipse((x - 12, y - 12, x + 12, y + 12), fill="#75ead2")
    ICON.parent.mkdir(parents=True, exist_ok=True)
    icon.save(ICON, sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])


def copy_notices() -> None:
    notices = BUNDLE / "licenses"
    notices.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "LICENSE", BUNDLE / "LICENSE")
    python = Path(sys.base_prefix)
    shutil.copy2(python / "LICENSE.txt", notices / "CPython.txt")
    for license_file in (python / "tcl").glob("*/license.terms"):
        shutil.copy2(license_file, notices / f"{license_file.parent.name}.terms")
    if not list(notices.glob("tcl*.terms")):
        shutil.copy2(ROOT / "scripts/tcl-license.terms", notices / "Tcl.terms")
    for name in LIBRARIES:
        distribution = metadata.distribution(name)
        folder = notices / f"{name}-{distribution.version}"
        found = False
        for entry in distribution.files or ():
            if not (entry.name.lower().startswith(("license", "copying", "authors", "notice"))
                    or "license" in entry.parts or "licenses" in entry.parts):
                continue
            if not distribution.locate_file(entry).is_file() or ".." in entry.parts:
                continue
            target = folder.joinpath(*entry.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(distribution.locate_file(entry), target)
            found = True
        if not found:
            raise RuntimeError(f"Licença ausente na distribuição instalada de {name}")
    shutil.copy2(ROOT / "scripts/distribution-notices.txt", notices / "Distribuicao.txt")
    for license_file in (ROOT / "scripts").glob("*-license.txt"):
        shutil.copy2(license_file, notices / license_file.name)


def main() -> None:
    if sys.platform != "win32" or struct.calcsize("P") != 8 or platform.machine().upper() != "AMD64":
        raise SystemExit("Execute com Python x64 no Windows.")
    make_icon()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    str(ROOT / "scripts/NetworkMonitor.spec")], cwd=ROOT, check=True)
    copy_notices()
    version = metadata.version("NetworkMonitor")
    archive = Path(shutil.make_archive(str(DIST / f"NetworkMonitor-{version}-windows-x64"),
                                      "zip", DIST, BUNDLE.name))
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n",
                                                 encoding="ascii")
    print(archive)


if __name__ == "__main__":
    main()
