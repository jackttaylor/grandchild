# PyInstaller recipe: builds dist/Grandchild/Grandchild.exe
# Run from the repository root:  pyinstaller packaging/grandchild.spec --noconfirm
from pathlib import Path

root = Path(SPECPATH).parent

a = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root)],
    datas=[
        (str(root / "grandchild" / "web"), "grandchild/web"),
        (str(root / "grandchild" / "data"), "grandchild/data"),
    ],
    hiddenimports=["grandchild.backend.windows", "grandchild.backend.demo", "webview.platforms.edgechromium", "webview.platforms.winforms"],
    excludes=["tkinter", "PIL", "playwright", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Grandchild",
    icon=str(root / "packaging" / "grandchild.ico"),
    console=False,
    version=str(root / "packaging" / "version_info.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="Grandchild")
