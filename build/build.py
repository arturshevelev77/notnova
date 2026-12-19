#!/usr/bin/env python3
"""NotNova Browser builder.

Takes the official Zen Browser build for Linux and/or Windows, rebrands it to
NotNova, injects the Material You theme, FastProxy (autoconfig chrome JS),
RAM/privacy/tweak defaults and produces ready-to-use archives.

Examples:
    python3 build/build.py --platform all
    python3 build/build.py --platform linux --palette theme/palettes/green.css
    python3 build/build.py --platform windows --proxies fastproxy/proxies.example.json
    python3 build/build.py --platform linux --src-linux /path/to/extracted/zen

Only Python 3.10+ stdlib is required (tar, xz, zip tools are used for archives).
"""
from __future__ import annotations

import argparse
import bz2
import json
import lzma
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "VERSION"
DEFAULT_VERSION = VERSION_FILE.read_text().strip() if VERSION_FILE.exists() else "1.27.1b"

BRAND = "NotNova"
BRAND_FULL = "NotNova Browser"
PROFILE_NAME = "notnova"

RELEASE_URL = "https://github.com/zen-browser/desktop/releases/download/{ver}/{asset}"
ASSETS = {
    "linux": "zen.linux-x86_64.tar.xz",
    "windows": "windows.mar",
}

BRAND_PROPERTIES = """brandShorterName=NotNova
brandShortName=NotNova
brandFullName=NotNova Browser
vendorShortName=NotNova
"""

BRAND_FTL = """-brand-shorter-name = NotNova
-brand-short-name = NotNova
-brand-full-name = NotNova Browser
-brand-product-name = NotNova Browser
-vendor-short-name = NotNova
trademarkInfo = { " " }
"""

FIREFOX_BRANDING_JS = """/* NotNova Browser branding defaults (replaces upstream Zen branding) */

pref("startup.homepage_override_url", "");

pref("app.update.promptWaitTime", 691200);
pref("app.update.url.manual", "");
pref("app.update.url.details", "");
pref("app.releaseNotesURL", "");
pref("app.releaseNotesURL.aboutDialog", "");
pref("app.releaseNotesURL.prompt", "");

pref("devtools.selfxss.count", 5);
"""

WORDMARK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 96" width="520" height="96">
  <defs>
    <linearGradient id="nn-wm" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#6750A4"/>
      <stop offset="0.55" stop-color="#7D5260"/>
      <stop offset="1" stop-color="#B3261E"/>
    </linearGradient>
  </defs>
  <text x="4" y="70" font-family="Roboto, 'Segoe UI', 'Noto Sans', sans-serif" font-size="70"
        font-weight="700" letter-spacing="-1.5" fill="url(#nn-wm)">NotNova</text>
</svg>
"""

POLICIES = {
    "policies": {
        "DisableAppUpdate": True,
        "DisableTelemetry": True,
        "DontCheckDefaultBrowser": True,
        "DefaultSerialGuardSetting": 3,
        "UserMessaging": {
            "WhatsNew": False,
            "ExtensionRecommendations": False,
            "FeatureRecommendations": False,
            "UrlbarInterventions": False,
            "SkipOnboarding": True,
            "MoreFromMozilla": False,
        },
    }
}

WINDOWS_README = """NotNova Browser (портативная сборка для Windows x64)
====================================================

Запуск:
  * notnova.exe            — обычный запуск (профиль в %APPDATA%\\NotNova)
  * NotNova.vbs            — запуск без мелькающего окна консоли (двойной клик)
  * NotNova.bat            — то же самое через bat-файл
  * Create-Shortcut.ps1    — создать ярлык на рабочем столе с иконкой NotNova:
        powershell -ExecutionPolicy Bypass -File .\\Create-Shortcut.ps1

Что внутри:
  * Material You тема (палитра меняется при пересборке: --palette)
  * FastProxy: кнопка-молния на панели или пункт «FastProxy» в меню (≡).
    Alt+Shift+P — открыть панель. Добавьте HTTP/HTTPS или SOCKS5 прокси
    (без логина/пароля), нажмите «Тест всех» — выберется самый быстрый.
  * RAM-твики: ограничение процессов, автовыгрузка вкладок, урезанные кеши.
  * Отключены телеметрия, реклама, ИИ-фичи и автообновления.

