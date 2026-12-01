"""Fit and evaluate local reading corrections on pypinyin or the current Misaki frontend."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple

from pypinyin import Style, lazy_pinyin

HERE = Path(__file__).resolve().parent


class Case(NamedTuple):
    source: str
    surface: bool
    sentence: str
    at: int
    label: str
    misaki_hit: bool
    stock: str
    test: bool


@lru_cache(maxsize=1024)
def readings(sentence, surface):
    result = lazy_pinyin(sentence, style=Style.TONE3, neutral_tone_with_five=True,
                         errors=list, tone_sandhi=surface)
    if len(result) != len(sentence):
        raise ValueError(f"Character alignment failed for {sentence!r}")
    return result


def held_out(sentence):
    return int.from_bytes(hashlib.sha256(sentence.encode()).digest()[:4], 'big') % 5 == 0


def load(data, misaki, frontend):
    rows = []
    with data.open(encoding='utf-8') as src, misaki.open(encoding='utf-8-sig') as ref:
        for line, (raw, scored) in enumerate(zip_longest(src, csv.DictReader(ref)), 1):
            if raw is None or scored is None:
                raise ValueError(f"Misaki CSV length differs from JSONL at line {line}")
            case = json.loads(raw)
            sentence, offset = case['sentence'], case['offset']
            level = case.get('reference_level', 'lexical')
            label = case['expected'].replace('ü', 'v')
            if not (int(scored['line']) == line and int(scored['offset']) == offset
                    and all(case[k] == scored[k] for k in ('source', 'sentence', 'target'))
                    and sentence[offset] == case['target'] and label == scored['expected']
                    and level == scored['reference_level']
                    and case.get('recording', '') == scored['recording']):
                raise ValueError(f"Misaki CSV differs from JSONL at line {line}")
            surface = level == 'surface'
            hit = scored['result'] == 'match' if surface else scored['before_sandhi'] == label
            if frontend == 'misaki':
                stock = scored['actual' if surface else 'before_sandhi']
                if (stock == label) != hit:
                    raise ValueError(f"Misaki spelling and score disagree at line {line}")
            else:
                stock = readings(sentence, surface)[offset]
            rows.append(Case(case['source'], surface, sentence, offset, label, hit,
                             stock, held_out(sentence)))
    return rows


# Each pass proposes replacements for the previous pass's prediction. Every
# candidate is scored against all matching training rows, including regressions.
def contexts(sentence, at, width):
    for left in range(width):
        start = at - left
        if start >= 0 and start + width <= len(sentence):
            yield left, sentence[start:start + width]


def fit(rows, predictions, width):
    counts = defaultdict(Counter)
    for row, old in zip(rows, predictions):
        if row.test or not old:
            continue
        for left, phrase in contexts(row.sentence, row.at, width):
            counts[row.surface, old, left, phrase][row.label] += 1
    rules = {}
    for key, labels in counts.items():
        label, hits = labels.most_common(1)[0]
        gain = hits - labels[key[1]]
        if gain >= 3 and hits / labels.total() >= 0.8:
            rules[key] = (hits / labels.total(), gain, label)
    return rules


def apply(rows, predictions, width, rules):
    for i, row in enumerate(rows):
        old = predictions[i]
        choices = (rules.get((row.surface, old, left, phrase), (0, 0, old))
                   for left, phrase in contexts(row.sentence, row.at, width))
        predictions[i] = max(choices, default=(0, 0, old))[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=HERE / 'dataset.jsonl')
    parser.add_argument('--misaki', type=Path, default=Path('outputs/g2p/all.csv'))
    parser.add_argument('--frontend', choices=('pypinyin', 'misaki'), default='pypinyin')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.output is None:
        args.output = Path('outputs/g2p') / args.frontend
    args.output.mkdir(parents=True, exist_ok=True)
    rows = load(args.data, args.misaki, args.frontend)
    predictions = [row.stock for row in rows]
    stages = [('Misaki', [row.misaki_hit for row in rows])]
    rounds = []
    for width in (0, 2, 1, 3, 4):
        if width:
            rules = fit(rows, predictions, width)
            apply(rows, predictions, width, rules)
            rounds.append(dict(width=width, rules=[[*k, *v] for k, v in sorted(rules.items())]))
        stages.append((f'width-{width}', [p == r.label for p, r in zip(predictions, rows)]))
    (args.output / 'rules.json').write_text(json.dumps(rounds, ensure_ascii=False), encoding='utf-8')
    with (args.output / 'scores.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['split', 'source', 'total', *(name for name, _ in stages)])
        for split in ('all', 'held-out'):
            for source in ['ALL', *sorted({r.source for r in rows})]:
                indices = [i for i, row in enumerate(rows) if (source == 'ALL' or row.source == source)
                           and (split == 'all' or row.test)]
                writer.writerow([split, source, len(indices),
                                 *(sum(hits[i] for i in indices) for _, hits in stages)])
    with (args.output / 'predictions.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['line', 'held_out', 'stock', 'corrected', 'expected', 'misaki_hit'])
        for i, (row, pred) in enumerate(zip(rows, predictions), 1):
            writer.writerow([i, int(row.test), row.stock, pred, row.label, int(row.misaki_hit)])


if __name__ == '__main__':
    main()
