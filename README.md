# DeployBoard

[![Docker test deployment](https://github.com/crvstxllize/deployboard/actions/workflows/docker-test.yml/badge.svg?branch=main&event=push)](https://github.com/crvstxllize/deployboard/actions/workflows/docker-test.yml?query=branch%3Amain)
[![Flask CI-CD](https://github.com/crvstxllize/deployboard/actions/workflows/ci.yml/badge.svg?branch=main&event=push)](https://github.com/crvstxllize/deployboard/actions/workflows/ci.yml?query=branch%3Amain)

Учебный проект Satbayev University по автоматическому развёртыванию веб-приложения с Docker. DeployBoard создаёт и хранит задачи в SQLite. Панель релиза показывает версию, Git SHA и доступность сервиса. Интерфейс поддерживает светлую и тёмную темы.

## Запуск приложения и панели на Mac

Для существующей установки в `~/Desktop/Task M` выполните:

```sh
cd "$HOME/Desktop/Task M"
./scripts/start_mac.sh
```

Скрипт запускает Docker Desktop, существующий контейнер с его томом и панель.
В браузере откроются [приложение на 5000](http://127.0.0.1:5000/) и
[панель на 8000](http://127.0.0.1:8000/). Для обновления панель находит SHA ветки
`main` по ID репозитория и ждёт успешных push-проверок обоих workflow для этого SHA.
Имя проекта Compose, контейнера и тома сохранено для совместимости с установленной копией.

## Запуск через Docker Compose

Нужны Git, запущенный Docker Desktop и Docker Compose. Откройте терминал в чистой рабочей копии нужного коммита.

**Windows PowerShell**

```powershell
$env:GIT_SHA = git rev-parse HEAD
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:5002/health
Invoke-RestMethod http://127.0.0.1:5002/version
```

**macOS**

```sh
export GIT_SHA="$(git rev-parse HEAD)"
docker compose up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:5002/health
curl -fsS http://127.0.0.1:5002/version
```

Откройте <http://127.0.0.1:5002/>. Compose публикует **5002 → 5000**. Браузер обращается к порту 5002 на хосте, Flask слушает порт 5000 в контейнере. Чтобы выбрать другой внешний порт, задайте `$env:TASK_MANAGER_PORT = '5010'` в PowerShell или `export TASK_MANAGER_PORT=5010` на macOS. Если сайт уже запущен для защиты, сначала проверьте, какой Compose-проект обслуживает этот порт.

В штатной конфигурации том `devops-task-manager_sqlite-data` подключается к `/data`. SQLite хранит задачи в `/data/tasks.sqlite3`, поэтому пересоздание контейнера с тем же томом сохраняет записи. `docker compose stop` останавливает сервис с сохранением данных. Команда `docker compose down -v` удаляет том и задачи.

`GET /health` возвращает HTTP 200 и `{"status":"ok"}`. `GET /version` возвращает версию приложения и полный `git_sha`, переданный при сборке. Тот же SHA записывается в метку Docker-образа.

## Конвейер GitHub Actions

```text
Git checkout → Ruff → pytest → Docker build → Compose up → healthy → HTTP CRUD
                                                              ↓
    Старый образ → завершённая задача в SQLite → новый образ + тот же том
                                                              ↓
               Новый контейнер и SHA → прежние ID и статус задачи → очистка
```

**Docker test deployment** запускается для PR в `main` и при push в `main` или `defense/final-v1`. Это автоматическое развёртывание и обновление во временной тестовой среде GitHub Actions. Для проверки обновления workflow собирает два образа из Git: `af400ff` и ревизию текущего запуска. Он создаёт задачу через HTTP в старой версии, завершает её и сверяет ID и статус в новом контейнере. Для каждого прогона создаётся отдельный именованный том SQLite. Тестовые контейнер, сеть и том удаляются после проверки. Сайт для показа запускается локально через Compose.

Отдельный **Flask CI-CD** сохраняет ZIP-артефакт и проверяет запуск из распакованной копии. Порядок показа логов и ссылки на подтверждённые прогоны собраны в [EVIDENCE.md](EVIDENCE.md).

## Сценарий живого показа

1. **Сайт.** Откройте DeployBoard, добавьте задачу, завершите её и покажите SHA в панели релиза.
2. **Контейнер.** Выполните `docker compose ps` из папки запуска. Покажите `healthy`, привязку порта и ответы `/health` и `/version`.
3. **Логи Actions.** Откройте успешный Docker-workflow. Покажите Ruff, pytest, сборку образа, запуск Compose и HTTP CRUD.
4. **Сохранность данных.** Раскройте `Verify upgrade preserves tasks`. Сравните SHA и ID двух контейнеров. Покажите одинаковый том, ID задачи и подтверждённый статус завершения.

## Проверки без Docker

Активируйте отдельное окружение Python 3.12 и установите зависимости командой `python -m pip install -r requirements-dev.txt`. Запустите `python -m ruff check .`, `python -m ruff format --check .` и `python -m pytest -q`. Для запуска Flask без Docker используйте `python app.py` и <http://127.0.0.1:5000/>. В этом режиме по умолчанию используется `instance/tasks.sqlite3`. Тесты используют временные базы.

## Локальная панель развёртывания на macOS

[Запуск панели, проверка обновления и сценарий защиты на 60 секунд](PANEL.md).

## Локальный стенд мониторинга

Запустите из корня проекта при работающем Docker Desktop. Явное имя проекта
`deployboard-demo` создаёт отдельный том `deployboard-demo_sqlite-data`.

```sh
cd "$HOME/Desktop/Task M"
export GIT_SHA="$(git rev-parse HEAD)"
export TASK_MANAGER_PORT=5001
docker compose -p deployboard-demo -f compose.yaml -f monitoring/compose.yaml up -d --build --wait
curl -fsS http://127.0.0.1:5001/health
curl -fsS http://127.0.0.1:5001/version
open http://127.0.0.1:5001/ http://127.0.0.1:8001/ http://127.0.0.1:9091/targets http://127.0.0.1:3001/d/deployboard/deployboard
```

| Адрес | Что показать |
|---|---|
| <http://127.0.0.1:5001/> | Тестовое приложение, версия и Git SHA сборки |
| <http://127.0.0.1:8001/> | Тестовая панель со статусом приложения. Кнопка развёртывания отключена, автоматический исполнитель отсутствует |
| <http://127.0.0.1:9091/targets> | Prometheus опрашивает `/metrics` и Blackbox Exporter каждые 5 секунд |
| <http://127.0.0.1:3001/d/deployboard/deployboard> | Grafana с готовыми графиками, доступ с Mac по loopback |

Flask формирует счётчик HTTP-ответов и гистограмму задержек в `app.py`.
Пробы `/health` и запросы `/metrics` исключены из статистики пользовательского трафика.
Доступность берётся из `probe_success`. Blackbox проверяет HTTP 200 и содержимое
`/health`, а Flask проверяет чтение SQLite. Конфигурация находится в
`monitoring/blackbox.yml` и `monitoring/prometheus.yml`. Источник данных и дашборд
Grafana загружаются из `monitoring/provisioning/` и `monitoring/dashboards/`.

Для показа подождите два цикла опроса Prometheus. Откройте Grafana, выберите
**Last 5 minutes** и выполните в отдельном окне Terminal:

```sh
python3 scripts/demo_traffic.py
```

Скрипт отправит 120 обычных GET-запросов и 30 запросов по отсутствующему URL на
5001. За несколько секунд после начала появятся пики запросов и HTTP 4xx.
Проверьте p95 задержки и линию доступности на уровне 1. Графики частоты и p95
используют окно в одну минуту, поэтому значения сгладятся после окончания нагрузки.

Чтобы остановить стенд с сохранением тестовых данных:

```sh
docker compose -p deployboard-demo -f compose.yaml -f monitoring/compose.yaml down
```

Если рабочее дерево содержит локальные правки, `/version` покажет переданный
базовый SHA из `GIT_SHA`. Сам образ при этом включает текущие локальные исходники.

### Loki и проверка восстановления

Команда запуска стенда выше поднимает Loki на <http://127.0.0.1:3101/ready>
и подключает его к Grafana. После запуска дождитесь HTTP 200 на `/ready`.

```sh
curl --retry 15 --retry-delay 2 -fsS http://127.0.0.1:3101/ready
bash scripts/demo_failures.sh
python3 scripts/demo_traffic.py
python3 scripts/publish_logs.py
open http://127.0.0.1:3001/d/deployboard/deployboard http://127.0.0.1:3001/explore
```

В первом сценарии скрипт ждёт `probe_success = 1`, останавливает тестовый
`web`, ждёт `0`, держит его остановленным ещё 25 секунд и запускает снова.
Подтверждение восстановления — `probe_success = 1` и HTTP 200 на
`http://127.0.0.1:5001/health`. Для графика выберите **Last 5 minutes**.

Во втором сценарии Dockerfile отклоняет `GIT_SHA=invalid`. Скрипт проверяет
диагностику сборки, прежний ID контейнера и ответ `/health`. Затем собирает
образ с полным SHA, пересоздаёт тестовый контейнер и проверяет доступность и
совпадение `/version`. Вывод команд хранится в `instance/demo-deployment.log`.

В **Grafana → Explore** выберите источник **Loki**, режим **Code** и **Last 15 minutes**.
Запустите запрос:

```logql
{product="deployboard", environment="demo", source=~"web|deployment"}
```

Импорт берёт записи текущего контейнера из `docker logs` и вывод фактической
сборки и развёртывания из `instance/demo-deployment.log` за последние 15 минут.
Для вывода Docker BuildKit время привязано к началу соответствующего этапа.
Добавьте `|= "Build requires"`, чтобы найти строку намеренной ошибки.

### CPU и RAM в Grafana

Две панели показывают ресурсы **процесса Flask** в Linux-контейнере `web`.
CPU рассчитывается за минуту. 100% соответствует полной загрузке одного
логического ядра. RAM — резидентная память RSS в МиБ.

```promql
100 * rate(process_cpu_seconds_total{job="deployboard"}[1m])
process_resident_memory_bytes{job="deployboard"} / 1048576
```

Для показа откройте последние 5 минут в Grafana, запустите `python3 scripts/demo_traffic.py`
и дождитесь следующего сбора Prometheus. На Mac с занятым портом 5000 стенд
демонстрации доступен на 5001/8001, Grafana — на 3001.
