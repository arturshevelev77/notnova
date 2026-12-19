// NotNova MemSaver — чистит память и выгружает фоновые вкладки,
// когда окно не в фокусе или нет действий пользователя дольше notnova.memsaver.idleMs.
// Вкладки не закрываются: выгруженная вкладка перезагружается при переключении на неё.
var NNMemSaver = (function () {
  const PREF_ON = "notnova.memsaver.enabled";
  const PREF_IDLE = "notnova.memsaver.idleMs";
  const ACTIVITY = ["mousedown", "keydown", "wheel", "mousemove"];
  const states = new WeakMap();

  function enabled() {
    try { return Services.prefs.getBoolPref(PREF_ON, true); } catch (e) { return true; }
  }
  function idleMs() {
    try { return Services.prefs.getIntPref(PREF_IDLE, 5000); } catch (e) { return 5000; }
  }

  function cleanup(win) {
    if (!enabled() || !win || win.closed) return;
    try {
      Components.utils.forceGC();
      Components.utils.forceCC();
    } catch (e) {}
    try {
      // Сброс кэшей; с browser.tabs.unloadOnLowMemory=true Firefox выгружает фоновые вкладки.
      Services.obs.notifyObservers(null, "memory-pressure", "low-memory");
    } catch (e) {}
    try {
      const gb = win.gBrowser;
      if (!gb || typeof gb.discardBrowser !== "function") return;
      for (const tab of gb.tabs) {
        if (tab.selected || tab.pinned || tab.soundPlaying || tab.hasAttribute("pending")) continue;
        try { gb.discardBrowser(tab, true); } catch (e) {}
      }
    } catch (e) {}
  }

  function attach(win) {
    if (!win || states.has(win)) return;
    const st = { timer: null };
    states.set(win, st);
    const arm = () => {
      win.clearTimeout(st.timer);
      st.timer = win.setTimeout(() => cleanup(win), idleMs());
    };
    for (const ev of ACTIVITY) win.addEventListener(ev, arm, true);
    win.addEventListener("focus", arm, true);
    win.addEventListener("blur", () => {
      win.clearTimeout(st.timer);
      st.timer = win.setTimeout(() => cleanup(win), 1000);
    }, true);
    arm();
  }

  const en = Services.wm.getEnumerator("navigator:browser");
  while (en.hasMoreElements()) {
    const w = en.getNext();
    if (w.document && w.document.readyState === "complete") attach(w);
  }
  Services.obs.addObserver({ observe(subject) { attach(subject); } }, "browser-delayed-startup-finished");

  return { attach, cleanup };
})();
