"""Build the standalone solo game in runs/site with Python 3.10+ and curl.

Only build time needs external sources. The browser gets Pyodide, NumPy, the
rules and the selected pair of networks from the same origin as the page.
"""

import hashlib
import json
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
STATIC = ROOT / "coupbot/server/static"
SITE = ROOT / "runs/site"
CACHE = ROOT / "runs/site-deps"
PYODIDE = "314.0.8"
MODELS = {"classic": "coupbot", "expansion": "expansion"}


def download(url, sha):
    """Use an immutable, verified cache even on repeated local builds."""
    path = CACHE / sha
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        body = subprocess.check_output(["curl", "-fsSL", "--retry", "3", url])
        if hashlib.sha256(body).hexdigest() != sha:
            raise ValueError(f"Unexpected checksum for {url}")
        path.write_bytes(body)
    return path


def runtime():
    # The core npm package includes a lockfile with checksums of extra wheels.
    # https://pyodide.org/en/stable/usage/downloading-and-deploying.html
    dest = SITE / "runtime"
    dest.mkdir()
    core = download(
        f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz",
        "9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb",
    )
    with tarfile.open(core) as archive:
        for name in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
            (dest / name).write_bytes(archive.extractfile(f"package/{name}").read())
    lock = json.loads((dest / "pyodide-lock.json").read_bytes())
    numpy = lock["packages"]["numpy"]
    wheel = numpy["file_name"]
    shutil.copyfile(download(f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/{wheel}", numpy["sha256"]), dest / wheel)
    # The NumPy wheel contains its own notices. Include sources and notices for
    # the unmodified Pyodide distribution and the bundled Python runtime too.
    for project, version, sha in (
        ("pyodide/pyodide", PYODIDE, "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5"),
        ("python/cpython", "v" + lock["info"]["python"], "b0e25a78cffb43f4d92de8b61ccfa1f1f98ecbc22330b54b5251e7b6ba010231"),
    ):
        license_file = download(f"https://raw.githubusercontent.com/{project}/{version}/LICENSE", sha)
        with (dest / "NOTICE.txt").open("ab") as notices:
            notices.write(f"Source: https://github.com/{project}/tree/{version}\n\n".encode())
            notices.write(license_file.read_bytes() + b"\n\n")


def add_file(archive, source, name):
    # ZipInfo's fixed timestamp makes a new checkout produce the same archives.
    archive.writestr(zipfile.ZipInfo(name), source.read_bytes(), compress_type=archive.compression)


def bundle():
    # Allowlist game code and weights. In particular, never include my-cards,
    # private training runs, the server process or Python caches.
    with zipfile.ZipFile(SITE / "rules.zip", "w", zipfile.ZIP_DEFLATED) as rules:
        for folder in ("coupbot", "coupbot/expansion"):
            for name in ("__init__", "engine", "features", "scripted", "vecenv"):
                path = f"{folder}/{name}.py"
                add_file(rules, ROOT / path, path)
        for path in ("coupbot/games.py", "coupbot/model.py", "coupbot/server/__init__.py", "coupbot/server/rooms.py"):
            add_file(rules, ROOT / path, path)
        add_file(rules, WEB / "solo.py", "solo.py")
    for game, stem in MODELS.items():
        with zipfile.ZipFile(SITE / f"{game}.zip", "w") as weights:
            for suffix in (".npz", "-critic.npz"):
                add_file(weights, ROOT / "models" / (stem + suffix), "policy" + suffix)


def build():
    CACHE.mkdir(parents=True, exist_ok=True)
    if (SITE / ".nojekyll").is_file():
        shutil.rmtree(SITE)
    SITE.mkdir()
    (SITE / ".nojekyll").touch()
    runtime()
    bundle()
    shutil.copyfile(WEB / "worker.js", SITE / "worker.js")
    shutil.copyfile(WEB / "cover.png", SITE / "cover.png")
    # This page may live several directories below the domain root. DOM URLs
    # resolve against index.html, while CSS assets resolve against style.css.
    for src in STATIC.rglob("*"):
        if not src.is_file() or src.suffix not in (".css", ".js", ".woff2", ".svg", ".png", ".txt"):
            continue
        dst = SITE / "static" / src.relative_to(STATIC)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".js":
            dst.write_text(src.read_text().replace("/static/", "./static/"))
        elif src.suffix == ".css":
            dst.write_text(src.read_text().replace("/static/", "./"))
        else:
            shutil.copyfile(src, dst)
    page = (STATIC / "index.html").read_text().replace("/static/", "./static/")
    page = page.replace("</head>", '  <meta name="coupbot-mode" content="solo">\n</head>')
    (SITE / "index.html").write_text(page)
    print(f"Built {SITE}")


if __name__ == "__main__":
    build()
