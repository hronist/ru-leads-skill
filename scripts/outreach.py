#!/usr/bin/env python3
"""
Генерирует персонализированные outreach-сообщения для лида.

Использование:
  python scripts/outreach.py "Рога и копыта" "Афонцева Анастасия"
  python scripts/outreach.py "Рога и копыта" "Афонцева Анастасия" --channel email
  python scripts/outreach.py "Рога и копыта" "Афонцева Анастасия" --channel tg
  python scripts/outreach.py "Рога и копыта" "Афонцева Анастасия" --service "retail media"
  python scripts/outreach.py "Рога и копыта" --all    # для всех найденных лидов компании
"""
import argparse
import json
import os
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent.parent
DB_PATH = ROOT / "contacts_db.json"

# Описание продаваемой услуги по умолчанию — меняй под свой продукт
DEFAULT_SERVICE = """
Retail Media платформа OKKAM: размещение рекламы брендов внутри торговых сетей
(баннеры, спонсорские полки, push-уведомления в приложениях ритейлеров).
Помогаем брендам увеличить продажи в точках продаж через данные самого ритейлера.
"""

EMAIL_PROMPT = """\
Напиши холодное продающее письмо для outreach.

Получатель:
  Имя: {name}
  Роль: {role}
  Компания: {company}

Услуга, которую предлагаем:
{service}

Требования к письму:
- Тема письма: цепляющая, под роль получателя, без спама
- Длина тела: 5-7 предложений максимум
- Персонализация: упомяни роль и компанию естественно
- Тон: профессиональный, без заискивания, равный к равному
- Конкретный CTA в конце: предложи 20-минутный звонок или короткое демо
- НЕ используй клише: "Надеюсь, это письмо застанет вас в добром здравии" и подобное
- Язык: русский

Формат ответа — строго JSON:
{{
  "subject": "тема письма",
  "body": "тело письма",
  "followup_1": "follow-up через 3 дня (2-3 предложения)",
  "followup_2": "follow-up через 7 дней (1-2 предложения, последний)"
}}
"""

TG_PROMPT = """\
Напиши короткое холодное сообщение в Telegram для outreach.

Получатель:
  Имя: {name}
  Роль: {role}
  Компания: {company}

Услуга:
{service}

Требования:
- Длина: 3-4 предложения, не больше
- Первое предложение: кто ты и почему пишешь именно ему
- Персонализация: роль и/или компания
- CTA: предложи короткий звонок или ссылку
- Тон: живой, как от человека к человеку, не как массовая рассылка
- Язык: русский

Формат ответа — строго JSON:
{{
  "message": "текст сообщения",
  "followup": "follow-up через 2 дня (1-2 предложения)"
}}
"""


def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"contacts": []}


def find_contact(db: dict, company: str, name: str) -> dict | None:
    company_lower = company.strip().lower()
    name_lower = name.strip().lower()
    for c in db["contacts"]:
        if company_lower not in (c.get("company") or "").lower():
            continue
        contact_name = (c.get("name") or "").lower()
        if name_lower in contact_name or contact_name in name_lower:
            return c
    return None


def find_all_contacts(db: dict, company: str) -> list[dict]:
    company_lower = company.strip().lower()
    return [
        c for c in db["contacts"]
        if company_lower in (c.get("company") or "").lower()
        and c.get("name")
    ]


def generate_email(
    claude: anthropic.Anthropic,
    contact: dict,
    service: str,
) -> dict:
    name = contact.get("name") or "?"
    role = contact.get("role") or "?"
    company = contact.get("company") or "?"

    prompt = EMAIL_PROMPT.format(name=name, role=role, company=company, service=service)
    resp = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = resp.content[0].text.strip()

    import re
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        return json.loads(match.group())
    return {"error": raw}


def generate_tg(
    claude: anthropic.Anthropic,
    contact: dict,
    service: str,
) -> dict:
    import re
    name = contact.get("name") or "?"
    role = contact.get("role") or "?"
    company = contact.get("company") or "?"

    prompt = TG_PROMPT.format(name=name, role=role, company=company, service=service)
    resp = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = resp.content[0].text.strip()

    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        return json.loads(match.group())
    return {"error": raw}


