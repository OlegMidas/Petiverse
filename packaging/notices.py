import sys
from importlib.metadata import distribution
from pathlib import Path
from shutil import copy2


def main():
    target = Path(sys.argv[1])
    root = Path(__file__).resolve().parents[1]
    notices = target / "licenses"
    notices.mkdir(parents=True, exist_ok=True)
    for file in (root / "packaging" / "licenses").iterdir():
        copy2(file, notices / file.name)
    for name in ("Pillow", "PyInstaller"):
        package = distribution(name)
        for file in package.files or ():
            if file.name in {"LICENSE", "COPYING.txt"}:
                copy2(file.locate(), notices / f"{name}-{file.name}")
    copy2(root / "README.md", target / "README.md")


if __name__ == "__main__":
    main()
