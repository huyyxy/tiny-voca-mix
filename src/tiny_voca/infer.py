import argparse
from pathlib import Path
import torch
from .config import CHECKPOINT_FORMAT, Config
from .model import TinyVoca, UtteranceTooLong
from .sentences import finished, sentences, shorter
from .frontend_compat import supports_weights
from .text import NothingToPronounce, phonemize

# The loudest sample of the audio that ``speak_text`` and the command return.
PEAK = 0.99
# Said when no sentence of a text could be read. The browser demo says the same.
LANGUAGE_ONLY = "tiny-voca only reads the language it was trained on"


def load_model(path, device="cpu"):
    """Load a checkpoint trained with the active Misaki frontend and inventory."""
    state = torch.load(path, map_location="cpu", weights_only=True)
    if state.get("format_version") != CHECKPOINT_FORMAT:
        raise ValueError("unsupported checkpoint format: byte-token checkpoints (format 2-3) cannot be used with this code")
    frontend = state["frontend"]
    if not supports_weights(frontend["phonemizer"], frontend["symbols"], frontend["fingerprint"]):
        raise ValueError("checkpoint requires a different frontend; expected the current Misaki fingerprint and inventory")
    model = TinyVoca(Config.from_dict(state["config"]))
    model.load_state_dict(state["model"], strict=True)
    return model.to(device).eval()


def limit_peak(wave, peak=PEAK):
    """``wave`` scaled down as a whole when its loudest sample is above
    ``peak``; quieter audio is returned as it is. The model sometimes peaks
    above 1.0, and that clips when the audio is saved as 16-bit samples."""
    loudest = float(wave.abs().max()) if wave.numel() else 0.0
    return wave * (peak / loudest) if loudest > peak else wave


def _voice(model, phones, voice, speed, pitch_shift, seed, pitch_range):
    """Phonemes -> (float waveform tensor, details): one call of the model."""
    device = next(model.parameters()).device
    tokens = torch.tensor([phones.ids], device=device)
    stress = torch.tensor([phones.stress], device=device)
    speaker = torch.tensor([model.config.speakers.index(voice)], device=device)
    audio, lengths, details = model.synthesize(tokens, stress, torch.tensor([len(phones)], device=device), speaker, speed, pitch_shift, seed, pitch_range)
    if not torch.isfinite(audio).all():
        raise RuntimeError("model produced non-finite audio")
    return audio[0, :int(lengths[0])].cpu(), details


def speak(model, text, voice, speed=1.0, pitch_shift=0.0, seed=0, pitch_range=1.0):
    """One utterance: text -> (float waveform tensor, phonemized text, details).
    Same front end as training. The audio is the model's output as it is and
    can peak above 1.0 (see ``limit_peak``). ``speak_text`` reads text of any
    length."""
    phones = phonemize(text)
    if len(phones) > model.config.max_tokens:
        raise ValueError("text is too long for one utterance; speak_text splits it into sentences")
    wave, details = _voice(model, phones, voice, speed, pitch_shift, seed, pitch_range)
    return wave, phones, details


def speak_text(model, text, voice, speed=1.0, pitch_shift=0.0, seed=0, pitch_range=1.0, peak=PEAK):
    """Text of any length -> (float waveform tensor, phonemized utterances).

    The text is read sentence by sentence and the audio is joined. A text that
    ends without a mark gets a full stop (``finished``). A sentence
    too long for one call of the model (``max_tokens`` phonemes or
    ``max_frames`` frames) is cut after commas, then between words. A sentence
    with nothing to pronounce (another script, a face, signs only) is skipped;
    when no sentence could be read, ``NothingToPronounce`` says so. The audio
    is scaled down as a whole when it peaks above ``peak``, so that it can be
    saved as 16-bit samples without clipping; ``peak=None`` returns the
    model's output as it is."""
    limit = model.config.max_tokens - 12
    waves, spoken = [], []

    def read(piece):
        try:
            phones = phonemize(piece)
        except NothingToPronounce:
            return
        if len(phones) <= limit:
            try:
                wave, _ = _voice(model, phones, voice, speed, pitch_shift, seed + len(spoken), pitch_range)
            except UtteranceTooLong:
                pass
            else:
                waves.append(wave)
                spoken.append(phones)
                return
        pieces = shorter(piece)
        if not pieces:
            raise ValueError(f"one word is too long to speak: {piece[:40]!r}")
        for part in pieces:
            read(part)

    for sentence in sentences(finished(text)):
        start = len(waves)
        read(sentence)
        if 0 < start < len(waves):
            target = round(model.config.sample_rate * 0.35)
            # Credit contiguous quiet samples (at most -40 dBFS) on both sides.
            tail, head = waves[start - 1][-target:], waves[start][:target]
            last_loud = (tail.abs() > 0.01).nonzero()
            first_loud = (head.abs() > 0.01).nonzero()
            trailing = len(tail) - 1 - int(last_loud[-1, 0]) if len(last_loud) else len(tail)
            leading = int(first_loud[0, 0]) if len(first_loud) else len(head)
            gap = target - trailing - leading
            if gap > 0:
                waves.insert(start, head.new_zeros(gap))
    if not waves:
        raise NothingToPronounce(f"nothing in the text could be read: {LANGUAGE_ONLY}")
    wave = torch.cat(waves)
    return (wave if peak is None else limit_peak(wave, peak)), spoken


def main():
    parser = argparse.ArgumentParser(description="Generate speech from a trained tiny-voca inference checkpoint")
    parser.add_argument("--checkpoint", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", help="Text of any length; it is read sentence by sentence")
    source.add_argument("--text-file", type=Path, help="Read the text from a file (UTF-8)")
    parser.add_argument("--voice", help="voice name (defaults to the first voice in the checkpoint)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--speed", type=float, default=1)
    parser.add_argument("--pitch-shift", type=float, default=0, help="Added to log F0 (0.058 is about one semitone)")
    parser.add_argument("--pitch-range", type=float, default=1, help="Scale pitch movement around the utterance mean (1 = as predicted)")
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    import soundfile as sf
    model = load_model(args.checkpoint, args.device)
    if args.voice is None:
        args.voice = model.config.speakers[0]
    if args.voice not in model.config.speakers:
        parser.exit(2, f"unknown voice {args.voice!r}; this checkpoint has {list(model.config.speakers)}\n")
    text = args.text if args.text is not None else args.text_file.read_text(encoding="utf-8")
    try:
        raw, spoken = speak_text(model, text, args.voice, args.speed, args.pitch_shift, pitch_range=args.pitch_range, peak=None)
    except NothingToPronounce:
        parser.exit(1, f"{LANGUAGE_ONLY}. Nothing in the text could be read, so no file was written.\n")
    wave = limit_peak(raw)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Float samples, never above PEAK: a later conversion to 16-bit does not clip.
    sf.write(args.output, wave.numpy(), model.config.sample_rate, subtype="FLOAT")
    for phones in spoken:
        print(" ".join(phones.symbols))
    loudest = float(raw.abs().max())
    scaled = f", scaled down to {PEAK}" if wave is not raw else ""
    print(f"Saved {len(wave)/model.config.sample_rate:.2f}s in {len(spoken)} utterance{'s' if len(spoken) != 1 else ''}; peak={loudest:.4f}{scaled}")


if __name__ == "__main__":
    main()
