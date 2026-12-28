import asyncio
import unittest
from unittest.mock import patch, Mock
import press

now = press.datetime(2026, 12, 28, 13, tzinfo=press.TZ)
start, end = press.window("2026-12-28", 24, now)


def page(mid, stamp):
    html = f"""<div class="tgme_widget_message" data-post="Exile_plus/{mid}">
    <time datetime="{stamp}"></time><video></video>
    <div class="tgme_widget_message_text">тест<br>消息</div></div>"""
    return Mock(content=html.encode())


class TestPress(unittest.TestCase):
    def test_day(self):
        self.assertEqual(start.hour, 0)
        self.assertEqual(end, now)
        self.assertEqual(press.window("", 24, now)[0].day, 27)
        self.assertRaises(ValueError, press.window, "", 0, now)

    @patch("press.requests.get")
    def test_pages(self, get):
        get.side_effect = [page(9, end.isoformat()), page(8, "2026-12-27T16:00:00Z")]
        rows, status = press.web("exile_plus", start, end)
        self.assertEqual(status, "covered")
        self.assertEqual(list(rows), [8])
        self.assertEqual(rows[8][2:4], ("тест\n消息", ["video"]))
        self.assertEqual(get.call_args.kwargs["params"]["before"], 9)

    @patch("press.requests.get")
    def test_stuck(self, get):
        get.return_value = page(8, "2026-12-28T02:00:00Z")
        rows, status = press.web("exile_plus", start, end)
        self.assertEqual((len(rows), status), (1, "partial"))

    @patch("press.connect", return_value=None)
    @patch("press.requests.get", return_value=Mock(content=b""))
    def test_empty(self, get, connect):
        data = asyncio.run(press.collect(start, end))
        self.assertEqual(len(data["sources"]), 7)
        self.assertTrue(all(s["status"] == "failed" for s in data["sources"].values()))
