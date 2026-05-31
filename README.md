# ru-leads-skill

Находит ЛПР (директора по ecom / маркетингу / digital) в российских компаниях и готовит персонализированный outreach.

## Установка

```bash
cd /home/makar/ru-leads-skill
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

---

## Настройка ключей (.env)

Скопируй шаблон и заполни:

```bash
cp .env.example .env
```

Открой `.env` и вставь значения:

```
ANTHROPIC_API_KEY=sk-ant-...
TG_API_ID=12345678
TG_API_HASH=abcdef1234567890abcdef1234567890
```

### Где взять ANTHROPIC_API_KEY

1. Зайди на [console.anthropic.com](https://console.anthropic.com)
2. Слева: **API Keys** → **Create Key**
3. Скопируй ключ — он показывается **один раз**, сохрани сразу
4. Ключ начинается с `sk-ant-api03-...`

> Без этого ключа не работают `/find-leads`, `/batch-leads`, `/outreach`.  
> `/scan-channel` без него тоже не работает (Claude извлекает контакты из постов).

### Где взять TG_API_ID и TG_API_HASH

Нужны только для `/scan-channel` (чтение Telegram-каналов). Получить бесплатно:

1. Открой [my.telegram.org](https://my.telegram.org) в браузере
2. Войди с номером телефона от Telegram-аккаунта
3. Раздел **API development tools** → **Create new application**
4. Заполни любые данные (название приложения, платформа — не важно)
5. Скопируй **App api_id** (число) и **App api_hash** (строка)

> При первом запуске `/scan-channel` Telethon попросит авторизоваться — ввести номер и код из Telegram. Сессия сохраняется в файл `ru_leads_session.session` и больше не запрашивается.

---

## Скиллы

### `/scan-channel <канал>` — прочитать Telegram-канал

Читает посты канала, извлекает контакты и сохраняет в `contacts_db.json`.

```bash
# Один канал
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/tg_channels.py ecrcommunity

# С лимитом постов (по умолчанию 500)
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/tg_channels.py ecrcommunity --limit 1000

# Ручной экспорт (если не хочешь давать API-ключи TG)
# В Telegram Desktop: Настройки → Продвинутые → Экспорт данных → JSON
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/tg_channels.py --json /path/to/result.json

# Два основных канала сразу
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/tg_channels.py ecrcommunity
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/tg_channels.py FMCGvacancy
```

**Рекомендуемый порядок**: сначала запусти `ecrcommunity` — он даёт лучшие контакты. `FMCGvacancy` — HR-контакты, полезны как точка входа.

**Требует**: `ANTHROPIC_API_KEY` + `TG_API_ID` + `TG_API_HASH` (или `--json` без TG-ключей)

---

### `/find-leads <компания>` — найти ЛПР компании

Сначала проверяет `contacts_db.json`, затем ищет в интернете (vc.ru, adindex.ru, sostav.ru, retail.ru, LinkedIn и др.).

```bash
# Базовый поиск (ecom + коммерческий + маркетинг + digital)
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта"

# Сохранить в базу
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта" --save

# Только интернет, игнорировать базу
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта" --no-db

# Искать технических директоров
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта" --category tech

# Несколько категорий (через пробел или запятую)
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта" --category ecom tech
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта" --category ecom,tech

# Все категории
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/search.py "Рога и копыта" --category all

# Показать карточку (после поиска с --save)
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/report.py "Рога и копыта"

