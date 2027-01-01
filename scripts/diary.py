"""The forecast diary's daily run and its schedule (macOS).

    backend/.venv/bin/python scripts/diary.py run          # save today's forecasts, score old ones
    backend/.venv/bin/python scripts/diary.py schedule     # run by itself every day at 06:15
    backend/.venv/bin/python scripts/diary.py unschedule   # stop that
    backend/.venv/bin/python scripts/diary.py status       # schedule, last run, saved forecasts

Running it twice does no harm: a session that already has a forecast keeps the one it has.
Exit code: 0 if all went well, 2 if some prices could not be updated, 1 on an error.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

LABEL = "com.quantx.diary"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
# the laptop must not fall asleep again in the middle of a run
KEEP_AWAKE = ("/usr/bin/caffeinate", "-i")
HOUR, MINUTE = 6, 15  # after New York has closed and before the Asian markets open (India time)


def run() -> int:
    # imported here, so that scheduling does not wait for the model libraries
    from app.core.config import get_config, get_settings
    from app.core.exceptions import QuantXError
    from app.core.logging import configure_logging
    from app.data.provider import get_provider
    from app.diary.run import run as run_diary

    configure_logging("WARNING")
    settings, cfg = get_settings(), get_config()
    print(f"== {datetime.now():%Y-%m-%d %H:%M:%S}", flush=True)
    try:
        result = run_diary(
            settings.quantx_diary_dir,
            settings.quantx_db_path,
            cfg,
            get_provider(cfg.data.provider),
        )
    except QuantXError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 1
    for name, value in result.items():
        text = (", ".join(value) or "none") if isinstance(value, list) else value
        print(f"{name.replace('_', ' ')}: {text}")
    return 2 if result["not_updated"] else 0


def _launchctl(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True, check=False)


def unschedule() -> int:
    _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    PLIST.unlink(missing_ok=True)
    print("The daily run is off. Saved forecasts are kept.")
    return 0


def schedule() -> int:
    log = ROOT / "data" / "diary" / "run.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    script = str(ROOT / "scripts" / "diary.py")
    job = {
        "Label": LABEL,
        "ProgramArguments": [*KEEP_AWAKE, sys.executable, script, "run"],
        "StartCalendarInterval": {"Hour": HOUR, "Minute": MINUTE},
        "RunAtLoad": True,  # after a restart; macOS itself catches up after sleep
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }
    _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    PLIST.write_bytes(plistlib.dumps(job))
    done = _launchctl("bootstrap", f"gui/{os.getuid()}", str(PLIST))
    if done.returncode:
        print(f"error: {done.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Runs every day at {HOUR:02}:{MINUTE:02}, and once now. Log: {log}")
    return 0


def status() -> int:
    found = _launchctl("print", f"gui/{os.getuid()}/{LABEL}").returncode == 0
    print(f"schedule: {f'every day at {HOUR:02}:{MINUTE:02}' if found else 'off'}")
    summary = ROOT / "data" / "diary" / "summary.json"
    if not summary.exists():
        print("no run yet")
        return 0
    d = json.loads(summary.read_text())
    when = datetime.fromisoformat(d["updated_at"]).astimezone()
    print(f"last run: {when:%Y-%m-%d %H:%M}\nforecasts: {d['saved']} saved, {d['scored']} scored")
    print(f"missed: {len(d['missed'])}\nintact: {'yes' if d['intact'] else 'NO'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("action", choices=["run", "schedule", "unschedule", "status"])
    actions = {"run": run, "schedule": schedule, "unschedule": unschedule, "status": status}
    return actions[p.parse_args(argv).action]()


if __name__ == "__main__":
    sys.exit(main())
