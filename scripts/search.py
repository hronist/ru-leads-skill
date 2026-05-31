#!/usr/bin/env python3
"""
Ищет ЛПР компании через поисковые запросы по отраслевым медиа.
Сначала проверяет contacts_db.json, затем идёт в интернет.

Использование:
  python scripts/search.py "Лента"
  python scripts/search.py "Лента" --save     # сохранить в contacts_db.json
  python scripts/search.py "Лента" --no-db    # только интернет, без проверки базы
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from ddgs import DDGS

load_dotenv()

ROOT = Path(__file__).parent.parent
DB_PATH = ROOT / "contacts_db.json"

# Каталог категорий: ключ → {label, ru (основная роль для запросов), en, all_roles (для Claude)}
ROLE_CATALOG: dict[str, dict] = {
    "ecom": {
        "label": "Ecom-директор",
        "ru": "директор по электронной коммерции",
        "en": "head of ecommerce",
        "all_roles": [
            "директор по электронной коммерции",
            "руководитель электронной коммерции",
            "head of ecommerce",
            "ecommerce director",
            "VP ecommerce",
        ],
    },
    "commercial": {
        "label": "Коммерческий директор",
        "ru": "коммерческий директор",
        "en": "commercial director",
        "all_roles": [
            "коммерческий директор",
            "commercial director",
            "chief commercial officer",
            "CCO",
        ],
    },
    "marketing": {
        "label": "Директор по маркетингу",
        "ru": "директор по маркетингу",
        "en": "head of marketing",
        "all_roles": [
            "директор по маркетингу",
            "marketing director",
            "head of marketing",
            "CMO",
        ],
    },
    "digital": {
        "label": "Digital-директор",
        "ru": "диджитал директор",
        "en": "head of digital",
        "all_roles": [
            "диджитал директор",
            "digital director",
            "head of digital",
        ],
    },
    "tech": {
        "label": "Тех-директор / CTO",
        "ru": "технический директор",
        "en": "CTO",
        "all_roles": [
            "технический директор",
            "директор по информационным технологиям",
            "директор по разработке",
            "CTO",
            "chief technology officer",
            "VP engineering",
            "head of IT",
        ],
    },
    "product": {
        "label": "Продакт-директор / CPO",
        "ru": "директор по продукту",
        "en": "chief product officer",
        "all_roles": [
            "директор по продукту",
            "руководитель продукта",
            "CPO",
            "chief product officer",
            "head of product",
            "VP product",
        ],
    },
    "hr": {
        "label": "HR-директор / CHRO",
        "ru": "директор по персоналу",
        "en": "HR director",
        "all_roles": [
            "директор по персоналу",
            "HR директор",
            "CHRO",
            "HR director",
            "head of HR",
            "VP people",
        ],
    },
    "ceo": {
        "label": "CEO / Генеральный директор",
        "ru": "генеральный директор",
        "en": "CEO",
        "all_roles": [
            "генеральный директор",
            "исполнительный директор",
            "CEO",
            "general director",
            "managing director",
        ],
    },
}

# Категории по умолчанию (исходный набор)
DEFAULT_CATEGORIES = ["ecom", "commercial", "marketing", "digital"]

# Отраслевые источники
SITE_SOURCES = [
    "vc.ru",
    "adindex.ru",
    "sostav.ru",
    "retail.ru",
    "e-pepper.ru",
    "rusbase.com",
    "linkedin.com",
]

EXTRACT_PROMPT = """\
Из фрагментов поисковой выдачи извлеки контакты людей с целевыми ролями в компании "{company}".

Целевые роли:
{roles_list}

Верни только JSON-массив, без пояснений. Если никого не найдено — [].

[
  {{
    "name": "Иван Иванов",           // ФИО или null
    "role": "роль как в тексте",
    "company": "{company}",
    "telegram": "@username или null",
    "email": "a@b.ru или null",
    "phone": "+7... или null",
    "linkedin": "https://... или null",
    "confidence": "high",            // high/medium/low
    "source_url": "https://..."
  }}
]

confidence:
- high: ФИО + роль + хотя бы один контакт (tg/email/phone)
- medium: ФИО + роль, без контактов
- low: только роль или только контакт без ФИО

