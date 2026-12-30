<div align="center">

[English](README.md) · **Русский**

# Neskit

### Создавайте веб-приложения визуально или на Python

**[Документация](https://neskit.neshtat.ru/ru/)** · [Быстрый старт](#попробуйте-конструктор) · [Конструктор](https://neskit.neshtat.ru/builder/) · [Apache 2.0](LICENSE)

</div>

Neskit — открытый набор инструментов для Python от [НЕШТАТ](https://github.com/NESHTAT). Размещайте компоненты на холсте, назначайте действия кнопкам и сразу проверяйте результат в браузере. Скачайте код или начните с `import neskit as nk`. Для локальной работы не нужны сервер Node.js и аккаунт ИИ.

[![Форма с условными полями в конструкторе Neskit](docs/screens/builder-rules.png)](https://neskit.neshtat.ru/builder/)

**Предварительная версия 0.1.0a79 из исходников.** Используйте в доверенной локальной среде. API может измениться. Сборка ещё не прошла проверку для Public Alpha и не опубликована в PyPI. [Первое приложение](https://neskit.neshtat.ru/ru/#local-builder) · [Новости](docs/ru/news.md).

## Попробуйте конструктор

Установите [uv](https://docs.astral.sh/uv/) и выполните:

```bash
git clone https://github.com/NESHTAT/neskit.git
cd neskit
uvx --python 3.12 --from . neskit workspace
```

Откройте адрес из терминала. Нажмите **Build your first app**, измените заголовок и выберите **Go to counter**. Нажмите Enter, чтобы увеличить счётчик. Вернитесь через **Back to steps**, посмотрите код в **View Python** и скачайте `app.py`. Выберите **Save to Workspace** и назовите проект `books` или `books-2`, если имя занято. Нажмите Enter на **Start**, затем **Open app**. Остановите приложение на его карточке, а Workspace — сочетанием Ctrl+C в терминале.

При следующем запуске нажмите **Недавние**. Вы увидите пять последних проектов, которые запускали или открывали в конструкторе. Повторное нажатие вернёт полный список.

### Быстрый старт из шаблона Python

Нажмите **Новый проект** и подтвердите [предложенное имя](docs/ru.md#starters) клавишей Enter. Повторное нажатие Enter на кнопке **Запустить** запустит приложение. Выберите **Открыть приложение** и попробуйте кнопки **Increment** и **Reset**.

### Проверка перед переносом

В папке исходников выполните `uvx --python 3.12 --from . neskit check-backup orders.nkbackup`, указав путь к своей копии. Команда проверит файл без создания проекта. [Как восстановить проект](docs/ru.md#backup).

### Избранное и фильтры

Отметьте проект звездой, включите **Избранное** и выберите **Состояние проекта → Запущен**. В списке останутся только работающие избранные приложения. Если остановить одно из них, оно исчезнет из списка, но сохранит звезду. Чтобы увидеть его снова, выберите **Все состояния**.

Поиск и **Недавние** дополнительно сужают список. После создания проекта или восстановления из резервной копии рабочая область сбрасывает фильтры и очищает поиск, чтобы новая карточка была видна сразу.

Рабочая область хранит до 256 отметок в файле `.neskit-favorites.json` в общей папке проектов. Чтобы убрать проект из избранного, нажмите звезду ещё раз.

[Карта развития](docs/ru/roadmap.md) · [План в CSV](docs/downloads/roadmap.csv)

## Запуск из локальной копии

Проверено на macOS arm64 с Python 3.12. Из папки `neskit/`:

```bash
uv venv --python 3.12
uv pip install -e .
.venv/bin/neskit run examples/counter.py
```

На http://127.0.0.1:8080/ нажмите Increment. Остановка — Ctrl+C. Попробуйте `.venv/bin/python examples/dashboard.py` или `.venv/bin/python examples/chat.py`. Другой порт: `NESKIT_PORT=8090 .venv/bin/python examples/chat.py`. Чат демонстрационный, модель не нужна.

### Начните с готового приложения

Запустите `.venv/bin/neskit gallery --open`, чтобы попробовать десять шаблонов и скачать их код. Остановите галерею через Ctrl+C. Чтобы изменить панель показателей:

```bash
.venv/bin/neskit templates
.venv/bin/neskit create sales -t dashboard
.venv/bin/neskit check sales/app.py
.venv/bin/neskit dev sales/app.py --open
```

[Снимок галереи](docs/screens/gallery.png) · [Команды CLI](docs/quickstart.md)

### Изучите движение денег

```bash
.venv/bin/neskit create budget -t finance
.venv/bin/neskit run budget/app.py --open
```

Отфильтруйте операции по дате и категории или импортируйте CSV или JSON. [Финансовая панель](docs/finance.md)

### Ведите контакты и сделки

```bash
.venv/bin/neskit create pipeline -t crm
.venv/bin/neskit run pipeline/app.py --open
```

Проект хранит сделки в `pipeline/contacts.sqlite3` между запусками. В галерее данные временные. [CRM и хранение данных](docs/storage.md)

### Соберите форму

В [редакторе форм](https://neskit.neshtat.ru/builder/#visual-forms) задайте обязательные поля, подсказки, начальные значения и проверки. Испытайте форму на холсте и экспортируйте в Python. Для [сохранения в SQLite](https://neskit.neshtat.ru/builder/#form-records) сопоставьте поля со столбцами таблицы. Добавьте [списки, даты, флажки, переключатели и заметки](https://neskit.neshtat.ru/builder/#form-fields). Задавайте уточняющие вопросы через [условные поля](https://neskit.neshtat.ru/builder/#conditional-fields).

### Управляйте данными проекта

В [Data manager](https://neskit.neshtat.ru/builder/#data-manager) создайте таблицы SQLite для нескольких страниц. Сохраните проект в Workspace, чтобы редактировать записи без запуска приложения. Тестовые строки холста хранятся отдельно. При [импорте CSV или Excel](https://neskit.neshtat.ru/builder/#import-records) в отдельную таблицу сопоставьте столбцы и проверьте результат. Выберите [ключевое поле](https://neskit.neshtat.ru/builder/#import-duplicates), чтобы обновлять или пропускать совпадения. Проверьте [связи таблиц](https://neskit.neshtat.ru/builder/#table-relationships) и выберите поле для отображения родительской записи.

### Настройте тему

В [Design theme](https://neskit.neshtat.ru/builder/#theme-designer) проверьте оформление на холсте и сохраните его для всех страниц. В [My themes](https://neskit.neshtat.ru/builder/#my-themes) можно переносить темы между проектами и обмениваться JSON со Studio.

Запустите `.venv/bin/neskit studio --open`, выберите образец и измените палитру. **Download Python** сохранит исполняемый `theme.py` с объектом `THEME` для импорта, **Download JSON** — только параметры оформления. [Studio](docs/studio.md) · [Снимок](docs/screens/studio.png)

### Создайте многостраничное приложение

В Workspace есть девять [редактируемых макетов](https://neskit.neshtat.ru/workspace/#layouts). Попробуйте изменить обе страницы учёта запасов, базы клиентов или планировщика бюджета.

- [Backup and restore](https://neskit.neshtat.ru/workspace/#backup) переносит остановленный проект Builder с базой SQLite, историей и портом в другой Workspace.
- В [Order insights](https://neskit.neshtat.ru/builder/#linked-pages) вводите заказы на одной странице и группируйте по региону и клиенту на другой.
- [Studio pulse](https://neskit.neshtat.ru/builder/#studio-pulse) показывает пиксельную обложку и анимированный показатель для двух диаграмм. В Python это `nk.pixel_banner` и `nk.animated_metric`. В свойствах блока выберите **Entrance** и проверьте [анимацию появления](https://neskit.neshtat.ru/builder/#motion).
- В [AI assistant](https://neskit.neshtat.ru/builder/#assistant) попробуйте `Sales plan at 75%, 2 columns` без сети или подключите модель. Проверьте предложение до добавления на страницу.
- В **API sales** обновите таблицу и график по двум локальным снимкам или через [источник JSON на сервере](https://neskit.neshtat.ru/builder/#api-table).
- Через [If, Then и Else](https://neskit.neshtat.ru/builder/#conditional-actions) показывайте подтверждение или просьбу ввести имя. Добавьте проверку доступности через [AND или OR](https://neskit.neshtat.ru/builder/#compound-conditions). Запускайте действия [при изменении поля](https://neskit.neshtat.ru/builder/#field-events).
- В [Sales actions](https://neskit.neshtat.ru/builder/#actions) свяжите кнопки с числовым полем и пересчитайте график. В [Order book](https://neskit.neshtat.ru/builder/#sqlite) попробуйте форму с типами полей, SQLite и графиком продаж. В редакторе записи временные, приложение сохраняет их рядом со скриптом.

Запустите `.venv/bin/neskit workspace --open` и откройте **Builder**. Через **Pages → +** добавьте маршрут `/finance`. Выберите **Finance dashboard** для журнала операций с фильтрами и карточек показателей. Свяжите график с таблицей CSV/JSON, сгруппируйте строки по категории и просуммируйте столбец. Перетаскивайте компоненты, меняйте размер и стиль. Экспортируйте `app.py` или сохраните проект с черновиком JSON. В **Edit project** сравнивайте, сохраняйте и восстанавливайте версии или скачайте ZIP. [Конструктор](docs/builder.md)

### Управляйте локальными приложениями

В `.venv/bin/neskit workspace --open` доступны десять интерактивных примеров, загрузка исходников Python, создание проектов, запуск, остановка и журналы. [Руководство](docs/workspace.md)

### Попробуйте многостраничный пример

```bash
.venv/bin/neskit run examples/workspace.py --open
```

Нажмите **Review next**, откройте **history** в другой вкладке. Счётчик общий для этого браузера. Найдите North, отсортируйте по Minutes и выгрузите JSON. В файле будут все три совпадения по порядку, даже если на странице две строки. [Снимок](docs/screens/workspace.png) · [Страницы и сессии](docs/develop.md)

Для Pandas, Polars и Excel:

```bash
uv pip install -e '.[data,xlsx]'
.venv/bin/neskit run examples/imports.py
```

Загрузите `examples/deliveries.csv` и экспортируйте XLSX. Его можно открыть в том же приложении. [Поля и ограничения](docs/API_SPEC.md#data)

### Исследуйте CSV

```bash
.venv/bin/neskit run examples/explorer.py --open
```

Загрузите `examples/deliveries.csv`, выберите North → Median → Summarize. Результат: `Peak: Tue · 30 min`. При выборе Maximum он сбросится. [Примеры](docs/examples.md) · [CLI](docs/quickstart.md)

```bash
.venv/bin/neskit create my-app
.venv/bin/neskit dev my-app/app.py
```

```python
import neskit as nk

app = nk.App("Example")

@app.page("/")
def home():
    count = nk.State(0)
    nk.metric("Count", count)
    nk.button("Add", lambda: count.update(lambda n: n + 1))

app.run()
```

### Попробуйте компоненты ИИ без сети

Команда `.venv/bin/neskit run examples/playground.py --open` позволяет переключаться между двумя демонстрационными потоками. Остановите пример, аналогично запустите `examples/agent.py` и предложите `12 18 42`. Сумма вычислится только после **Approve once**. [Руководство](docs/ai.md) · [Снимки](docs/screens/playground.png)

Для совместимого с OpenAI сервиса выполните `uv pip install -e '.[ai]'`. Задайте **на сервере** `NESKIT_BASE_URL` с `/v1`, `NESKIT_MODEL` и при необходимости `NESKIT_API_KEY`. Запустите `.venv/bin/python examples/model.py`. Команды Send и Retry передают запрос и историю завершённых сообщений этому сервису. Проверки проводились с локальной имитацией HTTP-сервиса.

## Проверки

```bash
uv pip install -e '.[test,docs,data,xlsx]' --group dev
.venv/bin/python -m pytest -q
.venv/bin/mypy src --check-untyped-defs
.venv/bin/ruff check research src examples tests benchmarks
.venv/bin/mkdocs build --strict
.venv/bin/python tests/site_smoke.py
uv build
.venv/bin/python tests/check_dist.py
uv venv --python 3.12 .venv-wheel
uv pip install --python .venv-wheel/bin/python dist/neskit-0.1.0a79-py3-none-any.whl
uv pip check --python .venv-wheel/bin/python
.venv-wheel/bin/python -I benchmarks/inventory.py
.venv/bin/python tests/wheel_smoke.py
```

Для тестов нужен Chrome, которым управляет Playwright. Для замеров выполните `uv pip install -r benchmarks/requirements.txt`, затем `.venv/bin/python benchmarks/local.py`. Скрипту `benchmarks/run.py` нужен свободный порт 8765. Он перезаписывает отчёты JSON.

Для проверки параллельных сессий установите тестовые зависимости и `psutil`, запустите `.venv/bin/python benchmarks/sessions.py`. Перед оценкой памяти и задержек изучите [методику](docs/contribute.md).

## Материалы

- [Пилот](https://neskit.neshtat.ru/local/#pilot) · [Исследование](research/MATRIX.md) · [Эксперименты](research/EXPERIMENT.md) · [Проверка CSV](research/TRANSFER.md)
- [Изменения](CHANGELOG.md) · [Участие](CONTRIBUTING.md) · [Архитектура](docs/ARCHITECTURE.md) · [API](docs/API_SPEC.md) · [Протокол](docs/PROTOCOL.md)
- Снимки: [счётчик](docs/screens/counter.png) · [панель](docs/screens/dashboard.png) · [чат](docs/screens/chat.png) · [таблица](docs/screens/explorer.png) · [формы](docs/screens/forms.png) · [тема](docs/screens/theme.png)

Локальная документация: `.venv/bin/mkdocs serve -a 127.0.0.1:8000`.

Запускайте в одном процессе в доверенной среде. Переход на страницу и перезагрузка создают новое состояние страницы. Ячейки `session_state` переживают переходы, но не перезапуск сервера. [Ограничения](SECURITY.md)

## Основные термины

- **Builder** — визуальный редактор компонентов и связей между ними.
- **Workspace** — локальная панель для сохранения, запуска и управления проектами.
- **Состояние** — значение, которое меняется во время работы приложения, например показание счётчика.