# Карточка + экспорт в CSV
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/report.py "Рога и копыта" --csv
```

**Категории ролей:**

| Ключ | Роли |
|------|------|
| `ecom` | Директор по электронной коммерции, Head of Ecommerce *(по умолчанию)* |
| `commercial` | Коммерческий директор, CCO *(по умолчанию)* |
| `marketing` | Директор по маркетингу, CMO *(по умолчанию)* |
| `digital` | Диджитал директор, Head of Digital *(по умолчанию)* |
| `tech` | Технический директор, CTO, VP Engineering |
| `product` | Директор по продукту, CPO |
| `hr` | Директор по персоналу, CHRO |
| `ceo` | Генеральный директор, CEO |
| `all` | Все категории сразу |

**Полный цикл для одной компании:**

```bash
cd /home/makar/ru-leads-skill
.venv/bin/python scripts/search.py "Лента" --save
.venv/bin/python scripts/report.py "Лента"
```

**Требует**: `ANTHROPIC_API_KEY`

---

### `/batch-leads <файл.csv>` — пакетный поиск по списку

Обрабатывает список компаний и записывает всё в `leads_output.csv`.

**Формат входного CSV** — просто список компаний:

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

```bash
# Базовый запуск
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv

# Указать выходной файл
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv --output my_leads.csv

# Пауза между запросами 2 сек (если DuckDuckGo блокирует)
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv --delay 2.0

# Только интернет, без проверки базы
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv --no-db

# Искать технических директоров
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv --category tech

# Несколько категорий
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv --category ecom tech ceo

# Все категории
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/batch_leads.py companies.csv --category all
```

**Выходной CSV** — колонки:

```
Компания | ФИО | Роль | Достоверность | Telegram | Email | Телефон | LinkedIn | URL источника | Источник | Дата поста
```

Кодировка: UTF-8 с BOM — открывается в Excel без кракозябр.

**Советы:**
- Начни с 5–10 компаний, проверь качество
- Если много "No results" — добавь `--delay 2.0`
- Если компания не нашлась — попробуй официальное юрлицо или английский вариант

**Требует**: `ANTHROPIC_API_KEY`

---

### `/outreach <компания> <имя>` — сгенерировать outreach

Пишет холодное письмо и TG-сообщение с follow-up'ами на основе роли и компании контакта.

```bash
# По имени из базы (оба канала)
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/outreach.py "Рога и копыта" "Афонцева Анастасия"

# Только email
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/outreach.py "Рога и копыта" "Афонцева" --channel email

# Только Telegram
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/outreach.py "Рога и копыта" "Афонцева" --channel tg

# Для всех лидов компании из базы
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/outreach.py "Рога и копыта" --all

# Своё описание услуги
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/outreach.py "Рога и копыта" "Афонцева" --service "SaaS-платформа для автоматизации закупок"

# Сохранить в файл
cd /home/makar/ru-leads-skill && .venv/bin/python scripts/outreach.py "Рога и копыта" "Афонцева" > outreach_roga.txt
```

> Если контакт не найден в базе — скрипт создаёт минимальную карточку из аргументов и всё равно генерирует текст.

> Дефолтное описание услуги — Retail Media платформа OKKAM. Поменяй переменную `DEFAULT_SERVICE` в `scripts/outreach.py` под свой продукт.

**Требует**: `ANTHROPIC_API_KEY`

---

## Типичный рабочий флоу

```
# 1. Один раз: заполнить базу из TG-каналов
/scan-channel ecrcommunity
/scan-channel FMCGvacancy

# 2. Разовый поиск
/find-leads Лента --save

# 3. Пакетный поиск по списку
/batch-leads companies.csv          →  leads_output.csv

# 4. Outreach для найденных контактов
/outreach Лента --all
```

---

## Структура проекта

```
ru-leads-skill/
├── .env                  ← ключи (создать из .env.example)
├── .env.example          ← шаблон
├── channels.yml          ← список TG-каналов
├── contacts_db.json      ← локальная база контактов (создаётся автоматически)
├── leads_output.csv      ← результат batch-leads
├── requirements.txt
├── scripts/
│   ├── search.py         ← поиск в интернете
│   ├── tg_channels.py    ← чтение Telegram-каналов
│   ├── report.py         ← карточка + CSV
│   ├── batch_leads.py    ← пакетный режим
│   └── outreach.py       ← генерация сообщений
└── skills/
    ├── scan-channel/SKILL.md
    ├── find-leads/SKILL.md
    ├── batch-leads/SKILL.md
    └── outreach/SKILL.md
```
