"""Replay both real-data studies from a frozen local input archive, offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
STAGES = (
    "schedule",
    "ontology",
    "verify_facts",
    "learning",
    "evaluation",
    "channels",
    "validate",
    "sample",
    "covenants",
    "fit_slack",
    "metrics_slack",
    "check_slack",
    "compact",
    "export_xlsx",
)


def stage_inputs(kit, work):
    """Accept exactly the data in the pinned manifest. Never execute code from the kit."""
    manifest = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    with ZipFile(kit) as archive:
        for name, info in manifest.items():
            if archive.getinfo(name).file_size != info["bytes"]:
                raise ValueError(f"Input size mismatch for {name}")
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise ValueError(f"Input digest mismatch for {name}")
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    shutil.copytree(HERE / "schema", work / "schema")
    for folder in ("results", "test_slack", "logs"):
        (work / folder).mkdir()
    print(f"Verified {len(manifest)} input files.", flush=True)


def check_outputs(work):
    import pandas as pd

    count = 0
    for study, folder in (("network", "results"), ("slack", "test_slack")):
        for ref in sorted((HERE / "results" / study).glob("*.csv")):
            actual = pd.read_csv(work / folder / ref.name)
            expected = pd.read_csv(ref)
            pd.testing.assert_frame_equal(
                actual,
                expected,
                obj=f"{study}/{ref.name}",
                check_exact=False,
                rtol=1e-9,
                atol=1e-10,
            )
            count += 1
    if count != 20:
        raise RuntimeError("Incomplete snapshot of published results")
    print(f"Matched all {count} aggregate files.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kit", type=Path, required=True, help="FIDC_Folga_Incremental_Kit.zip"
    )
    parser.add_argument(
        "--output", type=Path, help="New, private directory (default: data/fidc-*)"
    )
    args = parser.parse_args()
    if not args.kit.is_file():
        parser.error("Supply the local input ZIP. No live data will be downloaded.")
    if args.output:
        work = args.output.resolve()
        work.mkdir(parents=True, exist_ok=False, mode=0o700)
    else:
        data = HERE.parents[1] / "data"
        data.mkdir(exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix="fidc-", dir=data))
    print(f"Local results: {work}", flush=True)
    stage_inputs(args.kit, work)
    env = dict(
        os.environ,
        OMP_NUM_THREADS="2",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
    )
    env.pop("PYTHONOPTIMIZE", None)
    for name in STAGES:
        print(f"Running {name}", flush=True)
        log = work / "logs" / f"{name}.log"
        with log.open("w", encoding="utf-8") as stream:
            result = subprocess.run(
                [sys.executable, "-u", str(HERE / "engine" / f"{name}.py")],
                cwd=work,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
        if result.returncode:
            raise SystemExit(f"{name} failed. See {log}")
    check_outputs(work)


if __name__ == "__main__":
    main()
