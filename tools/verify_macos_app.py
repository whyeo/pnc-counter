"""Smoke-check a relocated macOS app, optionally including real CPU SAM setup."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path


def verify(app, *, setup_sam=False):
    # Test the installed layout, including spaces, away from the build tree.
    with tempfile.TemporaryDirectory(prefix="pnc installed app ") as directory:
        root = Path(directory)
        installed = root / "PNC Counter.app"
        shutil.copytree(app, installed, symlinks=True)
        runtime = installed / "Contents/Resources/python"
        python = runtime / "bin/python3"
        preferences = root / "user data/preferences.json"
        script = (
            "import sys, tkinter as tk, numpy, scipy, skimage, nd2; "
            "from pathlib import Path; from tkinterdnd2 import TkinterDnD; "
            "from nucleus_analysis.managed_setup import runtime_base; "
            "from nucleus_analysis.gui import CounterApp; "
            "assert runtime_base() == Path(sys.base_prefix); "
            "r=tk.Tk(); r.withdraw(); TkinterDnD.require(r); "
            "CounterApp(r, preference_file=Path(sys.argv[1]), initialize=False); "
            "r.update(); r.destroy(); print('Relocated Python/Tk/drag-drop/desktop passed')"
        )
        subprocess.run([str(python), "-I", "-c", script, str(preferences)], check=True, timeout=120)
        if setup_sam:
            script = (
                "import sys; from nucleus_analysis.managed_setup import setup_environment; "
                "setup_environment(sys.base_prefix, sys.argv[1], 'cpu', 'tiny', "
                "lambda *event: print(event, flush=True))"
            )
            subprocess.run([str(python), "-I", "-c", script, str(preferences)], check=True, timeout=1800)
            profile = json.loads(preferences.read_text())["managed_runtime"]
            # Confirm the saved executable really selects the venv (not its
            # base symlink target), and can import both bundled app and SAM.
            subprocess.run([profile["python"], "-I", "-c",
                            "import sys, torch, sam2, nucleus_analysis; "
                            "assert sys.prefix != sys.base_prefix; print('Saved SAM runtime passed')"],
                           check=True, timeout=120)
        manifest = json.loads((runtime / "pnc-runtime.json").read_text())
        return {"schema": 1, "platform": "macos-arm64", "relocated_desktop": "passed",
                "sam_cpu": "passed" if setup_sam else "not_run", "source": manifest["source"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--setup-sam", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = verify(args.app, setup_sam=args.setup_sam)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
