"""Build a static web page (e.g. for GitHub Pages) running a Kivy app.

    python -m kivy.tools.web.deploy my_app --out site   # starts my_app/main.py
    python -m http.server -d site 8000                  # open http://localhost:8000

The whole app directory is shipped (kv files, images, ...) and is the working
directory in the browser. The page needs no server-side setup: python is pyjs
(from npm, copied into the page), Kivy and the other packages are conda
packages of emscripten-forge. Which ones is solved here, like for any conda
environment, and pinned in the page. Options: flags, or the keys of a
deploy.json in the app directory (flags win).

Needs py-rattler (the solver), not Kivy: this file also runs without Kivy
built, as `python kivy/tools/web/deploy.py ...`.
"""

import argparse
import asyncio
import contextlib
import gzip
import hashlib
import json
import shutil
import tarfile
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

# pyjs and the python its packages must be built for: update together
# (7: SDL3 in the runtime)
PYJS_VERSION = "7.0.0"
PYTHON_VERSION = "3.14"
PYJS_TARBALL = (
    f"https://registry.npmjs.org/@derthorsten/pyjs/-/pyjs-{PYJS_VERSION}.tgz")
FORGE = "https://repo.prefix.dev/emscripten-forge/6x"
CONDA_FORGE = "https://conda.anaconda.org/conda-forge"
PAGE = Path(__file__).resolve().parent

# the page options and their defaults: a flag each and a key of deploy.json
OPTIONS = {
    "title": "Kivy",  # the page title
    "main": "main.py",  # the file that is started
    "packages": [],  # more packages (conda match specs: "numpy", "numpy <3")
}
# in the pyjs runtime already
PROVIDED = {"python", "python_abi", "pyjs", "emscripten-abi"}


def load_options(code, given):
    """OPTIONS, overwritten by <code>/deploy.json, overwritten by `given`
    (the flags; None: not given)"""
    options = dict(OPTIONS)
    path = Path(code) / "deploy.json"
    if path.exists():
        options.update(json.loads(path.read_text()))
    options.update({k: v for k, v in given.items() if v is not None})
    if set(options) - set(OPTIONS):
        raise SystemExit(f"unknown options {sorted(set(options) - set(OPTIONS))}")
    return options


def _download(url):
    # the channel's storage refuses urllib's default user agent
    request = urllib.request.Request(url, headers={"User-Agent": "kivy-deploy"})
    with urllib.request.urlopen(request) as response:
        return response.read()


def _cached(url, cache):
    path = cache / url.rsplit("/", 1)[-1]
    if not path.exists():
        print(f"downloading {url}")
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_download(url))
    return path


def content_hash(data):
    return hashlib.sha256(data).hexdigest()[:16]


def solve(specs, channels, arch):
    """the urls of the packages for `specs` (conda match specs) with their
    dependencies: a real solve for the browser platform, the channels in
    order of priority (strict)"""
    try:
        import rattler
    except ImportError:
        raise SystemExit("the deploy tool needs py-rattler "
                         "(pip install py-rattler)") from None
    try:
        records = asyncio.run(rattler.solve(
            channels, specs, platforms=[f"emscripten-{arch}", "noarch"]))
    except Exception as error:
        raise SystemExit(f"no solution for {specs}:\n{error}") from None
    return sorted(
        r.url for r in records if r.name.normalized not in PROVIDED)


def _normalized(info):
    name = info.name.rsplit("/", 1)[-1]
    if name == "__pycache__" or name.endswith(".pyc") or (
            name.startswith(".") and name != "."):
        return None
    info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
    return info


def _package(out, path):
    """a package file copied into the page, in a dir named by its hash (pyjs
    caches packages by url, and needs the file name): its url"""
    data = Path(path).read_bytes()
    url = f"packages/{content_hash(data)}/{Path(path).name}"
    (out / url).parent.mkdir(parents=True, exist_ok=True)
    (out / url).write_bytes(data)
    return url


