"""Standalone historical press review. Never imports the map collector or emits raw messages."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
SOURCES = (
    "exile_plus", "supernova_plus", "absolutely_reliable", "kiber_boroshno",
    "DniproOfficial", "oko_gora", "Crimeanwind",
)
# Complete UTC publication days, not incident times. This is deliberately not configurable.
ARCHIVE_LAG = timedelta(days=2)
SPAN = timedelta(days=7)
LIMIT = 1500
OUT = Path(__file__).with_name("latest.md")

# Only use past-tense / retrospective reporting as context. Not a breaking-alert parser.
AFTERMATH = re.compile(
    r"після (?:обстріл|удар|атак)|наслідк[аиів]+ (?:обстріл|удар|атак)|"
    r"завдано удар|завдали удар|було атаковано|внаслідок (?:обстріл|удар|атак)|"
    r"после (?:обстрел|удар|атак)|последстви[яй] (?:обстрел|удар|атак)|"
    r"в результате (?:обстрел|удар|атак)|нанес[её]н удар|подвергл.{1,5} атаке|"
    r"\b(?:aftermath of|following|after) (?:a |the |an |overnight |reported )*"
    r"(?:long[ -]range |deep[ -])?(?:air ?strikes?|strikes?|attacks?|shelling)\b", re.I,
)
# Require explicit long-range / rear-area framing, not simply an explosion or frontline attack.
SCOPE = re.compile(
    r"далекобійн|дальнобійн|дальнобойн|глибок\w* (?:тил|удар)|глубок\w* (?:тыл|удар)|"
    r"у тилу|в тилу|по тилу|в тылу|по тылу|у глибині|в глибині|в глубине|"
    r"\b(?:deep[ -]strikes?|long[ -]range|rear[ -]area)\b", re.I,
)
TOPICS = {
    "救援与医疗": re.compile(r"рятувальни|гуманітарн|медичн.{0,15}допомог|постраждал|спасател|гуманитарн|медицинск.{0,15}помощ|пострадавш|\b(?:rescue|humanitarian|medical aid|injured)\b", re.I),
    "居民安置": re.compile(r"евакуйован|пункт.{0,14}розміщення|тимчасов.{0,12}житл|эвакуирован|пункт.{0,14}размещени|временн.{0,12}жиль|\b(?:evacuees?|evacuated|temporary housing)\b", re.I),
    "生活服务": re.compile(r"електропостачання|водопостачання|опалення|электроснабжени|водоснабжени|отоплени|\b(?:power supply|water supply|heating|electricity)\b", re.I),
    "公开声明与回应": re.compile(r"офіційн.{0,8}заяв|офіційно повідом|пресслужб|официальн.{0,8}заяв|официально сообщ|пресс-служб|\b(?:issued a statement|official statement|press office)\b", re.I),
    "核查与更正": re.compile(r"спростува|спростовано|виправлен|опровержени|опроверг|исправлен|\b(?:retraction|correction|fact.check|debunked)\b", re.I),
}
OTHER = "其他事后报道"
STATUS = {"complete": "已检查", "limited": "已达读取上限，覆盖不完整", "unavailable": "未能读取"}
LABELS = (*TOPICS, OTHER)


def window(now):
    if now.tzinfo is None:
        raise ValueError("UTC-aware clock required")
    end = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - ARCHIVE_LAG
    return end - SPAN, end


def normalized(raw):
    # Only exists in process memory. Do not output or persist source text, links or identifiers.
    return " ".join(re.sub(r"https?://\S+|@\w+", " ", raw.casefold()).split())


def synopsis(text):
    if not (SCOPE.search(text) and AFTERMATH.search(text)):
        return ()
    return tuple(k for k, regex in TOPICS.items() if regex.search(text)) or (OTHER,)


async def collect(client, now):
    start, end = window(now)
    health = {}
    groups = {}
    for source in SOURCES:
        # Keep source changes transactional: an interrupted page is not complete coverage.
        pending = []
        n = 0
        try:
            async for msg in client.iter_messages(source, offset_date=end, limit=LIMIT + 1):
                if msg.date is None or msg.date.tzinfo is None:
                    raise ValueError("missing publication date")
                if msg.date < start:
                    break
                n += 1
                if n > LIMIT:
                    break
                if msg.date >= end:
                    continue
                edit = getattr(msg, "edit_date", None)
                if edit is not None and (edit.tzinfo is None or edit >= end):
                    continue
                body = normalized(getattr(msg, "message", None) or "")
                labels = synopsis(body)
                if labels:
                    # Exact normalized text only. Paraphrases are not necessarily independent.
                    pending.append((hashlib.sha256(body.encode("utf-8")).digest(), labels))
            health[source] = "limited" if n > LIMIT else "complete"
        except Exception:
            # Do not print exception text: library errors may contain remote content or tokens.
            health[source] = "unavailable"
            continue
        for key, labels in pending:
            if key not in groups:
                groups[key] = (labels, set())
            groups[key][1].add(source)
    if all(v == "unavailable" for v in health.values()):
        raise RuntimeError("No source could be read; keeping the previous edition.")
    stats = {k: {"count": 0, "sources": set()} for k in LABELS}
    for labels, mentions in groups.values():
        for label in labels:
            stats[label]["count"] += 1
            stats[label]["sources"].update(mentions)
    return start, end, health, len(groups), stats


def render(result):
    start, end, health, total, stats = result
    complete = sum(v == "complete" for v in health.values())
    covered = sum(v != "unavailable" for v in health.values())
    topics = [k for k in TOPICS if stats[k]["count"]]
    heading = "、".join(topics)
    if total and topics:
        brief = f"纵深打击相关事后报道中，有频道提到{heading}。这些是媒体报道的主题，不代表其中的具体说法已经核实。"
    elif total:
        brief = "有频道刊发了涉及打击的事后报道，但未识别到可细分的民生或公共回应主题。"
    else:
        brief = "可读取的文字和视频说明中未识别到符合规则的事后报道。这不能说明没有相关事件。"
    lines = [
        "# 纵深打击新闻 · 频道回顾", "",
        f"**发帖范围（UTC）**：{start:%Y-%m-%d} 至 {end - timedelta(days=1):%Y-%m-%d}。这是发帖日期，不是事件日期。",
        "", "## 简报", "", brief, "",
        f"可读取 **{covered}/{len(SOURCES)}** 个频道，完整检查 **{complete}/{len(SOURCES)}** 个。"
        f"同文去重后，有 **{total}** 篇文本同时提到远程或后方背景及打击后的情况；这是稿件数，不是事件数。",
    ]
    if complete != len(SOURCES):
        lines += ["", "**本期覆盖不完整。** 未读到的内容不代表没有报道。"]
    if total:
        lines += ["", "## 主题与来源", ""]
        for label in LABELS:
            row = stats[label]
            if row["count"]:
                refs = "、".join("@" + src for src in SOURCES if src in row["sources"])
                lines.append(f"- **{label}**：{row['count']} 篇；{refs}。")
    lines += ["", "## 来源检查", ""]
    for source in SOURCES:
        lines.append(f"- [@{source}](https://t.me/{source})：{STATUS[health[source]]}")
    lines += ["", "> 仅为刊载主题索引，未经独立核实。完全相同的正文（忽略链接、账号、空白与大小写）合并；改写和交叉转载可能重复。"
              "一篇可涉及多个主题。仅收录有明确远程或后方表述的回顾，可能漏掉未明说的报道；关键词也不代表某种影响确实发生。"
              "不读取视频画面、不公开原文或事件级记录，不写入地图。", ""]
    return "\n".join(lines)


async def main():
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    keys = ["TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION"]
    if not all(os.getenv(k) for k in keys):
        raise RuntimeError("Telegram credentials not configured.")
    client = TelegramClient(StringSession(os.environ[keys[2]]), int(os.environ[keys[0]]),
                            os.environ[keys[1]], receive_updates=False, request_retries=2,
                            connection_retries=2, flood_sleep_threshold=30)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not authorized.")
        edition = render(await collect(client, datetime.now(UTC)))
    finally:
        await client.disconnect()
    stage = OUT.with_suffix(".md.tmp")
    stage.write_text(edition, encoding="utf-8")
    stage.replace(OUT)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except Exception:
        sys.exit("News digest unavailable. Check source access and existing Telegram secrets. Previous edition preserved.")
