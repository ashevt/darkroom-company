"""Build the trusted linux/amd64 gVisor verification image with an offline Docker build."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

source = Path(__file__).resolve().parent
repo = source.parents[1]
with tempfile.TemporaryDirectory(prefix="darkroom-browser-build-") as directory:
    context = Path(directory)
    for name in ("Dockerfile", "requirements.lock"):
        shutil.copy(source / name, context / name)
    (context / "factory").mkdir()
    for name in (source / "runtime-files.txt").read_text().splitlines():
        shutil.copy(repo / "factory" / name, context / "factory" / name)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "download",
            "--disable-pip-version-check",
            "--require-hashes",
            "--python-version",
            "3.12",
            "--implementation",
            "cp",
            "--abi",
            "cp312",
            "--platform",
            "manylinux_2_28_x86_64",
            "--platform",
            "manylinux2014_x86_64",
            "--platform",
            "manylinux1_x86_64",
            "--only-binary=:all:",
            "--dest",
            str(context / "wheels"),
            "-r",
            str(context / "requirements.lock"),
        ],
        check=True,
    )
    subprocess.run(
        [
            "docker",
            "build",
            "--platform",
            "linux/amd64",
            "--network",
            "none",
            "-t",
            "darkroom-browser:verified",
            str(context),
        ],
        check=True,
    )
    subprocess.run(
        ["docker", "image", "inspect", "darkroom-browser:verified", "--format", "{{.Id}}"], check=True
    )
