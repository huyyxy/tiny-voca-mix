"""Mandarin readings for the offline browser, using the shared training inventory."""
from dataclasses import dataclass
import re

import pypinyin as py

from .zh_text import _NEUTRAL_WORDS, _READING_RULES, fixed_one_positions, split_pinyin


@dataclass(frozen=True)
class Syllable:
    initial: str
    final: str
    tone: int
    char: str


def phrase_readings(phrase):
    """Lexical spellings shared by the acoustic tokens and the alignment transcript."""
    readings = py.lazy_pinyin(phrase, style=py.Style.TONE3, neutral_tone_with_five=True, errors=list)
    for word, reading in _NEUTRAL_WORDS.items():
        for match in re.finditer(word, phrase):
            readings[match.end()-1] = reading
    for pattern, reading in _READING_RULES:
        for match in pattern.finditer(phrase):
            readings[match.start(1)] = reading
    # Use the inventory's nasal final for the syllabic nasal interjection.
    for index, char in enumerate(phrase):
        if char == '嗯' and readings[index][:-1] in ('n', 'ng'):
            readings[index] = 'en' + readings[index][-1]
    for index in fixed_one_positions(phrase):
        readings[index] = "yi1"
    return readings


def apply_sandhi(syllables, fixed_ones=()):
    """Mandarin tone sandhi, applied left to right inside one phrase.

    * 不 (bu4) before a fourth tone -> second tone
    * 一 (yi1): before 4th -> 2nd; before 1st/2nd/3rd -> 4th; otherwise 1st
    * third tone + third tone -> second + third (iterative, so 3-3-3 -> 2-2-3)
    """
    result = list(syllables)
    count = len(result)
    for index, item in enumerate(result):
        if item is None:
            continue
        following = result[index + 1] if index + 1 < count else None
        if item.char == "不" and item.tone == 4 and following and following.tone == 4:
            result[index] = Syllable(item.initial, item.final, 2, item.char)
        elif item.char == "一" and item.tone == 1 and index not in fixed_ones:
            if following is None:
                continue
            if following.tone == 4:
                result[index] = Syllable(item.initial, item.final, 2, item.char)
            elif following.tone in (1, 2, 3):
                result[index] = Syllable(item.initial, item.final, 4, item.char)
    for index in range(count - 1):
        first, second = result[index], result[index + 1]
        if first and second and first.tone == 3 and second.tone == 3:
            result[index] = Syllable(first.initial, first.final, 2, first.char)
    return result


def phrase_syllables(phrase, readings=None):
    """Phonemize one run of text between punctuation marks."""
    if readings is None:
        readings = phrase_readings(phrase)
    syllables = []
    for index, value in enumerate(readings):
        char = phrase[index] if index < len(phrase) else "?"
        if not value or not value[-1].isdigit():
            syllables.append(None)
            continue
        parts = split_pinyin(value)
        if parts is None:
            syllables.append(None)
            continue
        initial, final, tone = parts
        syllables.append(Syllable(initial, final, tone, char))
    return apply_sandhi(syllables, fixed_one_positions(phrase))
