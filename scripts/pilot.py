"""Assemble a private macOS pilot from a checked wheel and its dependency list."""

import hashlib
import platform
import tomllib
import zipfile
from pathlib import Path


def main() -> None:
    version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
    stem = f"neskit-{version}"
    wheel = f"{stem}-py3-none-any.whl"
    dist = Path("dist")
    environment = (
        f"py{platform.python_version()}-{platform.system()}-{platform.machine()}"
    )
    inventory = dist / "review" / f"{version}-{environment}"
    files = {
        wheel: (dist / wheel).read_bytes(),
        "constraints.txt": (inventory / f"dependencies-{version}.txt").read_bytes(),
        "LICENSE": Path("LICENSE").read_bytes(),
        "THIRD_PARTY_NOTICES.md": Path("THIRD_PARTY_NOTICES.md").read_bytes(),
        "order-insights.json": Path("docs/downloads/order-insights.json").read_bytes(),
        "order-insights-ru.json": Path(
            "docs/downloads/order-insights-ru.json"
        ).read_bytes(),
    }
    digest = hashlib.sha256(files[wheel]).hexdigest()
    if (
        f"{digest}  {wheel}"
        not in (dist / f"{stem}-SHA256SUMS").read_text().splitlines()
    ):
        raise ValueError("Check this build with tests/check_dist.py first")
    commands = f"""shasum -a 256 -c SHA256SUMS
uv venv --python {platform.python_version()} .venv
uv pip install --python .venv/bin/python -c constraints.txt ./{wheel}
uv pip check --python .venv/bin/python
.venv/bin/neskit workspace --root ./pilot-apps --port 8090"""
    files["START-RU.txt"] = f"""Neskit {version} · закрытое тестирование · {environment}

Нужны uv и доступ к сети для установки зависимостей. Распакуйте архив
в пустую папку. В Терминале из этой папки выполните команды по очереди.
Если проверка файлов не прошла, остановитесь.

{commands}

Откройте http://127.0.0.1:8090/?lang=ru вручную. Для остановки нажмите Ctrl+C.
Работайте локально, только с вымышленными данными.

Первый запуск: «Собрать первое приложение» → «Изменить заголовок».
Введите «Мои книги», нажмите «Применить», затем «Увеличить».
Сравните код под предпросмотром со скачанным app.py. Сохраните проект
books в рабочей области, нажмите «Запустить» и «Открыть приложение».

На пустом холсте добавьте контейнер с двумя колонками. Перетащите в него
счётчик и текст. В режиме телефона проверьте, что блоки идут друг за другом.

С клавиатуры: выберите «Шаблоны» и нажмите Tab для перехода к макетам.
При открытии конструктора нажмите Tab и Enter для перехода на холст. Чтобы вернуться
к действиям проекта, на самом холсте нажмите Shift+Tab и Enter.

1. Шаблоны → Макеты конструктора → Аналитика заказов → Открыть в конструкторе.
   Или: Конструктор → Загрузить макет → order-insights-ru.json → Открыть макет.
2. Создать проект → trial → Сохранить проект. В рабочей области нажмите
   «Запустить» и перейдите по ссылке «Открыть приложение».
3. На странице «Заказы» нажмите «Добавить запись». Введите Пример, Запад, 4,
   42.50 и нажмите «Сохранить запись». Проверьте оба итога в разделе «Аналитика».
4. Остановите проект в рабочей области и запустите снова. Заказ должен остаться.
5. Откройте макет «Складской журнал». Добавьте товар, оформите поступление
   10 единиц и продажу 7. Проверьте остаток 3 и отказ при продаже ещё 4.
6. В макете «Клиенты, склад и заказы» добавьте клиента, товар и поступление
   10 единиц. Оформите заказ на 7. Остаток должен стать 3 без ручной продажи.
7. В «Корзине заказов» оформите 3 × 0.10 и 2 × 12.34 со скидкой 10%.
   Проверьте итог 22.48. Через «Подробнее» верните одну единицу второго
   товара. Проверьте выручку 11.38 и отмените остаток заказа.
8. На странице «Заказы» нажмите «Аналитика продаж». Выберите даты,
   сравните выручку с дневной таблицей и скачайте JSON.
9. В макете «Прибыль и рентабельность» продайте три единицы по 10.00
   с себестоимостью 6.00 и скидкой 10%. Верните одну. Проверьте прибыль 6.00.
10. В «Расходах» добавьте доставку 2.50. Откройте «Финансовый отчёт»
    и проверьте чистую прибыль 3.50.
11. Сообщите автору версию ОС и браузера, время до первого графика,
   где понадобилась помощь и что получилось вместо ожидаемого результата.
   Не отправляйте базу данных, токены или личные сведения.
""".encode()
    files["START-EN.txt"] = f"""Neskit {version} · private pilot · {environment}

Install uv and use a network connection for dependencies. Extract into an
empty directory. From that directory run one command at a time in Terminal.
Stop if verification fails.

{commands}

Visit http://127.0.0.1:8090/?lang=en manually. Stop with Ctrl+C. Local use only.
Use fictional data. To use the keyboard, activate Templates and press Tab for
Builder layouts. On entering Builder press Tab then Enter to skip to preview.
From the canvas press Shift+Tab then Enter to return to project actions.

First run: choose Build your first app, then Change heading. Enter Book club,
apply the change and click Increment. Compare the preview code with app.py.
Save to Workspace as books, then select Start and Open app.

On a blank canvas add a two-column container. Drag a counter and a text
block inside. Switch to phone preview and check that the blocks stack.

Choose Templates → Builder layouts → Order insights →
Open in Builder. Create project → trial → Save project. Start it in Workspace
and follow Open app. In Orders add Demo Finch, West, 4, 42.50. Check both
totals on Insights. Stop and restart the project; the order should persist.
Open Stock ledger in Builder layouts. Add a product, receive 10 and sell 7.
Check the balance is 3 and selling another 4 is refused.
In Sales desk add a client and a product. Receive 10, post an order for 7
and check that stock falls to 3 without a manual sale.
In Order cart post 3 × 0.10 and 2 × 12.34 with 10% off. Verify 22.48.
Return one unit of the second item. Check net sales of 11.38, then cancel
the rest via Details and check both stock balances are restored.
Open Sales dashboard on Orders, apply a date range and compare net sales
with the daily JSON export.
In Profit desk sell three units at 10.00 with cost 6.00 and a 10% discount.
Return one unit and verify that gross profit is 6.00.
Add delivery of 2.50 in Expenses. Verify net profit of 3.50 in Financial report.
Report OS, browser, time to first chart, steps needing help and any mismatch.
Do not share databases, tokens or personal data.
""".encode()
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files.items()
    ).encode()
    target = dist / f"{stem}-pilot-{environment}.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    print(target)


if __name__ == "__main__":
    main()
