"""Apply the frozen four-pass Misaki rules in their fitted order."""
import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_suffix('.json')


@lru_cache(maxsize=1)
def _index():
    stages = []
    for stage in json.loads(DATA.read_text(encoding='utf-8')):
        groups = {}
        for surface, old, left, phrase, confidence, gain, new in stage['rules']:
            key = surface, phrase[left], old
            groups.setdefault(key, []).append((left, phrase, (confidence, gain, new)))
        stages.append(groups)
    return stages


def correct(sentence, at, reading, surface):
    for groups in _index():
        candidates = groups.get((surface, sentence[at], reading))
        if candidates:
            best = max((rank for left, phrase, rank in candidates
                        if at >= left and sentence.startswith(phrase, at - left)),
                       default=None)
            if best:
                reading = best[2]
    return reading
