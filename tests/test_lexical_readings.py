import unittest

from tiny_voca.text import units


def readings(text):
    return [word + phones[-1][0][-1] for word, phones in units(text) if word]


class LexicalReadingsTest(unittest.TestCase):
    def test_decimal_and_count(self):
        self.assertEqual(readings('会保留小数点。')[-3:], ['xiao3', 'shu4', 'dian3'])
        self.assertEqual(readings('数羊'), ['shu3', 'yang2'])

    def test_readings_transfer_across_sentences(self):
        self.assertIn('zai4', readings('资料还没下载。'))
        self.assertIn('zai4', readings('这本字帖可以下载。'))
        self.assertIn('pu1', readings('把地图铺开。'))
        self.assertIn('pu4', readings('附近的商铺开门了。'))
        self.assertIn('xing3', readings('你今天回乡省亲吗？'))
        self.assertIn('qie4', readings('一切好的设计都有这个特点。'))

    def test_four_round_rules_in_spoken_output(self):
        self.assertEqual(readings('一个计划'), ['yi2', 'ge4', 'ji4', 'hua4'])
        self.assertEqual(readings('4幢'), ['si4', 'zhuang4'])
        self.assertEqual(readings('哪儿好'), ['na3', 'hao3'])
        self.assertIn('tiao2', readings('不不调整'))
