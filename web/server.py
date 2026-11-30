"""Local TTS demo. Run from the project with PYTHONPATH=src."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
from pathlib import Path

from tiny_voca.sentences import finished, sentences, shorter
from tiny_voca.frontend_compat import supports_weights
from tiny_voca.text import NothingToPronounce, phonemize

PAGE = Path(__file__).with_name("index.html")


ASSETS = PAGE.parent / "assets"
ORT = ASSETS / "ort"


def phone_chunks(text, limit):
    def split(piece):
        try:
            phones = phonemize(piece)
        except NothingToPronounce:
            return
        if len(phones) <= limit:
            yield [phones.ids, phones.stress]
            return
        parts = shorter(piece)
        if len(parts) < 2:
            boundaries = [match.end() for match in re.finditer(r"[，。！？；、\u3400-\u9fff]", piece)
                          if match.end() < len(piece)]
            if boundaries:
                cut = min(boundaries, key=lambda i: abs(i - len(piece) / 2))
                parts = [piece[:cut], piece[cut:]]
        if len(parts) < 2:
            raise ValueError("单个词超过模型支持的长度")
        for part in parts:
            yield from split(part)

    return [[ids, stress, index == 0] for piece in sentences(finished(text))
            for index, (ids, stress) in enumerate(split(piece))]


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, kind, data):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.server.browser_model:
            if self.path == "/voices":
                return self.reply(200, "application/json", json.dumps(self.server.browser_model["voices"]).encode())
            resources = {
                "/app.js": (PAGE.with_name("browser.js"), "application/javascript"),
                "/worker.js": (PAGE.with_name("worker.js"), "application/javascript"),
                "/sentence-pause.js": (PAGE.parent / "pages" / "sentence-pause.js", "application/javascript"),
                "/model.onnx": (ASSETS / "announcers.onnx", "application/octet-stream"),
                "/model.json": (ASSETS / "announcers.json", "application/json"),
                "/ort.wasm.min.js": (ORT / "ort.wasm.min.js", "application/javascript"),
                "/ort-wasm-simd-threaded.mjs": (ORT / "ort-wasm-simd-threaded.mjs", "application/javascript"),
                "/ort-wasm-simd-threaded.wasm": (ORT / "ort-wasm-simd-threaded.wasm", "application/wasm"),
            }
            if self.path in resources:
                path, kind = resources[self.path]
                return self.reply(200, kind, path.read_bytes())
        if self.path == "/voices":
            return self.reply(200, "application/json", json.dumps(self.server.model.config.speakers).encode())
        if self.path == "/app.js":
            return self.reply(200, "application/javascript", PAGE.with_name("app.js").read_bytes())
        if self.path != "/":
            return self.send_error(404)
        self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())

    def do_POST(self):
        expected = "/phonemize" if self.server.browser_model else "/synthesize"
        if self.path != expected:
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 32000:
                raise ValueError("请输入 1 至 2000 个字符")
            query = json.loads(self.rfile.read(length))
            phrase = query["text"]
            if not isinstance(phrase, str) or not 0 < len(phrase.strip()) <= 2000:
                raise ValueError("请输入 1 至 2000 个字符")
            if self.server.browser_model:
                chunks = phone_chunks(phrase.strip(), min(90, self.server.browser_model["max_tokens"]))
                if not chunks:
                    raise ValueError("请输入可朗读的中文、英文或数字")
                return self.reply(200, "application/json", json.dumps(chunks).encode())
            from tiny_voca.local_infer import synthesize_wav
            audio = synthesize_wav(self.server.model, phrase.strip(), float(query.get("speed", 1)), query.get("voice"))
        except (KeyError, TypeError, ValueError, RuntimeError) as exc:
            return self.reply(400, "text/plain; charset=utf-8", str(exc).encode())
        self.reply(200, "audio/wav", audio)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--checkpoint", type=Path, help="使用指定的 PyTorch 权重在服务端推理")
    args = parser.parse_args()
    metadata = None
    model = None
    if args.checkpoint:
        try:
            from tiny_voca.local_infer import load_local
        except ModuleNotFoundError as exc:
            if exc.name == "torch":
                parser.error("--checkpoint 需要安装 requirements-local.txt")
            raise
        model = load_local(args.checkpoint)
    else:
        metadata = json.loads((ASSETS / "announcers.json").read_text())
        if not supports_weights(metadata["frontend"], metadata["symbols"], metadata["frontend_fingerprint"]):
            parser.error("ONNX 模型与本机 Misaki 前端不匹配")
        if not (ORT / "ort.wasm.min.js").is_file():
            parser.error("请先运行 npm ci --prefix web 并执行 npm run prepare:wasm --prefix web")
        if not (ASSETS / "announcers.onnx").is_file():
            parser.error("找不到 web/assets/announcers.onnx")

    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.browser_model = metadata
        server.model = model
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
