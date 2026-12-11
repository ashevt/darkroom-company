"""Stream a local, single-layer browser image from trusted installed Linux packages."""

import importlib.metadata
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FACTORY = HERE.parents[1] / "factory"
MIB = 1024**2
SIZE_LIMIT = 1050 * MIB
TAG = "darkroom-browser:local-system"


class ImageFiles:
    def __init__(self):
        self.sources = {}
        self.executables = set()

    def add(self, source, destination=None, *, executable=False):
        source = Path(source)
        if not source.is_file():
            return
        self.sources[(destination or str(source)).lstrip("/")] = source.resolve()
        if executable or ".so" in source.name:
            self.executables.add(source.resolve())

    def tree(self, source, destination, *, exclude=()):
        source = Path(source)
        for folder, directories, files in os.walk(source):
            directories[:] = [d for d in directories if d not in (*exclude, "__pycache__", ".git")]
            for name in files:
                if name.startswith("_tkinter.") or name in {"sitecustomize.py", "usercustomize.py"}:
                    continue
                if name.endswith((".pyc", ".pyo", ".a", ".h", ".pyi")):
                    continue
                item = Path(folder) / name
                self.add(item, destination + "/" + str(item.relative_to(source)))

    def shared_libraries(self):
        for binary in sorted(self.executables):
            # Input is restricted to trusted operator-installed executables and shared libraries.
            listing = subprocess.run(["ldd", binary], capture_output=True, text=True, check=False).stdout
            if "not found" in listing:
                raise SystemExit(f"A shared library for {binary.name} is missing on this host.")
            for resolved in re.findall(r"(?:=>\s+|^\s*)(/[^\s(]+)", listing, re.MULTILINE):
                self.add(resolved)


def collect():
    files = ImageFiles()
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    executable = "/opt/python/bin/" + version
    files.add(sys.executable, executable, executable=True)
    stdlib = "/opt/python/lib/" + version
    files.tree(
        sysconfig.get_path("stdlib"),
        stdlib,
        exclude=(
            "site-packages",
            "dist-packages",
            "test",
            "tests",
            "idlelib",
            "ensurepip",
            "turtledemo",
            "tkinter",
        ),
    )
    site = stdlib + "/site-packages"
    for name in ("playwright", "pyee", "greenlet", "typing_extensions"):
        module = importlib.util.find_spec(name)
        if module is None or not module.origin:
            raise SystemExit("Install the operator-approved Python package " + name)
        source = Path(module.origin)
        if module.submodule_search_locations is None:
            files.add(source, site + "/" + source.name)
        else:
            files.tree(source.parent, site + "/" + name, exclude=("tests", "src"))
        if name == "playwright":
            files.add(source.parent / "driver/node", site + "/playwright/driver/node", executable=True)

    chrome = Path("/usr/lib/chromium")
    if not (chrome / "chromium").is_file():
        raise SystemExit("Install Chromium at /usr/lib/chromium/chromium.")
    for name in (
        "chromium",
        "chrome_crashpad_handler",
        "chrome_100_percent.pak",
        "chrome_200_percent.pak",
        "resources.pak",
        "icudtl.dat",
        "v8_context_snapshot.bin",
        "snapshot_blob.bin",
        "libEGL.so",
        "libGLESv2.so",
        "libvk_swiftshader.so",
        "libvulkan.so.1",
        "vk_swiftshader_icd.json",
        "locales/en-US.pak",
    ):
        files.add(chrome / name, executable=name in {"chromium", "chrome_crashpad_handler"})

    for name in (
        "libnss_files.so.2",
        "libnss_dns.so.2",
        "libnssckbi.so",
        "libnssdbm3.so",
        "libsoftokn3.so",
        "libfreeblpriv3.so",
        "libfreebl3.so",
        "libnspr4.so",
    ):
        files.add(Path("/usr/lib/x86_64-linux-gnu") / name, "/lib/x86_64-linux-gnu/" + name)
    files.shared_libraries()
    files.tree("/etc/fonts", "/etc/fonts")
    files.tree("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/dejavu")
    files.add("/etc/mime.types")
    for name in (HERE / "runtime-files.txt").read_text().splitlines():
        files.add(FACTORY / name, "/opt/darkroom/factory/" + name)
    return files.sources, executable


def stream(sources, target):
    with tarfile.open(fileobj=target, mode="w|", dereference=True) as archive:
        for name, path in sorted(sources.items()):
            item = archive.gettarinfo(str(path), arcname=name)
            item.uid = item.gid = 0
            item.uname = item.gname = ""
            item.mode = 0o755 if item.mode & 0o100 else 0o644
            with path.open("rb") as data:
                archive.addfile(item, data)
        accounts = {
            "etc/passwd": "root:x:0:0:root:/root:/bin/false\nworker:x:1000:1000:Worker:/tmp:/bin/false\n",
            "etc/group": "root:x:0:\nworker:x:1000:\n",
        }
        for name, content in accounts.items():
            data = content.encode()
            item = tarfile.TarInfo(name)
            item.mode, item.size = 0o644, len(data)
            archive.addfile(item, io.BytesIO(data))


def main():
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        raise SystemExit("This image profile requires Linux x86-64.")
    sources, executable = collect()
    size = sum(p.stat().st_size for p in sources.values())
    if size > SIZE_LIMIT:
        raise SystemExit(f"Input exceeds the {SIZE_LIMIT // MIB} MiB single-layer budget.")
    print(
        f"Streaming {len(sources)} public runtime files ({size // MIB} MiB), "
        f"Playwright {importlib.metadata.version('playwright')}.",
        flush=True,
    )
    docker = shutil.which("docker")
    if not docker:
        raise SystemExit("Install Docker with the runsc runtime first.")
    configuration = [
        "ENTRYPOINT " + json.dumps([executable, "-m", "factory.browser_box"]),
        "ENV PYTHONHOME=/opt/python",
        "ENV PYTHONPATH=/opt/darkroom",
        "ENV HOME=/tmp",
        "ENV DARKROOM_CHROMIUM=/usr/lib/chromium/chromium",
        "USER 1000:1000",
    ]
    args = [docker, "import", "--platform=linux/amd64"]
    for change in configuration:
        args.extend(["--change", change])
    with subprocess.Popen([*args, "-", TAG], stdin=subprocess.PIPE) as proc:
        with proc.stdin as dest:
            stream(sources, dest)
        if proc.wait():
            raise SystemExit("Docker did not import the image.")


if __name__ == "__main__":
    main()
