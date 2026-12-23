"""Verify a served Pages release with Playwright, Chrome and the training input ZIP."""
import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def evaluation_rows(path, all_sentences=False):
    ids = {json.loads(line)["id"] for ref in (ROOT / "evaluation/g2p/references").glob("misaki-*-references.jsonl")
           for line in ref.read_text().splitlines()}
    ids.update(json.loads((ROOT / "tests/fixtures/pages-misaki-punctuation.json").read_text()))
    with ZipFile(path) as archive:
        def rows(name):
            member, = [p for p in archive.namelist() if p.endswith("/" + name)]
            with archive.open(member) as stream:
                return {r["id"]: r for r in map(json.loads, stream) if all_sentences or r["id"] in ids}
        texts, labels = rows("corpus.jsonl"), rows("misaki.jsonl")
    if all_sentences:
        ids = texts.keys()
    assert ids == texts.keys() == labels.keys()
    return [(texts[key], labels[key]) for key in sorted(ids)]


def synthesize(page, text, voice):
    page.locator("#text").fill(text)
    page.locator("#voice").select_option(voice)
    page.locator("#speak").click()
    page.wait_for_function("!document.querySelector('#speak').disabled", timeout=300000)
    status = page.locator("#status").inner_text()
    assert "合成完成" in status, status
    frames = page.locator("#audio").evaluate("""async a => {
        const buffer = await (await fetch(a.src)).arrayBuffer();
        const pcm = new Int16Array(buffer, 44);
        if (new DataView(buffer).getUint32(24, true) !== 24000 ||
            !pcm.some(value => Math.abs(value) > 100)) throw Error('Invalid wave');
        return pcm.length;
    }""")
    print(f"{voice}: {text} ({frames} frames)", flush=True)


def check(url, archive, all_sentences=False):
    cases = evaluation_rows(archive, all_sentences)
    with sync_playwright() as tools:
        browser = tools.chromium.launch(channel="chrome")
        context = browser.new_context()
        page = context.new_page()
        page.goto(url)
        synthesize(page, "第一次使用，请准备语音资源。", "male")
        context.set_offline(True)
        page.reload()
        assert page.evaluate("navigator.onLine") is False
        synthesize(page, "窗外的梧桐树今天又长高了一点。", "female")
        synthesize(page, "Please record a message after the meeting.", "male")
        page.reload()
        synthesize(page, "这次 rehearsal 改在星期四的下午。", "female")
        worker, = page.workers
        for symbol, word in (("=", "equals"), ("+", "plus"), ("/", "slash"), ("&", "and")):
            phrase = f"a {symbol} b"
            expected = f"a {word} b"
            assert worker.evaluate("t => JSON.parse(phonemize(t))", phrase) == worker.evaluate(
                "t => JSON.parse(phonemize(t))", expected), phrase
            synthesize(page, phrase, "female")
        for phrase, expected in (("1 = 2", "one equals two"),
                                 ("一加一 tiny = voca 二", "一加一 tiny equals voca 二")):
            assert worker.evaluate("t => JSON.parse(phonemize(t))", phrase) == worker.evaluate(
                "t => JSON.parse(phonemize(t))", expected), phrase
            synthesize(page, phrase, "male")
        page.locator("#text").fill("a ☃ b")
        page.locator("#speak").click()
        page.wait_for_function("!document.querySelector('#speak').disabled", timeout=300000)
        status = page.locator("#status").inner_text()
        assert "暂不支持符号" in status and "Traceback" not in status, status
        synthesize(page, "a equals b", "female")
        counts = Counter()
        failures = []
        fallback = json.loads((ROOT / "tests/fixtures/pages-misaki-fallback.json").read_text())
        assert worker.evaluate("t => JSON.parse(phonemize(t))", fallback["text"]) == [
            fallback["tokens"], fallback["stress"]], "eSpeak fallback differs from native Misaki"
        for start in range(0, len(cases), 128):
            batch = cases[start:start+128]
            actual = worker.evaluate(
                "texts => texts.map(t => JSON.parse(phonemize(t)))",
                [record["text"] for record, _ in batch])
            for (record, label), result in zip(batch, actual, strict=True):
                if result != [label["tokens"], label["stress"]]:
                    failures.append((record["id"], record["text"], result, label["tokens"], label["stress"]))
                counts[record["language"]] += 1
        print("Compared complete token and stress sequences:", dict(counts), flush=True)
        assert not failures, (len(failures), failures[:3])
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("training_zip", type=Path)
    parser.add_argument("--all-sentences", action="store_true", help="Compare every saved training annotation")
    args = parser.parse_args()
    check(args.url, args.training_zip, args.all_sentences)
