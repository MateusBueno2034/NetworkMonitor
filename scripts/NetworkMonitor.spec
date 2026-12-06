from pathlib import Path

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
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name="NetworkMonitor", upx=False)
