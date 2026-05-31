#!/usr/bin/env python3
"""
Читает посты из Telegram-каналов через Telethon,
извлекает контакты ЛПР (ecom/marketing/digital) через Claude
и сохраняет в contacts_db.json.

Использование:
  python scripts/tg_channels.py                        # все каналы из channels.yml
  python scripts/tg_channels.py ecrcommunity           # конкретный канал
  python scripts/tg_channels.py ecrcommunity --limit 200
"""
import argparse
import asyncio
import base64
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import anthropic
import yaml
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.tl.types import MessageMediaDocument, MessageMediaPhoto

load_dotenv()

ROOT = Path(__file__).parent.parent
DB_PATH = ROOT / "contacts_db.json"
CHANNELS_PATH = ROOT / "channels.yml"
TMP_DIR = ROOT / ".tmp_media"
SESSION_PATH = ROOT / "ru_leads_session"

TARGET_ROLE_HINTS = [
    "директор по электронной коммерции",
    "head of ecommerce",
    "ecommerce director",
    "коммерческий директор",
    "commercial director",
    "директор по маркетингу",
    "marketing director",
    "head of marketing",
    "диджитал директор",
    "digital director",
    "head of digital",
    "cmo",
]

# Мягкие маркеры — хотя бы один нужен если нет точного совпадения роли
SOFT_HINTS = [
    "директор", "director", "head of", "ecommerce", "маркетинг",
    "digital", "коммерч", "диджитал",
]

EXTRACT_PROMPT = """\
Ты извлекаешь контактную информацию из поста Telegram-канала.

Целевые роли (ищи ТОЛЬКО их):
- Директор по электронной коммерции / Head of Ecommerce
- Коммерческий директор / Commercial Director
- Директор по маркетингу / Marketing Director / CMO
- Диджитал директор / Head of Digital / Digital Director

Из текста поста извлеки всех людей с этими ролями.
Если таких людей нет — верни пустой массив [].

Верни JSON-массив объектов, без пояснений:
[
  {
    "name": "Иван Иванов",        // ФИО или null
    "role": "точная роль из текста",
    "company": "Компания X",      // или null
    "telegram": "@username",      // или null
    "email": "a@b.ru",            // или null
    "phone": "+79001234567",      // или null
    "confidence": "high"          // high/medium/low
  }
]

confidence:
- high: есть ФИО + роль + хотя бы один контакт
- medium: есть ФИО + роль, без контактов
- low: только роль или только контакт без ФИО

Пост:
"""


def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"contacts": [], "channels_scanned": [], "last_updated": None}


def save_db(db: dict) -> None:
    db["last_updated"] = datetime.now().isoformat()
    DB_PATH.write_text(
        json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_channels() -> list[str]:
    if not CHANNELS_PATH.exists():
        return []
    data = yaml.safe_load(CHANNELS_PATH.read_text(encoding="utf-8"))
    return [c["name"] for c in data.get("channels", [])]


def is_relevant(text: str) -> bool:
    """Быстрая проверка: стоит ли отправлять пост в Claude."""
    t = text.lower()
    if any(role in t for role in TARGET_ROLE_HINTS):
        return True
    has_contact = bool(re.search(r'@\w{3,}|[\w.+-]+@[\w-]+\.\w+|\+7\d{10}', text))
    has_hint = any(w in t for w in SOFT_HINTS)
    return has_contact and has_hint


def parse_claude_response(raw: str, source: str, post_date: str | None) -> list[dict]:
    match = re.search(r'\[.*?\]', raw, re.DOTALL)
    if not match:
        return []
    try:
        contacts = json.loads(match.group())
    except json.JSONDecodeError:
        return []
    result = []
    for c in contacts:
        if not isinstance(c, dict):
            continue
        c["source"] = source
        c["post_date"] = post_date
        result.append(c)
    return result


def call_claude_text(claude: anthropic.Anthropic, text: str, source: str, post_date: str | None) -> list[dict]:
    if not text or not is_relevant(text):
        return []
    try:
        resp = claude.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            messages=[{"role": "user", "content": EXTRACT_PROMPT + text}],
        )
        return parse_claude_response(resp.content[0].text, source, post_date)
    except Exception as e:
        print(f"    [warn] Claude text error: {e}")
        return []


def call_claude_image(claude: anthropic.Anthropic, img_path: Path, source: str, post_date: str | None) -> list[dict]:
    try:
        data = base64.standard_b64encode(img_path.read_bytes()).decode()
        ext = img_path.suffix.lower().lstrip(".")
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(ext, "image/jpeg")
        resp = claude.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}},
                    {"type": "text", "text": EXTRACT_PROMPT + "[изображение — прочитай весь текст и найди контакты]"},
                ],
            }],
        )
        return parse_claude_response(resp.content[0].text, source, post_date)
    except Exception as e:
        print(f"    [warn] Claude image error: {e}")
        return []
    finally:
        if img_path.exists():
            img_path.unlink(missing_ok=True)


