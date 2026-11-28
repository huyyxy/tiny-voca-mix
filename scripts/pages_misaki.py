"""Package the training G2P code, dictionaries and English tagger for Pyodide."""
import ast
from importlib.metadata import distribution
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

WHEELHOUSE = ("https://raw.githubusercontent.com/krmanik/misaki-wasm/"
              "b624ac897d4bb514f2386b18d3789a26b68b8eeb/wheelhouse/pyodide-cp312/")
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
RUNTIME = "numpy regex pydantic setuptools jinja2 requests wrapt packaging tqdm smart-open pyyaml click rich pygments".split()


def needed(path):
    parts = path.parts
    if ".." in parts or any(p in ("__pycache__", "test", "tests") for p in parts):
        return False
    if path.suffix in (".pyc", ".p", ".so", ".dylib") or path.name in ("direct_url.json", "RECORD", "INSTALLER", "REQUESTED"):
        return False
    if parts[0] == "pypinyin_dict":
        return (path.name == "__init__.py" and len(parts) <= 3
                or path.match("phrase_pinyin_data/large_pinyin*.py"))
    if parts[0] == "jieba":
        return len(parts) == 2 or parts[1] in ("finalseg", "posseg")
    if parts[0] == "misaki":
        return path.name in ("__init__.py", "en.py", "token.py", "zh_frontend.py", "tone_sandhi.py", "us_gold.json", "us_silver.json")
    return True


def build_frontend(root, assets, downloads, download):
    offline = root / "web/offline"
    runtime = assets / "pyodide"
    lock = json.loads((runtime / "pyodide-lock.json").read_text())["packages"]
    todo, seen = list(RUNTIME), set()
    while todo:
        name = todo.pop().replace("_", "-")
        if name in seen:
            continue
        seen.add(name)
        info = lock[name]
        filename = info["file_name"]
        path = downloads / filename
        download(PYODIDE + filename, path, "sha256", bytes.fromhex(info["sha256"]))
        shutil.copyfile(path, runtime / filename)
        todo.extend(info["depends"])
    (assets / "runtime.json").write_text(json.dumps(RUNTIME))

    with ZipFile(assets / "frontend.zip", "w", ZIP_DEFLATED) as archive:
        archive.writestr("tiny_voca/__init__.py", "")
        for name in ("text", "zh_text", "en_text", "context_en"):
            archive.write(root / "src/tiny_voca" / (name + ".py"), "tiny_voca/" + name + ".py")
        for requirement in (offline / "requirements.txt").read_text().splitlines():
            if not requirement or requirement.startswith("#"):
                continue
            dist = distribution(requirement.split("==")[0].split(" @ ")[0])
            for path in dist.files:
                if needed(path) and dist.locate_file(path).is_file():
                    archive.write(dist.locate_file(path), str(path))
        # Retain Misaki's exact IPA conversion; only the eSpeak library binding
        # changes from native ctypes to the en-us WebAssembly instance.
        source = distribution("misaki").locate_file("misaki/espeak.py").read_text()
        cls = next(node for node in ast.parse(source).body if getattr(node, "name", "") == "EspeakFallback")
        # Copy the original class body verbatim, omitting the native constructor.
        lines = source.splitlines(keepends=True)
        implementation = "".join("".join(lines[node.lineno-1:node.end_lineno]) for node in cls.body
                                 if getattr(node, "name", "") != "__init__")
        adapter = (offline / "espeak_binding.py").read_text()
        archive.writestr("misaki/espeak.py", adapter + "\nclass EspeakFallback(BrowserFallback):\n" + implementation)
        for filename, digest in json.loads((offline / "wasm-wheels.json").read_text()).items():
            path = downloads / filename
            download(WHEELHOUSE + filename, path, "sha256", bytes.fromhex(digest))
            with ZipFile(path) as wheel:
                for entry in wheel.infolist():
                    if not entry.is_dir() and not {"tests", "test", "__pycache__"}.intersection(Path(entry.filename).parts):
                        archive.writestr(entry.filename, wheel.read(entry))
