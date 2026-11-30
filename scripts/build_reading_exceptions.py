"""Build exact lexical exceptions from the pre-exception G2PL front-end audit."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
import re
import unicodedata

from tiny_voca import zh_text
from tiny_voca.reading_rules import sentence_key


def normalize(text):
    text = unicodedata.normalize('NFKC', text).translate(zh_text._QUOTES)
    return zh_text.normalize_text(re.sub(r'[-−](?=\d)', '负', text))


def build(rows, decisions):
    references = defaultdict(set)
    for row in rows:
        references[row['sentence'], int(row['offset'])].add(row['expected'])
    conflicts = {key for key, labels in references.items() if len(labels) > 1}
    if conflicts != decisions.keys():
        raise ValueError('Require one offline decision for every conflicting position')
    result = defaultdict(dict)
    for row in rows:
        sentence, pos = row['sentence'], int(row['offset'])
        expected = decisions.get((sentence, pos), row['expected'])
        if not row['before_sandhi']:
            raise ValueError(f"Unscored target: {row['split']} {row['line']}")
        if expected == row['before_sandhi']:
            continue
        marker = '\ue000'
        text = normalize(sentence)
        tagged = normalize(sentence[:pos] + marker + sentence[pos:])
        if marker in sentence or tagged.replace(marker, '') != text:
            raise ValueError('Target lost during normalization')
        index = tagged.index(marker)
        existing = result[sentence_key(text)].setdefault(index, expected)
        if text[index] != row['target'] or existing != expected:
            raise ValueError('Conflicting normalized positions')
    return {key: sorted(positions.items()) for key, positions in sorted(result.items())}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('audit', 'decisions', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    decisions = {(r['sentence'], r['offset']): r['reading']
                 for r in json.loads(args.decisions.read_text())}
    with args.audit.open(encoding='utf-8-sig') as stream:
        table = build(list(csv.DictReader(stream)), decisions)
    args.output.write_text(json.dumps(table, ensure_ascii=False, indent=None,
                                     separators=(',', ':')).replace(']],', ']],\n') + '\n')
