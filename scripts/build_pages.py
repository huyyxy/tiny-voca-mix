"""Assemble the self-contained GitHub Pages site in a new output directory."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from pages_misaki import build_frontend

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

# Exact npm archives, verified against each release's published integrity hash.
PACKAGES = {
    "ort": (
        "onnxruntime-web/-/onnxruntime-web-1.20.1.tgz",
        "TePF6XVpLL1rWVMIl5Y9ACBQcyCNFThZON/jgElNd9Txb73CIEGlklhYR3UEr1cp5r0rbGI6nDwwrs79g7WjoA==",
        ["dist/ort.wasm.min.js", "dist/ort-wasm-simd-threaded.mjs",
         "dist/ort-wasm-simd-threaded.wasm"],
    ),
    "pyodide": (
        "pyodide/-/pyodide-0.26.4.tgz",
        "z2CHsjVlhhJi5tYBF0AYAfNEPo3zq/z+xOpFtk1tweJkRaTqU4UK/7pLvo8DBU2VDPH31vB3pSI+8fnoqrVrFg==",
        ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm",
         "pyodide-lock.json", "python_stdlib.zip"],
    ),
    "espeak": (
        "@spelling-creator/spellophone/-/spellophone-0.2.1.tgz",
        "VIqceoh9+mdm63S2pY1FGGVH5nateiLZY0PoD+ADFqKWl+zYLnY13zeywVDzc/w+hv9uLTItSC96sHbHBiNPtA==",
        ["dist/browser.js", "dist/core-w4y-vCu9.js", "wasm/espeak-ng.js",
         "wasm/espeak-ng.wasm", "espeak-ng-data/manifest.json",
         "espeak-ng-data/core.bin.gz", "espeak-ng-data/en_dict.gz", "LICENSE"],
    ),
}


def download(url, path, algorithm, digest):
    if not path.exists() or hashlib.new(algorithm, path.read_bytes()).digest() != digest:
        subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                        "--retry", "3", "--max-time", "180", url, "-o", str(path)], check=True)
    if hashlib.new(algorithm, path.read_bytes()).digest() != digest:
        raise ValueError(f"Checksum mismatch: {url}")


def build(site, downloads):
    site.mkdir(parents=True, exist_ok=True)
    if any(site.iterdir()):
        raise ValueError(f"Use an empty output directory: {site}")
    shutil.copytree(WEB / "pages", site, dirs_exist_ok=True)
    assets = site / "assets"
    shutil.copytree(WEB / "assets" / "licenses", assets / "licenses")
    for name in ("announcers.onnx", "announcers.json"):
        shutil.copyfile(WEB / "assets" / name, assets / name)
    for name, (package, checksum, files) in PACKAGES.items():
        archive = downloads / (name + ".tgz")
        download("https://registry.npmjs.org/" + package, archive, "sha512", base64.b64decode(checksum))
        with tarfile.open(archive) as tar:
            for member in files:
                target = assets / name / member
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(tar.extractfile("package/" + member).read())

    build_frontend(ROOT, assets, downloads, download)

    template = (WEB / "sw.js").read_text()
    digest = hashlib.sha256(template.encode())
    sizes = {}
    packed = {}
    for path in sorted(site.rglob("*")):
        if path.is_file():
            url = path.relative_to(site).as_posix()
            sizes[url] = path.stat().st_size
            data = path.read_bytes()
            digest.update(url.encode() + hashlib.sha256(data).digest())
            if len(data) >= 16384 and path.suffix not in (".gz", ".zip"):
                payload = gzip.compress(data, compresslevel=9, mtime=0)
                if len(payload) < 0.95 * len(data):
                    # Opaque suffix keeps static hosts from decoding the payload in transit.
                    path.with_name(path.name + ".pack").write_bytes(payload)
                    packed[url] = len(payload)
    (site / "sw.js").write_text(template.replace("__VERSION__", digest.hexdigest()[:16])
                                .replace("/* FILE SIZES */ {}", json.dumps(sizes))
                                .replace("/* PACKED SIZES */ {}", json.dumps(packed)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--downloads", type=Path, help="Reuse verified package downloads")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        downloads = args.downloads or Path(tmp)
        downloads.mkdir(parents=True, exist_ok=True)
        build(args.output, downloads)
