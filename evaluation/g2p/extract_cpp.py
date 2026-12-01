"""Emit revised CPP targets absent from the existing unified evaluation set."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cpp', type=Path, help='upstream data/cpp directory')
    parser.add_argument('existing', type=Path, help='dataset JSONL for overlap checks')
    args = parser.parse_args()
    with args.existing.open(encoding='utf-8') as stream:
        seen = {(r['sentence'], r['offset']) for r in map(json.loads, stream)}
    for part in ('train', 'dev', 'test'):
        with (args.cpp / f'{part}.sent').open(encoding='utf-8') as sentences, (
            args.cpp / f'{part}.lb'
        ).open(encoding='utf-8') as labels:
            for marked, label in zip(sentences, labels, strict=True):
                left, target, right = marked.rstrip('\r\n').split('▁')
                if len(target) != 1:
                    raise ValueError(f'Expected one marked character: {marked!r}')
                sentence = left + target + right
                key = sentence, len(left)
                if key in seen:
                    continue
                seen.add(key)
                row = dict(source='CPP-revised', sentence=sentence, offset=len(left), target=target,
                           expected=label.strip().replace('u:', 'v'))
                print(json.dumps(row, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    main()
