"""Write AISHELL-3 single-character surface-reading cases to standard output."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys


def utterances(paths):
    for path in paths:
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                recording, *tokens = line.split()
                yield recording, list(zip(tokens[::2], tokens[1::2], strict=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path)
    parser.add_argument('transcripts', nargs='+', type=Path)
    args = parser.parse_args()
    inventory = defaultdict(set)
    for line in args.inventory.read_text(encoding='utf-8').splitlines():
        char, reading = line.split('\t')
        inventory[char].add(reading)
    observed = defaultdict(set)
    for _, pairs in utterances(args.transcripts):
        for text, reading in pairs:
            if len(text) == 1 and reading in inventory.get(text, ()):
                observed[text].add(reading)
    targets = {char for char, readings in observed.items() if len(readings) >= 2}
    cases = recordings = 0
    sentences = set()
    for recording, pairs in utterances(args.transcripts):
        if not any(text in targets for text, _ in pairs):
            continue
        sentence = ''.join(text for text, _ in pairs)
        sentences.add(sentence)
        recordings += 1
        offset = 0
        for text, reading in pairs:
            if text in targets:
                case = dict(source='AISHELL-3', sentence=sentence, target=text, offset=offset,
                            expected=reading, reference_level='surface', recording=recording)
                print(json.dumps(case, ensure_ascii=False, separators=(',', ':')))
                cases += 1
            offset += len(text)
    print(f'{len(targets)} characters, {recordings} recordings, {len(sentences)} distinct texts, '
          f'{cases} cases', file=sys.stderr)


if __name__ == '__main__':
    main()
