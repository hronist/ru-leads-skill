# /scan-channel

Читает посты Telegram-канала и извлекает контакты ЛПР в ecom/marketing/digital.
Результат сохраняется в `contacts_db.json` — база для `/find-leads` и `/batch-leads`.

## Использование

```
/scan-channel ecrcommunity
/scan-channel ecrcommunity --limit 200
/scan-channel                          # все каналы из channels.yml
```

## Что делает

1. Подключается к Telegram через Telethon (api_id/api_hash из .env)
2. Читает посты канала (по умолчанию последние 500)
3. Текстовые посты → Claude Haiku извлекает ФИО, роль, компанию, Telegram, email
4. Картинки (визитки, слайды) → Claude Vision читает текст и извлекает то же самое
5. Новые контакты дописываются в `contacts_db.json` без дублей

## Перед первым запуском

Убедись что в `.env` заданы:
- `TG_API_ID` и `TG_API_HASH` — получить на https://my.telegram.org
- `ANTHROPIC_API_KEY`

При первом запуске Telegram попросит войти в аккаунт (номер телефона + код).
Сессия сохраняется в `ru_leads_session.session` — повторный вход не нужен.

## Инструкция для Claude

Когда пользователь вызывает `/scan-channel`:

1. Извлеки имя канала из аргументов (если нет — используй channels.yml)
2. Проверь что `.env` существует и содержит нужные ключи
3. Запусти команду:
   ```bash
   cd /home/makar/ru-leads-skill && python scripts/tg_channels.py <channel> --limit <limit>
   ```
4. Выведи итог: сколько постов обработано, сколько контактов найдено и добавлено
5. Если Telegram просит авторизацию — сообщи пользователю что нужно войти интерактивно:
   ```bash
   cd /home/makar/ru-leads-skill && python scripts/tg_channels.py <channel>
   ```
   (запустить в терминале вручную первый раз)
