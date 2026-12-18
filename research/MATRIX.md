# PHASE 0 · OpenKit × НЕШТАТ · 2026-12-16

Снимки официальных репозиториев и SHA256 скачанных файлов — [sources](sources.txt);
дополнительные страницы документации и код — [supplement](supplement.txt).
Скрипт `python research/survey.py` обновляет первую выборку по текущим HEAD, а не
по версиям установленных пакетов. Сетевые ошибки отмечаются в stderr; для недоступных
сайтов использованы исходники официальной документации. Дополнительно:
[Reflex](https://reflex.dev/docs/state/overview/),
[AG-UI Schema](https://github.com/ag-ui-protocol/ag-ui/blob/main/spec/1.0/schema.json),
[Streamlit license](https://github.com/streamlit/streamlit/blob/develop/LICENSE).
Ниже — анализ путей выполнения и инженерные оценки, не аудит всех конфигураций.
Лицензии относятся к корню репозитория, не облачным услугам и не всем транзитивным пакетам.

## Модель выполнения

|Проект / лицензия|Python API → жизненный цикл, состояние и реактивность|Транспорт, изоляция, стоимость/ограничение|Решение|
|---|---|---|---|
|Streamlit Apache-2.0|`st.button`, `session_state`; `AppSession.request_rerun` передаёт запрос ScriptRunner до точки прерывания; fragments ограничивают область повторения|Protobuf по WS на вкладку; очередь браузера, общие кэши требуют контроля; большие скрипты повторяют работу|REFERENCE краткость, REJECT полный rerun по умолчанию|
|Gradio Apache-2.0|Blocks `.click`, генераторы, `StateHolder` вытесняет записи, `Queue` ведёт pending id и очереди по session_hash|HTTP/SSE, concurrency groups; очередь ограничивает ресурсы, hash не авторизация|REFERENCE очереди и TTL|
|NiceGUI MIT|`@ui.page`, обработчики в замыкании; `Client.handle_event` ищет элемент и listener; `Outbox.updates[id]` объединяет записи до emit, хранит историю|FastAPI + Socket.IO, комната клиента; удаление после окна reconnect, память на дерево, быстрые изменения могут сливаться|TAKE локальный runtime, renderer и ECharts|
|Reflex Apache-2.0|`rx.State`, event и computed vars; карта зависимостей substate и dirty delta, компиляция React|Socket.IO, state manager по token; блокировка состояния и отдельная сборка|REFERENCE зависимости, REJECT обязательная компиляция приложения|
|Chainlit Apache-2.0|`on_message`, Message, Step, stop; socket проверяет владельца при restore, WebsocketSession меняет socket_id|Socket.IO, пользовательская сессия и опциональная БД диалогов; оптимизирован для чата, не общего layout|REFERENCE stop/resume|
|Dash MIT|layout, `@callback(Input,Output)`; callback_map, async invoke, фоновые jobs; граф запускает зависимые outputs|HTTP по умолчанию, клиентский Store или внешнее хранилище; передача больших props дорога|REFERENCE явные зависимости|
|Panel BSD-3-Clause|`pn.bind`, Param; Bokeh Document на сессию, next-tick для мутаций, очистка через session_destroyed|WS patches, lock документа; async сам по себе не делает мутации безопасными|REFERENCE пакетные patches|
|FastHTML Apache-2.0|`@rt`, FT → HTML-фрагмент, sync в threadpool; mount/swap на клиенте|HTTP/HTMX, опциональный WS; cookies/БД; явно согласовывать DOM targets|REFERENCE простота, REJECT второй DOM-движок|
|Shiny Python MIT|`reactive.value`, calc, effect, `render`; смена значения инвалидирует dependents, flush запускает эффекты|WS, server closure на клиента; граф экономит пересчёт, ошибки зависимостей сложнее локализовать|REFERENCE invalidate, REJECT неявный граф в прототипе|
|Solara MIT|`@component`, hooks, reactive; listeners по scope, kernel_context отменяет отложенный cull при возврате|Jupyter comm/WS, kernel context на сессию; затраты удержания kernel|REFERENCE уборка и scope|
|Flet Apache-2.0|Page, controls, `update`; session индексирует controls, удаляет индексы при patch, отменяет update task|Flutter по WS в серверном режиме; отдельные сессии, стоимость клиентского движка|REFERENCE ID, REJECT второй клиент|
|Taipy Apache-2.0|Gui, State, `on_change`; client_id связан с набором sid, таймер удаления после последнего disconnect|Socket.IO; удержание состояния и преобразование данных стоят памяти|REFERENCE retention|
|Mesop Apache-2.0|`me.stateclass`, register_page до начала трафика; server нормализует coroutine/генератор в последовательность ответов|HTTP stream до STREAM_END; state запроса/страницы не источник полномочий, повторный render имеет цену|REFERENCE yield|
|CopilotKit MIT|React `useAgent` подписывается на изменения, private/proxied agent; Python через backend, не UI DSL|AG-UI через HTTP, изоляция thread на сервере; нужны JS host и контроль подписчиков|REFERENCE UX, REJECT обязательный JS host|
|AG-UI MIT|Python events.py реэкспортирует модели из schema 1.0; Run → message/tool chunks → результат, snapshot/delta|транспорт независим, часто SSE; thread/run сами не проверяют владельца, требуется восстановление snapshot|ADAPT будущий agent bridge, не UI-протокол|
|Hermes MIT|AIAgent и registry.register при импорте, диспетчер batch; собственный цикл вместо дерева UI|локально или gateway, изоляция процесса и ключей у оператора; широкие полномочия tools|REJECT in-process, REFERENCE read-only события внешнего агента|
|Pydantic AI MIT|Agent, deps, typed result; `_agent_graph` буферизует события, lifecycle hooks и отмена run|async iterators, адаптер AG-UI; контекст на run, история и права у приложения; цена зависит от модели|ADAPT публичный streaming API в будущем|
|LangGraph MIT|StateGraph, Pregel steps, snapshot/checkpointer, interrupt/resume; узел может выполниться заново|stream/astream, thread_id не идентификация; запись checkpoints, нужны идемпотентные эффекты|REFERENCE подтверждение, REJECT свой graph executor|

## Интеграции и эксплуатация

Колонка «проверка» — подходящий тест для интегратора, а не утверждение о его запуске.
«Хост» означает, что обязанность остаётся на приложении.

|Стек|Маршруты / файлы|Расширение / AI|Доступ / развёртывание / проверка|
|---|---|---|---|
|Streamlit|navigation / uploader|components, chat, write_stream|OIDC; streamlit run, affinity; AppTest|
|Gradio|mount FastAPI / File|custom component, ChatInterface|auth dependency; ASGI; gradio_client|
|NiceGUI|page / upload|Vue elements, chat_message, модель у хоста|middleware; один Uvicorn; user fixture + Chrome|
|Reflex|add_page / upload|React wraps, AI через events|состояние + серверная проверка; web/backend; AppHarness|
|Chainlit|chat threads, mount / AskFile|actions, steps, model hooks|OAuth/header/password; ASGI + data layer; E2E|
|Dash|Pages / Upload base64|React components, модель у хоста|middleware; WSGI или ASGI по версии; dash.testing|
|Panel|server paths / FileInput|custom models, ChatInterface|OAuth; panel serve; pytest + browser|
|FastHTML|Starlette / UploadFile|FT, AI через handlers|Beforeware; ASGI; TestClient|
|Shiny|modules, URL / input_file|custom bindings, shinychat|прокси; ASGI; Playwright|
|Solara|Router / FileDrop|ipywidgets, модель у хоста|прокси или enterprise; solara run; render + browser|
|Flet|views / FilePicker|Flutter controls, модель у хоста|OAuth; ASGI; тест handlers и браузер|
|Taipy|pages / file_selector|controls, сценарии ML|прокси; GUI server; callback tests|
|Pydantic AI|хост / typed binary content|tools, providers, deferred tools|deps плюс host auth; Python/ASGI; TestModel|
|LangGraph|хост / ссылки в state|nodes, channels, tools|хост; library/server; in-memory saver tests|
|Mesop|page / uploader|web components, chat patterns|прокси; Python server; browser|
|CopilotKit|Next/host / host attachments|React hooks, UI tools|endpoint middleware; JS runtime; mock agent|
|AG-UI|endpoint хоста / мультимодальные сообщения|custom events и адаптеры|host auth; Python/TS SDK; schema fixtures|
|Hermes|gateway / host workspace|registry, skills, модели|политика gateway; отдельный процесс; mock tools|
