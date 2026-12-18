"""Make a self-contained Russian overview from selected synthetic demo screens."""

import base64
import os
import tomllib
from pathlib import Path

from playwright.sync_api import sync_playwright


def image(name: str) -> str:
    data = (Path("docs/screens") / f"{name}.png").read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def main() -> None:
    version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
    pages = [
        f"""<div class="cover">
          <h1>Neskit</h1>
          <p>Визуальный конструктор и Python SDK<br>для локальных веб-приложений</p>
          <div class="pixels"><img src="{image('workspace-ru')}" alt="Рабочая область"></div>
        </div>""",
        f"""<h2>От макета до приложения</h2>
        <p>Выберите готовый макет, настройте поля и действия на холсте.
        Сохраните проект или скачайте Python-код и продолжите работу в редакторе.</p>
        <img class="screen" src="{image('builder-motion')}" alt="Конструктор плана продаж">""",
        f"""<h2>Одна таблица, два отчёта</h2>
        <p>В примере «Аналитика заказов» заказы вводят на странице «Заказы».
        На странице «Аналитика» видны объём продаж по регионам и суммы по клиентам.</p>
        <img class="screen" src="{image('order-insights-ru')}" alt="Отчёты по вымышленным заказам">""",
        """<h2>Что попробовать</h2>
        <p>Для самостоятельной проверки попросите у отправителя архив пилотной версии.
        Понадобятся Mac с Apple Silicon, uv и интернет для установки зависимостей.</p>
        <ol>
          <li><b>Создайте проект.</b> Начните с инструкции START-RU.txt.
          Откройте «Шаблоны → Макеты конструктора» и выберите «Аналитика заказов».</li>
          <li><b>Добавьте тестовый заказ.</b> Запустите проект. На странице «Заказы»
          введите Пример, Запад, 4 и 42.50. Проверьте итоги в разделе «Аналитика».</li>
          <li><b>Перезапустите проект.</b> Проверьте, остался ли заказ.
          Расскажите отправителю, сколько времени заняла проверка и где понадобилась помощь.</li>
        </ol>
        <aside>Пилот для локальной работы на доверенном компьютере.
        Используйте вымышленные данные. Не отправляйте базу, ключи или личные сведения.</aside>""",
    ]
    html = """<!doctype html><html lang="ru"><meta charset="utf-8">
    <title>Neskit · обзор для пилотного тестирования</title>
    <style>
    @page {size:1280px 840px;margin:0}
    * {box-sizing:border-box}
    body {margin:0;color:#1c1d21;font:24px/1.35 "Helvetica Neue",Arial,sans-serif}
    section {width:1280px;height:840px;padding:38px 60px;background:#f3f4f6;break-after:page}
    section:last-child {break-after:auto}
    header {display:flex;justify-content:space-between;font-size:19px;color:#424850;
      border-bottom:1px solid #c7cad0;padding-bottom:14px}
    header b,li::marker {color:#1745df}
    h1,h2 {font-weight:550;letter-spacing:-.05em;line-height:1.04;margin:26px 0 12px}
    h1 {font-size:118px} h2 {font-size:54px}
    p {max-width:1090px;margin:0 0 20px}
    .cover p {font-size:36px;line-height:1.14;letter-spacing:-.025em}
    .pixels {height:336px;overflow:hidden;border-radius:12px;margin-top:54px}
    .pixels img {width:103%;margin:-5.5% 0 0 -1.5%}
    .screen {display:block;margin:auto;height:552px;max-width:100%;object-fit:contain;
      border:1px solid #c7cad0;border-radius:10px}
    ol {padding:0;list-style-position:inside;margin:36px 0}
    li {border-top:1px solid #c7cad0;padding:24px 0;font-size:26px}
    aside {background:#e5ebff;padding:22px;border-radius:10px;font-size:22px}
    </style><body>"""
    for i, body in enumerate(pages, 1):
        html += (
            f"<section><header><b>neskit / {version}</b>"
            f"<span>Локальная версия · {i} / {len(pages)}</span></header>{body}</section>"
        )
    target = Path("dist") / f"neskit-{version}-overview-ru.pdf"
    target.parent.mkdir(exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            channel=os.getenv("BROWSER_CHANNEL", "chrome"),
            args=["--disable-gpu"],
        )
        page = browser.new_page(offline=True)
        page.set_content(html + "</body></html>")
        page.emulate_media(media="print")
        page.evaluate("async () => Promise.all([...document.images].map(i=>i.decode()))")
        assert page.evaluate("""() => [...document.querySelectorAll('section')].every(
            s=>s.scrollHeight<=s.clientHeight && s.scrollWidth<=s.clientWidth)""")
        page.pdf(path=target, prefer_css_page_size=True, print_background=True)
        browser.close()
    print(target)


if __name__ == "__main__":
    main()
