import unittest

from tiny_voca.text import units


def readings(text):
    return [word + phones[-1][0][-1] for word, phones in units(text) if word]


class G2PLReadingsTest(unittest.TestCase):
    def test_decimal_and_count(self):
        self.assertEqual(readings('会保留小数点。')[-3:], ['xiao3', 'shu4', 'dian3'])
        self.assertEqual(readings('数羊'), ['shu3', 'yang2'])

    def test_conflicting_positions_use_frozen_decisions(self):
        self.assertEqual(readings('不同产区的长相思干白葡萄酒有什么不同之处吗？')[5], 'zhang3')
        self.assertEqual(readings('渔夫会在湖上厚冰钻多个钻孔来下网，然后透过透明的冰层追踪鱼群的动向。')[8], 'zuan1')
