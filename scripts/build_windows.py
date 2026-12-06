"""Build the Windows x64 bundle and copy upstream license notices."""
import hashlib
import importlib.metadata as metadata
import json
import platform
import re
import shutil
import ssl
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
VC_RUNTIME = re.compile(
    r"(?:(?:vcruntime|msvcp|msvcr|concrt|vcomp|vcamp|vccorlib)\d.*|ucrtbase|api-ms-win-.*)\.dll",
    re.I,
)
NOTICE_SUFFIXES = {"", ".apache", ".bsd", ".external", ".md", ".rst", ".terms", ".txt"}
OPENSSL_MINIMUM = (3, 5, 10)


def is_notice(path: Path) -> bool:
    if path.anchor or ".." in path.parts or "__pycache__" in path.parts:
        return False
    return path.suffix.lower() in NOTICE_SUFFIXES and (
        path.name.lower().startswith(("license", "copying", "authors", "notice"))
        or any(part.endswith(".dist-info") for part in path.parts)
        and "licenses" in path.parts
    )


def conda_packages(prefix: Path) -> list[dict]:
    records = sorted((prefix / "conda-meta").glob("*.json"))
    version = re.match(r"OpenSSL (\d+)\.(\d+)\.(\d+)", ssl.OPENSSL_VERSION)
    if not records or not version or tuple(map(int, version.groups())) < OPENSSL_MINIMUM:
        raise RuntimeError("Use o ambiente conda-forge de release documentado no README.")
    return [json.loads(record.read_text(encoding="utf-8")) for record in records]


def copy_native_notices(notices: Path, packages: list[dict]) -> None:
    bundled = {file.name.casefold() for file in BUNDLE.rglob("*")
               if file.suffix.lower() in {".dll", ".pyd"}}
    for record in packages:
        if not bundled.intersection(Path(file).name.casefold() for file in record["files"]):
            continue
        prefix = Path(record["link"]["source"]) / "info" / "licenses"
        texts = [file for file in prefix.rglob("*") if file.is_file()]
        if record["name"] == "libsqlite" and record.get("license") == "blessing":
            # SQLite's public-domain dedication is referenced in Distribuicao.txt.
            continue
        if not texts:
            raise RuntimeError(f"Avisos do pacote nativo ausentes no cache: {record['name']}")
        folder = notices / f"{record['name']}-{record['version']}" / "conda"
        for file in texts:
            target = folder / file.relative_to(prefix)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)


def verify_binaries() -> None:
    import pefile

    for file in BUNDLE.rglob("*"):
        if file.suffix.lower() not in {".dll", ".pyd", ".exe"}:
            continue
        if VC_RUNTIME.fullmatch(file.name):
            raise RuntimeError(f"Visual C++ Runtime incluído indevidamente: {file.name}")
        with pefile.PE(str(file), fast_load=True) as binary:
            directories = ("IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT")
            binary.parse_data_directories(
                directories=[pefile.DIRECTORY_ENTRY[name] for name in directories]
            )
            for kind in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
                for item in getattr(binary, kind, ()):
                    name = item.dll.decode("ascii")
                    if VC_RUNTIME.fullmatch(name) and re.search(r"-[0-9a-f]{16,}\.dll$", name, re.I):
                        raise RuntimeError(f"{file.name} requer uma cópia privada de {name}")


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


def copy_notices(packages: list[dict]) -> None:
    notices = BUNDLE / "licenses"
    notices.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "LICENSE", BUNDLE / "LICENSE")
    python = Path(sys.base_prefix)
    if (python / "LICENSE.txt").is_file():
        shutil.copy2(python / "LICENSE.txt", notices / "CPython.txt")
    copy_native_notices(notices, packages)
    for name in LIBRARIES:
        distribution = metadata.distribution(name)
        folder = notices / f"{name}-{distribution.version}"
        found = False
        for entry in distribution.files or ():
            if not is_notice(entry):
                continue
            if not distribution.locate_file(entry).is_file():
                continue
            target = folder.joinpath(*entry.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(distribution.locate_file(entry), target)
            found = True
        if not found and not (folder / "conda").is_dir():
            raise RuntimeError(f"Licença ausente na distribuição instalada de {name}")
    shutil.copy2(ROOT / "scripts/distribution-notices.txt", notices / "Distribuicao.txt")
    shutil.copy2(ROOT / "scripts/roboto-license.txt", notices / "roboto-license.txt")


def main() -> None:
    if sys.platform != "win32" or struct.calcsize("P") != 8 or platform.machine().upper() != "AMD64":
        raise SystemExit("Execute com Python x64 no Windows.")
    packages = conda_packages(Path(sys.base_prefix))
    make_icon()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    str(ROOT / "scripts/NetworkMonitor.spec")], cwd=ROOT, check=True)
    verify_binaries()
    copy_notices(packages)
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
