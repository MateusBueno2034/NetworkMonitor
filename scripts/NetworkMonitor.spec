from pathlib import Path
import re

root = Path(SPECPATH).parent
icon = root / "networkmonitor/assets/networkmonitor.ico"

analysis = Analysis(
    [str(root / "networkmonitor/__main__.py")],
    pathex=[str(root)],
    datas=[(str(icon), "networkmonitor/assets")],
    excludes=["pytest", "IPython", "PyQt5", "PyQt6", "PySide2", "PySide6"],
    hooksconfig={"matplotlib": {"backends": ["TkAgg"]}},
)
archive = PYZ(analysis.pure)
exe = EXE(archive, analysis.scripts, [], exclude_binaries=True, name="NetworkMonitor",
          console=False, icon=str(icon), upx=False,
          version=str(root / "scripts/windows-version.txt"))
vc_runtime = re.compile(
    r"(?:(?:vcruntime|msvcp|msvcr|concrt|vcomp|vcamp|vccorlib)\d.*|ucrtbase|api-ms-win-.*)\.dll",
    re.I,
)
binaries = [item for item in analysis.binaries if not vc_runtime.fullmatch(Path(item[0]).name)]
datas = [item for item in analysis.datas if Path(item[0]).name != ".DS_Store"]
bundle = COLLECT(exe, binaries, datas, name="NetworkMonitor", upx=False)
