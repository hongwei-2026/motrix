"""Download the exact promoted controller checkpoint and verify its digest."""

import argparse
import hashlib
import json
from pathlib import Path
import time

import requests


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    root = Path(__file__).resolve().parent
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", type=Path, default=root / "deployment.json")
    p.add_argument(
        "--output", type=Path, default=root / "checkpoints/g1_motrixsim_v2.pt"
    )
    a = p.parse_args()
    config = json.loads(a.manifest.read_text())
    if a.output.is_file() and digest(a.output) == config["checkpoint_sha256"]:
        print("POLICY_VERIFIED", a.output)
        return
    a.output.parent.mkdir(exist_ok=True, parents=True)
    temp = a.output.with_suffix(".part")
    for attempt in range(5):
        try:
            with requests.get(
                config["download_url"], stream=True, timeout=(20, 120)
            ) as response:
                response.raise_for_status()
                with temp.open("wb") as stream:
                    for block in response.iter_content(1024 * 1024):
                        stream.write(block)
            if digest(temp) != config["checkpoint_sha256"]:
                raise ValueError("Checkpoint SHA256 mismatch; refusing to install")
            temp.replace(a.output)
            print("POLICY_VERIFIED", a.output)
            return
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(attempt + 1)


if __name__ == "__main__":
    main()
