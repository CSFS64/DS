import unittest
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace as Msg
from unittest.mock import patch

import digest as d

NOW = datetime(2026, 5, 9, 14, tzinfo=timezone.utc)
START, END = d.window(NOW)
TEXT = "Following the strike, local press discussed medical aid. A previous long-range attack was referenced."


class Client:
    def __init__(self, messages=None):
        self.messages = messages or {}
        self.calls = []

    async def iter_messages(self, source, *, offset_date, limit):
        self.calls.append((source, offset_date, limit))
        rows = self.messages.get(source, [])
        for row in rows:
            if isinstance(row, Exception):
                raise row
            yield row


def post(text=TEXT, date=None, edit=None):
    return Msg(message=text, date=date or (END - timedelta(seconds=1)), edit_date=edit)


class Review(unittest.IsolatedAsyncioTestCase):
    async def test_cutoff_source_list_and_defense_in_depth(self):
        c = Client({d.SOURCES[0]: [post(date=END), post(edit=END), post(date=START),
                                            post(date=START-timedelta(seconds=1))]})
        result = await d.collect(c, NOW)
        self.assertEqual(result[3], 1)
        self.assertEqual(result[4]["救援与医疗"]["count"], 1)
        self.assertEqual({r[0] for r in c.calls}, {
            "exile_plus", "supernova_plus", "absolutely_reliable", "kiber_boroshno",
            "DniproOfficial", "oko_gora", "Crimeanwind"})
        self.assertEqual(len(c.calls), 7)
        for _, requested, limit in c.calls:
            self.assertEqual(requested, END)
            self.assertGreaterEqual(NOW-requested, timedelta(hours=48))
            self.assertEqual(limit, d.LIMIT+1)

    async def test_dedup_and_allowlist_output(self):
        marker = "PRIVATE-RAW-TEXT 12.34567 76.54321 17:01"
        a, b = d.SOURCES[:2]
        c = Client({a: [post(TEXT+" "+marker+" https://example.invalid/one")],
                    b: [post(TEXT.upper()+" "+marker+" https://example.invalid/two")]})
        result = await d.collect(c, NOW)
        self.assertEqual(result[3], 1)
        self.assertEqual(result[4]["救援与医疗"]["sources"], {a,b})
        rendered = d.render(result)
        for word in marker.split()+["example.invalid", TEXT, "medical aid"]:
            self.assertNotIn(word, rendered)
        self.assertIn("1 篇", rendered)
        self.assertIn("不是事件数", rendered)

    async def test_noise_missing_text_and_negation_are_not_factual_claims(self):
        a = d.SOURCES[0]
        c = Client({a:[post("help after a strike without any long-range framing".replace("long-range","range")),
                       post("An unconfirmed long-range alert"), post(""), post(None),
                       post("Після удару в тилу повідомлень про евакуйованих немає.")]})
        result = await d.collect(c, NOW)
        self.assertEqual(result[3], 1)
        self.assertEqual(result[4]["居民安置"]["count"], 1)
        self.assertNotIn("居民已撤离", d.render(result))
        self.assertIn("未经独立核实", d.render(result))

    async def test_ukrainian_russian_and_other(self):
        a = d.SOURCES[0]
        c = Client({a:[post("Наслідки удару в тилу: повідомлення про електропостачання."),
                       post("После удара в тылу опубликовано официальное заявление."),
                       post("В результате атаки в глубине страны опубликована заметка.")]})
        result = await d.collect(c, NOW)
        self.assertEqual(result[3], 3)
        for topic in ("生活服务","公开声明与回应",d.OTHER):
            self.assertEqual(result[4][topic]["count"], 1)

    async def test_partial_failure_discards_partial_channel_and_marks_limit(self):
        a,b = d.SOURCES[:2]
        c = Client({a:[post(), RuntimeError("no network")],
                    b:[post(),post(TEXT+" additional."),post(TEXT+" more.")]})
        with patch.object(d, "LIMIT", 2):
            result = await d.collect(c, NOW)
        self.assertEqual(result[3], 2)
        self.assertEqual(result[2][a], "unavailable")
        self.assertEqual(result[2][b], "limited")
        self.assertEqual(result[4]["救援与医疗"]["sources"], {b})
        self.assertIn("覆盖不完整", d.render(result))

    async def test_all_failed_no_replacement_and_empty_success(self):
        c = Client({s:[RuntimeError("redacted")] for s in d.SOURCES})
        with self.assertRaisesRegex(RuntimeError, "keeping the previous"):
            await d.collect(c, NOW)
        self.assertIn("不能说明没有相关事件", d.render(await d.collect(Client(), NOW)))


if __name__ == "__main__":
    unittest.main()
