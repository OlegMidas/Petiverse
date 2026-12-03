from pathlib import Path

root = Path(SPECPATH).parent
assets = root / "petiverse" / "assets"

analysis = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root)],
    datas=[(str(assets), "petiverse/assets")],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    exclude_binaries=True,
    name="Petiverse",
    console=False,
    icon=str(assets / "petiverse.ico"),
    version=str(root / "packaging" / "windows-version.txt"),
    upx=False,
)
collect = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    name="Petiverse",
    upx=False,
)
