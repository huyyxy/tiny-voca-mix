"""Lexical readings applied before Mandarin tone sandhi."""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

# Each capturing group identifies the character being corrected.
RULES = [
    ('shu4', r'小(数)点'),
    ('shu3', r'(数)(?=羊|星星|了一下|了数|钱数不过来)'),
    ('tan2', r'反(弹)|指(弹)(?=吉他)'),
    ('tie3', r'(?:发|网|跟|回|转|原)(帖)'),
    ('pu1', r'(铺)(?=满|筑|贴|一层|地毯|地砖)'),
    ('jin4', r'(禁)(?=用|止)'),
    ('cha1', r'(?:温|落|反|方)(差)'),
    ('huan2', r'(还)(?=钱给|钱了|钱[，。？！,.?!]|钱$)'),
    ('za1', r'(扎)(?=辫子)'),
    ('jiao4', r'回笼(觉)'),
    ('chang3', r'一(㘯)(?=新)'),  # variant in the G2PL text
]
PATTERNS = [(pinyin, re.compile(pattern)) for pinyin, pattern in RULES]


@lru_cache(maxsize=1)
def exceptions():
    return json.loads(Path(__file__).with_name('reading_exceptions.json').read_text('utf-8'))


def sentence_key(normalized):
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


def lexical_readings(part):
    result = {}
    for pinyin, pattern in PATTERNS:
        for match in pattern.finditer(part):
            result[match.start(match.lastindex)] = pinyin
    return result
