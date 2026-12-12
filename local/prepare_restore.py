"""Prepare a guarded restore and safety copy without replacing the current database."""
import argparse
import json
from db_recovery import prepare_restore

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current")
    parser.add_argument("backup")
    parser.add_argument("restored")
    parser.add_argument("safety")
    parser.add_argument("evidence")
    parser.add_argument("--authorize-downgrade", action="store_true")
    parser.add_argument("--acknowledge-later-writes", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare_restore(args.current, args.backup, args.restored, args.safety, args.evidence,
                                    authorize_downgrade=args.authorize_downgrade,
                                    acknowledge_later_writes=args.acknowledge_later_writes), indent=2))
