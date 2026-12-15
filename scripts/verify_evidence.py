"""Check the bytes of the published evidence against its committed manifest."""

import argparse
import hashlib
import json
import re
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "evidence" / "manifest.json",
    )
    manifest = parser.parse_args().manifest
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files = data.get("files")
    if data.get("algorithm") != "sha256" or not isinstance(files, dict) or not files:
        print("Invalid SHA-256 manifest.")
        return 1

    failures = 0
    for name, expected in files.items():
        if (
            name in {"", ".", ".."}
            or "/" in name
            or "\\" in name
            or not isinstance(expected, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected)
        ):
            print(f"Invalid manifest entry: {name}")
            failures += 1
            continue
        path = manifest.parent / name
        if not path.is_file():
            print(f"Missing: {name}")
            failures += 1
            continue
        with path.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != expected:
            print(f"Hash mismatch: {name}")
            failures += 1
    print(f"Verified {len(files) - failures}/{len(files)} evidence files.")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
