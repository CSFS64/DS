"""Collect public posts for editorial review independently of the map."""
import argparse
import asyncio
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

CHANNELS = ("exile_plus", "supernova_plus", "absolutely_reliable", "kiber_boroshno",
            "DniproOfficial", "oko_gora", "Crimeanwind")
TZ = timezone(timedelta(hours=8))
UTC = timezone.utc


def window(day, hours, now):
    if day:
        start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=TZ)
        if start > now:
            raise ValueError("Future date")
        return start, min(now, start + timedelta(days=1))
    if not 1 <= hours <= 168:
        raise ValueError("Use 1 to 168 hours")
    return now - timedelta(hours=hours), now


def parse(html, channel):
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for node in soup.select(".tgme_widget_message[data-post]"):
        source, _, mid = node["data-post"].partition("/")
        if source.lower() != channel.lower() or not mid.isdigit():
            continue
        stamp = node.select_one(".tgme_widget_message_date time[datetime], time[datetime]")
        if not stamp:
            raise ValueError("Missing date")
        dt = datetime.fromisoformat(stamp["datetime"])
        if dt.tzinfo is None:
            raise ValueError("Missing timezone")
        body = node.select_one(".tgme_widget_message_text")
        if body:
            for br in body.select("br"):
                br.replace_with("\n")
        media = [name for name in ("video", "photo", "document", "voice")
                 if node.select_one(f'[class*="tgme_widget_message_{name}"], {name}')]
        forward = node.select_one(".tgme_widget_message_forwarded_from")
        rows.append((int(mid), dt, body.get_text().strip() if body else "",
                     media, forward.get_text(" ", strip=True) if forward else None))
    return rows


def web(channel, start, end):
    posts = {}
    before = None
    deadline = time.monotonic() + 70
    for _ in range(80):
        if time.monotonic() >= deadline:
            if posts:
                break
            raise TimeoutError
        response = requests.get("https://t.me/s/" + channel,
                                params={"before": before}, timeout=(5, 12))
        response.raise_for_status()
        page = parse(response.content.decode("utf-8"), channel)
        if not page:
            if posts:
                break
            raise ValueError("No parseable posts")
        oldest = min(row[0] for row in page)
        if before is not None and oldest >= before:
            break
        before = oldest
        for row in page:
            if start <= row[1] < end:
                posts[row[0]] = row
        if min(row[1] for row in page) <= start or oldest == 1:
            return posts, "covered"
    return posts, "partial"


async def history(client, channel, start, end):
    posts = {}
    count = 0
    async for msg in client.iter_messages(channel, offset_date=end, limit=2001):
        count += 1
        if msg.date < start:
            return posts, "covered"
        if count > 2000:
            return posts, "partial"
        if msg.date >= end or getattr(msg, 'action', None):
            continue
        media = next(([k] for k in ("video", "photo", "voice", "document")
                      if getattr(msg, k, None)), [])
        posts[msg.id] = (msg.id, msg.date, msg.message or "", media,
                         "forwarded" if msg.fwd_from else None)
    if not count:
        raise ValueError("Empty history")
    return posts, "covered"


async def connect():
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
        client = TelegramClient(StringSession(os.environ["TELEGRAM_SESSION"]),
                                int(os.environ["TELEGRAM_API_ID"]), os.environ["TELEGRAM_API_HASH"],
                                flood_sleep_threshold=0, request_retries=1, connection_retries=1)
        await client.connect()
        if await client.is_user_authorized():
            return client
        await client.disconnect()
    except Exception:
        print("Telegram API unavailable, using public previews")
    return None


async def collect(start, end):
    client = await connect()
    result = dict(start=start.isoformat(), end_exclusive=end.isoformat(), sources={}, posts=[])
    try:
        for channel in CHANNELS:
            method = "api"
            try:
                if client is None:
                    raise RuntimeError
                posts, state = await asyncio.wait_for(history(client, channel, start, end), 75)
            except Exception:
                method = "web"
                try:
                    posts, state = await asyncio.wait_for(
                        asyncio.to_thread(web, channel, start, end), 90)
                except Exception as exc:
                    posts, state = {}, "failed"
                    print(channel, type(exc).__name__)
            print(channel, method, state, len(posts))
            result["sources"][channel] = dict(method=method, status=state, count=len(posts))
            for mid, dt, body, media, forward in posts.values():
                result["posts"].append(dict(channel=channel, published=dt.astimezone(TZ).isoformat(),
                    url=f"https://t.me/{channel}/{mid}", text=body, media=media, forwarded=forward))
    finally:
        if client:
            await client.disconnect()
    result["posts"].sort(key=lambda p: p["published"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--day", default=os.getenv("NEWS_DAY", ""))
    parser.add_argument("--hours", type=int, default=os.getenv("NEWS_HOURS") or 24)
    parser.add_argument("--out", default="press.json")
    args = parser.parse_args()
    bounds = window(args.day, args.hours, datetime.now(TZ))
    data = asyncio.run(collect(*bounds))
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if all(s["status"] == "failed" for s in data["sources"].values()):
        raise SystemExit("All channels failed")
    if any(s["status"] != "covered" for s in data["sources"].values()):
        print("::warning::Incomplete coverage. Check sources in press.json")
