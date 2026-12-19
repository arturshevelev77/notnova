// Загружает autoconfig-скрипт NotNova (FastProxy и пр.).
// Файл кладётся в <install>/defaults/pref/notnova-autoconfig.js
pref("general.config.filename", "notnova.cfg");
pref("general.config.obscure_value", 0);
// Autoconfig должен иметь доступ к chrome-привилегиям (нужно для FastProxy).
pref("general.config.sandbox_enabled", false);
