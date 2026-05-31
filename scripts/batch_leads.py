#!/usr/bin/env python3
"""
Пакетный поиск ЛПР по списку компаний из CSV.

Формат входного CSV (первая строка — заголовок или просто компании):
  Лента
  ВкусВилл
  Магнит
  X5 Retail Group

Или с заголовком:
  company
  Лента
  ВкусВилл

Использование:
  python scripts/batch_leads.py companies.csv
  python scripts/batch_leads.py companies.csv --output my_leads.csv
  python scripts/batch_leads.py companies.csv --delay 2.0   # пауза между компаниями
  python scripts/batch_leads.py companies.csv --no-db       # только интернет
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent.parent
DB_PATH = ROOT / "contacts_db.json"
DEFAULT_OUTPUT = ROOT / "leads_output.csv"


def load_companies(csv_path: Path) -> list[str]:
    """Читает список компаний из CSV. Поддерживает файлы с заголовком и без."""
    text = csv_path.read_text(encoding="utf-8-sig").strip()
    if not text:
        return []

    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return []

    # Определяем есть ли заголовок — пробуем первую строку как CSV
    reader = csv.DictReader(lines[0:1] + lines)
    first_lower = lines[0].lower().strip()

    # Если первая строка — явный заголовок ("company", "компания", "название")
    if first_lower in ("company", "компания", "название", "name"):
        companies = [row.get(lines[0], "").strip() for row in csv.DictReader(lines)]
    else:
        # Просто список — каждая строка это компания
        companies = [l.split(",")[0].strip().strip('"') for l in lines]

    return [c for c in companies if c]


def save_db(db: dict) -> None:
    from datetime import datetime
    db["last_updated"] = datetime.now().isoformat()
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def load_db() -> dict:
    if DB_PATH.exists():
        return json.loads(DB_PATH.read_text(encoding="utf-8"))
    return {"contacts": [], "channels_scanned": [], "last_updated": None}


def write_csv_header(output: Path) -> None:
    from scripts.report import FIELD_LABELS, CSV_FIELDS
    with output.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(FIELD_LABELS.values()))
        writer.writeheader()


def append_to_csv(contacts: list[dict], output: Path) -> None:
    from scripts.report import export_csv
    export_csv(contacts, path=output, append=True)


def print_progress(i: int, total: int, company: str, found: int) -> None:
    pct = int(i / total * 100)
    bar = "█" * (pct // 5) + "░" * (20 - pct // 5)
    status = f"+{found}" if found else "—"
    print(f"  [{bar}] {pct:3d}%  {company[:30]:<30}  {status}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Пакетный поиск ЛПР по списку компаний")
    parser.add_argument("input", help="CSV-файл со списком компаний")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="Выходной CSV (default: leads_output.csv)")
    parser.add_argument("--delay", type=float, default=1.5, help="Пауза между компаниями в секундах (default: 1.5)")
    parser.add_argument("--no-db", action="store_true", help="Не проверять локальную базу")
    parser.add_argument(
        "--category", "-c",
        nargs="+",
        default=None,
        metavar="CAT",
        help="Категории ролей: ecom commercial marketing digital tech product hr ceo all (можно несколько)",
    )
    args = parser.parse_args()

    # Поддержка запятой: --category ecom,tech → ['ecom', 'tech']
    raw_cats: list[str] = []
    if args.category:
        for c in args.category:
            raw_cats.extend(c.split(","))

    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        print(f"Ошибка: файл не найден — {input_path}")
        sys.exit(1)

    companies = load_companies(input_path)
    if not companies:
        print("Список компаний пуст.")
        sys.exit(1)

    print(f"\nПакетный поиск: {len(companies)} компаний")
    print(f"Выходной файл: {output_path}")
    print(f"Пауза между запросами: {args.delay}с\n")

    # Импортируем здесь чтобы не грузить при --help
    from scripts.search import search_company
    from scripts.report import print_card

    db = load_db()
    write_csv_header(output_path)

    total_contacts = 0
    summary_rows: list[tuple[str, int, int, int]] = []  # company, total, with_tg, with_email

    for i, company in enumerate(companies, 1):
        print(f"\n[{i}/{len(companies)}] {company}")

        try:
            contacts = search_company(
                company=company,
                use_db=not args.no_db,
                save=True,
                categories=raw_cats or None,
            )
        except Exception as e:
            print(f"  [error] {e}")
            contacts = []

        if contacts:
            append_to_csv(contacts, output_path)

        with_tg = sum(1 for c in contacts if c.get("telegram"))
        with_email = sum(1 for c in contacts if c.get("email"))
        total_contacts += len(contacts)
        summary_rows.append((company, len(contacts), with_tg, with_email))

        print_progress(i, len(companies), company, len(contacts))

        if i < len(companies):
            time.sleep(args.delay)

    # Итоговая сводка
    print(f"\n{'═' * 54}")
    print(f"  ИТОГ ПАКЕТНОГО ПОИСКА")
    print(f"{'═' * 54}")
    print(f"  {'Компания':<28} {'Лидов':>6} {'TG':>4} {'Email':>6}")
    print(f"  {'─' * 50}")
    for company, total, tg, email in summary_rows:
        marker = "  " if total == 0 else "✓ "
        print(f"  {marker}{company[:26]:<26} {total:>6} {tg:>4} {email:>6}")
    print(f"  {'─' * 50}")
    print(f"  {'ИТОГО':<28} {total_contacts:>6}")
    print(f"{'═' * 54}")
    print(f"\n  Файл: {output_path}")
    print(f"  Строк: {total_contacts}\n")


if __name__ == "__main__":
    main()
