# Приём заявок в магазин (асинхронная версия)

Сервис принимает заявки от пользователей: хранит их в PostgreSQL, кэширует чтение в Redis и отправляет уведомления о новых заявках через RabbitMQ: событие сначала пишется в таблицу `outbox`, отдельный сервис relay публикует его в брокер, а worker записывает уведомление в БД. API написан на FastAPI, всё запускается через Docker Compose.

Сервис полностью асинхронный: ручки API, работа с БД, Redis и RabbitMQ, relay, worker и тесты написаны на `async`/`await`.

## Технологии

FastAPI, PostgreSQL (asyncpg), SQLAlchemy (async), Alembic, Redis (redis.asyncio), RabbitMQ (aio-pika), Docker Compose, pytest (pytest-asyncio, httpx.AsyncClient).

Миграции Alembic работают синхронно через драйвер psycopg (сервисы `migrate` и `test-migrate`), всё остальное ходит в БД через asyncpg.

## Что умеет

1. Регистрация, аутентификация и авторизация пользователей
2. Создание заявок пользователей
3. Просмотр заявок
4. Смена статуса заявки
5. Запись заявок в базу данных
6. Отправка уведомлений через брокера (через таблицу `outbox`, без потери при недоступном брокере)
7. Заявка кэшируется при чтении по id в Redis на 60 секунд

## Схема работы

1. Пользователь регистрируется и входит в аккаунт
2. Создаёт новую заявку
3. Заявка и событие о ней записываются в БД одной транзакцией: заявка в таблицу `applications`, событие в таблицу `outbox`
4. Сервис relay раз в секунду берёт из `outbox` строки с пустым `sent_at` и публикует их в очередь брокера (RabbitMQ) с `message_id` из строки
5. Брокер передаёт сообщение worker
6. Worker записывает сообщение в таблицу `notifications`

```
Клиент ──► API (FastAPI) ──► PostgreSQL (пользователи, заявки, outbox, notifications)
                 ▲                    │
     Redis ──────┘                    ▼
 (кэш заявки по id, 60 с)   relay (раз в секунду читает outbox)
                                      │
              ┌───────────────────────┘
              ▼
        RabbitMQ (очередь applications)
              │
              ▼
           worker ──► PostgreSQL (таблица notifications)
              │
              └─────► очередь applications.dead (сообщения, которые не удалось обработать)
```

## Структура проекта

```
app/                      код сервиса
├── main.py               приложение FastAPI, обработчик ошибок БД (503)
├── config.py             настройки из переменных окружения
├── database.py           асинхронное подключение к БД и сессии (asyncpg)
├── model.py              таблицы (SQLAlchemy)
├── schemas.py            схемы запросов и ответов (Pydantic)
├── cache.py              клиент redis.asyncio и ключи кэша
├── dependencies.py       проверка токена (get_current_user)
├── routers/              ручки API: applications.py, auth.py
├── services/             запись уведомления в БД (notification_service.py)
└── messaging/            RabbitMQ на aio-pika: producer.py (отправка), relay.py (outbox → брокер), consumer.py (worker)
migrations/               миграции Alembic
tests/                    тесты pytest (асинхронные)
docs/                     сценарии API-тестов (api_test_cases.md)
static/, templates/       главная страница
compose.yaml              запуск сервиса в Docker
compose.test.yaml         БД и Redis для тестов в Docker
Dockerfile                образ приложения
```

Контейнер `worker` в `compose.yaml` запускает `app/messaging/consumer.py` командой `python -m app.messaging.consumer`, контейнер `relay` запускает `app/messaging/relay.py` командой `python -m app.messaging.relay`.

## Что установить

1. Docker Desktop. Перед запуском он должен быть открыт и полностью загружен.
2. Git (нужен, чтобы скачать проект).
3. uv (нужен только для тестов; он при необходимости сам скачает Python 3.14).

## Как запустить

1. Скачать проект и перейти в его папку:

   ```
   git clone https://github.com/maks-ang/first-async-project
   cd first-async-project
   ```

2. Создать файл `.env` из шаблона:

   ```
   cp .env.example .env
   ```

   Открыть `.env` и после `TOKEN_KEY=` записать любую длинную случайную строку (секретный ключ для токенов). Например, её можно получить командой `openssl rand -hex 32`. Без этого ключа сервис не запустится.

3. Собрать образы и запустить контейнеры (`-d` запускает их в фоне, `--build` собирает образы; первая сборка занимает несколько минут):

   ```
   docker compose up -d --build
   ```

   Порядок запуска задан в `compose.yaml`: сначала `database`, затем `migrate` создаёт таблицы; `application` ждёт `migrate` и `cache`; `worker` и `relay` ждут `migrate` и готовности брокера (у `broker` есть healthcheck, поэтому они не стартуют раньше, чем RabbitMQ начнёт принимать подключения).

