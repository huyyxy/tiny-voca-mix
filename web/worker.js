importScripts('/sentence-pause.js', '/ort.wasm.min.js');
ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = new URL('/', self.location.href).href;
let session, config;

function ints(values, dims) {
  return new ort.Tensor('int64', BigInt64Array.from(values, BigInt), dims);
}
function scalar(value) {
  return new ort.Tensor('float32', Float32Array.of(value), [1]);
}

async function speak(text, speed, voice) {
  const response = await fetch('/phonemize', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text}),
  });
  if (!response.ok) throw Error(await response.text());
  const chunks = await response.json();
  const speaker = config.voices.indexOf(voice);
  if (speaker < 0) throw Error('未知音色');
  const clips = [];
  for (const [ids, stress, startsSentence] of chunks) {
    const result = await session.run({
      tokens: ints(ids, [1, ids.length]), stress: ints(stress, [1, ids.length]),
      voice: ints([speaker], [1]), speed: scalar(speed), pitch_shift: scalar(0), pitch_range: scalar(1),
    });
    if (startsSentence) addSentencePause(clips, result.audio.data, config.sample_rate);
    clips.push(result.audio.data);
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
    if (!session) {
      postMessage({status: '正在加载 ONNX 模型…'});
      config = await fetch('/model.json').then(response => response.json());
      session = await ort.InferenceSession.create('/model.onnx', {executionProviders: ['wasm']});
    }
    postMessage({status: '正在浏览器中合成…'});
    const wav = await speak(data.text, data.speed, data.voice);
    postMessage({wav}, [wav]);
  } catch (error) {
    postMessage({error: error.message || String(error)});
  }
};
