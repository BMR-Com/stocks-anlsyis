"""Before a data commit: put back any changed JSON file whose only difference from the committed version is a run
timestamp (top-level "updated", "asOf", "run", "generated"). Unchanged data then adds nothing to the repo history.
Usage: python _tools/skip_stamp_only.py [paths...]   (default: data)"""
import json, subprocess, sys

VOLATILE = {"updated", "asOf", "run", "generated", "as_of"}


def strip(d):
    return {k: v for k, v in d.items() if k not in VOLATILE} if isinstance(d, dict) else d


def main():
    roots = sys.argv[1:] or ["data"]
    files = subprocess.run(["git", "diff", "--name-only", "--diff-filter=M", "--", *roots],
                           capture_output=True, text=True).stdout.split()
    kept, reverted = 0, []
    for p in files:
        if not p.endswith(".json"):
            kept += 1; continue
        try:
            old = json.loads(subprocess.run(["git", "show", f"HEAD:{p}"], capture_output=True, text=True, check=True).stdout)
            new = json.load(open(p))
        except Exception:
            kept += 1; continue
        if strip(old) == strip(new):
            reverted.append(p)
        else:
            kept += 1
    for i in range(0, len(reverted), 200):
        subprocess.run(["git", "checkout", "--", *reverted[i:i + 200]], check=False)
    print(f"stamp-only changes put back: {len(reverted)}; real changes kept: {kept}")


if __name__ == "__main__":
    main()
