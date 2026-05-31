# /find-leads

Ищет ЛПР компании в ecom/marketing/digital-ролях.
Сначала проверяет локальную базу (`contacts_db.json`), затем ищет в интернете.
Выводит карточку с ФИО, Telegram, email и источниками.

## Использование

```
/find-leads Лента
/find-leads "ВкусВилл"
/find-leads Магнит --save                    # сохранить новые контакты в базу
/find-leads Магнит --no-db                   # только интернет, игнорировать базу
/find-leads Магнит --csv                     # карточка + экспорт строк в leads_output.csv
/find-leads Магнит --category tech           # только тех-директора
/find-leads Магнит --category ecom tech      # ecom + тех-директора
/find-leads Магнит --category all            # все категории
```

## Категории ролей (`--category`)

| Ключ | Роли |
|------|------|
| `ecom` | Директор по электронной коммерции, Head of Ecommerce (по умолчанию) |
| `commercial` | Коммерческий директор, CCO (по умолчанию) |
| `marketing` | Директор по маркетингу, CMO (по умолчанию) |
| `digital` | Диджитал директор, Head of Digital (по умолчанию) |
| `tech` | Технический директор, CTO, VP Engineering |
| `product` | Директор по продукту, CPO |
| `hr` | Директор по персоналу, CHRO |
| `ceo` | Генеральный директор, CEO |
| `all` | Все категории сразу |

По умолчанию ищет: `ecom commercial marketing digital`.

Источники: contacts_db.json → vc.ru → adindex.ru → sostav.ru → retail.ru →
           e-pepper.ru → rusbase.com → linkedin.com → общий поиск → конференции

## Инструкция для Claude

Когда пользователь вызывает `/find-leads <компания>`:

1. Разбери аргументы:
   - `company` — название компании (обязательный)
   - `--save` — сохранить результаты в contacts_db.json
   - `--no-db` — не проверять локальную базу
   - `--csv` — экспорт в leads_output.csv

2. Запусти поиск:
   ```bash
   cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "<company>" [--save] [--no-db] [--category cat1 cat2]
   ```

3. Сформируй карточку:
   ```bash
   cd /home/makar/ru-leads-skill && .venv/bin/python scripts/report.py "<company>" [--csv]
   ```
   Если contacts_db.json не содержит результатов для компании — используй
   вывод search.py напрямую (передай контакты через временный JSON).

4. Выведи карточку пользователю.

## Пример вывода

```
══════════════════════════════════════════════════════
  ЛИДЫ — ВкусВилл
══════════════════════════════════════════════════════

  1. Иванова Анна  ★★★
     Роль:     Директор по электронной коммерции
     Telegram: @anna_ivanova
     Email:    a.ivanova@vkusvill.ru  (паттерн)
     Источник: vc.ru/... · 2025-11-15

  2. Петров Дмитрий  ★★☆
     Роль:     Head of Digital
     LinkedIn: linkedin.com/in/dmitry-petrov
     Источник: adindex.ru/... · 2025-09-03

──────────────────────────────────────────────────────
  Итого: 2 контакта  │  ★★★ 1  ★★☆ 1  ★☆☆ 0
  Telegram: 1  │  Email: 1
══════════════════════════════════════════════════════
```

## Если ничего не найдено

Сообщи пользователю что контакты не найдены и предложи:
1. Проверить название компании (юридическое vs. торговое)
2. Запустить `/scan-channel ecrcommunity` если ещё не делали — база может быть пуста
3. Попробовать английское название компании