4. Проверить статусы контейнеров:

   ```
   docker compose ps -a
   ```

   Ожидаемый результат:
   - `database`, `cache` и `broker`: `Up` и `(healthy)`;
   - `application`, `worker`, `relay`: `Up`;
   - `migrate`: `Exited (0)`. Это успех: он один раз создаёт таблицы в БД и завершается.

## Адреса сервисов

| Сервис | Адрес | Логин и пароль |
| --- | --- | --- |
| API (Swagger) | http://localhost:8080/docs | |
| RabbitMQ (интерфейс) | http://localhost:15672 | `guest` / `guest` |
| PostgreSQL | `localhost:5434`, база `first_async_project` | `postgres` / `postgres` |
| Redis | `localhost:6380` | |

## Проверка работы

1. Открыть http://localhost:8080/docs
2. Зарегистрировать нового пользователя: `POST /auth/register` (пароль от 8 до 20 символов)
3. Войти в аккаунт: `POST /auth/login`. Из ответа взять значение `access_token`
4. Справа сверху нажать на **Authorize**, вставить туда токен (без слова Bearer) и выполнить авторизацию. Токен действует 30 минут
5. Создать новую заявку: `POST /applications` (обязательны `customer_name`, `phone`, `order_details`, `email` можно не указывать). Запомнить её `id`
6. Получить заявку по `id`: `GET /applications/{id}` (в первый раз она берётся из БД, во второй раз из кэша, поэтому отдаётся быстрее)
7. Проверить, что уведомление записалось в БД (через несколько секунд после создания заявки):

   ```
   docker compose exec database psql -U postgres -d first_async_project -c "SELECT id, application_id, text FROM notifications ORDER BY id DESC LIMIT 3;"
   ```

   Ожидаемый результат: строка `Заявка N создана`, где N это `id` созданной заявки.
8. Если что-то не работает, смотреть логи: `docker compose logs application`, `docker compose logs relay` и `docker compose logs worker`

## Как работают уведомления

### Outbox

При создании заявки (`POST /applications`) в той же транзакции в таблицу `outbox` пишется строка: `payload` (JSON с `application_id` и `text`), `message_id` (UUID), `created_at` и пустой `sent_at`. Сервис relay (`app/messaging/relay.py`) раз в секунду выбирает строки с пустым `sent_at`, публикует их в брокер и проставляет `sent_at`.

Если брокер недоступен, заявка всё равно создаётся (ответ 201), а отправка откладывается: строка остаётся с пустым `sent_at`, и relay отправит её, когда брокер вернётся.

### Worker

Worker (`app/messaging/consumer.py`) подключается к брокеру через `aio_pika.connect_robust`, берёт сообщения из очереди `applications` и обрабатывает каждое.

- Если связь с брокером пропала, worker сам переподключается и продолжает читать очередь, когда брокер вернётся.
- Брокер доставляет сообщения «хотя бы один раз», поэтому сообщение может прийти повторно (например, если worker упал). Чтобы не создать дубликат, у каждого сообщения есть `message_id`, а в таблице `notifications` оно уникально. Повторное сообщение с тем же `message_id` дубликата не создаёт.
- Подтверждение (ack) worker отправляет только после записи в БД.
- Для временных ошибок предусмотрены повторы: счётчик `tries` хранится в заголовке сообщения, всего до `MAX_TRIES` (3) попыток. После этого, а также при постоянных ошибках (например, заявки с таким `id` нет), сообщение отправляется в мёртвую очередь `applications.dead` (через exchange `trash`), чтобы не блокировать обработку остальных.
- Сообщения обрабатываются по одному (`prefetch_count=1`).

## Поведение при недоступных сервисах

| Сервис недоступен | Что делает приложение |
|---|---|
| PostgreSQL | отвечает 503 с общим сообщением, без хоста, порта и текста SQL-ошибки |
| Redis | запрос работает дальше, данные берутся из базы, в лог пишется предупреждение (таймаут 1 с) |
| RabbitMQ | заявка создаётся, ответ 201 (POST брокер не трогает, событие лежит в `outbox`); relay пишет ошибку в лог и повторяет попытку каждую секунду (таймаут подключения 3 с), а когда брокер возвращается, отправляет накопившиеся строки; worker переподключается сам (`connect_robust`) |

Проверено тестами: `test_get_redis_error`, `test_set_redis_error`, `test_patch_redis_error` для Redis, `test_db_error` для PostgreSQL и `test_relay_fail` для RabbitMQ. Сценарий с остановленным брокером (заявка создаётся, relay догоняет после запуска брокера, worker переподключается), а также повторы и попадание сообщения в `applications.dead` проверены вручную.

## Ограничения

