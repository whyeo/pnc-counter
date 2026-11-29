"""Verify a relocated app and real engine setup, including Core ML CPU fallback."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path


def verify(app, *, setup_sam=False, setup_coreml=False):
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
        checks = {}
        for mode in (["cpu"] if setup_sam else []) + (["coreml"] if setup_coreml else []):
            outcome = root / f"{mode}-setup-outcome.json"
            script = f"""
import json, sys
from pathlib import Path
from nucleus_analysis.managed_setup import setup_with_cpu_fallback
fallback = []
def emit(*event):
    print(event, flush=True)
    if event[0] == 'fallback':
        fallback.append(event[1])
setup_with_cpu_fallback(sys.base_prefix, sys.argv[1], '{mode}', 'tiny', emit)
Path(sys.argv[2]).write_text(json.dumps({{'fallback': fallback}}))
"""
            subprocess.run([str(python), "-I", "-c", script, str(preferences), str(outcome)], check=True, timeout=1800)
            profile = json.loads(preferences.read_text())["managed_runtime"]
            # Confirm the saved executable really selects the venv (not its
            # base symlink target), and can import both bundled app and SAM.
            subprocess.run([profile["python"], "-I", "-c",
                            "import sys, torch, sam2, nucleus_analysis; "
                            "assert sys.prefix != sys.base_prefix; print('Saved SAM runtime passed')"],
                           check=True, timeout=120)
            saved = json.loads(preferences.read_text())
            checks[mode] = json.loads((Path(profile["python"]).parent.parent / "verification.json").read_text())
            effective = profile["mode"]
            fallback = json.loads(outcome.read_text())["fallback"]
            checks[mode]["fallback_reason"] = "\n".join(fallback)
            assert saved["analysis"]["device"] == effective
            assert checks[mode]["ok"] is True and checks[mode]["device"] == effective
            assert effective == mode or (mode == "coreml" and effective == "cpu" and fallback)
            if mode == "coreml":
                script = (
                    "import json,sys; from pathlib import Path; "
                    "from nucleus_analysis.config import AnalysisConfig; "
                    "from nucleus_analysis.preferences import automatic_device; "
                    "p=json.loads(Path(sys.argv[1]).read_text()); "
                    f"assert p['device_choice'] == '{'auto' if effective == 'coreml' else 'cpu'}'; "
                    f"assert automatic_device(p['hardware'], AnalysisConfig.from_dict(p['analysis']), p) == '{effective}'; "
                    "print('Automatic device selection passed')"
                )
                subprocess.run([profile["python"], "-I", "-c", script, str(preferences)], check=True, timeout=120)
        manifest = json.loads((runtime / "pnc-runtime.json").read_text())
        return {"schema": 1, "platform": "macos-arm64", "relocated_desktop": "passed",
                "sam_cpu": "passed" if setup_sam else "not_run",
                "sam_coreml": ("passed" if checks["coreml"]["device"] == "coreml" else "unavailable") if setup_coreml else "not_run",
                "sam_coreml_cpu_fallback": "passed" if setup_coreml and checks["coreml"]["device"] == "cpu" else "not_run",
                "checks": checks,
                "source": manifest["source"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--setup-sam", action="store_true")
    parser.add_argument("--setup-coreml", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = verify(args.app, setup_sam=args.setup_sam, setup_coreml=args.setup_coreml)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
