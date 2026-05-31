# RU Leads Skill — План разработки

## Цель

По названию компании найти конкретных людей в ecom/маркетинг/digital-ролях,
достать их ФИО, email и Telegram для холодного outreach.

## Целевые роли (ЛПР)

- Директор по электронной коммерции / Head of Ecommerce
- Коммерческий директор
- Директор по маркетингу
- Диджитал директор / Head of Digital

ЕГРЮЛ для этих ролей **не подходит** — там только генеральный директор.
Ищем через открытый интернет, LinkedIn, отраслевые медиа и конференции.

---

## Скиллы (slash-команды)

| Команда | Что делает |
|---------|-----------|
| `/scan-channel <канал>` | Один раз читает TG-канал → пополняет `contacts_db.json` |
| `/find-leads <компания>` | Разовый поиск ЛПР: база → WebSearch → карточка |
| `/batch-leads <файл.csv>` | Пакетный поиск → `leads_output.csv` |
| `/outreach <компания> <имя>` | Персонализированное письмо / Telegram-сообщение |

## Флоу использования

```
Подготовка (один раз):
  /scan-channel ecrcommunity   →  contacts_db.json
  /scan-channel FMCGvacancy    →  contacts_db.json (дополняется)

Разовый поиск:
  /find-leads Лента  →  карточка лида в терминале

Пакетный поиск:
  companies.csv  →  /batch-leads companies.csv  →  leads_output.csv

Таблица leads_output.csv:
  компания | роль | ФИО | email | telegram | источник | достоверность
```

---

## Архитектура

```
/ru-leads-skill
├── PLAN.md
├── SKILL.md
├── skills/
│   ├── find-leads/SKILL.md
│   ├── outreach/SKILL.md
│   ├── call-prep/SKILL.md
│   └── batch-leads/SKILL.md
├── scripts/
│   ├── search.py        ← поиск людей по роли + компании (WebSearch)
│   ├── tg_channels.py   ← чтение Telegram-каналов через Telethon + парсинг JSON
│   ├── enrich.py        ← обогащение: email pattern, Telegram, соцсети
│   ├── company.py       ← базовая инфо о компании (сайт, домен, размер)
│   ├── outreach.py      ← генерация сообщений
│   └── report.py        ← итоговая карточка
├── channels.yml         ← список каналов для мониторинга
├── requirements.txt
└── .env.example
```

---

## Источники данных

### Приоритет 1 — Поиск людей по роли

| Источник | Метод | Что даёт |
|----------|-------|----------|
| Google/Yandex | WebSearch `"директор по электронной коммерции" "Компания X"` | ФИО, иногда email |
| LinkedIn | WebSearch `site:linkedin.com "head of ecommerce" "Company X"` | ФИО, должность, фото |
| vc.ru / retail.ru / e-pepper.ru | WebSearch по компании | Интервью с упоминанием имени и роли |
| **adindex.ru** | WebSearch `site:adindex.ru "Компания X"` | Интервью с маркетинг/digital директорами, рейтинги |
| **sostav.ru** | WebSearch `site:sostav.ru "Компания X"` | Статьи, колонки, интервью с директорами по маркетингу |
| Rusbase | WebSearch | Статьи, профили |
| Конференции (Ecom Expo, RACE, Retail Week) | WebSearch `"Company X" спикер ecommerce` | ФИО + должность из программы |
| Сайт компании `/team`, `/about`, `/contacts` | Scrape | ФИО + иногда email напрямую |

### Приоритет 2 — Email

| Метод | Как работает |
|-------|-------------|
| Pattern guess | Знаем домен + ФИО → пробуем `i.ivanov@`, `ivan.ivanov@`, `ivanov.i@`, `ivanov@` |
| Сайт компании | Парсим страницы контактов — email иногда лежит открыто |
| Google | `"@romashka.ru" ecommerce` |
| HH.ru вакансии | Email в тексте вакансии (редко, но бывает) |

### Приоритет 3 — Telegram-каналы (основной источник)

**Способ A — Автоматический (Telethon, рекомендуется):**

Telethon читает публичные каналы через официальный Telegram API.
Нужен api_id + api_hash — бесплатно на my.telegram.org.

```python
# scripts/tg_channels.py
from telethon.sync import TelegramClient

CHANNELS = [
    "ecrcommunity",    # ecom-сообщество, посты с представлениями и контактами
    "FMCGvacancy",     # HR-контакты как точка входа
    # + любые другие каналы в нише
]
```

Что извлекаем из каждого поста:
- Текст → ФИО, должность, компания, @username, email, телефон
- Картинки → передаём в Claude Vision → извлекаем текст с визиток / слайдов

**Способ B — Ручной экспорт (fallback):**

Telegram Desktop → Экспорт → JSON.
Скилл принимает путь к файлу и парсит его так же, как посты из Telethon.
Удобно для закрытых каналов куда уже вступили вручную.

**Приоритетные каналы:**

| Канал | Тип контента | Ценность |
|-------|-------------|----------|
| t.me/ecrcommunity | Представления, анонсы спикеров, вакансии | Высокая — ФИО + роль + @username |
| t.me/FMCGvacancy | Вакансии с HR-контактами | Средняя — точка входа в компанию |

Дополнительные каналы для добавления вручную в конфиг (retail, ecom, marketing ниши).

**Личный Telegram через другие источники:**
- Google: `"Иван Иванов" site:t.me` / `t.me/username`
- vc.ru / adindex.ru / sostav.ru профиль автора → ссылка на канал

---

## Блоки разработки

### Блок 1 — Базовая информация о компании
**Файл:** `scripts/company.py`

