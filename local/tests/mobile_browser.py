"""Run with Node, Playwright and Chrome installed. Only temporary fixture data is used."""
from pathlib import Path
import subprocess
import sys
from threading import Thread
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import make_server
from test_mobile_completion import MobileCompletion


def main():
    fixture = MobileCompletion()
    fixture.setUp()
    try:
        fixture.store.acknowledge_directive(fixture.project, fixture.did,
            dict(revision=1, agent="copilot", recordedBy="copilot"))
        with fixture.store.transaction() as db:
            db.execute("UPDATE hub_work_items SET title=?", ("Mobile operation readiness test",))
        fixture.record("Waiting for a verified phone check")
        with make_server(0, fixture.store, "createxp-hub") as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                subprocess.run(["node", str(Path(__file__).with_suffix(".cjs")), "http://" + server.host], check=True)
            finally:
                server.shutdown()
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    main()