async def scan_channel(
    tg: TelegramClient,
    claude: anthropic.Anthropic,
    channel: str,
    limit: int,
) -> list[dict]:
    TMP_DIR.mkdir(exist_ok=True)
    found: list[dict] = []

    print(f"\n→ t.me/{channel}  (лимит: {limit} постов)")

    try:
        entity = await tg.get_entity(channel)
    except Exception as e:
        print(f"  [error] Канал недоступен: {e}")
        return []

    processed = 0
    async for msg in tg.iter_messages(entity, limit=limit):
        processed += 1
        source = f"t.me/{channel}/{msg.id}"
        post_date = msg.date.strftime("%Y-%m-%d") if msg.date else None
        contacts: list[dict] = []

        if msg.text:
            contacts = call_claude_text(claude, msg.text, source, post_date)

        # Картинки — только если в тексте не нашли или картинка без текста
        if msg.media and isinstance(msg.media, (MessageMediaPhoto, MessageMediaDocument)):
            is_image = isinstance(msg.media, MessageMediaPhoto)
            if isinstance(msg.media, MessageMediaDocument):
                mime = getattr(msg.media.document, "mime_type", "")
                is_image = mime.startswith("image/")

            if is_image and not contacts:
                ext = "jpg"
                if isinstance(msg.media, MessageMediaDocument):
                    mime = getattr(msg.media.document, "mime_type", "")
                    ext = "png" if "png" in mime else "webp" if "webp" in mime else "jpg"
                img_path = TMP_DIR / f"{channel}_{msg.id}.{ext}"
                try:
                    await tg.download_media(msg, file=str(img_path))
                    contacts = call_claude_image(claude, img_path, source, post_date)
                except Exception as e:
                    print(f"    [warn] Не скачать медиа: {e}")

        for c in contacts:
            found.append(c)
            name = c.get("name") or "?"
            role = (c.get("role") or "?")[:50]
            tg_handle = c.get("telegram") or c.get("email") or "-"
            conf = c.get("confidence", "?")
            print(f"  [{conf}] {name} | {role} | {tg_handle}")

        if processed % 100 == 0:
            print(f"  ... {processed} постов, {len(found)} найдено")

        await asyncio.sleep(0.05)

    print(f"  Готово: {processed} постов → {len(found)} контактов")
    return found


def merge_into_db(db: dict, new_contacts: list[dict], channel: str) -> int:
    existing = {
        (c.get("name", "").strip().lower(), c.get("company", "").strip().lower())
        for c in db["contacts"]
        if c.get("name")
    }
    added = 0
    for c in new_contacts:
        name = (c.get("name") or "").strip()
        if not name:
            continue
        key = (name.lower(), (c.get("company") or "").strip().lower())
        if key in existing:
            continue
        db["contacts"].append(c)
        existing.add(key)
        added += 1
    if channel not in db["channels_scanned"]:
        db["channels_scanned"].append(channel)
    return added


async def main(channels: list[str], limit: int) -> None:
    api_id = os.getenv("TG_API_ID")
    api_hash = os.getenv("TG_API_HASH")
    api_key = os.getenv("ANTHROPIC_API_KEY")

    missing = [k for k, v in {"TG_API_ID": api_id, "TG_API_HASH": api_hash, "ANTHROPIC_API_KEY": api_key}.items() if not v]
    if missing:
        print(f"Ошибка: не заданы переменные в .env: {', '.join(missing)}")
        if "TG_API_ID" in missing or "TG_API_HASH" in missing:
            print("Получи TG_API_ID и TG_API_HASH на https://my.telegram.org")
        sys.exit(1)

    if not channels:
        channels = load_channels()
    if not channels:
        print("Нет каналов. Укажи в channels.yml или передай аргументом.")
        sys.exit(1)

    claude = anthropic.Anthropic(api_key=api_key)
    db = load_db()

    async with TelegramClient(str(SESSION_PATH), int(api_id), api_hash) as tg:
        for ch in channels:
            ch = ch.lstrip("@").replace("https://t.me/", "").strip("/")
            contacts = await scan_channel(tg, claude, ch, limit)
            added = merge_into_db(db, contacts, ch)
            save_db(db)
            print(f"  Добавлено новых в базу: {added}")

    total = len(db["contacts"])
    print(f"\n✓ contacts_db.json: {total} контактов из {len(db['channels_scanned'])} каналов")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("channels", nargs="*", help="Каналы (без @), иначе берём из channels.yml")
    parser.add_argument("--limit", type=int, default=500, help="Постов на канал (default: 500)")
    args = parser.parse_args()
    asyncio.run(main(args.channels, args.limit))
