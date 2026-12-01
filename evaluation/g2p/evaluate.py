"""Evaluate Mandarin target syllables before and after Mandarin tone sandhi."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import re
import unicodedata
from pathlib import Path

from tiny_voca import text as frontend, zh_text as zh

COLS = ['source','line','target','offset','expected','before_sandhi','actual','result','detail','sentence','reference_level','recording']
trace = []
runs = []
HAN = re.compile(frontend._HAN)
MARK = '\ue000'


def init():
    modifier = frontend._mandarin().tone_modifier
    original = modifier.modified_tone

    def observe(word, pos, finals):
        trace.append((word, list(finals)))
        return original(word, pos, finals)
    modifier.modified_tone = observe
    mandarin_units = frontend._mandarin_units

    def observe_run(part, *args):
        start = len(trace)
        produced = list(mandarin_units(part, *args))
        runs.append((part, trace[start:], produced))
        yield from produced

    frontend._mandarin_units = observe_run


def normalized(sentence):
    text = unicodedata.normalize('NFKC',sentence).translate(zh._QUOTES)
    return zh.normalize_text(re.sub(r'[-−](?=\d)', '负', text))


def reading(phones):
    syllable = [s.removeprefix('zh/') for s, _ in phones]
    rhotic = syllable[-1] == 'r'
    if rhotic:
        syllable.pop()
    final, tone = syllable[-1][:-1], syllable[-1][-1]
    initial = ''.join(syllable[:-1])
    if initial:
        body = initial + (final.replace('v','u') if initial in ('j','q','x') else final)
    else:
        body = frontend._ZERO_SPELLING.get(final, final)
    return body + ('r' if rhotic else '') + tone


def score(row):
    source, line, sentence, target, offset, label, level, recording = row
    left, right = sentence[:offset], sentence[offset + 1:]
    base = [source, line, target, offset, label]
    def output(before, actual, status, detail=''):
        return base + [before, actual, status, detail, sentence, level, recording]
    trace.clear()
    runs.clear()
    try:
        frontend.units(sentence)
    except Exception as error:
        return output('', '', 'frontend_error', type(error).__name__ + ': ' + str(error))
    norm = normalized(sentence)
    tagged = normalized(left + MARK + target + right)
    if tagged.replace(MARK,'') != norm:
        # Attaching to the right instead preserves transformations that use left context.
        tagged = normalized(left + target + MARK + right)
        if tagged.replace(MARK,'') != norm:
            return output('', '', 'alignment_error', 'target offsets changed under normalization')
        index = tagged.index(MARK)-1
    else:
        index = tagged.index(MARK)
    spans = list(re.finditer(frontend._HAN + '+', norm))
    if [span.group() for span in spans] != [part for part, _, _ in runs]:
        return output('', '', 'alignment_error', 'normalized runs differ')
    for run_i, span in enumerate(spans):
        if span.start() <= index < span.end():
            break
    else:
        return output('', '', 'alignment_error', 'target outside normalized Mandarin runs')
    part, local_trace, produced = runs[run_i]
    chars = list(part)
    at = index - span.start()
    if norm[index]!=target or chars[at]!=target:
        return output('', '', 'alignment_error', 'target character mismatch')
    spoken = [p for w,p in produced]
    by_char = []
    for phones in spoken:
        by_char.append(phones)
        if phones[-1][0]=='zh/r':
            if len(by_char)>=len(chars) or chars[len(by_char)]!='儿':
                return output('', '', 'alignment_error', 'unexpected rhotic boundary')
            by_char.append(None)
    if len(by_char)!=len(chars) or ''.join(word for word, finals in local_trace)!=''.join(chars):
        return output('', '', 'alignment_error', 'character count or segmentation mismatch')
    if not by_char[at]:
        return output('', '', 'alignment_error', 'target absorbed by erhua')
    # Tone modification can change final/tone. Capture initial + pre-sandhi final
    # from the actual call, preserving project reading overrides and segmentation.
    prefinals = [f for w, fs in local_trace for f in fs]
    if len(prefinals)!=len(chars):
        return output('', '', 'alignment_error', 'lexical length mismatch')
    ph = by_char[at]
    initial = ph[0][0][3:] if ph[0][0][3:] in zh.INITIALS else ''
    lex = reading(frontend._zh_unit(initial,prefinals[at])[1])
    actual = reading(ph)
    parts = zh.split_pinyin(label)
    expected = label
    if parts is not None:
        i, f, tone = parts
        expected = reading([(f'zh/{x}',0) for x in ([i] if i else []) + [f+str(tone)]])
    if actual==expected:
        return output(lex,actual,'match')
    if actual[:-1]==expected[:-1]:
        status = 'tone_only'
    elif actual[:-1]==expected[:-1]+'r' and ph[-1][0]=='zh/r':
        status = 'erhua'
    else:
        status = 'different_syllable'
    return output(lex,actual,status)


def read_cases(path):
    rows = []
    with path.open(encoding='utf-8') as stream:
        for line, record in enumerate(stream, 1):
            try:
                case = json.loads(record)
                source, sentence, target, offset, label = (
                    case[key] for key in ('source', 'sentence', 'target', 'offset', 'expected')
                )
                if not isinstance(source, str) or not source.strip():
                    raise ValueError('source must be a nonempty name')
                if (not isinstance(sentence, str) or MARK in sentence or type(offset) is not int
                        or not 0 <= offset < len(sentence) or not HAN.fullmatch(target)
                        or sentence[offset] != target):
                    raise ValueError('target must match the Han character at offset')
                if not re.fullmatch(r'[a-zü]+[1-5]', label) or (zh.split_pinyin(label) is None
                        and label[:-1] not in ('yo', 'ng')):
                    raise ValueError('expected must be a supported pinyin syllable with tone 1-5')
                level = case.get('reference_level', 'lexical')
                if level not in ('lexical', 'surface'):
                    raise ValueError('reference_level must be lexical or surface')
                rows.append((source, line, sentence, target, offset, label.replace('ü', 'v'),
                             level, case.get('recording', '')))
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f'{path}:{line}: {error}') from error
    if not rows:
        raise ValueError(f'{path}: empty dataset')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path(__file__).with_name('dataset.jsonl'))
    parser.add_argument('--output', type=Path, default=Path('outputs/g2p'))
    args = parser.parse_args()
    rows = read_cases(args.data)
    args.output.mkdir(parents=True, exist_ok=True)
    scores = defaultdict(Counter)
    with ProcessPoolExecutor(max_workers=5, initializer=init) as pool, (
        args.output / 'all.csv'
    ).open('w', newline='', encoding='utf-8-sig') as allfile, (
        args.output / 'differences.csv'
    ).open('w', newline='', encoding='utf-8-sig') as diff:
        all_rows, differences = csv.writer(allfile), csv.writer(diff)
        all_rows.writerow(COLS)
        differences.writerow(COLS)
        for result in pool.map(score, rows, chunksize=100):
            expected, lexical, _, status = result[4:8]
            lexical_match = lexical == expected
            level = result[-2]
            counts = scores[result[0], level]
            counts['total'] += 1
            counts['lexical'] += lexical_match
            counts['surface'] += status == 'match'
            all_rows.writerow(result)
            if (level == 'lexical' and not lexical_match) or status != 'match':
                differences.writerow(result)
    for (source, level), counts in scores.items():
        metrics = ('lexical', 'surface') if level == 'lexical' else ('surface',)
        for metric in metrics:
            print(f"{source} {metric} vs {level}: {counts[metric]} / {counts['total']} "
                  f"({counts[metric] / counts['total']:.2%})")


if __name__ == '__main__':
    main()
