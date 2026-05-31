# /batch-leads

Пакетный поиск ЛПР по списку компаний из CSV.
Для каждой компании ищет в базе и в интернете, результат пишет в `leads_output.csv`.

## Использование

```
/batch-leads companies.csv
/batch-leads companies.csv --output my_leads.csv
/batch-leads companies.csv --delay 2.0              # пауза между компаниями
/batch-leads companies.csv --no-db                  # только интернет
/batch-leads companies.csv --category tech          # только тех-директора
/batch-leads companies.csv --category ecom tech     # ecom + тех-директора
/batch-leads companies.csv --category all           # все категории ролей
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

## Формат входного CSV

Просто список компаний, по одной в строке:
```
Лента
ВкусВилл
Магнит
Рога и копыта
X5 Retail Group
```

Или с заголовком:
```
company
Лента
ВкусВилл
```

## Что делает

1. Читает список компаний из CSV
2. Для каждой: проверяет `contacts_db.json` → ищет в интернете (vc.ru, adindex.ru, sostav.ru, retail.ru, e-pepper.ru, linkedin.com)
3. Показывает прогресс-бар в терминале
4. Все найденные контакты пишет в `leads_output.csv`
5. В конце — сводная таблица: компания / лидов / с TG / с email

## Выходной CSV — колонки

```
Компания | ФИО | Роль | Достоверность | Telegram | Email | Телефон | LinkedIn | URL источника | Источник | Дата поста
```

Кодировка: UTF-8 с BOM — открывается в Excel без кракозябр.

## Инструкция для Claude

Когда пользователь вызывает `/batch-leads <файл>`:

1. Проверь что файл существует. Если нет — попроси передать правильный путь.

2. Проверь `.env` на наличие `ANTHROPIC_API_KEY`.

3. Запусти:
   ```bash
   cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py <файл> [--output <путь>] [--delay <сек>] [--no-db] [--category cat1 cat2]
   ```

4. После завершения сообщи:
   - Сколько компаний обработано
   - Сколько контактов найдено всего
   - Путь к выходному файлу
   - Какие компании дали 0 результатов (если есть)

5. Предложи открыть карточку конкретной компании:
   ```bash
   cd /home/makar/ru-leads-skill && .venv/bin/python scripts/report.py "<компания>"
   ```

## Советы по использованию

- Начни с малого: 5-10 компаний, проверь качество, потом масштабируй
- `--delay 2.0` если DuckDuckGo начинает блокировать (признак: много "No results")
- Если компания не нашлась — попробуй официальное юридическое название или английский вариант
- После `/batch-leads` запусти `/scan-channel ecrcommunity` — база пополнится TG-контактами