Фрагменты:
{snippets}
"""


def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"contacts": [], "channels_scanned": [], "last_updated": None}


def save_db(db: dict) -> None:
    from datetime import datetime
    db["last_updated"] = datetime.now().isoformat()
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def find_in_db(db: dict, company: str) -> list[dict]:
    """Ищет существующие контакты компании в базе."""
    company_lower = company.lower()
    return [
        c for c in db["contacts"]
        if company_lower in (c.get("company") or "").lower()
    ]


def resolve_categories(raw: list[str]) -> list[str]:
    """Раскрывает 'all' и валидирует список категорий."""
    if "all" in raw:
        return list(ROLE_CATALOG.keys())
    unknown = [c for c in raw if c not in ROLE_CATALOG]
    if unknown:
        valid = ", ".join(ROLE_CATALOG.keys())
        print(f"[warn] Неизвестные категории: {unknown}. Доступные: {valid}")
    return [c for c in raw if c in ROLE_CATALOG] or DEFAULT_CATEGORIES


def build_queries(company: str, categories: list[str]) -> list[tuple[str, str]]:
    """
    Строит поисковые запросы: (описание, запрос).
    Стратегия: простые запросы — один сайт + одна роль.
    DuckDuckGo плохо обрабатывает сложные OR-цепочки.
    """
    queries = []

    for cat in categories:
        info = ROLE_CATALOG[cat]
        ru_role = info["ru"]
        en_role = info["en"]

        for site in SITE_SOURCES:
            if site == "linkedin.com":
                queries.append((f"{cat}/linkedin", f'site:linkedin.com "{company}" "{en_role}"'))
            else:
                queries.append((f"{cat}/{site}", f'site:{site} "{company}" "{ru_role}"'))

        # Общий поиск — интервью и конференции
        queries.append((f"{cat}/general", f'"{company}" "{ru_role}" интервью'))
        queries.append((f"{cat}/conf",    f'"{company}" "{ru_role}" спикер'))

    return queries


def build_roles_list(categories: list[str]) -> str:
    """Форматирует список ролей для EXTRACT_PROMPT."""
    lines = []
    for cat in categories:
        info = ROLE_CATALOG[cat]
        roles_str = " / ".join(info["all_roles"])
        lines.append(f"- {info['label']}: {roles_str}")
    return "\n".join(lines)


def run_search(query: str, max_results: int = 8) -> list[dict]:
    """Запускает DuckDuckGo поиск, возвращает сниппеты."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        return results
    except Exception as e:
        print(f"  [warn] Поиск не удался: {e}")
        return []


def snippets_to_text(results: list[dict]) -> str:
    """Форматирует сниппеты для передачи в Claude."""
    parts = []
    for r in results:
        url = r.get("href", "")
        title = r.get("title", "")
        body = r.get("body", "")
        parts.append(f"URL: {url}\nЗаголовок: {title}\nТекст: {body}")
    return "\n---\n".join(parts)


def extract_contacts(
    claude: anthropic.Anthropic,
    company: str,
    snippets_text: str,
    categories: list[str],
) -> list[dict]:
    """Отправляет сниппеты в Claude для извлечения контактов."""
    if not snippets_text.strip():
        return []
    roles_list = build_roles_list(categories)
    prompt = EXTRACT_PROMPT.format(company=company, snippets=snippets_text, roles_list=roles_list)
    try:
        resp = claude.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = resp.content[0].text.strip()
        match = re.search(r"\[.*?\]", raw, re.DOTALL)
        if not match:
            return []
        contacts = json.loads(match.group())
        return [c for c in contacts if isinstance(c, dict)]
    except Exception as e:
        print(f"  [warn] Claude error: {e}")
        return []


def dedup(contacts: list[dict]) -> list[dict]:
    """Убирает дубли по (name, company)."""
    seen: set[tuple] = set()
    result = []
    for c in contacts:
        key = ((c.get("name") or "").lower(), (c.get("company") or "").lower())
        if key in seen:
            continue
        seen.add(key)
        result.append(c)
    return result


def merge_into_db(db: dict, contacts: list[dict], source_label: str) -> int:
    existing = {
        ((c.get("name") or "").strip().lower(), (c.get("company") or "").strip().lower())
        for c in db["contacts"]
        if c.get("name")
    }
    added = 0
    for c in contacts:
        name = (c.get("name") or "").strip()
        if not name:
            continue
        key = (name.lower(), (c.get("company") or "").strip().lower())
        if key in existing:
            continue
        c.setdefault("source", source_label)
        db["contacts"].append(c)
        existing.add(key)
        added += 1
    return added


