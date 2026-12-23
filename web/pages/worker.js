const asset = path => new URL('assets/' + path, self.location.href).href;
importScripts('sentence-pause.js', asset('pyodide/pyodide.js'), asset('ort/dist/ort.wasm.min.js'));

let session, config, phonemize, splitSentences;
let preparationStarted, preparationMs = 0;

function beginLanguage(language) {
  preparationStarted = performance.now();
  postMessage({status: `首次使用${language}，正在准备${language}发音…`});
}

function endLanguage() {
  preparationMs += performance.now() - preparationStarted;
  postMessage({status: '正在合成语音…'});
}

async function initialize() {
  const {createEspeak} = await import(asset('espeak/dist/browser.js'));
  const [py, espeak, archive, metadata] = await Promise.all([
    loadPyodide({indexURL: asset('pyodide/')}),
    createEspeak({dataUrl: asset('espeak/espeak-ng-data/')}),
    fetch(asset('frontend.zip')).then(response => response.arrayBuffer()),
    fetch(asset('announcers.json')).then(response => response.json()),
  ]);
  const packages = await fetch(asset('runtime.json')).then(response => response.json());
  postMessage({status: '首次合成：正在加载发音组件…'});
  await py.loadPackage(packages);
  config = metadata;
  espeak.setVoice('en-us');
  py.registerJsModule('browser_speech', {
    begin_language: beginLanguage, end_language: endLanguage,
    english_ipa: word => espeak.phonemes(word, {tie: true, separator: '^'}),
  });
  postMessage({status: '首次合成：正在解压发音词典…'});
  py.unpackArchive(archive, 'zip', {extractDir: '/frontend'});
  py.runPython(`
import sys, json
sys.path.insert(0, '/frontend')
from tiny_voca import text
from tiny_voca.sentences import finished, sentences
from browser_speech import begin_language, end_language

def prepare_mandarin():
    from jieba import posseg
    text._mandarin()
    posseg.dt.tokenizer.initialize()

def on_first_use(name, language, prepare):
    original = getattr(text, name)
    def first(*args):
        begin_language(language)
        try:
            prepare()
            setattr(text, name, original)
        finally:
            end_language()
        return original(*args)
    setattr(text, name, first)

on_first_use('_mandarin_units', '中文', prepare_mandarin)
on_first_use('_english_units', '英文', text._american)

def sentences_json(phrase):
    return json.dumps(sentences(finished(phrase)))

def phonemize_json(phrase):
    try:
        result = text.phonemize(phrase)
    except text.NothingToPronounce:
        return 'null'
    except text.UnsupportedSymbol as error:
        return json.dumps({"inputError": str(error)})
    return json.dumps([result.ids, result.stress])
`);
  const symbols = JSON.parse(py.runPython('json.dumps(text.SYMBOLS)'));
  if (JSON.stringify(symbols) !== JSON.stringify(config.symbols)) throw Error('模型与浏览器音素表不匹配');
  phonemize = py.globals.get('phonemize_json');
  splitSentences = py.globals.get('sentences_json');
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = asset('ort/dist/');
  postMessage({status: '正在加载语音模型…'});
  session = await ort.InferenceSession.create(asset('announcers.onnx'), {executionProviders: ['wasm']});
}

// Bound the frame-level attention matrix on phones and low-memory devices.
function* utterances(phrase) {
  const phones = JSON.parse(phonemize(phrase));
  if (!phones) return;
  if (phones.inputError) throw Error(phones.inputError);
  if (phones[0].length <= Math.min(90, config.max_tokens)) {
    yield phones;
    return;
  }
  const middle = Math.floor(phrase.length / 2);
  const breaks = [...phrase.matchAll(/[，,；;：:、\s]|[\u3400-\u9fff]/gu)]
    .map(match => match.index + 1).filter(i => i < phrase.length);
  const cut = breaks.length ? breaks.reduce((a, b) =>
    Math.abs(a - middle) <= Math.abs(b - middle) ? a : b) : middle;
  if (!cut) throw Error('单个词超过模型支持的长度。');
  yield* utterances(phrase.slice(0, cut));
  yield* utterances(phrase.slice(cut));
}

function ints(values, dims) {
  return new ort.Tensor('int64', BigInt64Array.from(values, BigInt), dims);
}
function scalar(value) {
  return new ort.Tensor('float32', Float32Array.of(value), [1]);
}

async function speak(text, speed, voice) {
  const speaker = config.voices.indexOf(voice);
  if (speaker < 0) throw Error("未知音色");
  const pieces = JSON.parse(splitSentences(text));
  const clips = [];
  for (const piece of pieces) {
    let startsSentence = true;
    for (const [ids, stress] of utterances(piece)) {
      const result = await session.run({
        tokens: ints(ids, [1, ids.length]), stress: ints(stress, [1, ids.length]),
        voice: ints([speaker], [1]), speed: scalar(speed), pitch_shift: scalar(0), pitch_range: scalar(1),
      });
      if (startsSentence) addSentencePause(clips, result.audio.data, config.sample_rate);
      clips.push(result.audio.data);
      startsSentence = false;
    }
  }
  if (!clips.length) throw Error('请输入可朗读的中文、英文或数字。');
  const samples = clips.reduce((n, clip) => n + clip.length, 0);
  const wav = new ArrayBuffer(44 + samples * 2);
  const view = new DataView(wav);
  function tag(at, value) {
    for (let i = 0; i < value.length; i++) view.setUint8(at + i, value.charCodeAt(i));
  }
  tag(0, 'RIFF');
  view.setUint32(4, 36 + samples * 2, true);
  tag(8, 'WAVE'); tag(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, config.sample_rate, true);
  view.setUint32(28, config.sample_rate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  tag(36, 'data'); view.setUint32(40, samples * 2, true);
  let peak = 0;
  for (const clip of clips) for (const sample of clip) peak = Math.max(peak, Math.abs(sample));
  if (!Number.isFinite(peak) || !peak) throw Error('模型未生成有效音频。');
  const scale = 32767 * Math.min(1, 0.99 / peak);
  let offset = 44;
  for (const clip of clips) {
    for (const sample of clip) {
      view.setInt16(offset, Math.round(sample * scale), true);
      offset += 2;
    }
  }
  return wav;
}

self.onmessage = async ({data}) => {
  try {
    if (!session) await initialize();
    postMessage({status: '正在合成语音…'});
    preparationMs = 0;
    const started = performance.now();
    const wav = await speak(data.text, data.speed, data.voice);
    const synthesisMs = Math.round(performance.now() - started - preparationMs);
    postMessage({wav, synthesisMs}, [wav]);
  } catch (error) {
    postMessage({error: error.message || String(error)});
  }
};
