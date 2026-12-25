"""Fail if a file git could commit contains an Exa key, or the value of the local one."""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERN = re.compile(rb"exa_sk_[A-Za-z0-9]{20,}")


def local_key() -> bytes:
    key = os.environ.get("EXA_API_KEY", "")
    env_file = ROOT / ".env"
    if not key and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("EXA_API_KEY="):
                key = line.partition("=")[2].strip()
    return key.encode()


def main() -> int:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout
    key = local_key()
    files = [ROOT / name.decode() for name in listed.split(b"\0") if name]
    bad = []
    for path in files:
        if not path.is_file():
            continue
        data = path.read_bytes()
        if PATTERN.search(data) or (key and key in data):
            bad.append(path.relative_to(ROOT).as_posix())
    if bad:
        print("Possible Exa key in: " + ", ".join(bad))
        return 1
    print(f"No keys in {len(files)} files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
