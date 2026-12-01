"""Package the training G2P code, dictionaries and English tagger for Pyodide."""
import ast
from importlib.metadata import distribution
import json
from pathlib import PurePosixPath
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

WHEELHOUSE = ("https://raw.githubusercontent.com/krmanik/misaki-wasm/"
              "b624ac897d4bb514f2386b18d3789a26b68b8eeb/wheelhouse/pyodide-cp312/")
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
RUNTIME = ["numpy", "regex", "packaging", "typing-extensions", "tqdm"]
# Misaki uses tok2vec and tagger. Exclude all other English model components.
UNUSED_PIPES = ("ner", "parser", "senter", "lemmatizer", "attribute_ruler")


def needed(path):
    parts = path.parts
    if ".." in parts or any(p in ("__pycache__", "test", "tests") for p in parts):
        return False
    if path.suffix in (".pyc", ".p", ".so", ".dylib") or path.name in ("direct_url.json", "RECORD", "INSTALLER", "REQUESTED"):
        return False
    if parts[0] == "pypinyin_dict":
        return (path.name == "__init__.py" and len(parts) <= 3
                or path.match("phrase_pinyin_data/large_pinyin*.py"))
    if parts[0] == "en_core_web_sm" and any(part in UNUSED_PIPES for part in parts):
        return False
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

    with ZipFile(assets / "frontend.zip", "w", ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("tiny_voca/__init__.py", "")
        for name in ("frontend_compat", "misaki_corrections", "reading_rules", "text", "zh_text", "en_text", "context_en", "sentences"):
            archive.write(root / "src/tiny_voca" / (name + ".py"), "tiny_voca/" + name + ".py")
        archive.write(root / "src/tiny_voca/misaki_corrections.json", "tiny_voca/misaki_corrections.json")
        for requirement in (offline / "requirements.txt").read_text().splitlines():
            if not requirement or requirement.startswith("#"):
                continue
            dist = distribution(requirement.split("==")[0].split(" @ ")[0])
            for path in dist.files:
                if needed(path) and dist.locate_file(path).is_file():
                    if str(path) == "misaki/en.py":
                        # enable= still loads unused component weights. Exclude them at load time.
                        original = "spacy.load(name, enable=components)"
                        source = dist.locate_file(path).read_text()
                        assert source.count(original) == 1
                        archive.writestr(str(path), source.replace(original, f"spacy.load(name, exclude={UNUSED_PIPES!r})"))
                    else:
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
        # spaCy and Thinc use Pydantic's v1 compatibility API. It is pure Python.
        info = lock["pydantic"]
        path = downloads / info["file_name"]
        download(PYODIDE + path.name, path, "sha256", bytes.fromhex(info["sha256"]))
        with ZipFile(path) as wheel:
            archive.writestr("pydantic/__init__.py", "from .v1 import *\n")
            for member in wheel.namelist():
                if (member.startswith("pydantic/v1/") and member.endswith(".py")) or "LICENSE" in member:
                    archive.writestr(member, wheel.read(member))
        for filename, digest in json.loads((offline / "wasm-wheels.json").read_text()).items():
            path = downloads / filename
            download(WHEELHOUSE + filename, path, "sha256", bytes.fromhex(digest))
            with ZipFile(path) as wheel:
                for entry in wheel.infolist():
                    member = PurePosixPath(entry.filename)
                    if entry.is_dir() or {"tests", "test", "__pycache__"}.intersection(member.parts):
                        continue
                    if member.suffix in (".cpp", ".c", ".h", ".hpp", ".pxd", ".pyx", ".pyi"):
                        continue
                    if member.parts[:2] == ("spacy", "lang") and len(member.parts) > 3 and member.parts[2] != "en":
                        continue
                    if entry.filename.startswith("spacy/cli/"):
                        continue
                    data = wheel.read(entry)
                    if entry.filename == "spacy/__init__.py":
                        # Importing CLI info eagerly pulls in registry download, templating,
                        # packaging and console tooling. Pages only calls spacy.load().
                        cli_import = b"from .cli.info import info  # noqa: F401"
                        assert data.count(cli_import) == 1
                        data = data.replace(cli_import, b"")
                    archive.writestr(entry.filename, data)
