"""Run one local Antigravity planning job and write a verifiable receipt.

This adapter does not record a Studio dispatch. The caller should do that only
after a successful receipt confirms that the agent produced a response.
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-file", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--agy", default="agy")
    parser.add_argument("--add-dir", type=Path, action="append", default=[])
    parser.add_argument("--settings", type=Path, help="Session-only Antigravity settings JSON")
    parser.add_argument("--timeout-seconds", type=int, default=900)
    args = parser.parse_args()

    prompt = args.prompt_file.read_text(encoding="utf-8")
    if not prompt.strip():
        parser.error("Prompt file is empty")
    if args.timeout_seconds < 1:
        parser.error("Timeout must be positive")

    command = [args.agy, "--mode", "plan", "--input-format", "stream-json",
               "--output-format", "stream-json"]
    for directory in args.add_dir:
        command.extend(["--add-dir", str(directory.resolve())])
    if args.settings:
        command.extend(["--settings", str(args.settings.resolve())])
    message = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"

    started = datetime.now(timezone.utc).isoformat()
    try:
        process = subprocess.run(
            command,
            cwd=args.workdir,
            input=message,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=args.timeout_seconds,
            check=False,
        )
        events = [json.loads(line.lstrip("\ufeff")) for line in process.stdout.splitlines() if line.strip()]
        result = next(event["result"] for event in reversed(events) if event.get("event") == "result")
        if not isinstance(result, dict):
            raise ValueError("Antigravity returned a non-object JSON result")
        denied = result.get("denied_actions") or []
        response = result.get("response") or ""
        success = (
            process.returncode == 0
            and result.get("status") == "SUCCESS"
            and isinstance(response, str)
            and bool(response.strip())
            and not denied
        )
        receipt = {
            "outcome": "completed" if success else "failed",
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "conversation_id": result.get("conversation_id"),
            "usage": result.get("usage"),
            "denied_actions": denied,
            "exit_code": process.returncode,
            "response": response,
            "error": process.stderr[-4000:],
        }
    except subprocess.TimeoutExpired:
        receipt = {
            "outcome": "timed_out",
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "timeout_seconds": args.timeout_seconds,
        }
    except (json.JSONDecodeError, ValueError, KeyError, StopIteration) as error:
        receipt = {
            "outcome": "failed",
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "error": f"Antigravity returned invalid JSON: {error}",
        }
    except OSError as error:
        receipt = {
            "outcome": "failed",
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "error": f"Could not start Antigravity: {error}",
        }

    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"{receipt['outcome']}: {args.receipt}")
    return 0 if receipt["outcome"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
