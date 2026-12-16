"""The repo is public: no personal paths or work emails in tracked files."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD = re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[a-z][A-Za-z0-9._-]*/|@linecorp\.com|\bsk-[A-Za-z0-9_-]{20,}")
ALLOWED = ("/Users/me", "/Users/you", "/home/you")


def test_no_private_data_in_tracked_files():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    hits = []
    for name in files:
        if name == "tests/test_no_private_data.py":
            continue
        try:
            text = (ROOT / name).read_text()
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for m in BAD.finditer(line):
                if not m.group(0).startswith(ALLOWED):
                    hits.append(f"{name}:{n}")
    assert not hits, f"private data in tracked files: {hits}"
