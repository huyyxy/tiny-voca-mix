"""Encode browser-generated readings for the bilingual announcers model."""
from functools import lru_cache
import re
import unicodedata

from browser_speech import english_ipa
from . import context_en, en_text as en, mandarin, zh_text as zh

NothingToPronounce = zh.NothingToPronounce
SYMBOLS = zh.SPECIALS + zh.PUNCTUATION + tuple("zh/" + p for p in zh.PHONES) + tuple("en/" + p for p in en.PHONES)
SYMBOL_TO_ID = {symbol: index for index, symbol in enumerate(SYMBOLS)}


@lru_cache(maxsize=16000)
def english(word):
    result = []
    for unit in re.sub(r"\([a-z-]+\)", "", english_ipa(word)).split("_"):
        phone = "".join(c for c in unit.strip() if c not in en.STRESS_MARKS and unicodedata.category(c) != "Cf")
        if not phone:
            continue
        mapped = en.canonical(phone)
        if mapped is None:
            raise ValueError(f"Unmapped English phoneme {phone!r} in {word!r}")
        stress = next((level for mark, level in en.STRESS_MARKS.items() if mark in unit), 0)
        carrier = next((i for i, p in enumerate(mapped) if p in en.VOWEL_SET), 0)
        result.extend(("en/" + p, stress if i == carrier else 0) for i, p in enumerate(mapped))
    return result


def phonemize(text):
    from num2words import num2words

    han = r"[\u3400-\u9fff]"
    text = unicodedata.normalize("NFKC", text).translate(zh._QUOTES)
    if re.search(han, text):
        text = zh.normalize_text(re.sub(r"[-−](?=\d)", "负", text))
    else:
        text = re.sub(r"-?\d+(?:\.\d+)?", lambda m: num2words(m.group()), text)

    pairs = [(zh.BOS, 0)]
    overrides = context_en.context_phones(text)
    for match in re.finditer(han + r"+|[A-Za-z]+(?:'[A-Za-z]+)*|[^\s]", text):
        part = match.group()
        if re.match(han, part):
            syllables = mandarin.phrase_syllables(part)
            if None in syllables:
                raise ValueError(f"无法读取汉字：{part}")
            for i, syllable in enumerate(syllables):
                if (i and part[i-1:i+1] in ("会儿", "块儿", "那儿", "玩儿")
                        and not part.startswith(("儿童", "儿科", "儿子", "儿女", "儿歌", "儿孙"), i)):
                    pairs.append(("zh/r", 0))
                    continue
                if syllable.initial:
                    pairs.append(("zh/" + syllable.initial, 0))
                pairs.append((f"zh/{syllable.final}{syllable.tone}", 0))
        elif re.match("[A-Za-z]", part):
            if pairs[-1][0].startswith(("zh/", "en/")):
                pairs.append((zh.SP, 0))
            pairs.extend(overrides.get(match.start()) or english(part))
        elif part in zh.PUNCTUATION:
            pairs.append((part, 0))
    if not any(symbol.startswith(("zh/", "en/")) for symbol, _ in pairs):
        raise NothingToPronounce(text)
    pairs.append((zh.EOS, 0))
    symbols, stress = zip(*pairs)
    return zh.Phonemized(symbols, tuple(SYMBOL_TO_ID[s] for s in symbols), stress, ())
