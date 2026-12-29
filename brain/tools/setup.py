import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from common import ROOT, TOOL, config, read_json, state_dir, write

AGAIN = 12 * 3600
SOON = 600
PATIENCE = 20
PATIENCE_HOOK = 3


def listed(root):
    needs = config(root).get("needs", [])
    return [n for n in needs if isinstance(n, dict) and "name" in n and "check" in n] if isinstance(needs, list) else []


def works(root, need, patience=PATIENCE):
    try:
        return subprocess.run(need["check"], cwd=root, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=patience).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def missing(root, patience=PATIENCE):
    needs = listed(root)
    with ThreadPoolExecutor(8) as pool:
        return [n for n, good in zip(needs, pool.map(lambda n: works(root, n, patience), needs)) if not good]


def notice(root):
    needs = listed(root)
    if not needs:
        return None
    file, now = state_dir(root) / "setup.json", time.time()
    last = read_json(file, {})
    lacking = last.get("missing", [])
    if last.get("needs") != needs or now - last.get("at", 0) >= (SOON if lacking else AGAIN):
        lacking = [n["name"] for n in missing(root, PATIENCE_HOOK)]
        write(file, json.dumps({"needs": needs, "at": now, "missing": lacking}))
    return f"Missing on this computer: {', '.join(lacking)}. `{TOOL} setup` shows what each is for; `{TOOL} setup --install` installs it after the owner's yes." if lacking else None


def main(argv=None, root=ROOT):
    install = "--install" in (argv or [])
    needs = listed(root)
    if not needs:
        print("This project names no needs. Add them in Brain/project.json: `needs`: [{name, why, check, install}].")
        return 0
    lacking, failed = missing(root), 0
    for need in needs:
        if need not in lacking:
            print(f"ready: {need['name']}")
            continue
        print(f"missing: {need['name']}. {need.get('why', '')}\n  install: {need.get('install', 'by hand')}", flush=True)
        if install and need.get("install"):
            subprocess.run(need["install"], cwd=root, shell=True)
            good = works(root, need)
            print(f"  {'installed' if good else 'still missing'}")
            failed += not good
        else:
            failed += 1
    (state_dir(root) / "setup.json").unlink(missing_ok=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
