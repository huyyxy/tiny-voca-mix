import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tiny_voca import frontend_compat, text


class SymbolPronunciationTest(unittest.TestCase):
    def test_standalone_symbols_preserve_misaki_phones_and_stress(self):
        for symbol, spelling in (("=", "equals"), ("+", "plus"), ("/", "slash"), ("&", "and")):
            with self.subTest(symbol=symbol):
                phrase = f"a {symbol} b"
                reference = f"a {spelling} b"
                self.assertEqual(text.units(phrase), text.units(reference))
                self.assertEqual(text.phonemize(phrase), text.phonemize(reference))

    def test_ampersand_keeps_contextual_reading(self):
        # With sentence-final punctuation Misaki reads the preceding "a" as
        # the letter A; replacing the entire text with "and" would change it.
        phones = dict((word, pairs) for word, pairs in text.units("a & b.") if word)
        spelled = dict((word, pairs) for word, pairs in text.units("a and b.") if word)
        self.assertEqual(phones["and"], spelled["and"])
        self.assertEqual(phones["a"], [("en/eɪ", 1)])

    def test_mixed_and_numeric_equals(self):
        for phrase, reference in (
            ("一加一 tiny = voca 二", "一加一 tiny equals voca 二"),
            ("1 = 2", "one equals two"),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(text.phonemize(phrase), text.phonemize(reference))

    def test_unspaced_equals_still_pronounces_operator(self):
        phones = text.phonemize("a=b").symbols
        operator = [phone for word, pairs in text.units("a = b") if word == "equals"
                    for phone, _ in pairs]
        self.assertTrue(any(list(phones[i:i + len(operator)]) == operator
                            for i in range(len(phones) - len(operator) + 1)))

    def test_unknown_spoken_symbol_has_short_input_error(self):
        with self.assertRaisesRegex(text.UnsupportedSymbol, "暂不支持符号.*☃"):
            text.phonemize("a ☃ b")

    def test_released_model_inference_compatibility(self):
        metadata = json.loads((Path(__file__).resolve().parents[1] /
                               "web/assets/announcers.json").read_text())
        current = text.frontend_fingerprint()
        self.assertEqual(current, frontend_compat.SYMBOL_SPELLINGS)
        self.assertNotEqual(current, metadata["frontend_fingerprint"])
        args = (metadata["frontend"], metadata["symbols"], metadata["frontend_fingerprint"])
        self.assertTrue(frontend_compat.supports_weights(*args))
        with patch.object(frontend_compat, "frontend_fingerprint", return_value="unknown"):
            self.assertFalse(frontend_compat.supports_weights(*args))
        self.assertFalse(frontend_compat.supports_weights(args[0], list(reversed(args[1])), args[2]))


if __name__ == "__main__":
    unittest.main()
