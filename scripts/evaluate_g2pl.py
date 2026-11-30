"""Audit marked G2PL targets before and after Mandarin tone sandhi."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import json
import re
import unicodedata
from pathlib import Path

from tiny_voca import text as frontend, zh_text as zh

COLS = ['split','line','target','offset','expected','before_sandhi','actual','result','detail','sentence']
trace = []
runs = []
HAN = re.compile(frontend._HAN)
MARK = '\ue000'


def init(general_only=False):
    if general_only:
        frontend.reading_rules.exceptions = dict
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
    split, idx, marked, label = row
    left, target, right = marked.split('▁')
    assert len(target)==1 and MARK not in marked
    sentence = left + target + right
    base = [split, idx, target, len(left), label]
    def output(before, actual, status, detail=''):
        return base + [before, actual, status, detail, sentence]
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
    run_i, span = next((i, span) for i, span in enumerate(spans) if span.start() <= index < span.end())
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
    if parts is None:
        return output(lex, actual, 'reference_unmapped', label)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument('--general-only', action='store_true')
    parser.add_argument('--decisions', type=Path, help='Frozen g2pW conflict decisions')
    args = parser.parse_args()
    decisions = {(r['sentence'], r['offset']): r['reading']
                 for r in json.loads(args.decisions.read_text())} if args.decisions else {}
    args.output.mkdir(parents=True, exist_ok=True)
    rows=[]
    for split in ('train','dev','test'):
        def lines(ext):
            return (args.data/f'{split}.{ext}').read_text().splitlines()
        for n, (s, label) in enumerate(zip(lines('sent'), lines('lb'), strict=True), 1):
            key = (s.replace('▁', ''), s.index('▁'))
            rows.append((split, n, s, decisions.get(key, label)))
    counts=Counter()
    with ProcessPoolExecutor(max_workers=5,initializer=init, initargs=(args.general_only,)) as pool, (args.output/'all.csv').open('w',newline='',encoding='utf-8-sig') as allfile, (args.output/'differences.csv').open('w',newline='',encoding='utf-8-sig') as diff:
        writers=[csv.writer(f) for f in (allfile,diff)]
        for writer in writers: writer.writerow(COLS)
        for n,result in enumerate(pool.map(score,rows,chunksize=100),1):
            counts[result[7]]+=1
            counts['lexical_match'] += result[4] == result[5]
            writers[0].writerow(result)
            if result[7]!='match': writers[1].writerow(result)
            if n%5000==0: print(n,dict(counts),flush=True)
    print('lexical matches:', counts['lexical_match'], '/', len(rows))
    print('finished',len(rows),dict(counts),flush=True)

if __name__=='__main__':
    main()