- Принимает: название компании
- Находит: официальный сайт, домен, размер (приблизительно), отрасль
- Источники: 2GIS API, Google, rusprofile (оборот/размер)
- Возвращает:
  ```json
  {
    "name": "Лента",
    "website": "lenta.com",
    "domain": "lenta.com",
    "industry": "retail / ecommerce",
    "size": "крупная (10 000+)",
    "inn": "7816129341"
  }
  ```

### Блок 2 — Поиск людей по ролям
**Файл:** `scripts/search.py`

Для каждой целевой роли выполняет серию WebSearch запросов:

```python
ROLES = [
    "директор по электронной коммерции",
    "head of ecommerce",
    "коммерческий директор",
    "директор по маркетингу",
    "диджитал директор",
    "head of digital",
]

# Запросы на каждую роль:
queries = [
    f'"{company}" "{role}"',
    f'site:linkedin.com "{company}" "{role}"',
    f'site:vc.ru "{company}" {role}',
    f'site:adindex.ru "{company}" {role}',
    f'site:sostav.ru "{company}" {role}',
    f'site:retail.ru "{company}" {role}',
    f'site:e-pepper.ru "{company}" {role}',
    f'"{company}" {role} интервью',
    f'"{company}" спикер {role} конференция',
]
```

Claude извлекает из результатов: ФИО, роль, источник, ссылку.

### Блок 3 — Обогащение контактов
**Файл:** `scripts/enrich.py`

**Email:**
```python
# По каждому найденному человеку:
# 1. Парсим сайт компании на наличие email этого человека
# 2. Пробуем паттерны:
patterns = [
    "{first[0]}.{last}@{domain}",   # i.ivanov@
    "{first}.{last}@{domain}",       # ivan.ivanov@
    "{last}.{first[0]}@{domain}",    # ivanov.i@
    "{last}@{domain}",               # ivanov@
    "{first}@{domain}",              # ivan@
]
# 3. Google: "@{domain}" + имя
```

**Telegram:**
```python
queries = [
    f'"{name}" telegram t.me',
    f'"{name}" site:vc.ru telegram',
    f'site:t.me "{name}"',
    f'site:tgstat.ru "{name}"',           # личный канал
    f'site:adindex.ru "{name}" telegram',
    f'site:sostav.ru "{name}" telegram',
]

# Отдельно: найти корпоративный канал компании
tgstat_queries = [
    f'site:tgstat.ru "{company}"',        # официальный канал → контакт в описании
]
# Извлекаем @username если найден
```

**ВКонтакте / LinkedIn:**
```python
queries = [
    f'site:linkedin.com/in "{name}" "{company}"',
    f'site:vk.com "{name}" {company}',
]
```

### Блок 4 — Итоговая карточка
**Файл:** `scripts/report.py`

```
═══════════════════════════════════════════════
 ЛИДЫ — Лента
═══════════════════════════════════════════════
Сайт: lenta.com  |  Отрасль: retail/ecommerce

1. Иванова Анна Сергеевна
   Роль:     Директор по электронной коммерции
   Email:    a.ivanova@lenta.com (паттерн, не верифицирован)
   Telegram: @anna_ivanova (найден на vc.ru)
   LinkedIn: linkedin.com/in/anna-ivanova
   Источник: интервью retail.ru 2025-11, LinkedIn

2. Петров Дмитрий Викторович
   Роль:     Head of Digital
   Email:    не найден
   Telegram: не найден
   LinkedIn: linkedin.com/in/dmitry-petrov
   Источник: программа Ecom Expo 2025

Не найдены роли: коммерческий директор
═══════════════════════════════════════════════
```

### Блок 5 — Outreach-генерация
**Файл:** `scripts/outreach.py`

На основе карточки Claude пишет:
- Короткое холодное письмо (5-7 строк, с персонализацией по роли)
- Telegram-сообщение (3-4 строки)
- Follow-up через 3 дня

### Блок 6 — SKILL.md манифесты

Каждый скилл — отдельный SKILL.md с инструкцией для Claude.

---

## Порядок реализации

| # | Задача | Оценка |
|---|--------|--------|
| 1 | `tg_channels.py` — Telethon: читать посты, извлекать контакты из текста | 3ч |
| 2 | `tg_channels.py` — Claude Vision: извлекать текст с картинок в постах | 2ч |
| 3 | `tg_channels.py` — парсер ручного JSON-экспорта (fallback) | 1ч |
| 4 | `company.py` — домен, размер, отрасль | 1ч |
| 5 | `search.py` — WebSearch по ролям + отраслевые медиа | 4ч |
| 6 | `enrich.py` — email pattern + Google | 3ч |
| 7 | `enrich.py` — парсинг сайта компании | 2ч |
| 8 | `report.py` — сводная карточка (TG-каналы + WebSearch) | 1ч |
| 9 | `outreach.py` — письмо + Telegram + follow-up | 2ч |
| 10 | `batch-leads` — пакетный CSV режим | 2ч |
| 11 | `channels.yml` — конфиг каналов + SKILL.md манифесты | 1ч |
| 12 | Тесты на 10 реальных компаниях | 2ч |

**Итого: ~24 часа**

---

## Ограничения

| Риск | Митигация |
|------|-----------|
| LinkedIn без авторизации даёт мало | Поиск через Google `site:linkedin.com` — достаточно для ФИО |
| Email не верифицирован | Явно помечать статус: `(паттерн)` / `(найден на сайте)` / `(из интервью)` |
| Telegram найти сложно | Это best-effort, часто будет пусто — честно показываем |
| Человек сменил работу | Указываем дату источника, чтобы видеть актуальность |
| Блокировка scraping | User-Agent rotation + задержки |

---

## Следующий шаг

Реализация шага 2 — `scripts/search.py` (поиск людей по ролям через WebSearch).
