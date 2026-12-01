import unittest

from tiny_voca.text import units


def tones(text, spelling):
    return [int(phones[-1][0][-1]) for word, phones in units(text) if word == spelling]


class CountingPronunciationTest(unittest.TestCase):
    def test_counting_people(self):
        self.assertEqual(tones("我们又数了一遍人数", "shu"), [3, 4])

    def test_sandhi_after_pronunciation_correction(self):
        self.assertEqual(tones("路口数了一遍人数", "kou"), [2])
        self.assertEqual(tones("路口数了一遍人数", "shu"), [3, 4])

    def test_reduplicated_counting_verbs(self):
        self.assertEqual(tones("你数数看。", "shu"), [3, 5])
        self.assertEqual(tones("你们来数一数。", "shu"), [3, 3])
        self.assertEqual(tones("你们来数一数。", "yi"), [5])
        self.assertEqual(tones("数一数二", "yi"), [4])
        self.assertEqual(tones("实数数据", "shu"), [4, 4])

    def test_nouns(self):
        for word in ("人数", "数字", "数量", "数学"):
            with self.subTest(word=word):
                self.assertEqual(tones(word, "shu"), [4])
