"""Run the platform diagnostic in the packaged EXE with a foreign real window."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from test_windows_geometry import FOREIGN_WINDOW


def probe(executable: Path):
    env = {**os.environ, "QT_QPA_PLATFORM": "windows"}
    with TemporaryDirectory(prefix="petiverse-probe-") as folder:
        control = Path(folder) / "control.txt"
        result = Path(folder) / "result.txt"
        with subprocess.Popen(
            [sys.executable, "-c", FOREIGN_WINDOW, str(control)],
            env=env,
            stdout=subprocess.PIPE,
            text=True,
        ) as foreign:
            try:
                hwnd = int(foreign.stdout.readline())
                completed = subprocess.run(
                    [
                        str(executable),
                        "--platform-smoke-test",
                        str(hwnd),
                        str(control),
                        str(result),
                    ],
                    env=env,
                    timeout=80,
                )
                diagnostic = result.read_text(encoding="utf-8")
                print(diagnostic)
                assert completed.returncode == 0, diagnostic
                assert diagnostic.startswith(
                    f"DPR {float(env.get('QT_SCALE_FACTOR', '1')):g}:"
                )
            finally:
                control.write_text("quit", encoding="ascii")
                try:
                    foreign.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    foreign.kill()


if __name__ == "__main__":
    probe(Path(sys.argv[1]).resolve())
