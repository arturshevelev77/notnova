// NotNova Browser — твики по умолчанию.
// Загружается из autoconfig (notnova.cfg) через defaultPref(): значения перекрывают
// firefox.js из omni.ja, но остаются обычными default-prefs — их можно менять в about:config.

// ---------------------------------------------------------------------------
// RAM: меньше процессов и агрессивнее выгрузка вкладок
// ---------------------------------------------------------------------------
// Ограничиваем число контентных процессов (по умолчанию Firefox берёт до 8).
defaultPref("dom.ipc.processCount", 2);
// Без предзапуска процесса контента и без Fission (отдельный процесс на каждый сайт).
defaultPref("dom.ipc.processPrelaunch.enabled", false);
defaultPref("fission.autostart", false);
// Короче история назад/вперёд в каждой вкладке (меньше памяти на вкладку).
defaultPref("browser.sessionhistory.max_entries", 10);
// Меньше памяти на графику: программная отрисовка вместо GPU-процесса и LLVM-шейдеров.
defaultPref("layers.acceleration.disabled", true);
defaultPref("gfx.webrender.software", true);
defaultPref("gfx.webrender.all", false);
// Меньше кэшей изображений и JS-кучи.
defaultPref("image.cache.size", 2097152);
defaultPref("javascript.options.mem.high_water_mark", 8);
defaultPref("dom.ipc.processCount.extension", 1);
defaultPref("dom.ipc.processCount.file", 1);
// Расширения работают в родительском процессе — минус один процесс.
defaultPref("extensions.webextensions.remote", false);
// Служебные страницы не плодят отдельный привилегированный процесс.
defaultPref("browser.tabs.remote.separatePrivilegedContentProcess", false);
// Автовыгрузка вкладок при нехватке памяти и активнее ручное поднятие старых вкладок.
defaultPref("browser.tabs.unloadOnLowMemory", true);
defaultPref("browser.tabs.min_inactive_duration_before_unload", 300000);
// Не держим bfcache-снимки страниц (кнопка «Назад» перезагрузит страницу).
defaultPref("browser.sessionhistory.max_total_viewers", 0);
// Урезаем кеши в памяти.
defaultPref("browser.cache.memory.capacity", 32768);
defaultPref("media.memory_cache_max_size", 16384);
// Реже пишем сессию на диск.
defaultPref("browser.sessionstore.interval", 60000);

// ---------------------------------------------------------------------------
// Твики: чистим лишнее, отключаем телеметрию, рекламу и ИИ-фичи
// ---------------------------------------------------------------------------
defaultPref("toolkit.telemetry.enabled", false);
defaultPref("toolkit.telemetry.unified", false);
defaultPref("toolkit.telemetry.reportingpolicy.firstRun", false);
defaultPref("datareporting.healthreport.uploadEnabled", false);
defaultPref("datareporting.policy.dataSubmissionEnabled", false);
defaultPref("browser.ping-centre.telemetry", false);
defaultPref("app.shield.optoutstudies.enabled", false);
defaultPref("browser.discovery.enabled", false);
defaultPref("browser.tabs.crashReporting.sendReport", false);
defaultPref("breakpad.reportURL", "");

defaultPref("extensions.pocket.enabled", false);
defaultPref("browser.newtabpage.activity-stream.showSponsored", false);
defaultPref("browser.newtabpage.activity-stream.showSponsoredTopSites", false);
defaultPref("browser.newtabpage.activity-stream.feeds.telemetry", false);
defaultPref("browser.newtabpage.activity-stream.feeds.snippets", false);
defaultPref("browser.newtabpage.activity-stream.feeds.section.topstories", false);
defaultPref("browser.urlbar.quicksuggest.enabled", false);
defaultPref("browser.urlbar.suggest.quicksuggest.sponsored", false);
defaultPref("browser.urlbar.suggest.quicksuggest.nonsponsored", false);
defaultPref("browser.urlbar.trending.featureGate", false);
defaultPref("browser.ml.enable", false);
defaultPref("browser.ml.chat.enabled", false);
defaultPref("browser.ml.linkPreview.enabled", false);

// Обновления и приветственные страницы отключены (сборка неофициальная).
defaultPref("app.update.enabled", false);
defaultPref("app.update.auto", false);
defaultPref("app.update.background.enabled", false);
defaultPref("browser.startup.homepage_override.mstone", "ignore");
defaultPref("browser.aboutwelcome.enabled", true);
defaultPref("browser.shell.checkDefaultBrowser", false);
// Не показываем мастер первого запуска Zen (он всё равно с брендингом Zen).
defaultPref("zen.welcome-screen.seen", false);
// Язык интерфейса по умолчанию — русский (локаль ru входит в сборку).
defaultPref("intl.locale.requested", "ru");
defaultPref("termsofuse.bypassNotification", true);

// UI-твики
defaultPref("browser.compactmode.show", true);
defaultPref("browser.tabs.closeWindowWithLastTab", false);
defaultPref("browser.tabs.warnOnClose", false);
defaultPref("browser.download.alwaysOpenPanel", false);
defaultPref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
defaultPref("xpinstall.signatures.required", false);

// ---------------------------------------------------------------------------
// FastProxy (chrome JS из autoconfig)
// ---------------------------------------------------------------------------
defaultPref("notnova.fastproxy.active", "");
defaultPref("notnova.fastproxy.list", "[]");
defaultPref("notnova.fastproxy.best", "");
defaultPref("notnova.fastproxy.latency", "{}");
defaultPref("notnova.fastproxy.timeoutMs", 6000);
defaultPref("notnova.fastproxy.debug", false);
defaultPref("notnova.fastproxy.testUrls", "");

// ---------------------------------------------------------------------------
// MemSaver: очистка памяти и выгрузка фоновых вкладок
// ---------------------------------------------------------------------------
defaultPref("notnova.memsaver.enabled", true);
defaultPref("notnova.memsaver.idleMs", 5000);

// ---------------------------------------------------------------------------
// Жёсткие лимиты памяти для тяжёлых сайтов (YouTube, Reddit, Gemini)
// ---------------------------------------------------------------------------
// Кэш видеопотока: 16 МБ вместо сотен.
defaultPref("media.cache_size", 16384);
// Удалять просмотренные куски видео из памяти раньше (16 МБ).
defaultPref("media.mediasource.eviction_threshold", 16777216);
// Защита от трекеров на максимум.
defaultPref("browser.contentblocking.category", "strict");
// Не предзагружать ссылки и DNS в фоне (меньше сетевого мусора в памяти).
defaultPref("network.prefetch-next", false);
defaultPref("network.dns.disablePrefetch", true);
// WebGL отключён: экономит память, но сломает карты и 3D-сайты.
defaultPref("webgl.disabled", true);
