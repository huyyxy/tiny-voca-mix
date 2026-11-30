// Count quiet samples already present at the join (-40 dBFS peak threshold).
function addSentencePause(clips, next, sampleRate) {
  if (!clips.length) return;
  const target = Math.round(sampleRate * 0.35);
  const previous = clips[clips.length - 1];
  let quiet = 0;
  for (let i = previous.length - 1; i >= 0 && quiet < target; i--) {
    if (Math.abs(previous[i]) > 0.01) break;
    quiet++;
  }
  for (let i = 0; i < next.length && quiet < target; i++) {
    if (Math.abs(next[i]) > 0.01) break;
    quiet++;
  }
  if (quiet < target) clips.push(new Float32Array(target - quiet));
}