def print_card(company: str, contacts: list[dict]) -> None:
    print(f"\n{'═' * 50}")
    print(f" ЛИДЫ — {company}")
    print(f"{'═' * 50}")

    if not contacts:
        print("  Контакты не найдены.")
        print(f"{'═' * 50}")
        return

    for i, c in enumerate(contacts, 1):
        name = c.get("name") or "?"
        role = c.get("role") or "?"
        tg = c.get("telegram") or "—"
        email = c.get("email") or "—"
        phone = c.get("phone") or "—"
        linkedin = c.get("linkedin") or "—"
        conf = c.get("confidence", "?")
        source = c.get("source_url") or c.get("source") or "?"

        print(f"\n{i}. {name}  [{conf}]")
        print(f"   Роль:      {role}")
        if tg != "—":
            print(f"   Telegram:  {tg}")
        if email != "—":
            print(f"   Email:     {email}")
        if phone != "—":
            print(f"   Телефон:   {phone}")
        if linkedin != "—":
            print(f"   LinkedIn:  {linkedin}")
        print(f"   Источник:  {source}")

    print(f"\n{'═' * 50}")
    print(f" Итого: {len(contacts)} контактов")
    print(f"{'═' * 50}\n")


def search_company(
    company: str,
    use_db: bool = True,
    save: bool = False,
    categories: list[str] | None = None,
) -> list[dict]:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("Ошибка: ANTHROPIC_API_KEY не задан в .env")
        sys.exit(1)

    cats = resolve_categories(categories or DEFAULT_CATEGORIES)
    claude = anthropic.Anthropic(api_key=api_key)
    db = load_db()
    all_contacts: list[dict] = []

    # Шаг 1 — проверяем базу
    if use_db:
        db_hits = find_in_db(db, company)
        if db_hits:
            print(f"  [база] Найдено {len(db_hits)} контактов в contacts_db.json")
            all_contacts.extend(db_hits)

    # Шаг 2 — поиск в интернете
    queries = build_queries(company, cats)
    cats_str = ", ".join(cats)
    print(f"  [поиск] {len(queries)} запросов | категории: {cats_str}")

    all_snippets: list[dict] = []
    seen_urls: set[str] = set()
    for label, query in queries:
        results = run_search(query, max_results=5)
        new = [r for r in results if r.get("href") not in seen_urls]
        seen_urls.update(r.get("href", "") for r in new)
        all_snippets.extend(new)
        if new:
            print(f"  [{label}] +{len(new)}")
        time.sleep(0.4)

    # Шаг 3 — отдаём все сниппеты в Claude одним вызовом
    if all_snippets:
        snippets_text = snippets_to_text(all_snippets)
        print(f"  [claude] Извлекаю контакты из {len(all_snippets)} результатов...")
        web_contacts = extract_contacts(claude, company, snippets_text, cats)
        for c in web_contacts:
            c.setdefault("company", company)
        all_contacts.extend(web_contacts)
        print(f"  [claude] Найдено: {len(web_contacts)}")

    all_contacts = dedup(all_contacts)

    # Шаг 4 — сохраняем в базу если нужно
    if save and all_contacts:
        added = merge_into_db(db, all_contacts, f"websearch:{company}")
        save_db(db)
        print(f"  [база] Добавлено новых: {added}")

    return all_contacts


def main() -> None:
    valid_cats = list(ROLE_CATALOG.keys())
    parser = argparse.ArgumentParser(
        description="Поиск ЛПР компании",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"Доступные категории: {', '.join(valid_cats)}, all\n"
               f"По умолчанию: {', '.join(DEFAULT_CATEGORIES)}",
    )
    parser.add_argument("company", help="Название компании")
    parser.add_argument("--save", action="store_true", help="Сохранить результаты в contacts_db.json")
    parser.add_argument("--no-db", action="store_true", help="Не проверять локальную базу")
    parser.add_argument(
        "--category", "-c",
        nargs="+",
        default=None,
        metavar="CAT",
        help="Категории ролей для поиска (можно несколько через пробел или 'all')",
    )
    args = parser.parse_args()

    # Поддержка запятой: --category ecom,tech → ['ecom', 'tech']
    raw_cats = []
    if args.category:
        for c in args.category:
            raw_cats.extend(c.split(","))

    contacts = search_company(
        company=args.company,
        use_db=not args.no_db,
        save=args.save,
        categories=raw_cats or None,
    )
    print_card(args.company, contacts)


if __name__ == "__main__":
    main()
