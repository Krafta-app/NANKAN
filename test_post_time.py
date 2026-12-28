import unittest

from bs4 import BeautifulSoup

from keiba_bot import _post_time_from_detail


class PostTimeTest(unittest.TestCase):
    def test_official_label_takes_priority(self):
        html = ('19:45発走 <span class="nk23_c-tab1__subtitle__text">'
                '発走時刻<span class="is-medium">10:50</span></span>')
        self.assertEqual(_post_time_from_detail(BeautifulSoup(html, "html.parser")), "10:50")

    def test_historical_and_unpublished(self):
        for text, expected in [("発走 9：05", "09:05"), ("20:10発走", "20:10"),
                               ("発走時刻 未定", ""), ("発走時刻 24:60", ""),
                               ("発売締切 14:20", "")]:
            with self.subTest(text=text):
                self.assertEqual(_post_time_from_detail(BeautifulSoup(text, "html.parser")), expected)
