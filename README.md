<p align="center">
  <img src="branding/png/notnova-256.png" alt="NotNova logo" width="128" height="128">
</p>

<h1 align="center">NotNova</h1>

**NotNova** — форк [Zen Browser](https://github.com/zen-browser/desktop) (на базе Firefox). Проект добавляет собственную тему оформления в стиле Material You, твики производительности и приватности, а также модуль **FastProxy** для быстрого выбора прокси.

Версия: 1.27.1b (см. `VERSION`).

## Что внутри

- `theme/` — тема `notnova-material.css`, палитры (green, blue, pink, orange, teal) и генератор `gen_palette.py`.
- `prefs/` — настройки по умолчанию: экономия RAM, отключение телеметрии, рекламы и ИИ-функций, отключение автообновлений (сборка неофициальная).
- `autoconfig/` — `notnova.cfg`, который загружает настройки и модули при старте.
- `fastproxy/` — модуль FastProxy: кнопка на панели инструментов и в меню приложения, панель выбора прокси, автоматический выбор по задержке.
- `branding/` — логотипы и иконки.
- `build/` — скрипты сборки и установки для Linux и Windows.

## Лицензия

Наследует лицензию Zen Browser / Firefox (MPL 2.0). Логотип Zen и торговые марки принадлежат их владельцам.
