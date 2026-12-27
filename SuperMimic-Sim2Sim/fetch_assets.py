"""Fetch only G1/LAFAN1 files, pin the dataset revision, and record SHA256s."""

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import time
import xml.etree.ElementTree as ET

import requests


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--upstream", type=Path, required=True)
    p.add_argument(
        "--endpoint", default=os.environ.get("HF_ENDPOINT", "https://huggingface.co")
    )
    p.add_argument("--revision", default="ce1572906efe6157840e8474d5a0d7aa87481e74")
    a = p.parse_args()
    repo = "lvhaidong/LAFAN1_Retargeting_Dataset"
    api = a.endpoint + "/api/datasets/" + repo
    revision = a.revision
    expected_path = Path(__file__).with_name("asset_manifest.json")
    expected = json.loads(expected_path.read_text()) if expected_path.exists() else None
    if expected is not None and expected["revision"] != revision:
        raise ValueError(
            "The requested dataset revision differs from the recorded asset manifest"
        )
    root = a.upstream / "tasks/g1_super_mimic/src/unisupermimic_g1/assets"
    robot = root / "robots/g1/assets"
    urdf = "robot_description/g1/g1_29dof_rev_1_0.urdf"
    records = {}

    def fetch(remote, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or not target.stat().st_size:
            for attempt in range(4):
                try:
                    with requests.get(
                        a.endpoint
                        + "/datasets/"
                        + repo
                        + "/resolve/"
                        + revision
                        + "/"
                        + remote,
                        stream=True,
                        timeout=(15, 90),
                    ) as response:
                        response.raise_for_status()
                        temp = target.with_suffix(target.suffix + ".part")
                        with open(temp, "wb") as stream:
                            for block in response.iter_content(1024 * 1024):
                                stream.write(block)
                        temp.replace(target)
                    break
                except requests.RequestException:
                    if attempt == 3:
                        raise
                    time.sleep(1 + attempt)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if expected is not None and digest != expected["files"][remote]["sha256"]:
            raise ValueError(f"Asset SHA256 mismatch: {target}")
        print(remote, target.stat().st_size, flush=True)
        return remote, {
            "sha256": digest,
            "bytes": target.stat().st_size,
            "local": str(target.relative_to(a.upstream)),
        }

    key, value = fetch(urdf, robot / "supermimic/g1_29dof_rev_1_0.urdf")
    records[key] = value
    tree = ET.parse(robot / "supermimic/g1_29dof_rev_1_0.urdf")
    meshes = sorted(
        {PurePosixPath(n.attrib["filename"]).name for n in tree.iter("mesh")}
    )
    response = requests.get(api + "/tree/" + revision + "/g1", timeout=30)
    response.raise_for_status()
    motions = [x["path"] for x in response.json() if x["path"].endswith(".csv")]
    if len(motions) != 40:
        raise ValueError(f"Expected 40 LAFAN1 clips, found {len(motions)}")
    todo = [("robot_description/g1/meshes/" + name, robot / name) for name in meshes]
    todo += [
        (n, root / "motions/g1/lafan1_supermimic" / PurePosixPath(n).name)
        for n in motions
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [pool.submit(fetch, remote, target) for remote, target in todo]
        for job in concurrent.futures.as_completed(jobs):
            key, value = job.result()
            records[key] = value
    dest = a.upstream.parent / "outputs/asset_manifest.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps({"dataset": repo, "revision": revision, "files": records}, indent=2),
        encoding="utf-8",
    )
    print("ASSETS_DOWNLOADED", len(records), flush=True)


if __name__ == "__main__":
    main()