Важно:
  * Сборка неофициальная, не связана с Zen Browser / Mozilla.
  * Профиль хранится отдельно от Zen (папка NotNova) — данные Zen не затрагиваются.
  * Иконка в заголовке окна и на панели задач берётся из ресурсов notnova.exe
    и остаётся от Zen; в интерфейсе и на ярлыке используется иконка NotNova.
"""

LINUX_README = """NotNova Browser (Linux x86_64)
==============================

Портативный запуск:
  ./notnova                 — обёртка над notnova-bin
  ./notnova-bin             — сам браузер

Установка в домашний каталог (без root) + ярлык в меню приложений:
  ./integration/install.sh
  (или ./install.sh, если файл лежит в корне)

После установки: ~/.local/opt/notnova, ярлык «NotNova Browser».
Удаление: rm -rf ~/.local/opt/notnova ~/.local/share/applications/notnova.desktop

Что внутри:
  * Material You тема
  * FastProxy: кнопка-молния на панели или пункт «FastProxy» в меню (≡),
    Alt+Shift+P. HTTP/HTTPS и SOCKS5 без логина/пароля, авто-выбор быстрейшего.
  * RAM-твики, отключённые телеметрия/реклама/ИИ/автообновления.
  * Профиль хранится отдельно от Zen: ~/.notnova (или ~/.mozilla/notnova — см. about:profiles).