def print_email_card(contact: dict, result: dict) -> None:
    name = contact.get("name") or "?"
    role = contact.get("role") or "?"
    company = contact.get("company") or "?"
    email = contact.get("email") or "—"

    print(f"\n{'═' * 56}")
    print(f"  EMAIL OUTREACH")
    print(f"  {name} | {role} | {company}")
    print(f"  Кому: {email}")
    print(f"{'═' * 56}")

    if "error" in result:
        print(f"  [error] {result['error']}")
        return

    print(f"\n  ТЕМА:\n  {result.get('subject','')}")
    print(f"\n  ТЕЛО:\n{_indent(result.get('body',''))}")
    print(f"\n  FOLLOW-UP #1 (через 3 дня):\n{_indent(result.get('followup_1',''))}")
    print(f"\n  FOLLOW-UP #2 (через 7 дней):\n{_indent(result.get('followup_2',''))}")
    print(f"\n{'═' * 56}\n")


def print_tg_card(contact: dict, result: dict) -> None:
    name = contact.get("name") or "?"
    role = contact.get("role") or "?"
    company = contact.get("company") or "?"
    tg = contact.get("telegram") or "—"

    print(f"\n{'═' * 56}")
    print(f"  TELEGRAM OUTREACH")
    print(f"  {name} | {role} | {company}")
    print(f"  Кому: {tg}")
    print(f"{'═' * 56}")

    if "error" in result:
        print(f"  [error] {result['error']}")
        return

    print(f"\n  СООБЩЕНИЕ:\n{_indent(result.get('message',''))}")
    print(f"\n  FOLLOW-UP (через 2 дня):\n{_indent(result.get('followup',''))}")
    print(f"\n{'═' * 56}\n")


def _indent(text: str, prefix: str = "  ") -> str:
    return "\n".join(prefix + line for line in text.strip().splitlines())


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерация outreach-сообщений для лида")
    parser.add_argument("company", help="Название компании")
    parser.add_argument("name", nargs="?", default=None, help="ФИО контакта (частично)")
    parser.add_argument(
        "--channel",
        choices=["email", "tg", "both"],
        default="both",
        help="Канал: email / tg / both (default: both)",
    )
    parser.add_argument(
        "--service",
        default=None,
        help="Описание услуги (если не указано — используется дефолтное из скрипта)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Сгенерировать для всех найденных лидов компании",
    )
    args = parser.parse_args()

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("Ошибка: ANTHROPIC_API_KEY не задан в .env")
        sys.exit(1)

    service = args.service or DEFAULT_SERVICE
    claude = anthropic.Anthropic(api_key=api_key)
    db = load_db()

    # Собираем контакты
    if args.all:
        contacts = find_all_contacts(db, args.company)
        if not contacts:
            print(f"Контакты для '{args.company}' не найдены в базе.")
            print("Сначала запусти: python scripts/search.py \"<компания>\" --save")
            sys.exit(0)
    elif args.name:
        contact = find_contact(db, args.company, args.name)
        if not contact:
            # Создаём минимальный контакт из аргументов — для генерации без базы
            print(f"[warn] Контакт '{args.name}' не найден в базе, генерирую по аргументам")
            contact = {"name": args.name, "company": args.company, "role": "ЛПР"}
        contacts = [contact]
    else:
        print("Укажи имя контакта или --all для всех лидов компании.")
        parser.print_help()
        sys.exit(1)

    # Генерируем
    for contact in contacts:
        name = contact.get("name") or "?"
        has_tg = bool(contact.get("telegram"))
        has_email = bool(contact.get("email"))

        channel = args.channel
        # Авто-подбор канала если не указан явно
        if args.channel == "both":
            if has_tg and not has_email:
                channel = "tg"
            elif has_email and not has_tg:
                channel = "email"
            # Если оба или ни одного — генерируем оба

        print(f"\n→ Генерирую outreach для {name}...")

        if channel in ("email", "both"):
            result = generate_email(claude, contact, service)
            print_email_card(contact, result)

        if channel in ("tg", "both"):
            result = generate_tg(claude, contact, service)
            print_tg_card(contact, result)


if __name__ == "__main__":
    main()
