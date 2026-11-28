const el = id => document.getElementById(id);
fetch('/voices').then(r => r.json()).then(voices => {
  const labels = {male:'男播音员', female:'女播音员'};
  for (const voice of voices) el('voice').add(new Option(labels[voice] || voice, voice));
  el('speak').disabled = !voices.length;
}).catch(error => { el('status').textContent = error.message; });
el('speed').oninput = () => el('rate').value = Number(el('speed').value).toFixed(2);
let worker;
el('speak').onclick = () => {
  el('speak').disabled = true;
  el('status').textContent = '正在准备浏览器推理…';
  if (!worker) {
    worker = new Worker('/worker.js');
    worker.onerror = event => {
      el('status').textContent = event.message || '推理启动失败';
      worker.terminate();
      worker = undefined;
      el('speak').disabled = false;
    };
    worker.onmessage = ({data}) => {
      if (data.status) {
        el('status').textContent = data.status;
        return;
      }
      el('speak').disabled = false;
      if (data.error) {
        el('status').textContent = data.error;
        return;
      }
      const audio = el('audio');
      if (audio.src) URL.revokeObjectURL(audio.src);
      audio.src = URL.createObjectURL(new Blob([data.wav], {type: 'audio/wav'}));
      audio.hidden = false;
      el('status').textContent = '合成完成。';
      audio.play().catch(() => {});
    };
  }
  worker.postMessage({text: el('text').value, speed: Number(el('speed').value), voice: el('voice').value});
};