def copy_pyjs(out, cache, arch, pyjs=None):
    """pyjs' dist/ and the assets of `arch` into the page (from npm, or the
    npm package dir `pyjs` of a local build): the entry module's url"""
    target = out / "pyjs"
    wanted = ("dist/", f"assets/{arch}/")
    if pyjs:
        for path in Path(pyjs).rglob("*"):
            name = path.relative_to(pyjs).as_posix()
            if path.is_file() and name.startswith(wanted):
                (target / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target / name)
    else:
        with tarfile.open(_cached(PYJS_TARBALL, cache), "r:gz") as tar:
            for member in tar.getmembers():
                name = member.name.removeprefix("package/")
                if member.isfile() and name.startswith(wanted):
                    (target / name).parent.mkdir(parents=True, exist_ok=True)
                    (target / name).write_bytes(tar.extractfile(member).read())
    # (index.js: the wasm32 runtime, wasm64.js: the wasm64 one)
    return f"./pyjs/dist/{'index' if arch == 'wasm32' else arch}.js"


def build(code, out, kivy=None, pyjs=None, cache=None, arch="wasm32", **given):
    """write the page for the app directory `code` into `out` (recreated)"""
    code, out = Path(code).resolve(), Path(out).resolve()
    options = load_options(code, given)
    cache = Path(cache) if cache else Path.home() / ".cache" / "kivy-deploy"
    if not (code / options["main"]).is_file():
        raise SystemExit(f"no {options['main']} in {code}")
    if out.exists():
        if any(out.iterdir()) and not (out / "main.js").exists():
            raise SystemExit(f"{out} is not empty and not a page of this tool")
        shutil.rmtree(out)
    out.mkdir(parents=True)

    index = (PAGE / "index.html").read_text()
    (out / "index.html").write_text(index.replace("__TITLE__", options["title"]))
    shutil.copyfile(PAGE / "main.js", out / "main.js")
    # Kivy's font and logo, for the loading screen
    data = PAGE.parents[1] / "data"
    shutil.copyfile(data / "fonts/Roboto-Regular.ttf", out / "roboto.ttf")
    shutil.copyfile(data / "logo/kivy-icon-128.png", out / "logo.png")
    pyjs_url = copy_pyjs(out, cache, arch, pyjs)

    # the packages: solved here and pinned (no solver in the browser), for the
    # python and the pyjs of the runtime. emscripten-forge's are loaded from
    # there, the others (conda-forge, a local Kivy) are copied into the page
    specs = ["kivy", f"python {PYTHON_VERSION}.*", f"pyjs =={PYJS_VERSION}"]
    channels = [FORGE, CONDA_FORGE]
    if kivy is not None:
        channels.insert(0, Path(kivy).resolve().as_uri())
    urls = []
    for url in solve(specs + list(options["packages"]), channels, arch):
        if url.startswith(FORGE):
            urls.append(url)
        elif url.startswith("file:"):
            urls.append(_package(out, url2pathname(urlparse(url).path)))
        else:
            urls.append(_package(out, _cached(url, cache)))

    # the app: an archive named by its content (browsers cache it by url)
    with contextlib.ExitStack() as stack:
        gz = stack.enter_context(gzip.GzipFile(out / "app.tar.gz", "wb", mtime=0))
        tar = stack.enter_context(tarfile.open(fileobj=gz, mode="w"))
        tar.add(code, arcname=".", filter=_normalized)
    app = f"app-{content_hash((out / 'app.tar.gz').read_bytes())}.tar.gz"
    (out / "app.tar.gz").rename(out / app)

    config = {
        "pyjs": pyjs_url,
        "urls": urls,
        "archives": [{"url": app, "path": "/app"}],
        "main": options["main"],
    }
    (out / "config.json").write_text(json.dumps(config, indent=2))
    print(f"page for {code.name} ({options['main']}) written to {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("code", type=Path, help="the app directory")
    parser.add_argument("--out", type=Path, required=True,
                        help="the page directory (recreated)")
    parser.add_argument("--kivy", type=Path,
                        help="a local Kivy: a rattler-build output dir, "
                        "used as the first channel (default: Kivy from "
                        "emscripten-forge)")
    parser.add_argument("--pyjs", type=Path,
                        help="the npm package dir of a local pyjs build "
                        "(default: pyjs from npm)")
    parser.add_argument("--cache", type=Path,
                        help="download cache (default: ~/.cache/kivy-deploy)")
    parser.add_argument("--arch", choices=["wasm32", "wasm64"],
                        default="wasm32", help="the WebAssembly architecture")
    parser.add_argument("--title", help="the page title")
    parser.add_argument("--main", help="the file to start (default: main.py)")
    parser.add_argument("--packages", nargs="*", help="more packages")
    args = vars(parser.parse_args())
    build(args.pop("code"), args.pop("out"), **args)


if __name__ == "__main__":
    main()