1. Доставка «как минимум один раз»: если relay упадёт после публикации, но до записи `sent_at`, сообщение уйдёт повторно. Дубли отсекает уникальный `message_id` в таблице `notifications`.
2. Одна строка `outbox`, которую не удаётся разобрать или отправить, останавливает проход relay (цикл прерывается на ней), и строки после неё ждут, пока она не уйдёт.
3. Relay опрашивает таблицу раз в секунду (polling), поэтому уведомление уходит с задержкой до секунды, а запрос к БД идёт даже когда новых строк нет.
4. Relay открывает новое подключение к брокеру на каждое сообщение, поэтому при большом потоке заявок отправка будет медленной.
5. У брокера нет volume, поэтому очереди и сообщения пропадают при удалении его контейнера (например, после `docker compose down`).
6. Временная ошибка в worker сейчас имитируется сообщением с текстом `temp` (для проверки повторов); настоящие временные ошибки отдельно не выделены.
7. Тесты не проверяют связку с настоящим брокером и worker (отправка в тестах relay заменена асинхронной заглушкой). Эта связка проверялась вручную.

## Тесты

Тесты асинхронные (pytest-asyncio, запросы к API через `httpx.AsyncClient`) и запускаются на отдельных контейнерах из `compose.test.yaml`, они не трогают основную базу:

- `test-database`: PostgreSQL, порт `5435`, база `test_async_db` (`postgres` / `postgres`);
- `test-cache`: Redis, порт `6381`;
- `test-migrate`: один раз создаёт таблицы в `test_async_db` и завершается.

Адреса тестовой БД и Redis заданы в `pyproject.toml` (раздел `[tool.pytest.ini_options]`, через pytest-env), поэтому переменные окружения вручную задавать не нужно.

1. Запустить тестовые контейнеры (основной `compose.yaml` для тестов не нужен):

   ```
   docker compose -f compose.test.yaml up -d --build
   ```

   Проверить: `docker compose -f compose.test.yaml ps -a`. Ожидаемый результат: `test-database` и `test-cache` в статусе `Up (healthy)`, `test-migrate` в статусе `Exited (0)`.

2. Запустить тесты:

   ```
   uv run pytest -q
   ```

   Ожидаемый результат: в конце строка `40 passed`, без `failed`.

3. Остановить тестовые контейнеры и удалить их данные:

   ```
   docker compose -f compose.test.yaml down -v
   ```

Что важно знать:
- Брокер для тестов не нужен: `POST /applications` только пишет строку в `outbox`, а в тестах relay (`tests/test_relay.py`) отправка заменена заглушкой. Проверяется, что строка помечается отправленной, а при ошибке брокера `sent_at` остаётся пустым.
- Тесты очищают тестовый Redis (`flushdb`).
- После каждого теста изменения в БД откатываются, поэтому тестовая база остаётся пустой.
- Если схема БД меняется (новая миграция), тестовые контейнеры нужно пересоздать: `down -v`, затем снова шаг 1.
- Подробные сценарии API-тестов описаны в `docs/api_test_cases.md`.

## Остановка и сброс

1. Остановка (контейнеры удаляются, данные БД сохраняются): `docker compose down`
2. Остановка и удаление данных БД (необратимо): `docker compose down -v`
3. Запустить снова без пересборки: `docker compose up -d`

## Частые проблемы

- **`Cannot connect to the Docker daemon`.** Docker Desktop не запущен. Открыть его и подождать, пока он загрузится.
- **Порт занят (8080, 5434, 6380, 5672 или 15672; для тестов 5435 и 6381).** Найти процесс: `lsof -nP -iTCP:8080 -sTCP:LISTEN` (подставить нужный порт). Остановить его или поменять порт слева в `compose.yaml` (или `compose.test.yaml`).
- **`application` не стартует.** Проверить, что создан файл `.env` и в нём записан `TOKEN_KEY`; причину смотреть в логах: `docker compose logs application`.
- **Ответ 401 `токен недействителен`.** Токен действует 30 минут. Войти заново и снова нажать Authorize.
- **`worker` или `relay` долго не стартуют.** Они ждут, пока `broker` станет `healthy`; первый запуск RabbitMQ занимает до минуты. Посмотреть `docker compose logs broker` (при падении worker и relay перезапускаются сами).
- **Заявка создана, а уведомления нет.** Проверить, что `relay` и `worker` в статусе `Up` (`docker compose ps -a`), и посмотреть их логи (`docker compose logs relay`, `docker compose logs worker`). Если у строки в `outbox` пустой `sent_at`, relay её ещё не отправил: `docker compose exec database psql -U postgres -d first_async_project -c "SELECT id, message_id, sent_at FROM outbox ORDER BY id DESC LIMIT 3;"`. Если сообщение ушло, но в `notifications` его нет, проверить очередь `applications.dead` в интерфейсе RabbitMQ.
- **Тесты падают с ошибкой подключения.** Не запущены тестовые контейнеры или `test-migrate` не завершился с `Exited (0)`: `docker compose -f compose.test.yaml ps -a`.
