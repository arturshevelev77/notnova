/* NotNova FastProxy — встроенный быстрый переключатель прокси.
 *
 * Загружается из autoconfig (notnova.cfg) при старте браузера.
 * Не требует подписи расширений и не устанавливается в профиль.
 *
 * Возможности:
 *   - режимы: «Как в Firefox» / «Напрямую» / «Авто (самый быстрый)» / конкретный прокси;
 *   - свои HTTP(S)- и SOCKS5-прокси (без авторизации);
 *   - авто-тест: последовательно замеряет задержку через каждый прокси и выбирает лучший;
 *   - выбор запоминается в prefs и применяется при следующих запусках;
 *   - кнопка на панели + пункт в меню приложения.
 */
(function () {
  "use strict";

  // `Services` and `Components` are already globals in the autoconfig sandbox.
  // `CustomizableUI` is not importable as a module in Firefox 162+, it lives on
  // each browser window (win.CustomizableUI), so it is read from there.

  const HTML_NS = "http://www.w3.org/1999/xhtml";
  const WIDGET_ID = "notnova-fastproxy-button";
  const PANEL_ID = "notnova-fastproxy-panel";
  const MENU_ID = "appMenu-notnova-fastproxy-button";

  const P_LIST = "notnova.fastproxy.list";
  const P_ACTIVE = "notnova.fastproxy.active"; // "" | "direct" | "auto" | <proxy id>
  const P_BEST = "notnova.fastproxy.best";
  const P_LATENCY = "notnova.fastproxy.latency";
  const P_TIMEOUT = "notnova.fastproxy.timeoutMs";
  const P_DEBUG = "notnova.fastproxy.debug";
  const P_TARGETS = "notnova.fastproxy.testUrls";

  const DEFAULT_TARGETS = [
    "https://cp.cloudflare.com/generate_204",
    "https://www.gstatic.com/generate_204",
  ];

  let widgetCreated = false;
  let testHooksDone = false;
  let debugSeq = 0;

  // ------------------------------------------------------------------ helpers

  function debugLog(msg) {
    try {
      const envOn = Services.env && Services.env.get("NOTNOVA_DEBUG") === "1";
      if (!envOn && !Services.prefs.getBoolPref(P_DEBUG, false)) return;
      const file = Services.dirsvc.get("ProfD", Components.interfaces.nsIFile);
      file.append("notnova-fastproxy.log");
      const fos = Components.classes["@mozilla.org/network/file-output-stream;1"]
        .createInstance(Components.interfaces.nsIFileOutputStream);
      fos.init(file, 0x02 | 0x08 | 0x10, 0o644, 0);
      const conv = Components.classes["@mozilla.org/intl/converter-output-stream;1"]
        .createInstance(Components.interfaces.nsIConverterOutputStream);
      conv.init(fos, "UTF-8");
      conv.writeString(`${new Date().toISOString()} [${++debugSeq}] ${msg}\n`);
      conv.close();
    } catch (e) {
      /* логирование не должно ломать работу */
    }
  }

  function readJSONPref(name, fallback) {
    try {
      const raw = Services.prefs.getStringPref(name, "");
      if (!raw) return fallback;
      const value = JSON.parse(raw);
      return value === null || value === undefined ? fallback : value;
    } catch (e) {
      return fallback;
    }
  }

  function writeJSONPref(name, value) {
    Services.prefs.setStringPref(name, JSON.stringify(value));
  }

  function getList() {
    const list = readJSONPref(P_LIST, []);
    if (!Array.isArray(list)) return [];
    return list.filter(
      (p) =>
        p &&
        typeof p.id === "string" &&
        typeof p.host === "string" &&
        p.host &&
        Number.isInteger(p.port) &&
        p.port > 0 &&
        p.port < 65536
    );
  }

  function saveList(list) {
    writeJSONPref(P_LIST, list);
  }

  function getLatency() {
    const lat = readJSONPref(P_LATENCY, {});
    return lat && typeof lat === "object" ? lat : {};
  }

  function getTargets() {
    const raw = Services.prefs.getStringPref(P_TARGETS, "");
    if (raw) {
      const list = raw
        .split(/[\s,]+/)
        .map((s) => s.trim())
        .filter((s) => /^https?:\/\//i.test(s));
      if (list.length) return list;
    }
    return DEFAULT_TARGETS.slice();
  }

  function label(p) {
    const name = p.name && p.name.trim() ? p.name.trim() : p.host;
    return `${name} (${p.type === "socks5" ? "SOCKS5" : "HTTP"} ${p.host}:${p.port})`;
  }

  function shortAddr(p) {
    return `${p.type === "socks5" ? "socks5" : "http"}://${p.host}:${p.port}`;
  }

  function fmtMs(ms) {
    if (ms === null || ms === undefined) return "—";
    if (!Number.isFinite(ms)) return "нет ответа";
    return `${Math.round(ms)} мс`;
  }

  function el(doc, tag, attrs, text) {
    const node = doc.createElementNS(HTML_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") {
          node.addEventListener(k.slice(2).toLowerCase(), v);
        } else node.setAttribute(k, v === true ? "" : String(v));
      }
    }
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // ----------------------------------------------------------- proxy plumbing

  function applyProxy(proxy) {
    const p = Services.prefs;
    if (!proxy) {
      p.setIntPref("network.proxy.type", 0);
      return;
    }
    p.setStringPref("network.proxy.no_proxies_on", "localhost, 127.0.0.1, ::1");
    if (proxy.type === "socks5") {
      p.setIntPref("network.proxy.type", 1);
      p.setStringPref("network.proxy.socks", proxy.host);
      p.setIntPref("network.proxy.socks_port", proxy.port);
      p.setIntPref("network.proxy.socks_version", 5);
      p.setBoolPref("network.proxy.socks_remote_dns", true);
      p.setStringPref("network.proxy.http", "");
      p.setIntPref("network.proxy.http_port", 0);
      p.setStringPref("network.proxy.ssl", "");
      p.setIntPref("network.proxy.ssl_port", 0);
      p.setBoolPref("network.proxy.share_proxy_settings", false);
    } else {
      p.setIntPref("network.proxy.type", 1);
      p.setStringPref("network.proxy.http", proxy.host);
      p.setIntPref("network.proxy.http_port", proxy.port);
      p.setStringPref("network.proxy.ssl", proxy.host);
      p.setIntPref("network.proxy.ssl_port", proxy.port);
      p.setBoolPref("network.proxy.share_proxy_settings", true);
      p.setStringPref("network.proxy.socks", "");
      p.setIntPref("network.proxy.socks_port", 0);
    }
    debugLog(
      `applyProxy ${proxy.type}://${proxy.host}:${proxy.port} -> ` +
        JSON.stringify(snapshotProxyPrefs())
    );
  }

  function snapshotProxyPrefs() {
    const p = Services.prefs;
    const getStr = (n, d = "") => {
      try {
        return p.getStringPref(n, d);
      } catch (e) {
        return d;
      }
    };
    const getInt = (n, d = 0) => {
      try {
        return p.getIntPref(n, d);
      } catch (e) {
        return d;
      }
    };
    const getBool = (n, d = false) => {
      try {
        return p.getBoolPref(n, d);
      } catch (e) {
        return d;
      }
    };
    return {
      type: getInt("network.proxy.type", 5),
      http: getStr("network.proxy.http"),
      http_port: getInt("network.proxy.http_port"),
      ssl: getStr("network.proxy.ssl"),
      ssl_port: getInt("network.proxy.ssl_port"),
      socks: getStr("network.proxy.socks"),
      socks_port: getInt("network.proxy.socks_port"),
      socks_version: getInt("network.proxy.socks_version", 5),
      socks_remote_dns: getBool("network.proxy.socks_remote_dns"),
      share: getBool("network.proxy.share_proxy_settings"),
      no_proxies_on: getStr("network.proxy.no_proxies_on"),
    };
  }

  function restoreProxyPrefs(s) {
    const p = Services.prefs;
    p.setStringPref("network.proxy.http", s.http);
    p.setIntPref("network.proxy.http_port", s.http_port);
    p.setStringPref("network.proxy.ssl", s.ssl);
    p.setIntPref("network.proxy.ssl_port", s.ssl_port);
    p.setStringPref("network.proxy.socks", s.socks);
    p.setIntPref("network.proxy.socks_port", s.socks_port);
    p.setIntPref("network.proxy.socks_version", s.socks_version);
    p.setBoolPref("network.proxy.socks_remote_dns", s.socks_remote_dns);
    p.setBoolPref("network.proxy.share_proxy_settings", s.share);
    p.setStringPref("network.proxy.no_proxies_on", s.no_proxies_on);
    p.setIntPref("network.proxy.type", s.type);
  }

  /** Применяет сохранённый режим. При active === "" ничего не трогает. */
  function applyActive() {
    const active = Services.prefs.getStringPref(P_ACTIVE, "");
    if (active === "") return { mode: "unmanaged", proxy: null };
    if (active === "direct") {
      applyProxy(null);
      return { mode: "direct", proxy: null };
    }
    const list = getList();
    let proxy = null;
    if (active === "auto") {
      const bestId = Services.prefs.getStringPref(P_BEST, "");
      proxy = list.find((p) => p.id === bestId) || null;
    } else {
      proxy = list.find((p) => p.id === active) || null;
    }
    if (!proxy) {
      // Прокси удалён или тест ещё не проводился — не оставляем «мёртвый» прокси.
      applyProxy(null);
      return { mode: active, proxy: null, missing: true };
    }
    applyProxy(proxy);
    return { mode: active, proxy };
  }

  function activeSummary() {
    const active = Services.prefs.getStringPref(P_ACTIVE, "");
    const latency = getLatency();
    if (active === "") {
      return {
        text: "Не управляется — используются настройки прокси из Firefox.",
        state: "",
      };
    }
    if (active === "direct") {
      return { text: "Напрямую — соединение без прокси.", state: "ok" };
    }
    const list = getList();
    if (active === "auto") {
      const p = list.find((x) => x.id === Services.prefs.getStringPref(P_BEST, ""));
      if (!p) {
        return {
          text: "Авто: тест ещё не проводился. Нажмите «Тест всех».",
          state: "warn",
        };
      }
      return {
        text: `Авто → ${label(p)} · ${fmtMs(latency[p.id])}`,
        state: "ok",
      };
    }
    const p = list.find((x) => x.id === active);
    if (!p) {
      return {
        text: "Выбранный прокси удалён — соединение идёт напрямую.",
        state: "warn",
      };
    }
    return { text: `Активен: ${label(p)} · ${fmtMs(latency[p.id])}`, state: "ok" };
  }

  // ------------------------------------------------------------- UI: skeleton

  function ensurePanel(win) {
    if (win.__notnovaFP) return win.__notnovaFP;
    const doc = win.document;

    let panel = doc.getElementById(PANEL_ID);
    if (!panel) {
      panel = doc.createXULElement("panel");
      panel.id = PANEL_ID;
      panel.setAttribute("type", "arrow");
      panel.setAttribute("orient", "vertical");
      panel.setAttribute("role", "group");
      panel.setAttribute("consumeoutsideclicks", "true");
      panel.setAttribute("position", "bottomcenter topleft");
      const popupSet = doc.getElementById("mainPopupSet") || doc.documentElement;
      popupSet.appendChild(panel);
    }

    const root = el(doc, "div", { class: "nnfp-panel" });

    // header
    const header = el(doc, "div", { class: "nnfp-header" });
    header.appendChild(el(doc, "div", { class: "nnfp-logo" }));
    const titles = el(doc, "div");
    titles.appendChild(el(doc, "h2", { class: "nnfp-title", text: "FastProxy" }));
    titles.appendChild(el(doc, "p", { class: "nnfp-sub", text: "NotNova · быстрый выбор прокси" }));
    header.appendChild(titles);
    root.appendChild(header);

    const status = el(doc, "div", { class: "nnfp-status" });
    root.appendChild(status);

    const rows = el(doc, "div", { class: "nnfp-rows" });
    root.appendChild(rows);

    const actions = el(doc, "div", { class: "nnfp-actions" });
    const btnTest = el(doc, "button", { class: "nnfp-btn", type: "button", "data-primary": "true" }, "Тест всех");
    const btnAdd = el(doc, "button", { class: "nnfp-btn", type: "button" }, "＋ Добавить");
    actions.appendChild(btnTest);
    actions.appendChild(btnAdd);
    root.appendChild(actions);

    // add form
    const form = el(doc, "div", { class: "nnfp-form" });
    const grid = el(doc, "div", { class: "nnfp-grid" });
    const mkField = (labelText, input, span) => {
      const field = el(doc, "label", { class: "nnfp-field", "data-span": span ? "2" : null });
      field.appendChild(el(doc, "span", null, labelText));
      field.appendChild(input);
      return field;
    };
    const inName = el(doc, "input", { class: "nnfp-input", type: "text", placeholder: "Германия, хостера…", maxlength: "40", autocomplete: "off" });
    const inType = el(doc, "select", { class: "nnfp-select" });
    inType.appendChild(el(doc, "option", { value: "http" }, "HTTP / HTTPS"));
    inType.appendChild(el(doc, "option", { value: "socks5" }, "SOCKS5"));
    const inHost = el(doc, "input", { class: "nnfp-input", type: "text", placeholder: "1.2.3.4 или proxy.example", autocomplete: "off", spellcheck: "false" });
    const inPort = el(doc, "input", { class: "nnfp-input", type: "number", placeholder: "8080", min: "1", max: "65535", inputmode: "numeric" });
    grid.appendChild(mkField("Название", inName, true));
    grid.appendChild(mkField("Тип", inType, false));
    grid.appendChild(mkField("Порт", inPort, false));
    grid.appendChild(mkField("Хост", inHost, true));
    form.appendChild(grid);
    form.appendChild(el(doc, "p", { class: "nnfp-hint", text: "Прокси без логина/пароля. Конфигурация хранится в prefs профиля (notnova.fastproxy.list)." }));
    const formActions = el(doc, "div", { class: "nnfp-actions" });
    const btnSave = el(doc, "button", { class: "nnfp-btn", type: "button", "data-primary": "true" }, "Сохранить");
    const btnCancel = el(doc, "button", { class: "nnfp-btn", type: "button" }, "Отмена");
    formActions.appendChild(btnSave);
    formActions.appendChild(btnCancel);
    form.appendChild(formActions);
    root.appendChild(form);

    const footer = el(doc, "div", { class: "nnfp-footer" });
    footer.appendChild(el(doc, "span", { text: "Тест: Cloudflare / Google · таймаут 6 с" }));
    const kbd = el(doc, "span");
    kbd.appendChild(el(doc, "span", { class: "nnfp-kbd", text: "Alt+Shift+P" }));
    footer.appendChild(kbd);
    root.appendChild(footer);

    panel.appendChild(root);

    const fp = {
      win,
      doc,
      panel,
      root,
      status,
      rows,
      form,
      btnTest,
      btnAdd,
      btnSave,
      btnCancel,
      inName,
      inType,
      inHost,
      inPort,
      testing: false,
      testingId: null,
      testingDone: false,
      lastResults: null,
      statusOverride: null,
    };
    win.__notnovaFP = fp;

    // --- events
    btnAdd.addEventListener("click", () => {
      fp.form.setAttribute("data-open", fp.form.getAttribute("data-open") === "true" ? "false" : "true");
      if (fp.form.getAttribute("data-open") === "true") fp.inName.focus();
    });
    btnCancel.addEventListener("click", () => {
      fp.form.setAttribute("data-open", "false");
    });
    btnSave.addEventListener("click", () => saveNewProxy(fp));
    form.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        saveNewProxy(fp);
      }
    });
    btnTest.addEventListener("click", () => autoSelect(fp));
    panel.addEventListener("popupshown", () => refreshUI(fp));
    panel.addEventListener("popuphidden", () => {
      fp.form.setAttribute("data-open", "false");
    });

    // Alt+Shift+P — открыть/закрыть панель
    win.addEventListener("keydown", (e) => {
      if (e.altKey && e.shiftKey && !e.ctrlKey && !e.metaKey && e.code === "KeyP") {
        e.preventDefault();
        togglePanel(win, doc.getElementById("PanelUI-menu-button"));
      }
    });

    // Меню приложения строится лениво, поэтому пункт добавляем при каждом открытии.
    const appMenu = doc.getElementById("appMenu-popup");
    if (appMenu) {
      appMenu.addEventListener("popupshown", () => {
        try {
          addAppMenuItem(win);
        } catch (e) {
          debugLog("addAppMenuItem on popupshown: " + e);
        }
      });
    }

    return fp;
  }

  // ---------------------------------------------------------------- UI: render

  function setStatus(fp, text, state) {
    fp.statusOverride = { text, state: state || "" };
    fp.status.textContent = text;
    fp.status.setAttribute("data-state", state || "");
  }

  function resetStatus(fp) {
    fp.statusOverride = null;
    const s = activeSummary();
    fp.status.textContent = s.text;
    fp.status.setAttribute("data-state", s.state || "");
  }

  function makeRow(fp, { key, title, subtitle, active, badge, onSelect, onDelete }) {
    const doc = fp.doc;
    const item = el(doc, "div", { class: "nnfp-item" });
    const row = el(doc, "button", {
      class: "nnfp-row",
      type: "button",
      "aria-pressed": active ? "true" : "false",
      "data-key": key,
    });
    row.appendChild(el(doc, "span", { class: "nnfp-dot" }));
    const main = el(doc, "span", { class: "nnfp-row-main" });
    main.appendChild(el(doc, "span", { class: "nnfp-row-name", text: title }));
    main.appendChild(el(doc, "span", { class: "nnfp-row-addr", text: subtitle }));
    row.appendChild(main);
    if (badge) {
      row.appendChild(
        el(doc, "span", {
          class: "nnfp-badge",
          text: badge.text,
          "data-good": badge.good ? "true" : null,
        })
      );
    }
    row.addEventListener("click", onSelect);
    item.appendChild(row);
    if (onDelete) {
      const del = el(doc, "button", {
        class: "nnfp-del",
        type: "button",
        title: "Удалить прокси",
        "aria-label": "Удалить прокси",
      }, "×");
      del.addEventListener("click", (e) => {
        e.stopPropagation();
        onDelete();
      });
      item.appendChild(del);
    }
    return item;
  }

  function renderRows(fp) {
    const list = getList();
    const active = Services.prefs.getStringPref(P_ACTIVE, "");
    const bestId = Services.prefs.getStringPref(P_BEST, "");
    const latency = fp.lastResults || getLatency();
    const rows = fp.rows;
    rows.textContent = "";

    const selectAndClose = (key) => () => selectMode(fp, key);

    rows.appendChild(
      makeRow(fp, {
        key: "unmanaged",
        title: "Как в Firefox",
        subtitle: "не вмешиваться в настройки прокси браузера",
        active: active === "",
        onSelect: selectAndClose("unmanaged"),
      })
    );
    rows.appendChild(
      makeRow(fp, {
        key: "direct",
        title: "Напрямую",
        subtitle: "без прокси",
        active: active === "direct",
        onSelect: selectAndClose("direct"),
      })
    );
    const bestProxy = list.find((p) => p.id === bestId);
    rows.appendChild(
      makeRow(fp, {
        key: "auto",
        title: "Авто — самый быстрый",
        subtitle: bestProxy ? `сейчас: ${bestProxy.name || bestProxy.host}` : "тест всех прокси и выбор лучшего",
        active: active === "auto",
        badge: bestProxy
          ? { text: fmtMs(latency[bestProxy.id]), good: true }
          : null,
        onSelect: selectAndClose("auto"),
      })
    );

    for (const proxy of list) {
      let badge = null;
      if (fp.testing && fp.testingId === proxy.id) {
        badge = { text: "…", good: false };
      } else if (latency[proxy.id] !== undefined) {
        const ms = latency[proxy.id];
        badge = { text: fmtMs(ms), good: Number.isFinite(ms) };
      }
      rows.appendChild(
        makeRow(fp, {
          key: proxy.id,
          title: proxy.name || proxy.host,
          subtitle: shortAddr(proxy),
          active: active === proxy.id,
          badge,
          onSelect: () => selectMode(fp, proxy.id),
          onDelete: () => deleteProxy(fp, proxy.id),
        })
      );
    }

    fp.btnTest.disabled = fp.testing || list.length === 0;
    fp.btnAdd.disabled = fp.testing;
  }

  function refreshUI(fp) {
    renderRows(fp);
    if (!fp.statusOverride) resetStatus(fp);
    else {
      fp.status.textContent = fp.statusOverride.text;
      fp.status.setAttribute("data-state", fp.statusOverride.state || "");
    }
    syncButton(fp.win);
  }

  function syncButton(win) {
    const active = Services.prefs.getStringPref(P_ACTIVE, "");
    const btn = win.document.getElementById(WIDGET_ID);
    if (btn) {
      if (active && active !== "direct") btn.setAttribute("data-active", "true");
      else btn.removeAttribute("data-active");
      btn.setAttribute(
        "tooltiptext",
        active && active !== "direct" ? `NotNova FastProxy: ${activeSummary().text}` : "NotNova FastProxy"
      );
    }
  }

  // ------------------------------------------------------------- UI: actions

  function selectMode(fp, key) {
    if (fp.testing) return;
    const p = Services.prefs;
    if (key === "unmanaged") {
      p.setStringPref(P_ACTIVE, "");
      fp.statusOverride = { text: "FastProxy больше не управляет прокси — используются настройки Firefox.", state: "" };
    } else if (key === "direct") {
      p.setStringPref(P_ACTIVE, "direct");
      applyProxy(null);
      fp.statusOverride = { text: "Готово: соединение напрямую, без прокси.", state: "ok" };
    } else if (key === "auto") {
      const bestId = p.getStringPref(P_BEST, "");
      const best = getList().find((x) => x.id === bestId);
      if (!best) {
        fp.statusOverride = { text: "Авто: сначала запустите «Тест всех» — нужен хотя бы один рабочий прокси.", state: "warn" };
      } else {
        p.setStringPref(P_ACTIVE, "auto");
        applyProxy(best);
        fp.statusOverride = { text: `Авто: применён ${label(best)} · ${fmtMs(getLatency()[best.id])}.`, state: "ok" };
      }
    } else {
      const proxy = getList().find((x) => x.id === key);
      if (!proxy) return;
      p.setStringPref(P_ACTIVE, key);
      applyProxy(proxy);
      fp.statusOverride = { text: `Готово: трафик идёт через ${label(proxy)}.`, state: "ok" };
    }
    refreshUI(fp);
    closeSoon(fp);
  }

  function deleteProxy(fp, id) {
    if (fp.testing) return;
    const p = Services.prefs;
    const list = getList().filter((x) => x.id !== id);
    saveList(list);
    const latency = getLatency();
    delete latency[id];
    writeJSONPref(P_LATENCY, latency);
    if (p.getStringPref(P_BEST, "") === id) p.setStringPref(P_BEST, "");
    const active = p.getStringPref(P_ACTIVE, "");
    if (active === id) {
      p.setStringPref(P_ACTIVE, "direct");
      applyProxy(null);
      fp.statusOverride = { text: "Прокси удалён. Соединение переключено напрямую.", state: "warn" };
    } else {
      fp.statusOverride = { text: "Прокси удалён.", state: "" };
    }
    refreshUI(fp);
  }

  function saveNewProxy(fp) {
    const name = fp.inName.value.trim().slice(0, 40);
    const host = fp.inHost.value.trim();
    const port = Number.parseInt(fp.inPort.value, 10);
    const type = fp.inType.value === "socks5" ? "socks5" : "http";

    if (!host || /\s/.test(host) || host.length > 253) {
      setStatus(fp, "Укажите хост прокси (IP или домен, без пробелов).", "warn");
      fp.inHost.focus();
      return;
    }
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      setStatus(fp, "Порт должен быть числом от 1 до 65535.", "warn");
      fp.inPort.focus();
      return;
    }
    const list = getList();
    if (list.some((x) => x.host === host && x.port === port && x.type === type)) {
      setStatus(fp, "Такой прокси уже есть в списке.", "warn");
      return;
    }
    const id = `p${Date.now().toString(36)}${Math.floor(Math.random() * 1e4).toString(36)}`;
    list.push({ id, name, type, host, port });
    saveList(list);
    fp.inName.value = "";
    fp.inHost.value = "";
    fp.inPort.value = "";
    fp.inType.value = "http";
    fp.form.setAttribute("data-open", "false");
    setStatus(fp, `Добавлено: ${label({ name, type, host, port })}. Нажмите «Тест всех» или выберите его в списке.`, "ok");
    refreshUI(fp);
  }

  function closeSoon(fp) {
    try {
      fp.win.setTimeout(() => {
        try {
          if (fp.panel.state === "open") fp.panel.hidePopup();
        } catch (e) {}
      }, 450);
    } catch (e) {}
  }

  // ------------------------------------------------------------- speed test

  async function measure(win, proxy) {
    const timeout = Math.max(1000, Services.prefs.getIntPref(P_TIMEOUT, 6000));
    const targets = getTargets();
    const Controller = win.AbortController;
    const ctrl = new Controller();
    const timer = win.setTimeout(() => {
      try {
        ctrl.abort();
      } catch (e) {}
    }, timeout);

    applyProxy(proxy);
    const t0 = win.performance.now();
    try {
      for (const url of targets) {
        try {
          await win.fetch(url, {
            mode: "no-cors",
            cache: "no-store",
            credentials: "omit",
            redirect: "manual",
            signal: ctrl.signal,
          });
          return Math.round(win.performance.now() - t0);
        } catch (e) {
          if (ctrl.signal.aborted) return Infinity;
          // пробуем следующий URL
        }
      }
      return Infinity;
    } catch (e) {
      return Infinity;
    } finally {
      try {
        win.clearTimeout(timer);
      } catch (e) {}
    }
  }

  async function autoSelect(fp) {
    if (fp.testing) return;
    const list = getList();
    if (!list.length) {
      setStatus(fp, "Список пуст — нажмите «＋ Добавить» и укажите прокси.", "warn");
      return;
    }
    const prevMode = Services.prefs.getStringPref(P_ACTIVE, "");
    const prevPrefs = snapshotProxyPrefs();
    fp.testing = true;
    fp.lastResults = {};
    fp.statusOverride = null;
    let best = null;
    debugLog(`auto test started, proxies=${list.length}`);

    for (const proxy of list) {
      fp.testingId = proxy.id;
      fp.lastResults[proxy.id] = undefined;
      setStatus(fp, `Проверяю ${label(proxy)}…`, "");
      renderRows(fp);
      // Даём прокси-сервису применить новые prefs перед запросом.
      await new Promise((resolve) => fp.win.setTimeout(resolve, 30));
      const ms = await measure(fp.win, proxy);
      const value = Number.isFinite(ms) ? ms : null;
      fp.lastResults[proxy.id] = value;
      debugLog(`measured ${shortAddr(proxy)} => ${value === null ? "fail" : value + "ms"}`);
      if (value !== null && (!best || value < fp.lastResults[best.id])) best = proxy;
      renderRows(fp);
    }

    fp.testing = false;
    fp.testingId = null;
    fp.testingDone = true;

    const results = {};
    for (const [id, ms] of Object.entries(fp.lastResults)) results[id] = ms;
    writeJSONPref(P_LATENCY, results);
    fp.lastResults = null;

    if (!best) {
      // Ничего не работает — возвращаем прежний режим, чтобы не сломать сеть.
      if (prevMode === "") restoreProxyPrefs(prevPrefs);
      else if (prevMode === "direct") applyProxy(null);
      else applyActive();
      fp.statusOverride = {
        text: "Ни один прокси не ответил. Оставлен предыдущий режим.",
        state: "warn",
      };
      refreshUI(fp);
      return;
    }

    Services.prefs.setStringPref(P_BEST, best.id);
    Services.prefs.setStringPref(P_ACTIVE, "auto");
    applyProxy(best);
    fp.statusOverride = {
      text: `Авто: выбран ${label(best)} — ${fmtMs(results[best.id])}.`,
      state: "ok",
    };
    debugLog(`auto test winner: ${shortAddr(best)} (${results[best.id]}ms)`);
    refreshUI(fp);
  }

  // ------------------------------------------------------------- integration

  function ensureWidget(win) {
    if (widgetCreated) return;
    try {
      const CUI = win.CustomizableUI;
      if (!CUI) {
        debugLog("win.CustomizableUI is not available");
        return;
      }
      CUI.createWidget({
        id: WIDGET_ID,
        type: "button",
        defaultArea: CUI.AREA_NAVBAR,
        label: "FastProxy",
        tooltiptext: "NotNova FastProxy — быстрый выбор прокси",
        onCommand(event) {
          const target = event.target;
          const btn = (target.closest && target.closest(`#${WIDGET_ID}`)) || target;
          const w = btn.ownerGlobal || event.view;
          if (w) togglePanel(w, btn);
        },
        onCreated(node) {
          node.setAttribute("label", "FastProxy");
          node.setAttribute("tooltiptext", "NotNova FastProxy");
        },
      });
      widgetCreated = true;
      debugLog("CustomizableUI widget created");
    } catch (e) {
      // Например, виджет уже существует после перезагрузки скрипта.
      widgetCreated = true;
      debugLog("createWidget: " + e);
    }
  }

  function addAppMenuItem(win) {
    const doc = win.document;
    if (doc.getElementById(MENU_ID)) return true;
    const body = doc
      .getElementById("appMenu-mainView")
      ?.querySelector(".panel-subview-body");
    if (!body) return false;
    const item = doc.createXULElement("toolbarbutton");
    item.id = MENU_ID;
    item.className = "subviewbutton";
    item.setAttribute("label", "FastProxy");
    item.addEventListener("command", () => {
      try {
        win.PanelUI?.hide();
      } catch (e) {}
      win.setTimeout(() => {
        togglePanel(win, doc.getElementById("PanelUI-menu-button"));
      }, 80);
    });
    body.appendChild(item);
    debugLog("app menu item added");
    return true;
  }

  function togglePanel(win, anchor) {
    try {
      const fp = ensurePanel(win);
      if (fp.panel.state === "open") {
        fp.panel.hidePopup();
        return;
      }
      resetStatus(fp);
      renderRows(fp);
      syncButton(win);
      let a = anchor;
      try {
        if (!a || !a.isConnected || a.getBoundingClientRect().width === 0) {
          a = win.document.getElementById("PanelUI-menu-button");
        }
      } catch (e) {
        a = win.document.getElementById("PanelUI-menu-button");
      }
      if (a) fp.panel.openPopup(a, "bottomcenter topcenter", 0, 6, false, false);
      else fp.panel.openPopupAtScreen(120, 80, true);
    } catch (e) {
      debugLog("togglePanel failed: " + e + "\n" + (e && e.stack));
      try {
        Components.utils.reportError("NotNova FastProxy: " + e);
      } catch (e2) {}
    }
  }

  function onBrowserReady(win) {
    try {
      if (!win || !win.document) return;
      if (win.document.documentElement.getAttribute("windowtype") !== "navigator:browser") return;
      ensureWidget(win);
      addAppMenuItem(win);
      const fp = ensurePanel(win);
      const applied = applyActive();
      resetStatus(fp);
      renderRows(fp);
      syncButton(win);
      debugLog(`browser ready; active=${Services.prefs.getStringPref(P_ACTIVE, "")}; applied=${JSON.stringify({ mode: applied.mode, host: applied.proxy && applied.proxy.host, missing: !!applied.missing })}; theme=${win.getComputedStyle(win.document.documentElement).getPropertyValue("--nn-primary").trim()}`);
      maybeTestHooks(win, fp);
    } catch (e) {
      debugLog("onBrowserReady failed: " + e + "\n" + (e && e.stack));
      try {
        Components.utils.reportError("NotNova FastProxy: " + e);
      } catch (e2) {}
    }
  }

  /** Тестовые хуки (только при заданных env-переменных, для автотестов сборки). */
  function maybeTestHooks(win, fp) {
    if (testHooksDone) return;
    try {
      const openPanel = Services.env.get("NOTNOVA_TEST_OPEN_PANEL") === "1";
      const auto = Services.env.get("NOTNOVA_TEST_AUTOSELECT") === "1";
      if (!openPanel && !auto) return;
      testHooksDone = true;
      win.setTimeout(() => {
        togglePanel(win, win.document.getElementById("PanelUI-menu-button"));
        win.setTimeout(() => {
          const p = win.document.getElementById("notnova-fastproxy-panel");
          debugLog(`test hook: panel=${p && p.state}; rect=${p && JSON.stringify(p.getBoundingClientRect())}; activeWin=${Services.focus.activeWindow === win}`);
        }, 500);
        if (auto) win.setTimeout(() => autoSelect(fp), 1200);
      }, 1200);
    } catch (e) {
      debugLog("test hooks: " + e);
    }
  }

  // ------------------------------------------------------------------- start

  debugLog(
    "fastproxy.js loaded; app=" + Services.appinfo.name + " " + Services.appinfo.version +
      "; prefs: processCount=" + Services.prefs.getIntPref("dom.ipc.processCount", -1) +
      " unloadOnLowMemory=" + Services.prefs.getBoolPref("browser.tabs.unloadOnLowMemory", false) +
      " timeoutMs=" + Services.prefs.getIntPref("notnova.fastproxy.timeoutMs", -1) +
      " policies=" + Services.prefs.getBoolPref("browser.policies.applied", false)
  );
  try {
    Services.obs.addObserver(
      function observer(subject, topic) {
        if (topic === "browser-delayed-startup-finished") onBrowserReady(subject);
      },
      "browser-delayed-startup-finished"
    );
    // Окна, уже открытые к моменту загрузки автоконфига.
    const enumerator = Services.wm.getEnumerator("navigator:browser");
    while (enumerator.hasMoreElements()) {
      const win = enumerator.getNext();
      try {
        if (win.document && win.document.readyState === "complete") onBrowserReady(win);
      } catch (e) {}
    }
  } catch (e) {
    debugLog("startup failed: " + e + "\n" + (e && e.stack));
  }
})();