Сборка неофициальная, не связана с Zen Browser / Mozilla.
"""


# --------------------------------------------------------------------------- #
# Small utilities
# --------------------------------------------------------------------------- #

def log(msg: str) -> None:
    print(f"[notnova] {msg}", flush=True)


def run(cmd: list[str], **kw) -> None:
    log("$ " + " ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True, **kw)


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    log(f"download {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "notnova-builder/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        last = 0.0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            now = time.time()
            if now - last > 5:
                last = now
                pct = f" ({done * 100 // total}%)" if total else ""
                log(f"  {done // (1 << 20)} MiB{pct}")
    tmp.rename(dest)


def rm_rf(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)


def rsvg(src: Path, dst: Path, size: int) -> bool:
    """Render SVG to PNG with rsvg-convert if available."""
    exe = shutil.which("rsvg-convert")
    if not exe:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([exe, "-w", str(size), "-h", str(size), "-o", str(dst), str(src)], check=True)
    return True


# --------------------------------------------------------------------------- #
# Source acquisition / extraction
# --------------------------------------------------------------------------- #

def extract_mar(mar_path: Path, out_dir: Path) -> None:
    """Extract a Mozilla MAR (supports xz-per-entry Zen builds and classic bz2 MAR)."""
    log(f"extract MAR {mar_path.name}")
    data = mar_path.read_bytes()
    if data[:4] != b"MAR1":
        raise ValueError("not a MAR file")
    idx_off = struct.unpack(">I", data[4:8])[0]
    idx_size = struct.unpack(">I", data[idx_off:idx_off + 4])[0]
    i = idx_off + 4
    end = idx_off + idx_size
    entries = []
    while i < end:
        a, b, c = struct.unpack(">III", data[i:i + 12])
        i += 12
        j = data.index(b"\0", i)
        name = data[i:j].decode("utf-8")
        i = j + 1
        entries.append((name, a, b, c))

    rm_rf(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    first_off = entries[0][1]
    xz_per_entry = data[first_off:first_off + 6] == b"\xfd7zXZ\x00"
    classic_payload = None

    if not xz_per_entry:
        payload_end = idx_off
        raw = data[8:payload_end]
        if raw[:3] == b"BZh":
            classic_payload = bz2.decompress(raw)
        else:
            raise ValueError("unsupported MAR payload format")

    for name, a, b, c in entries:
        rel = name.replace("\\", "/").lstrip("/")
        if ".." in rel.split("/") or not rel:
            continue
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if xz_per_entry:
            off, clen = a, b
            blob = data[off:off + clen]
            if blob[:6] == b"\xfd7zXZ\x00":
                content = lzma.decompress(blob)
            elif blob[:3] == b"BZh":
                content = bz2.decompress(blob)
            else:
                content = blob
        else:
            # classic index order: length, flags, offset
            length, _flags, off = a, b, c
            content = classic_payload[off:off + length]
        dest.write_bytes(content)
        if name.lower().endswith((".exe", ".dll")) and not rel.startswith("browser/"):
            try:
                os.chmod(dest, os.stat(dest).st_mode | stat.S_IXUSR)
            except OSError:
                pass


def prepare_source(platform: str, args) -> Path:
    """Return path to an extracted official Zen build directory."""
    src_arg = getattr(args, f"src_{platform}", None)
    if src_arg:
        p = Path(src_arg).resolve()
        if not (p / "application.ini").exists():
            raise SystemExit(f"--src-{platform}: application.ini not found in {p}")
        return p

    cache = Path(args.cache).expanduser().resolve()
    extracted = cache / platform / "source"
    if (extracted / "application.ini").exists():
        log(f"using cached source: {extracted}")
        return extracted

    dl_dir = cache / "downloads"
    asset = ASSETS[platform]
    url = RELEASE_URL.format(ver=args.version, asset=asset)
    archive = dl_dir / f"{args.version}-{asset}"
    if not archive.exists():
        download(url, archive)

    if platform == "linux":
        rm_rf(extracted)
        extracted.mkdir(parents=True, exist_ok=True)
        run(["tar", "-xJf", str(archive), "-C", str(extracted), "--strip-components=1"])
    else:
        extract_mar(archive, extracted)
    return extracted


# --------------------------------------------------------------------------- #
# Patching helpers
# --------------------------------------------------------------------------- #

def patch_application_ini(path: Path) -> None:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out, section = [], ""
    for line in lines:
        if line.startswith("["):
            section = line.strip()
        if section == "[App]":
            if line.startswith("Name="):
                line = f"Name={BRAND}"
            elif line.startswith("Vendor="):
                line = f"Vendor={BRAND}"
            elif line.startswith("RemotingName="):
                line = f"RemotingName={PROFILE_NAME}"
            elif line.startswith("Profile="):
                line = f"Profile={PROFILE_NAME}"
            elif line.startswith("SourceRepository="):
                line = "SourceRepository=https://github.com/notnova-browser/notnova"
        elif section == "[AppUpdate]":
            if line.startswith("URL="):
                line = "URL=https://notnova.invalid/update.xml"
        out.append(line)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


ZEN_WORD_RE = re.compile(r"\bZen\b")
BRAND_FTL_RE = re.compile(r"^localization/[^/]+/branding/brand\.ftl$")
BRAND_PROP_RE = re.compile(r"^chrome/[^/]+/locale/branding/brand\.properties$")


def rebrand_text(text: str) -> str:
    text = text.replace("Zen Browser", f"{BRAND_FULL}")
    text = text.replace("Zen OSS Team", f"{BRAND} Team")
    text = ZEN_WORD_RE.sub(BRAND, text)
    return text


def _branding_override(name: str) -> bytes | None:
    """Brand name files for every locale (not just en-US)."""
    if BRAND_FTL_RE.match(name):
        return BRAND_FTL.encode("utf-8")
    if BRAND_PROP_RE.match(name):
        return BRAND_PROPERTIES.encode("utf-8")
    return None


def _is_localization_path(name: str) -> bool:
    parts = name.split("/")
    if parts[0] == "localization" and len(parts) >= 3:
        return True
    if parts[0] == "chrome" and len(parts) >= 4 and parts[2] == "locale":
        return True
    return False


def _rebrand_bytes(original: bytes) -> bytes:
    if b"Zen" not in original:
        return original
    try:
        text = original.decode("utf-8")
    except UnicodeDecodeError:
        return original
    new_text = rebrand_text(text)
    return new_text.encode("utf-8") if new_text != text else original


# zip entries whose contents are replaced outright (keyed by archive path)
def build_omni_replacements(platform: str, palette_css: str | None) -> dict[str, bytes]:
    b = ROOT / "branding"
    png = b / "png"
    theme = (ROOT / "theme" / "notnova-material.css").read_text(encoding="utf-8")
    if palette_css:
        theme += "\n\n/* ---- palette override ---- */\n" + palette_css + "\n"

    rep: dict[str, bytes] = {
        "chrome/en-US/locale/branding/brand.properties": BRAND_PROPERTIES.encode(),
        "localization/en-US/branding/brand.ftl": BRAND_FTL.encode(),
        "defaults/preferences/firefox-branding.js": FIREFOX_BRANDING_JS.encode(),
        "chrome/browser/content/browser/zen-styles/notnova-material.css": theme.encode("utf-8"),
        # logos / icons
        "chrome/browser/content/branding/about-logo.png": (png / "notnova-256.png").read_bytes(),
        "chrome/browser/content/branding/about-logo@2x.png": (png / "notnova-512.png").read_bytes(),
        "chrome/browser/content/branding/about-logo-private.png": (png / "notnova-private-256.png").read_bytes(),
        "chrome/browser/content/branding/about-logo-private@2x.png": (png / "notnova-private-512.png").read_bytes(),
        "chrome/browser/content/branding/about-logo.svg": (b / "logo.svg").read_bytes(),
        "chrome/browser/content/branding/about-logo-private.svg": (b / "logo-private.svg").read_bytes(),
        "chrome/browser/content/branding/about.png": (png / "notnova-512.png").read_bytes(),
        "chrome/browser/content/branding/about-wordmark.svg": WORDMARK_SVG.encode(),
        "chrome/browser/content/branding/firefox-wordmark.svg": WORDMARK_SVG.encode(),
        "chrome/browser/content/branding/document.ico": (b / "notnova.ico").read_bytes(),
    }
    for s in (16, 32, 48, 64, 128):
        f = png / f"notnova-{s}.png"
        rep[f"chrome/browser/content/branding/icon{s}.png"] = f.read_bytes()
    return rep


def _is_standard_zip(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path, "r"):
            return True
    except zipfile.BadZipFile:
        return False


ZEN_BRANDING_LINE = (
    '<link rel="stylesheet" type="text/css" '
    'href="chrome://browser/content/zen-styles/zen-branding.css" />'
)
NOTNOVA_LINK_LINE = (
    '<link rel="stylesheet" type="text/css" '
    'href="chrome://browser/content/zen-styles/notnova-material.css" />'
)


def _add_theme_link(bx: Path) -> None:
    """Insert the theme <link> after zen-branding.css in browser.xhtml.

    An @import at the end of zen-branding.css would be ignored by CSS (imports
    must precede all rules), so the stylesheet gets its own <link> element.
    """
    text = bx.read_text(encoding="utf-8")
    if "notnova-material.css" in text:
        return
    if ZEN_BRANDING_LINE not in text:
        raise RuntimeError("zen-branding.css <link> not found in browser.xhtml")
    bx.write_text(text.replace(ZEN_BRANDING_LINE, ZEN_BRANDING_LINE + "\n" + NOTNOVA_LINK_LINE, 1), encoding="utf-8")


def patch_omni_ja(
    ja_path: Path,
    platform: str,
    palette_css: str | None,
    replace: dict[str, bytes],
) -> None:
    """Rebuild an omni.ja with rebranded strings, new icons and the theme import.

    Zen omni.ja files are "optimized" (central directory first), which Python's
    zipfile cannot read. Those are extracted with 7z and repacked as a regular zip,
    which Gecko reads just fine.
    """
    log(f"patch {ja_path.name} ({platform}, {ja_path.stat().st_size // (1 << 20)} MiB)")
    if _is_standard_zip(ja_path):
        _patch_omni_standard(ja_path, platform, replace)
    else:
        _patch_omni_via_7z(ja_path, platform, replace)


def _patch_omni_standard(
    ja_path: Path,
    platform: str,
    replace: dict[str, bytes],
) -> None:
    log("  layout: standard zip")
    tmp = ja_path.with_suffix(".ja.tmp")
    seen: set[str] = set()
    is_browser_ja = ja_path.parent.name == "browser"
    text_suffixes = (".ftl", ".properties", ".dtd")

    with zipfile.ZipFile(ja_path, "r") as zin, zipfile.ZipFile(
        tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True
    ) as zout:
        for info in zin.infolist():
            name = info.filename
            seen.add(name)
            if name in replace:
                data = replace[name]
            elif _branding_override(name) is not None:
                data = _branding_override(name)
            elif name == "chrome/browser/content/browser/browser.xhtml":
                original = zin.read(info)
                if b"notnova-material.css" in original:
                    data = original
                else:
                    text = original.decode("utf-8")
                    if ZEN_BRANDING_LINE not in text:
                        raise RuntimeError("zen-branding.css <link> not found in browser.xhtml")
                    data = text.replace(
                        ZEN_BRANDING_LINE, ZEN_BRANDING_LINE + "\n" + NOTNOVA_LINK_LINE, 1
                    ).encode("utf-8")
            elif (
                is_browser_ja
                and name.endswith(text_suffixes)
                and _is_localization_path(name)
            ):
                data = _rebrand_bytes(zin.read(info))
            else:
                data = zin.read(info)

            zi = zipfile.ZipInfo(name, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            zi.create_system = info.create_system
            zi.internal_attr = info.internal_attr
            zi.flag_bits = info.flag_bits & ~0x08
            zout.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

        for name, blob in replace.items():
            if name not in seen:
                _writestr_new(zout, name, blob)

    _verify_and_swap(tmp, ja_path)


def _writestr_new(zout: zipfile.ZipFile, name: str, blob: bytes) -> None:
    zi = zipfile.ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    zi.create_system = 3
    zout.writestr(zi, blob, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


def _verify_and_swap(tmp: Path, ja_path: Path) -> None:
    with zipfile.ZipFile(tmp, "r") as z:
        bad = z.testzip()
        if bad is not None:
            raise RuntimeError(f"corrupted entry after repack: {bad}")
    tmp.replace(ja_path)


def _patch_omni_via_7z(
    ja_path: Path,
    platform: str,
    replace: dict[str, bytes],
) -> None:
    seven = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz")
    if not seven:
        raise RuntimeError(
            f"{ja_path} uses the optimized omni.ja layout; install p7zip (7z) to rebuild it"
        )
    log("  layout: optimized omni.ja -> extract with 7z, repack as standard zip")
    tmpdir = ja_path.parent / (".omni-build-" + ja_path.name)
    rm_rf(tmpdir)
    tmpdir.mkdir(parents=True)
    try:
        # 7z reports "Headers Error" for optimized omni.ja (central directory is
        # stored at the front) but still extracts every entry; exit code is 2.
        res = subprocess.run(
            [seven, "x", "-y", "-bd", f"-o{tmpdir}", str(ja_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        extracted = sum(len(files) for _r, _d, files in os.walk(tmpdir))
        if res.returncode not in (0, 2) or extracted < 100:
            tail = "\n".join(res.stdout.splitlines()[-12:])
            raise RuntimeError(f"7z failed to extract {ja_path} (rc={res.returncode}, files={extracted}):\n{tail}")
        log(f"  extracted {extracted} files")
        for name, blob in replace.items():
            dest = tmpdir / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(blob)

        bx = tmpdir / "chrome/browser/content/browser/browser.xhtml"
        if bx.exists():
            _add_theme_link(bx)

        if ja_path.parent.name == "browser":
            suffixes = (".ftl", ".properties", ".dtd")
            changed = 0
            for top in (tmpdir / "localization", tmpdir / "chrome"):
                if not top.is_dir():
                    continue
                for p in top.rglob("*"):
                    if not p.is_file():
                        continue
                    rel = p.relative_to(tmpdir).as_posix()
                    override = _branding_override(rel)
                    if override is not None:
                        p.write_bytes(override)
                        changed += 1
                        continue
                    if p.suffix not in suffixes or not _is_localization_path(rel):
                        continue
                    raw = p.read_bytes()
                    new = _rebrand_bytes(raw)
                    if new != raw:
                        p.write_bytes(new)
                        changed += 1
            log(f"  rebranded {changed} localization files")

        tmp = ja_path.with_suffix(".ja.tmp")
        with zipfile.ZipFile(
            tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True
        ) as zout:
            for root, dirs, files in os.walk(tmpdir):
                dirs.sort()
                files.sort()
                root_p = Path(root)
                for fn in files:
                    full = root_p / fn
                    arc = full.relative_to(tmpdir).as_posix()
                    zout.write(full, arc, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        _verify_and_swap(tmp, ja_path)
    finally:
        rm_rf(tmpdir)


def install_common(work: Path, args, palette_css: str | None) -> None:
    """Copy NotNova runtime files into the install directory."""
    # Only the autoconfig switch belongs in defaults/pref: it has to be read before
    # autoconfig itself runs. Everything else is applied via defaultPref() from
    # notnova-core/prefs.js (local defaults/pref files get overridden by firefox.js).
    prefs_dir = work / "defaults" / "pref"
    prefs_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "prefs" / "notnova-autoconfig.js", prefs_dir / "notnova-autoconfig.js")

    # autoconfig loader at install root
    shutil.copy2(ROOT / "autoconfig" / "notnova.cfg", work / "notnova.cfg")

    # fastproxy runtime + tweak prefs
    nn_dir = work / "notnova-core"
    nn_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "fastproxy" / "fastproxy.js", nn_dir / "fastproxy.js")
    shutil.copy2(ROOT / "prefs" / "memsaver.js", nn_dir / "memsaver.js")
    prefs_text = (ROOT / "prefs" / "notnova.js").read_text(encoding="utf-8")
    if args.proxies:
        proxies = json.loads(Path(args.proxies).read_text(encoding="utf-8"))
        if not isinstance(proxies, list):
            raise SystemExit("--proxies: expected a JSON array")
        prefs_text += (
            "\n// Pre-seeded FastProxy list (--proxies)\n"
            f'defaultPref("notnova.fastproxy.list", {json.dumps(json.dumps(proxies, ensure_ascii=False))});\n'
        )
    (nn_dir / "prefs.js").write_text(prefs_text, encoding="utf-8")

    # enterprise policies: no updates, no telemetry, no default-browser nag
    dist = work / "distribution"
    dist.mkdir(parents=True, exist_ok=True)
    (dist / "policies.json").write_text(
        json.dumps(POLICIES, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # a readable copy of theme + docs for tweaking
    docs = nn_dir / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    theme_text = (ROOT / "theme" / "notnova-material.css").read_text(encoding="utf-8")
    if palette_css:
        theme_text += "\n/* ---- palette override ---- */\n" + palette_css + "\n"
    (docs / "notnova-material.css").write_text(theme_text, encoding="utf-8")
    shutil.copy2(ROOT / "branding" / "logo.svg", docs / "notnova-logo.svg")
    shutil.copy2(ROOT / "fastproxy" / "fastproxy.js", docs / "fastproxy.js")
    shutil.copy2(ROOT / "prefs" / "notnova.js", docs / "prefs.js")
    shutil.copy2(ROOT / "fastproxy" / "proxies.example.json", docs / "proxies.example.json")
    if (ROOT / "README.md").exists():
        shutil.copy2(ROOT / "README.md", docs / "README.md")



def replace_window_icons(work: Path) -> None:
    """Иконки окна, панели задач и загрузчика: browser/chrome/icons/default/default*.png (от Zen)."""
    png = ROOT / "branding" / "png"
    icons = work / "browser" / "chrome" / "icons" / "default"
    if not icons.exists():
        log("  window icons dir not found, skipped")
        return
    mapping = {16: 16, 32: 32, 48: 48, 64: 64, 128: 128}
    for dst_size, src_size in mapping.items():
        src = png / f"notnova-{src_size}.png"
        dst = icons / f"default{dst_size}.png"
        if src.exists():
            shutil.copy2(src, dst)
    log("  window icons replaced with NotNova")

def patch_omni_files(work: Path, platform: str, args, palette_css: str | None) -> None:
    replace_window_icons(work)
    replace = build_omni_replacements(platform, palette_css)
    browser_ja = work / "browser" / "omni.ja"
    patch_omni_ja(browser_ja, platform, palette_css, replace)
    # Корневой omni.ja тоже содержит видимый текст с «Zen» (например, окно выбора профиля
    # в chrome/*/locale/*/mozapps/profile/profileSelection.properties) — переименовываем и его.
    root_ja = work / "omni.ja"
    if root_ja.exists():
        patch_omni_ja(root_ja, platform, None, {})


# --------------------------------------------------------------------------- #
# Platform builders
# --------------------------------------------------------------------------- #

def build_linux(src: Path, work: Path, out_file: Path, args, palette_css: str | None) -> None:
    log(f"build Linux from {src}")
    work_parent = work.parent
    rm_rf(work)
    work_parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, work, symlinks=True)

    # binary + wrapper
    bins = [p for p in (work / "zen-bin", work / "zen") if p.exists()]
    if not bins:
        raise RuntimeError("zen binary not found in Linux source")
    main_bin = work / "notnova-bin"
    shutil.copy2(bins[0], main_bin)
    os.chmod(main_bin, 0o755)
    for p in bins:
        p.unlink(missing_ok=True)
    wrapper = work / "notnova"
    wrapper.write_text(
        '#!/bin/sh\nDIR="$(cd "$(dirname "$0")" && pwd)"\nexec "$DIR/notnova-bin" "$@"\n',
        encoding="utf-8",
    )
    os.chmod(wrapper, 0o755)

    patch_application_ini(work / "application.ini")

    # top-level PNG icons used by desktop environments
    icons_default = work / "browser" / "chrome" / "icons" / "default"
    if icons_default.is_dir():
        for s in (16, 32, 48, 64, 128):
            src_png = ROOT / "branding" / "png" / f"notnova-{s}.png"
            if src_png.exists():
                shutil.copy2(src_png, icons_default / f"default{s}.png")

    install_common(work, args, palette_css)
    patch_omni_files(work, "linux", args, palette_css)

    # integration assets
    integ = work / "integration"
    (integ / "icons").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        ROOT / "build" / "resources" / "linux" / "notnova.desktop.in",
        integ / "notnova.desktop.in",
    )
    for s in (16, 24, 32, 48, 64, 128, 256, 512):
        shutil.copy2(ROOT / "branding" / "png" / f"notnova-{s}.png", integ / "icons" / f"notnova-{s}.png")
    shutil.copy2(ROOT / "branding" / "logo.svg", integ / "icons" / "notnova.svg")
    shutil.copy2(ROOT / "build" / "resources" / "linux" / "install.sh", integ / "install.sh")
    shutil.copy2(ROOT / "build" / "resources" / "linux" / "install.sh", work / "install.sh")
    os.chmod(integ / "install.sh", 0o755)
    os.chmod(work / "install.sh", 0o755)
    (work / "README.txt").write_text(LINUX_README, encoding="utf-8")

    # archive: dist/NotNova-<ver>-linux-x86_64.tar.xz  (top dir: notnova/)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    if out_file.exists():
        out_file.unlink()
    env = dict(os.environ, XZ_OPT="-T0 -6")
    run(
        ["tar", "-cJf", str(out_file), "-C", str(work_parent), work.name],
        env=env,
    )
    log(f"created {out_file} ({out_file.stat().st_size / (1 << 20):.1f} MiB)")


def build_windows(src: Path, work: Path, out_file: Path, args, palette_css: str | None) -> None:
    log(f"build Windows from {src}")
    work_parent = work.parent
    rm_rf(work)
    work_parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, work)

    # executables
    if not (work / "zen.exe").exists():
        raise RuntimeError("zen.exe not found in Windows source")
    (work / "zen.exe").rename(work / "notnova.exe")
    if (work / "private_browsing.exe").exists():
        (work / "private_browsing.exe").rename(work / "notnova-private.exe")

    patch_application_ini(work / "application.ini")

    # Visual Elements (Windows tiles / taskbar preview assets)
    rsvg_logo = ROOT / "branding" / "logo.svg"
    rsvg_priv = ROOT / "branding" / "logo-private.svg"
    ve = work / "browser" / "VisualElements"
    if ve.is_dir():
        rsvg(rsvg_logo, ve / "VisualElements_150.png", 150)
        rsvg(rsvg_logo, ve / "VisualElements_70.png", 70)
        rsvg(rsvg_priv, ve / "PrivateBrowsing_150.png", 150)
        rsvg(rsvg_priv, ve / "PrivateBrowsing_70.png", 70)

    install_common(work, args, palette_css)
    patch_omni_files(work, "windows", args, palette_css)

    res = ROOT / "build" / "resources" / "windows"
    for name in ("NotNova.bat", "NotNova.vbs"):
        shutil.copy2(res / name, work / name)
    # PowerShell 5.1 reads script files without BOM as ANSI, so re-save with BOM.
    ps1 = (res / "Create-Shortcut.ps1").read_text(encoding="utf-8")
    (work / "Create-Shortcut.ps1").write_text(ps1, encoding="utf-8-sig")
    shutil.copy2(ROOT / "branding" / "notnova.ico", work / "notnova.ico")
    # UTF-8 with BOM so older Notepad shows Cyrillic correctly
    (work / "README.txt").write_text(WINDOWS_README, encoding="utf-8-sig")

    # archive: NotNova-<ver>-windows-x86_64.zip with top-level folder
    out_file.parent.mkdir(parents=True, exist_ok=True)
    if out_file.exists():
        out_file.unlink()
    archive_root = work_parent / f"NotNova-{args.version}-windows-x86_64"
    rm_rf(archive_root)
    work.rename(archive_root)
    try:
        zip_exe = shutil.which("zip")
        if zip_exe:
            run([zip_exe, "-6", "-r", "-q", str(out_file), archive_root.name], cwd=str(work_parent))
        else:
            log("zip not found, using python zipfile (slower)")
            with zipfile.ZipFile(out_file, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
                for root, _dirs, files in os.walk(archive_root):
                    for fn in files:
                        full = Path(root) / fn
                        z.write(full, str(full.relative_to(work_parent)))
    finally:
        archive_root.rename(work)
    log(f"created {out_file} ({out_file.stat().st_size / (1 << 20):.1f} MiB)")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build NotNova Browser from official Zen binaries")
    ap.add_argument("--platform", choices=["linux", "windows", "all"], default="all")
    ap.add_argument("--version", default=DEFAULT_VERSION, help=f"upstream Zen version (default {DEFAULT_VERSION})")
    ap.add_argument("--src-linux", help="already extracted zen.linux-x86_64 directory")
    ap.add_argument("--src-windows", help="already extracted windows build directory")
    ap.add_argument("--cache", default="~/.cache/notnova-build", help="cache dir for downloads/extracted sources")
    ap.add_argument("--work", default=None, help="work dir (default <cache>/work)")
    ap.add_argument("--out", default=str(ROOT / "dist"), help="output dir for archives (default: notnova/dist)")
    ap.add_argument("--palette", help="CSS file with Material You palette overrides (e.g. theme/palettes/green.css)")
    ap.add_argument("--proxies", help="JSON file with pre-seeded FastProxy list")
    ap.add_argument("--keep-work", action="store_true", help="do not delete work dir after build (kept anyway for inspection)")
    args = ap.parse_args(argv)

    ROOT.joinpath("VERSION").write_text(args.version + "\n", encoding="utf-8")

    palette_css = None
    if args.palette:
        palette_css = Path(args.palette).read_text(encoding="utf-8")
        log(f"palette override: {args.palette}")

    cache = Path(args.cache).expanduser().resolve()
    work_base = Path(args.work).expanduser().resolve() if args.work else cache / "work"
    out_dir = Path(args.out).expanduser().resolve()
    out_file_linux = out_dir / f"NotNova-{args.version}-linux-x86_64.tar.xz"
    out_file_windows = out_dir / f"NotNova-{args.version}-windows-x86_64.zip"

    platforms = ["linux", "windows"] if args.platform == "all" else [args.platform]
    for platform in platforms:
        src = prepare_source(platform, args)
        work = work_base / platform / "notnova"
        if platform == "linux":
            build_linux(src, work, out_file_linux, args, palette_css)
        else:
            build_windows(src, work, out_file_windows, args, palette_css)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
