#!/usr/bin/env python3
"""
Формирует карточку лида и экспортирует в CSV.

Использование:
  python scripts/report.py "Лента"              # карточка из базы
  python scripts/report.py "Лента" --csv        # + сохранить в leads_output.csv
  python scripts/report.py --all --csv          # все компании из базы в CSV
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent
DB_PATH = ROOT / "contacts_db.json"
CSV_PATH = ROOT / "leads_output.csv"

# Порядок ролей по приоритету (кто решает бюджет — выше)
ROLE_PRIORITY = [
    "коммерческий директор",
    "commercial director",
    "директор по электронной коммерции",
    "ecommerce director",
    "head of ecommerce",
    "директор по маркетингу",
    "marketing director",
    "head of marketing",
    "cmo",
    "диджитал директор",
    "digital director",
    "head of digital",
]

CONFIDENCE_ORDER = {"high": 0, "medium": 1, "low": 2}
CONFIDENCE_LABEL = {"high": "★★★", "medium": "★★☆", "low": "★☆☆"}


# ── Загрузка ──────────────────────────────────────────────────────────────────

def load_db() -> dict:
    if not DB_PATH.exists():
        return {"contacts": [], "channels_scanned": [], "last_updated": None}
    return json.loads(DB_PATH.read_text(encoding="utf-8"))


def get_contacts_for(db: dict, company: str) -> list[dict]:
    company_lower = company.strip().lower()
    return [
        c for c in db["contacts"]
        if company_lower in (c.get("company") or "").lower()
    ]


def get_all_companies(db: dict) -> dict[str, list[dict]]:
    by_company: dict[str, list[dict]] = defaultdict(list)
    for c in db["contacts"]:
        name = (c.get("company") or "Неизвестно").strip()
        by_company[name].append(c)
    return dict(by_company)


# ── Сортировка ────────────────────────────────────────────────────────────────

def role_rank(contact: dict) -> int:
    role = (contact.get("role") or "").lower()
    for i, r in enumerate(ROLE_PRIORITY):
        if r in role:
            return i
    return len(ROLE_PRIORITY)


def sort_contacts(contacts: list[dict]) -> list[dict]:
    return sorted(
        contacts,
        key=lambda c: (
            CONFIDENCE_ORDER.get(c.get("confidence", "low"), 2),
            role_rank(c),
        ),
    )


def has_contact(c: dict) -> bool:
    return bool(c.get("telegram") or c.get("email") or c.get("phone"))


# ── Терминальная карточка ─────────────────────────────────────────────────────

def print_card(company: str, contacts: list[dict]) -> None:
    contacts = sort_contacts(contacts)
    width = 54

    print(f"\n{'═' * width}")
    print(f"  ЛИДЫ — {company}")
    print(f"{'═' * width}")

    if not contacts:
        print("  Контакты не найдены.")
        print(f"{'═' * width}\n")
        return

    found_roles: set[str] = set()

    for i, c in enumerate(contacts, 1):
        name = c.get("name") or "?"
        role = c.get("role") or "?"
        conf = c.get("confidence", "low")
        stars = CONFIDENCE_LABEL.get(conf, "?")

        tg = c.get("telegram")
        email = c.get("email")
        phone = c.get("phone")
        linkedin = c.get("linkedin")
        source = c.get("source_url") or c.get("source") or "?"
        post_date = c.get("post_date") or ""

        found_roles.add(role.lower())

        print(f"\n  {i}. {name}  {stars}")
        print(f"     Роль:     {role}")
        if tg:
            print(f"     Telegram: {tg}")
        if email:
            suffix = "  (паттерн)" if c.get("email_guessed") else ""
            print(f"     Email:    {email}{suffix}")
        if phone:
            print(f"     Телефон:  {phone}")
        if linkedin:
            short = linkedin.replace("https://", "").replace("http://", "")[:50]
            print(f"     LinkedIn: {short}")
        src_display = source[:50] + ("…" if len(source) > 50 else "")
        date_str = f" · {post_date}" if post_date else ""
        print(f"     Источник: {src_display}{date_str}")

    # Итог
    high = sum(1 for c in contacts if c.get("confidence") == "high")
    med = sum(1 for c in contacts if c.get("confidence") == "medium")
    low = sum(1 for c in contacts if c.get("confidence") == "low")
    with_tg = sum(1 for c in contacts if c.get("telegram"))
    with_email = sum(1 for c in contacts if c.get("email"))

    print(f"\n{'─' * width}")
    print(f"  Итого: {len(contacts)} контактов  "
          f"│  ★★★ {high}  ★★☆ {med}  ★☆☆ {low}")
    print(f"  Telegram: {with_tg}  │  Email: {with_email}")
    print(f"{'═' * width}\n")


# ── CSV экспорт ───────────────────────────────────────────────────────────────

CSV_FIELDS = [
    "company", "name", "role", "confidence",
    "telegram", "email", "phone", "linkedin",
    "source_url", "source", "post_date",
]

FIELD_LABELS = {
    "company": "Компания",
    "name": "ФИО",
    "role": "Роль",
    "confidence": "Достоверность",
    "telegram": "Telegram",
    "email": "Email",
    "phone": "Телефон",
    "linkedin": "LinkedIn",
    "source_url": "URL источника",
    "source": "Источник",
    "post_date": "Дата поста",
}


def contacts_to_rows(contacts: list[dict]) -> list[dict]:
    rows = []
    for c in sort_contacts(contacts):
        row = {FIELD_LABELS[f]: c.get(f) or "" for f in CSV_FIELDS}
        rows.append(row)
    return rows


def export_csv(contacts: list[dict], path: Path = CSV_PATH, append: bool = False) -> None:
    mode = "a" if append else "w"
    need_header = not path.exists() or not append

    rows = contacts_to_rows(contacts)
    if not rows:
        return

    with path.open(mode, newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(FIELD_LABELS.values()))
        if need_header:
            writer.writeheader()
        writer.writerows(rows)


# ── Точка входа ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Карточка лида из contacts_db.json")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("company", nargs="?", help="Название компании")
    group.add_argument("--all", action="store_true", help="Все компании из базы")
    parser.add_argument("--csv", action="store_true", help="Экспорт в leads_output.csv")
    args = parser.parse_args()

    db = load_db()

    if args.all:
        by_company = get_all_companies(db)
        if not by_company:
            print("База пуста. Сначала запусти /scan-channel или /find-leads.")
            sys.exit(0)

        if args.csv and CSV_PATH.exists():
            CSV_PATH.unlink()  # чистый файл при --all

        for company, contacts in sorted(by_company.items()):
            print_card(company, contacts)
            if args.csv:
                export_csv(contacts, append=CSV_PATH.exists())

        if args.csv:
            total = sum(len(v) for v in by_company.values())
            print(f"Сохранено в {CSV_PATH}  ({total} строк, {len(by_company)} компаний)")

    else:
        contacts = get_contacts_for(db, args.company)
        print_card(args.company, contacts)

        if args.csv:
            export_csv(contacts)
            print(f"Сохранено в {CSV_PATH}  ({len(contacts)} строк)")


if __name__ == "__main__":
    main()
