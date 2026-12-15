# DecoBot V10.9 — Editor + Group Notes + Security + Logs + Music Metadata + Theme Preset + Auto-Backup + Uptime Monitor
# Requirements: pip install requests
# CHANGELOG V10.9 (dari V10.8):
#   - 🎵 Music Metadata: auto-extract title/performer/duration dari Telegram + fallback filename
#   - 🎨 Theme Preset: 10 preset HTML + CRUD custom themes
#   - 💾 Auto-Backup: state dikirim ke log channel setiap 6 jam (retensi 5)
#   - 📈 Uptime Monitor: cek URL channel/blog, alert down/up

import json
import csv
import os
import time
import html
import re
import secrets
import sys
import subprocess
import traceback
import datetime
from urllib.parse import quote, urlsplit
from html.parser import HTMLParser

try:
    import requests
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

# ====== SETUP ======
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "decobot_config.json")

BOT_TOKEN = "ISI_TOKEN_DI_SINI"
OWNER_ID = 0
LOG_CHANNEL_ID = 0

if os.path.exists(CONFIG_FILE):
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as _f:
            cfg = json.load(_f)
            BOT_TOKEN = str(cfg.get("bot_token", BOT_TOKEN)).strip()
            OWNER_ID = int(cfg.get("owner_id", OWNER_ID))
            LOG_CHANNEL_ID = int(cfg.get("log_channel_id", LOG_CHANNEL_ID))
    except Exception:
        pass

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
STATE_FILE = os.path.join(BASE_DIR, "decobot_v02_state.json")

sessions = {}
offset = 0
START_TIME = time.time()
BOT_USERNAME = ""
LOG_COUNTER = 0
MAX_BUTTON_ACTIONS = 2000
MAX_POST_LOG = 50
MAX_NOTES_PER_CHAT = 50

RESERVED_NOTE_NAMES = {
    "notes", "save", "clear", "help", "ping", "start", "menu",
    "cancel", "id", "setrules", "setchannel", "setlogs", "channel",
    "theme", "monitor", "backup",
}

# Background task constants
BACKUP_INTERVAL = 6 * 3600  # 6 jam
BACKUP_RETENTION = 5
MONITOR_INTERVAL = 5 * 60  # 5 menit
LAST_BACKUP = 0
LAST_MONITOR = 0

# ====== DEFAULT THEMES ======
DEFAULT_THEMES = {
    "tokyo_night": {
        "name": "🗼 Tokyo Night",
        "template": "━━━━━━━━━━━━━━━━━━━\n     <b>東京</b> <i>TOKYO</i>\n━━━━━━━━━━━━━━━━━━━\n\n<blockquote><i>{content}</i></blockquote>\n\n━━━━━━━━━━━━━━━━━━━\n<i>— {footer}</i>",
        "fields": ["content", "footer"]
    },
    "soft_pastel": {
        "name": "🌸 Soft Pastel",
        "template": "<b>✨ {title} ✨</b>\n\n{content}\n\n<blockquote>🌸 {quote}</blockquote>\n<i>— {footer}</i>",
        "fields": ["title", "content", "quote", "footer"]
    },
    "minimalist": {
        "name": "📜 Minimalist",
        "template": "<b>{title}</b>\n\n{content}\n\n<i>{footer}</i>",
        "fields": ["title", "content", "footer"]
    },
    "aesthetic_quote": {
        "name": "🎌 Aesthetic Quote",
        "template": "<blockquote>\n<i>\"{content}\"</i>\n</blockquote>\n\n<b>— {author}</b>",
        "fields": ["content", "author"]
    },
    "news": {
        "name": "📰 News Style",
        "template": "<b>📰 BREAKING</b>\n<b>{title}</b>\n━━━━━━━━━━━━━━\n\n{content}\n\n<i>🕐 {time} | {footer}</i>",
        "fields": ["title", "content", "time", "footer"]
    },
    "cinematic": {
        "name": "💫 Cinematic",
        "template": "<i>▸ {title}</i>\n<i>▸▸▸</i>\n\n{content}\n\n<b>▸ {footer}</b>",
        "fields": ["title", "content", "footer"]
    },
    "dark_aesthetic": {
        "name": "🖤 Dark Aesthetic",
        "template": "<b>〔 {title} 〕</b>\n\n{content}\n\n<blockquote expandable>🖤 {footer}</blockquote>",
        "fields": ["title", "content", "footer"]
    },
    "midnight": {
        "name": "🌙 Midnight",
        "template": "<b>─═══ ◐ MIDNIGHT ◑ ═══─</b>\n<i>☾ {title}</i>\n<b>─═══════════════─</b>\n\n{content}\n\n<i>☾ {footer}</i>",
        "fields": ["title", "content", "footer"]
    },
    "glow": {
        "name": "✨ Glow",
        "template": "<b>✨ ━━━ {title} ━━━ ✨</b>\n\n{content}\n\n<b>✨ ━━━ {footer} ━━━ ✨</b>",
        "fields": ["title", "content", "footer"]
    },
    "cyberpunk": {
        "name": "⚡ Cyberpunk",
        "template": "<b>╔═══ ◤ ELECTRIC ◢ ═══╗</b>\n<b>▶ {title}</b>\n<b>╚══════════════════╝</b>\n\n<code>{content}</code>\n\n<i>⚡ {footer}</i>",
        "fields": ["title", "content", "footer"]
    },
}

# ==================== STATE ====================
def load_state():
    global sessions
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            sessions = {int(k): v for k, v in loaded.items() if isinstance(v, dict)}
    except FileNotFoundError:
        sessions = {}
    except Exception as e:
        print("State load error:", e)
        sessions = {}

def save_config():
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as _f:
            json.dump({"bot_token": BOT_TOKEN, "owner_id": OWNER_ID, "log_channel_id": LOG_CHANNEL_ID}, _f, ensure_ascii=False, indent=2)
        try: os.chmod(CONFIG_FILE, 0o600)
        except OSError: pass
    except Exception as e: print("Config save error:", e)

def prune_button_actions(session):
    actions = session.get("button_actions")
    if not isinstance(actions, dict):
        session["button_actions"] = {}
        return
    if len(actions) <= MAX_BUTTON_ACTIONS: return
    excess = len(actions) - MAX_BUTTON_ACTIONS
    for key in list(actions.keys())[:excess]: actions.pop(key, None)

def save_state():
    try:
        for s in sessions.values(): prune_button_actions(s)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sessions, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception as e: print("State save error:", e)

def get_session(chat_id):
    s = sessions.setdefault(chat_id, {"items": [], "waiting": None, "channel_id": ""})
    if "channels" not in s:
        s["channels"] = []
        if s.get("channel_id"): s["channels"].append({"id": s["channel_id"], "name": s["channel_id"]})
    if "notes" not in s: s["notes"] = {}
    if "themes" not in s: s["themes"] = {}
    if "monitors" not in s: s["monitors"] = []
    return s

def is_group_admin(chat_id, user_id):
    if OWNER_ID and user_id == OWNER_ID:
        return True
    try:
        r = api("getChatMember", {"chat_id": chat_id, "user_id": user_id})
        return r.get("ok") and r.get("result", {}).get("status") in ("administrator", "creator")
    except Exception:
        return False

def is_owner(chat_id):
    return OWNER_ID != 0 and chat_id == OWNER_ID

# ==================== SAFE CSV PARSER ====================
def safe_csv_parse(text):
    clean = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    try:
        return [x.strip() for x in next(csv.reader([clean], skipinitialspace=True))]
    except Exception:
        return [x.strip() for x in clean.split(",")]

# ==================== TELEGRAM API ====================
def api(method, data=None, files=None, timeout=60, _retry=2):
    try:
        r = requests.post(f"{API}/{method}", data=data or {}, files=files, timeout=timeout)
        try: result = r.json()
        except ValueError: return {"ok": False, "description": f"HTTP {r.status_code}: bukan JSON"}
        if not result.get("ok"):
            desc = str(result.get("description", ""))
            if method in ("editMessageText", "editMessageReplyMarkup") and "message is not modified" in desc.lower():
                return {"ok": True, "result": {"message_id": (data or {}).get("message_id")}}
            if r.status_code == 429 and _retry > 0:
                retry_after = int(result.get("parameters", {}).get("retry_after", 3))
                time.sleep(retry_after + 1)
                return api(method, data, files, timeout, _retry - 1)
        return result
    except Exception as e:
        return {"ok": False, "description": str(e)}

def send_message(chat_id, text, markup=None, reply_to=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if markup: payload["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    if reply_to: payload["reply_to_message_id"] = reply_to
    result = api("sendMessage", payload)
    if result.get("ok") and isinstance(chat_id, int):
        try:
            s = get_session(chat_id)
            ids = s.setdefault("bot_message_ids", [])
            mid = result["result"]["message_id"]
            if mid not in ids: ids.append(mid)
        except Exception: pass
    return result

def edit_message(chat_id, message_id, text, markup=None):
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}
    if markup: payload["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    return api("editMessageText", payload)

def inline_keyboard(rows): return {"inline_keyboard": rows}

def send_media_raw(chat_id, media_type, file_id, caption="", markup=None, reply_to=None):
    payload = {"chat_id": chat_id, "parse_mode": "HTML", media_type: file_id}
    if caption: payload["caption"] = caption[:1024]
    if markup: payload["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    if reply_to: payload["reply_to_message_id"] = reply_to
    return api(f"send{media_type.capitalize()}", payload)

# ==================== LOG ====================
def send_log(text):
    global LOG_COUNTER
    if not LOG_CHANNEL_ID: return
    try:
        result = api("sendMessage", {"chat_id": LOG_CHANNEL_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True})
        if result.get("ok"):
            LOG_COUNTER += 1
    except Exception: pass

def notify_bot_online():
    if not LOG_CHANNEL_ID: return
    now = datetime.datetime.now()
    text = (
        f"🟢 <b>BOT ONLINE</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🤖 Bot: @{BOT_USERNAME}\n"
        f"🕐 Waktu: {now.strftime('%d/%m/%Y %H:%M:%S')}\n"
        f"📦 Versi: V10.9\n"
        f"👤 Owner: {OWNER_ID if OWNER_ID else '(belum diset)'}"
    )
    send_log(text)

def handle_my_chat_member(mcm):
    chat = mcm.get("chat", {})
    chat_id = chat.get("id")
    chat_type = chat.get("type", "?")
    if chat_type == "private":
        return
    if chat_id == LOG_CHANNEL_ID:
        return
    chat_title = chat.get("title") or chat.get("username") or str(chat_id)
    old_status = mcm.get("old_chat_member", {}).get("status", "")
    new_status = mcm.get("new_chat_member", {}).get("status", "")
    actor = mcm.get("from", {})
    actor_name = f"{actor.get('first_name', '')} {actor.get('last_name', '')}".strip() or actor.get("username", "Unknown")
    actor_id = actor.get("id", 0)
    actor_username = actor.get("username", "")
    waktu = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    type_emoji = {"group": "👥", "supergroup": "👥", "channel": "📺"}.get(chat_type, "📍")
    actor_line = f"👤 Oleh: {html.escape(actor_name)}"
    if actor_username:
        actor_line += f" (@{actor_username})"
    actor_line += f"\n🆔 ID: <code>{actor_id}</code>"

    if old_status in ("left", "kicked") and new_status not in ("left", "kicked"):
        text = (
            f"➕ <b>BOT DITAMBAHKAN</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{actor_line}\n"
            f"{type_emoji} Ke: {html.escape(chat_title)}\n"
            f"🆔 Chat ID: <code>{chat_id}</code>\n"
            f"📂 Tipe: {chat_type}\n"
            f"🕐 Waktu: {waktu}"
        )
        send_log(text)
    elif old_status not in ("left", "kicked") and new_status in ("left", "kicked"):
        text = (
            f"➖ <b>BOT DIKELUARKAN</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"{actor_line}\n"
            f"{type_emoji} Dari: {html.escape(chat_title)}\n"
            f"🆔 Chat ID: <code>{chat_id}</code>\n"
            f"📂 Tipe: {chat_type}\n"
            f"🕐 Waktu: {waktu}"
        )
        send_log(text)

# ==================== AUTO-BACKUP ====================
def get_backup_ids():
    if not OWNER_ID: return []
    s = sessions.setdefault(OWNER_ID, {})
    if "backup_ids" not in s: s["backup_ids"] = []
    return s["backup_ids"]

def auto_backup_state():
    global LAST_BACKUP
    LAST_BACKUP = time.time()
    if not LOG_CHANNEL_ID:
        return
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE, "rb") as f:
            file_bytes = f.read()
        size_kb = len(file_bytes) / 1024
        now = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        caption = (
            f"💾 <b>AUTO-BACKUP</b>\n"
            f"├ Waktu: {now}\n"
            f"├ Ukuran: {size_kb:.1f} KB\n"
            f"└ Total session: {len(sessions)}"
        )
        result = api("sendDocument", {
            "chat_id": LOG_CHANNEL_ID,
            "caption": caption,
            "parse_mode": "HTML"
        }, files={"document": ("decobot_state.json", file_bytes, "application/json")})
        if result.get("ok"):
            mid = result.get("result", {}).get("message_id")
            if mid and OWNER_ID:
                ids = get_backup_ids()
                ids.append(mid)
                while len(ids) > BACKUP_RETENTION:
                    old = ids.pop(0)
                    try: api("deleteMessage", {"chat_id": LOG_CHANNEL_ID, "message_id": old})
                    except Exception: pass
                save_state()
    except Exception as e:
        print("Backup error:", e)

# ==================== UPTIME MONITOR ====================
def check_monitors():
    global LAST_MONITOR
    LAST_MONITOR = time.time()
    if not OWNER_ID: return
    s = get_session(OWNER_ID)
    monitors = s.get("monitors", [])
    if not monitors: return
    changed = False
    for mon in monitors:
        url = mon.get("url", "")
        if not url: continue
        try:
            r = requests.head(url, timeout=10, allow_redirects=True)
            status = "up" if 200 <= r.status_code < 400 else "down"
            status_code = r.status_code
        except Exception:
            status = "down"
            status_code = 0
        prev = mon.get("status", "unknown")
        mon["status"] = status
        mon["last_check"] = int(time.time())
        mon["status_code"] = status_code
        changed = True
        if prev != "unknown" and prev != status:
            now = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
            name = mon.get("name", url)
            if status == "down":
                send_log(f"📉 <b>MONITOR DOWN</b>\n━━━━━━━━━━━━━━━━━━━━\n📛 {html.escape(name)}\n🔗 {html.escape(url)}\n🕐 {now}")
            else:
                send_log(f"📈 <b>MONITOR RECOVERED</b>\n━━━━━━━━━━━━━━━━━━━━\n📛 {html.escape(name)}\n🔗 {html.escape(url)}\n🕐 {now}")
    if changed: save_state()

def check_background_tasks():
    now = time.time()
    if now - LAST_BACKUP >= BACKUP_INTERVAL:
        auto_backup_state()
    if now - LAST_MONITOR >= MONITOR_INTERVAL:
        check_monitors()

# ==================== MUSIC METADATA ====================
def parse_audio_metadata(audio):
    """Extract title/performer/duration dari Telegram audio + fallback filename."""
    title = (audio.get("title") or "").strip()
    performer = (audio.get("performer") or "").strip()
    duration = audio.get("duration", 0) or 0
    file_name = audio.get("file_name", "") or ""
    if not title and file_name:
        base = os.path.splitext(file_name)[0].strip()
        if " - " in base:
            parts = base.split(" - ", 1)
            performer = performer or parts[0].strip()
            title = parts[1].strip()
        else:
            title = base
    return {"title": title, "performer": performer, "duration": duration}

def format_duration(seconds):
    if not seconds: return ""
    m, s = divmod(int(seconds), 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"

# ==================== THEMES ====================
def get_all_themes(session):
    themes = {}
    for k, v in DEFAULT_THEMES.items():
        themes[k] = {"name": v["name"], "template": v["template"], "fields": v["fields"], "is_custom": False}
    for k, v in session.get("themes", {}).items():
        themes[k] = {"name": v.get("name", k), "template": v.get("template", ""), "fields": v.get("fields", []), "is_custom": True}
    return themes

def apply_theme_template(template, fields):
    for k, v in fields.items():
        template = template.replace("{" + k + "}", str(v))
    return template

# ==================== NOTES HELPERS ====================
def fill_dynamic_vars(text, user, chat):
    if not text: return text
    now = datetime.datetime.now()
    days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
    months = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    fname = user.get("first_name", "") or ""
    lname = user.get("last_name", "") or ""
    uname = user.get("username") or fname
    uid = user.get("id", 0)
    mention = f'<a href="tg://user?id={uid}">{html.escape(fname)}</a>'
    chatname = html.escape(chat.get("title", "Grup"))
    reps = {
        "{first}": html.escape(fname), "{last}": html.escape(lname),
        "{fullname}": html.escape(f"{fname} {lname}".strip()),
        "{username}": f"@{uname}" if user.get("username") else html.escape(uname),
        "{mention}": mention, "{id}": str(uid),
        "{chatname}": chatname, "{day}": days[now.weekday()],
        "{date}": str(now.day), "{month}": months[now.month - 1],
        "{year}": str(now.year), "{hour}": str(now.hour).zfill(2),
        "{minute}": str(now.minute).zfill(2),
    }
    for k, v in reps.items(): text = text.replace(k, v)
    return text

def parse_simple_buttons(text):
    buttons = []
    matches = re.findall(r"\[\[(.+?)\]\]", text, flags=re.S)
    for m in matches:
        parts = [p.strip() for p in m.split("|")]
        if len(parts) < 2: continue
        label, action = parts[0], parts[1]
        if action.startswith("copy:"):
            buttons.append([{"text": label[:64], "copy_text": {"text": action[5:][:256]}}])
        elif action == "close":
            buttons.append([{"text": label[:64], "callback_data": "close_menu"}])
        elif action.startswith(("http://", "https://", "tg://")):
            buttons.append([{"text": label[:64], "url": action}])
        else:
            buttons.append([{"text": label[:64], "url": action}])
        text = text.replace(f"[[{m}]]", "")
    rows = [buttons[i:i+2] for i in range(0, len(buttons), 2)] if len(buttons) > 2 else buttons
    return text.strip(), ({"inline_keyboard": rows} if rows else None)

def extract_note_from_message(replied):
    if "text" in replied:
        return {"type": "text", "text": replied["text"]}
    if "photo" in replied:
        return {"type": "photo", "file_id": replied["photo"][-1]["file_id"], "text": replied.get("caption", "")}
    if "video" in replied:
        return {"type": "video", "file_id": replied["video"]["file_id"], "text": replied.get("caption", "")}
    if "animation" in replied:
        return {"type": "animation", "file_id": replied["animation"]["file_id"], "text": replied.get("caption", "")}
    if "document" in replied:
        return {"type": "document", "file_id": replied["document"]["file_id"], "text": replied.get("caption", "")}
    if "audio" in replied:
        return {"type": "audio", "file_id": replied["audio"]["file_id"], "text": replied.get("caption", "")}
    return None

def handle_group_notes(m, chat_id, text):
    user = m.get("from", {})
    chat = m["chat"]
    s = get_session(chat_id)
    if "notes" not in s: s["notes"] = {}

    if text == "/notes":
        if not s["notes"]:
            return send_message(chat_id, "📝 Belum ada notes di grup ini.\nSimpan dengan: <code>/save nama_note</code> (reply pesan).")
        keys = "\n".join([f"• <code>/{k}</code>" for k in s["notes"].keys()])
        return send_message(chat_id, f"📝 <b>DAFTAR NOTES:</b>\n\n{keys}\n\n<i>Trigger: /nama_note</i>")

    if text.startswith("/save") and not text.startswith("/savefile"):
        if not is_group_admin(chat_id, user.get("id", 0)):
            return send_message(chat_id, "❌ Cuma admin grup yang bisa simpan notes.")
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            return send_message(chat_id, "❌ Format: <code>/save nama_note</code> (sambil reply pesan).")
        name = parts[1].strip().lower()
        if not re.fullmatch(r"[a-z0-9_-]{1,32}", name):
            return send_message(chat_id, "❌ Nama notes cuma boleh huruf, angka, underscore, dash (maks 32).")
        if name in RESERVED_NOTE_NAMES:
            return send_message(chat_id, f"❌ Nama <code>{name}</code> reserved (dipakai sebagai command).\nPilih nama lain, contoh: <code>/save aturan_grup</code>")
        if not m.get("reply_to_message"):
            return send_message(chat_id, "❌ Reply pesan yang mau disimpan, lalu ketik /save nama_note.")
        if name not in s["notes"] and len(s["notes"]) >= MAX_NOTES_PER_CHAT:
            return send_message(chat_id, f"❌ Maksimal {MAX_NOTES_PER_CHAT} notes per grup.")
        note_data = extract_note_from_message(m["reply_to_message"])
        if not note_data:
            return send_message(chat_id, "❌ Format pesan tidak didukung. Cuma teks, foto, video, GIF, dokumen, audio.")
        s["notes"][name] = note_data
        save_state()
        return send_message(chat_id, f"✅ Note <code>/{name}</code> berhasil disimpan.", reply_to=m["message_id"])

    if text.startswith("/clear"):
        if not is_group_admin(chat_id, user.get("id", 0)):
            return send_message(chat_id, "❌ Cuma admin grup yang bisa hapus notes.")
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            return send_message(chat_id, "❌ Format: <code>/clear nama_note</code>.")
        name = parts[1].strip().lower()
        if name in s["notes"]:
            del s["notes"][name]
            save_state()
            return send_message(chat_id, f"🗑 Note <code>/{name}</code> dihapus.")
        return send_message(chat_id, "❌ Note tidak ditemukan.")

    if text.startswith("/"):
        parts = text[1:].split(maxsplit=1)
        if not parts: return
        cmd_name = parts[0].lower()
        if cmd_name in RESERVED_NOTE_NAMES:
            return
        if cmd_name in s["notes"]:
            note = s["notes"][cmd_name]
            raw = note.get("text", "")
            target_user = user
            reply_msg = m.get("reply_to_message")
            if reply_msg and reply_msg.get("from"):
                target_user = reply_msg["from"]
            filled = fill_dynamic_vars(raw, target_user, chat)
            clean_text, markup = parse_simple_buttons(filled)
            if note["type"] == "text":
                if not clean_text:
                    clean_text = "(kosong)"
                ok, err = validate_telegram_html(clean_text)
                if not ok:
                    clean_text = f"⚠️ HTML note error: {err}\n\n{html.escape(filled)}"
                send_message(chat_id, clean_text, markup, reply_to=m["message_id"])
            else:
                send_media_raw(chat_id, note["type"], note["file_id"], clean_text, markup, reply_to=m["message_id"])
        return

# ==================== POST LOG ====================
def get_post_log(session):
    log = session.setdefault("post_log", [])
    if not isinstance(log, list): log = []; session["post_log"] = log
    return log

def find_post_log(session, log_id):
    return next((p for p in get_post_log(session) if p.get("id") == log_id), None)

def add_post_log(session, entry):
    log = get_post_log(session)
    log.insert(0, entry)
    while len(log) > MAX_POST_LOG: log.pop()

def summarize_blocks(blocks):
    for block in blocks:
        btype = block.get("type")
        if btype in ("paragraph", "heading"):
            tv = block.get("text", "")
            if isinstance(tv, list):
                parts = []
                for x in tv:
                    if isinstance(x, str): parts.append(x)
                    elif isinstance(x, dict): parts.append(str(x.get("text", "")))
                tv = "".join(parts)
            if tv: return str(tv)[:40].replace("\n", " ").strip()
    return "(postingan)"

def extract_buttons_text(blocks, session):
    lines = []; actions = session.get("button_actions", {})
    for block in blocks:
        if block.get("type") != "buttons": continue
        parts = []
        for btn in block.get("buttons", []):
            label = btn.get("text", "?")
            if "url" in btn: spec = btn["url"]
            elif "callback_data" in btn:
                cb = btn["callback_data"]
                if cb.startswith("act_"):
                    cbp = cb.split("_", 2)
                    token = cbp[2] if len(cbp) == 3 else ""
                    action = actions.get(token, {})
                    if action.get("type") == "popup":
                        prefix = "alert:" if action.get("alert") else "popup:"
                        spec = prefix + " " + action.get("text", "")
                    elif action.get("type") == "rules": spec = "rules"
                    else: spec = "(aksi)"
                else: spec = "(callback)"
            elif "copy_text" in btn: spec = "copy: " + btn["copy_text"].get("text", "")
            else: spec = "?"
            parts.append(f"{label} - {spec}")
        if parts: lines.append(" && ".join(parts))
    return "\n".join(lines) if lines else "(tidak ada tombol)"

# ==================== MENUS ====================
def main_menu(chat_id, message_id=None):
    s = get_session(chat_id)
    count = len(s["items"]); chans = s.get("channels", [])
    ch_warn = "\n⚠️ <i>Tambahkan channel tujuan dulu di menu 📺 Kelola Channel.</i>" if not chans else ""
    owner_tag = "\n👑 <i>Mode Owner aktif</i>" if is_owner(chat_id) else ""
    text = (
        f"⛩️ <b>𝐃𝐄𝐂𝐎𝐁𝐎𝐓 𝐒𝐓𝐔𝐃𝐈𝐎</b> ⛩️\n"
        f"<i>東京 — Tokyo Aesthetic Edition</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Elemen Draft:</b> <code>{count}</code>\n"
        f"📺 <b>Channel:</b> <code>{len(chans)}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━{ch_warn}{owner_tag}\n"
        f"<i>Pilih menu di bawah untuk mulai mendekorasi:</i>"
    )
    rows = [
        [{"text": "📝 Teks", "callback_data": "add_text"}, {"text": "🖼 Media", "callback_data": "add_photo"}, {"text": "🎵 Lagu", "callback_data": "add_audio"}],
        [{"text": "🎨 Theme", "callback_data": "theme_menu"}, {"text": "🔗 Rich", "callback_data": "add_custom_buttons"}, {"text": "⌨️ Inline", "callback_data": "add_inline_keyboard"}],
        [{"text": "📊 Tabel", "callback_data": "add_table"}, {"text": "👍 Reaction", "callback_data": "add_reaction"}, {"text": "📋 Board", "callback_data": "add_board"}],
        [{"text": "↕️ Urutkan", "callback_data": "manage"}, {"text": "📜 Riwayat", "callback_data": "posts"}, {"text": "📺 Channel", "callback_data": "manage_channels"}],
        [{"text": "👁 Preview", "callback_data": "preview"}, {"text": "🚀 Terbitkan", "callback_data": "publish"}],
        [{"text": "🗑 Kosongkan Editor", "callback_data": "clear"}]
    ]
    if is_owner(chat_id):
        rows.append([{"text": "🔍 Cek Log", "callback_data": "owner_logs"}, {"text": "📈 Monitor", "callback_data": "monitor_menu"}])
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def owner_logs_menu(chat_id, message_id=None, note=""):
    if not is_owner(chat_id):
        return
    log_channel = LOG_CHANNEL_ID
    if log_channel:
        uid = bot_user_id()
        mem = api("getChatMember", {"chat_id": log_channel, "user_id": uid})
        bot_admin = mem.get("ok") and mem.get("result", {}).get("status") in ("administrator", "creator")
        ch_info = api("getChat", {"chat_id": log_channel})
        ch_name = ch_info.get("result", {}).get("title", str(log_channel)) if ch_info.get("ok") else "?"
        status_line = (
            f"📺 <b>Log Channel:</b> <code>{log_channel}</code>\n"
            f"📛 <b>Nama:</b> {html.escape(str(ch_name))}\n"
            f"🤖 <b>Bot Admin:</b> {'✅ Ya' if bot_admin else '❌ Tidak'}\n"
        )
    else:
        status_line = "📺 <b>Log Channel:</b> ❌ Belum diset\n"
    last_bk = time.strftime("%d/%m/%Y %H:%M", time.localtime(LAST_BACKUP)) if LAST_BACKUP else "belum pernah"
    text = (
        f"🔍 <b>STATUS LOG CHANNEL</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n\n" if note else "")
        + status_line
        + f"\n💾 <b>Backup Terakhir:</b> {last_bk}\n"
        + f"📈 <b>Log Sesi Ini:</b> <code>{LOG_COUNTER}</code> pesan\n"
        + f"⏱ <b>Uptime:</b> {format_uptime()}\n"
        + f"\n<i>Pengaturan via: /setlogs -100xxx</i>"
    )
    rows = []
    if log_channel:
        rows.append([{"text": "📤 Kirim Test Log", "callback_data": "owner_log_test"}, {"text": "💾 Backup Sekarang", "callback_data": "owner_backup_now"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

# ==================== THEME MENU ====================
def theme_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id)
    themes = get_all_themes(s)
    rows = []
    default_keys = list(DEFAULT_THEMES.keys())
    custom_keys = [k for k, v in themes.items() if v["is_custom"]]
    for k in default_keys:
        if k in themes:
            rows.append([{"text": themes[k]["name"], "callback_data": f"theme_pick_{k}"}])
    if custom_keys:
        rows.append([{"text": "── CUSTOM THEMES ──", "callback_data": "noop"}])
        for k in custom_keys:
            rows.append([{"text": f"🎨 {themes[k]['name']}", "callback_data": f"theme_pick_{k}"}, {"text": "🗑", "callback_data": f"theme_del_{k}"}])
    rows.append([{"text": "➕ Tambah Custom Theme", "callback_data": "theme_add"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    text = (
        f"🎨 <b>THEME PRESET</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n\n" if note else "")
        + f"<i>Pilih preset. Setelah dipilih, kamu isi field yang dibutuhkan.</i>\n\n"
        + f"📦 Default: <code>{len([k for k in default_keys if k in themes])}</code>\n"
        + f"🎨 Custom: <code>{len(custom_keys)}</code>"
    )
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def theme_pick_prompt(chat_id, theme_key, message_id=None):
    s = get_session(chat_id)
    themes = get_all_themes(s)
    theme = themes.get(theme_key)
    if not theme:
        theme_menu(chat_id, message_id, "Theme tidak ditemukan.")
        return
    fields = theme.get("fields", [])
    if not fields:
        # Langsung apply
        s["items"].append({"type": "text", "text": theme["template"]})
        save_state()
        send_message(chat_id, f"✅ Theme <b>{theme['name']}</b> ditambahkan ke draft.")
        main_menu(chat_id)
        return
    s["temp_theme_key"] = theme_key
    s["temp_theme_fields"] = {}
    s["temp_theme_field_idx"] = 0
    s["waiting"] = "theme_fill"
    field_name = fields[0]
    send_message(chat_id, f"🎨 <b>THEME: {theme['name']}</b>\n\nField 1/{len(fields)}: <code>{field_name}</code>\n\nKetik isinya (HTML allowed). /cancel batal.")

def theme_fill_next(chat_id, text):
    s = get_session(chat_id)
    themes = get_all_themes(s)
    theme_key = s.get("temp_theme_key")
    theme = themes.get(theme_key)
    if not theme:
        s["waiting"] = None
        send_message(chat_id, "❌ Theme hilang."); main_menu(chat_id)
        return
    fields = theme.get("fields", [])
    idx = s.get("temp_theme_field_idx", 0)
    ok, err = validate_telegram_html(text)
    if not ok:
        send_message(chat_id, html.escape(f"❌ HTML invalid: {err}\nKirim ulang atau /cancel."))
        return
    s["temp_theme_fields"][fields[idx]] = text
    idx += 1
    s["temp_theme_field_idx"] = idx
    if idx >= len(fields):
        final_text = apply_theme_template(theme["template"], s["temp_theme_fields"])
        ok, err = validate_telegram_html(final_text)
        if not ok:
            send_message(chat_id, html.escape(f"❌ Template final invalid: {err}\nCoba lagi /cancel."))
            s["waiting"] = None
            s.pop("temp_theme_key", None); s.pop("temp_theme_fields", None); s.pop("temp_theme_field_idx", None)
            return
        s["items"].append({"type": "text", "text": final_text})
        s["waiting"] = None
        s.pop("temp_theme_key", None); s.pop("temp_theme_fields", None); s.pop("temp_theme_field_idx", None)
        save_state()
        send_message(chat_id, f"✅ Theme <b>{theme['name']}</b> ditambahkan ke draft.")
        main_menu(chat_id)
        return
    field_name = fields[idx]
    send_message(chat_id, f"Field {idx + 1}/{len(fields)}: <code>{field_name}</code>\n\nKetik isinya:")

# ==================== MONITOR MENU ====================
def monitor_menu(chat_id, message_id=None, note=""):
    if not is_owner(chat_id):
        return
    s = get_session(chat_id)
    monitors = s.get("monitors", [])
    text = (
        f"📈 <b>UPTIME MONITOR</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n\n" if note else "")
    )
    if not monitors:
        text += "<i>Belum ada URL yang dimonitor.</i>"
    else:
        text += f"<i>Total: {len(monitors)} URL. Cek setiap 5 menit.</i>\n"
    rows = []
    for i, mon in enumerate(monitors):
        status_emoji = {"up": "🟢", "down": "🔴", "unknown": "⚪"}.get(mon.get("status", "unknown"), "⚪")
        name = mon.get("name", mon.get("url", "?"))
        rows.append([
            {"text": f"{status_emoji} {name[:30]}", "callback_data": "noop"},
            {"text": "🔄 Cek", "callback_data": f"monitor_test_{i}"},
            {"text": "🗑", "callback_data": f"monitor_del_{i}"}
        ])
    rows.append([{"text": "➕ Tambah URL", "callback_data": "monitor_add"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def post_log_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id); log = get_post_log(s)
    active = [e for e in log if not e.get("deleted")]
    rows = []
    for entry in active:
        dt = time.strftime("%d/%m %H:%M", time.localtime(entry.get("published_at", 0)))
        label = str(entry.get("preview", "Postingan"))[:35]
        rows.append([{"text": f"📄 {dt} | {label}", "callback_data": "post_view_" + entry["id"]}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    text = f"📜 <b>RIWAYAT POSTING</b>\n━━━━━━━━━━━━━━━━━━━━\n" + (note + "\n\n" if note else "") + f"<i>Tersimpan: {len(active)}/{MAX_POST_LOG}</i>\nPilih postingan untuk melihat detail."
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def post_detail(chat_id, log_id, message_id=None):
    s = get_session(chat_id); entry = find_post_log(s, log_id)
    if not entry: post_log_menu(chat_id, message_id, "Postingan tidak ditemukan."); return
    rows = [
        [{"text": "✏️ Edit Tombol", "callback_data": "post_edit_buttons_" + log_id}],
        [{"text": "🗑 Hapus dari log", "callback_data": "post_delete_" + log_id}],
        [{"text": "⬅️ Daftar Postingan", "callback_data": "posts"}],
    ]
    dt = time.strftime("%d/%m/%Y %H:%M", time.localtime(entry.get("published_at", 0)))
    btn_text = extract_buttons_text(entry.get("blocks", []), s)
    text = f"📄 <b>DETAIL POSTINGAN</b>\n\n📺 <b>Channel:</b> {entry.get('channel_id', '?')}\n🕐 <b>Waktu:</b> {dt}\n🆔 <b>Message ID:</b> {entry.get('message_id', '?')}\n📌 <b>Status:</b> {'❌ Terhapus' if entry.get('deleted') else '✅ Aktif'}\n\n━━━━━━━━━━━━━━━━━━━━\n<b>Tombol saat ini:</b>\n{btn_text}"
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def edit_post_buttons_prompt(chat_id, log_id, message_id=None):
    s = get_session(chat_id); entry = find_post_log(s, log_id)
    if not entry: post_log_menu(chat_id, message_id, "Postingan tidak ditemukan."); return
    s["waiting"] = "edit_post_buttons"; s["edit_post_log_id"] = log_id
    current = extract_buttons_text(entry.get("blocks", []), s)
    send_message(chat_id, f"✏️ <b>EDIT TOMBOL POSTINGAN</b>\n\nTombol saat ini:\n<code>{current}</code>\n\nKirim format tombol BARU.\nContoh: Judul - https://t.me/xxx\nBaris baru = baris tombol baru. Gunakan && untuk tombol sebaris.\nJenis: popup:, alert:, rules, share:, copy:.\n\nKetik - untuk menghapus semua tombol.\n/cancel untuk batal.")

def channels_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id); chans = s.get("channels", [])
    text = f"📺 <b>KELOLA CHANNEL</b>\n━━━━━━━━━━━━━━━━━━━━\n" + (note + "\n\n" if note else "")
    if not chans: text += "<i>Belum ada channel tujuan. Tambahkan channel.</i>"
    else: text += f"<i>Total channel terdaftar: {len(chans)}</i>\n"
    rows = []
    for i, c in enumerate(chans):
        rows.append([{"text": f"📢 {c['name']}", "callback_data": "noop"}, {"text": "🗑 Hapus", "callback_data": f"del_chan_{i}"}])
    rows.append([{"text": "➕ Tambah Channel Manual", "callback_data": "add_channel"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def publish_menu(chat_id, message_id=None):
    s = get_session(chat_id); chans = s.get("channels", [])
    if not chans: send_message(chat_id, "❌ Belum ada channel."); return
    if not s.get("items"): send_message(chat_id, "Postingan masih kosong."); return
    if "temp_publish_selected" not in s: s["temp_publish_selected"] = []
    selected = [i for i in s["temp_publish_selected"] if i < len(chans)]
    s["temp_publish_selected"] = selected
    text = "🚀 <b>PILIH CHANNEL TUJUAN</b>\n\nPilih channel yang ingin di-upload:\n"
    rows = []
    for i, c in enumerate(chans):
        mark = "☑️ " if i in selected else "▫️ "
        rows.append([{"text": f"{mark}{c['name']}", "callback_data": f"pub_pick_{i}"}])
    rows.append([{"text": f"🚀 Terbitkan ke {len(selected)} Channel", "callback_data": "pub_do"}])
    rows.append([{"text": "❌ Batal", "callback_data": "home"}])
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def execute_publish(chat_id, message_id=None):
    s = get_session(chat_id); chans = s.get("channels", []); selected = s.get("temp_publish_selected", [])
    if not selected:
        msg = "❌ Tidak ada channel yang dipilih. Batal."
        if message_id: edit_message(chat_id, message_id, msg)
        else: send_message(chat_id, msg)
        main_menu(chat_id); return
    items = s["items"]; blocks = build_blocks(items, chat_id); rich_json = json.dumps({"blocks": blocks}, ensure_ascii=False)
    inline_rows = []
    reaction_items = [i for i in items if i.get("type") == "reaction"]
    for r in reaction_items:
        row = [{"text": f"{emoji} 0", "callback_data": f"react_{chat_id}_{r['token']}_{idx}"} for idx, emoji in enumerate(r["emojis"])]
        if row: inline_rows.append(row)
    board_items = [i for i in items if i.get("type") == "board"]
    for b in board_items: inline_rows.append([{"text": b["btn_text"], "callback_data": f"board_{chat_id}_{b['token']}"}])
    existing_inline = next((i for i in items if i.get("type") == "inline_keyboard"), None)
    if existing_inline:
        for row in existing_inline["buttons"]: inline_rows.append(row)
    inline_markup = {"inline_keyboard": inline_rows} if inline_rows else None
    uid = bot_user_id()
    if uid is None: send_message(chat_id, "❌ Token bot tidak valid."); return
    success = 0; failed = []
    for idx in selected:
        if idx >= len(chans): continue
        chan = chans[idx]; channel_id = chan["id"]
        member = api("getChatMember", {"chat_id": channel_id, "user_id": uid})
        if not member.get("ok") or member.get("result", {}).get("status") not in ("administrator", "creator"):
            failed.append(f"{chan['name']} (Bot bukan admin)"); continue
        payload = {"chat_id": channel_id, "rich_message": rich_json}
        if inline_markup: payload["reply_markup"] = json.dumps(inline_markup, ensure_ascii=False)
        result = api("sendRichMessage", payload)
        if result.get("ok"):
            success += 1; sent_mid = result.get("result", {}).get("message_id")
            if sent_mid:
                for r in reaction_items: s.setdefault("reactions", {})[r["token"]] = {"votes": {}, "channel_id": channel_id, "message_id": sent_mid, "emojis": r["emojis"]}
                if board_items:
                    post_key = f"{channel_id}:{sent_mid}"; board_posts = s.setdefault("board_posts", {})
                    board_posts[post_key] = {"channel_id": str(channel_id), "message_id": sent_mid, "base_blocks": json.loads(json.dumps(blocks, ensure_ascii=False)), "messages": [], "tokens": [b["token"] for b in board_items], "reply_markup": json.loads(json.dumps(inline_markup, ensure_ascii=False)) if inline_markup else None}
                    for b in board_items: s.setdefault("boards", {})[b["token"]] = {"post_key": post_key, "channel_id": str(channel_id), "message_id": sent_mid}
                log_entry = {"id": secrets.token_hex(5), "channel_id": channel_id, "message_id": sent_mid, "blocks": json.loads(json.dumps(blocks, ensure_ascii=False)), "preview": summarize_blocks(blocks), "published_at": int(time.time()), "deleted": False}
                add_post_log(s, log_entry)
        else: failed.append(f"{chan['name']} ({result.get('description', 'Error')})")
    s.pop("temp_publish_selected", None)
    if success > 0:
        old = sessions.get(chat_id, {})
        sessions[chat_id] = {"items": [], "waiting": None, "channel_id": old.get("channel_id", ""), "bot_message_ids": old.get("bot_message_ids", []), "button_actions": old.get("button_actions", {}), "rules_text": old.get("rules_text", ""), "post_log": old.get("post_log", []), "channels": old.get("channels", []), "reactions": old.get("reactions", {}), "boards": old.get("boards", {}), "board_posts": old.get("board_posts", {}), "notes": old.get("notes", {}), "themes": old.get("themes", {}), "monitors": old.get("monitors", []), "backup_ids": old.get("backup_ids", [])}
        msg = f"✅ Berhasil diterbitkan ke {success} channel."
        if failed: msg += f"\n❌ Gagal:\n" + "\n".join(failed)
        if message_id: edit_message(chat_id, message_id, msg)
        else: send_message(chat_id, msg)
        main_menu(chat_id)
    else:
        msg = f"❌ Gagal menerbitkan:\n" + "\n".join(failed)
        if message_id: edit_message(chat_id, message_id, msg)
        else: send_message(chat_id, msg)

def prompt(chat_id, kind, text):
    get_session(chat_id)["waiting"] = kind
    send_message(chat_id, text + "\n\nKetik /cancel untuk batal.")

def start_rich_builder(chat_id, message_id=None):
    s = get_session(chat_id); s["temp_vb_rows"] = []; s["temp_vb_current_row"] = []; s["waiting"] = "vb_rich_label"
    text = "🔗 <b>VISUAL BUILDER (Rich)</b>\n\nLangkah 1: Ketik Teks/Label untuk tombol:\n\nKetik /cancel untuk batal."
    if message_id: edit_message(chat_id, message_id, text)
    else: send_message(chat_id, text)

def start_inline_builder(chat_id, message_id=None):
    s = get_session(chat_id); s["temp_vb_rows"] = []; s["temp_vb_current_row"] = []; s["waiting"] = "vb_inline_label"
    text = "⌨️ <b>VISUAL BUILDER (Inline)</b>\n\nLangkah 1: Ketik Teks/Label untuk tombol:\n\nKetik /cancel untuk batal."
    if message_id: edit_message(chat_id, message_id, text)
    else: send_message(chat_id, text)

def item_label(item, index):
    labels = {"text": "📝 Teks", "photo": "🖼 Foto", "video": "🎬 Video", "animation": "🎞 GIF", "audio": "🎵 Lagu", "quote": "❝ Blockquote", "button": "🔗 Tombol Link", "button_row": "🔗 Baris Tombol", "table": "📊 Tabel", "inline_keyboard": "⌨️ Inline Keyboard", "reaction": "👍 Reaction", "board": "📋 Board"}
    title = labels.get(item.get("type"), item.get("type", "Elemen"))
    preview = item.get("text", item.get("caption", ""))
    if item.get("type") in ("photo", "audio"): preview = item.get("caption", "")
    if item.get("type") == "audio":
        perf = item.get("performer", "")
        t = item.get("title", "")
        preview = f"{perf} - {t}".strip(" -") or "Audio"
    if item.get("type") == "reaction": preview = " ".join(item.get("emojis", []))
    if item.get("type") == "board": preview = item.get("prompt", "")
    if preview:
        preview = preview.replace("\n", " ")[:34]
        return f"{index + 1}. {title}: {preview}"
    return f"{index + 1}. {title}"

def manage_menu(chat_id, message_id=None):
    session = get_session(chat_id); items = session["items"]
    if not items: send_message(chat_id, "Belum ada elemen untuk diatur."); main_menu(chat_id); return
    rows = []
    for i, item in enumerate(items): rows.append([{"text": item_label(item, i), "callback_data": f"item_{i}"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    send_message(chat_id, "Pilih elemen untuk memindahkan posisi atau menghapusnya:", inline_keyboard(rows))

def item_actions(chat_id, index, message_id=None):
    items = sessions[chat_id]["items"]
    if index < 0 or index >= len(items): main_menu(chat_id, message_id); return
    rows = []; move = []
    if index > 0: move.append({"text": "⬆️ Naik", "callback_data": f"up_{index}"})
    if index < len(items) - 1: move.append({"text": "⬇️ Turun", "callback_data": f"down_{index}"})
    if move: rows.append(move)
    rows.append([{"text": "✏️ Edit", "callback_data": f"edit_{index}"}])
    if items[index].get("type") in ("photo", "video", "animation"): rows.append([{"text": "📝 Edit caption", "callback_data": f"edit_caption_{index}"}])
    rows.append([{"text": "🗑 Hapus", "callback_data": f"del_{index}"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "manage"}])
    send_message(chat_id, item_label(items[index], index) + "\nPilih tindakan:", inline_keyboard(rows))

# ==================== HTML PARSERS ====================
class RichHTMLTree(HTMLParser):
    VOID = {"br", "hr", "img", "input"}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.root = {"tag": "root", "attrs": {}, "children": []}; self.stack = [self.root]
    def handle_starttag(self, tag, attrs):
        node = {"tag": tag.lower(), "attrs": dict(attrs), "children": []}
        self.stack[-1]["children"].append(node)
        if tag.lower() not in self.VOID: self.stack.append(node)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in self.VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i]["tag"] == tag: del self.stack[i:]; break
    def handle_data(self, data):
        if data: self.stack[-1]["children"].append(data)

INLINE_TAGS = {"b": "bold", "strong": "bold", "i": "italic", "em": "italic", "u": "underline", "ins": "underline", "s": "strikethrough", "strike": "strikethrough", "del": "strikethrough", "tg-spoiler": "spoiler", "code": "code"}

def rich_inline(nodes):
    out = []
    for node in nodes:
        if isinstance(node, str): out.append(node); continue
        tag, attrs, children = node["tag"], node["attrs"], node["children"]; inner = rich_inline(children)
        if tag == "a" and attrs.get("href"): out.append({"type": "url", "text": inner, "url": attrs["href"]})
        elif tag == "span" and attrs.get("class") == "tg-spoiler": out.append({"type": "spoiler", "text": inner})
        elif tag in INLINE_TAGS: out.append({"type": INLINE_TAGS[tag], "text": inner})
        elif tag == "tg-math": out.append({"type": "mathematical_expression", "expression": plain_text(children)})
        elif tag == "tg-emoji" and attrs.get("emoji-id"): out.extend(inner)
        elif tag == "br": out.append("\n")
        else: out.extend(inner)
    return out[0] if len(out) == 1 and isinstance(out[0], str) else out

def plain_text(nodes):
    parts = []
    for node in nodes:
        if isinstance(node, str): parts.append(node)
        else: parts.append(plain_text(node["children"]))
    return "".join(parts)

def child_nodes(node, tag): return [x for x in node.get("children", []) if isinstance(x, dict) and x.get("tag") == tag]

def html_nodes_to_blocks(nodes):
    blocks = []; inline_acc = []
    def flush():
        nonlocal inline_acc
        text = rich_inline(inline_acc)
        if text not in ("", []): blocks.append({"type": "paragraph", "text": text})
        inline_acc = []
    for node in nodes:
        if isinstance(node, str):
            if node.strip() == "": continue
            inline_acc.append(node); continue
        tag, attrs, children = node["tag"], node["attrs"], node["children"]
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "hr", "details", "ul", "ol", "pre", "footer", "table", "tg-math-block"):
            flush()
            if tag == "hr": blocks.append({"type": "divider"})
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"): blocks.append({"type": "heading", "size": int(tag[1]), "text": rich_inline(children)})
            elif tag == "blockquote":
                qb = html_nodes_to_blocks(children)
                if not qb: qb = [{"type": "paragraph", "text": ""}]
                blocks.append({"type": "expandable_blockquote" if "expandable" in attrs else "blockquote", "blocks": qb})
            elif tag == "table":
                table_rows = []
                def find_trs(parent):
                    found = []
                    for child in parent.get("children", []):
                        if isinstance(child, dict):
                            if child.get("tag") == "tr": found.append(child)
                            else: found.extend(find_trs(child))
                    return found
                for tr in find_trs(node):
                    row_cells = []
                    for cell in tr.get("children", []):
                        if isinstance(cell, dict) and cell.get("tag") in ("th", "td"):
                            row_cells.append({"text": rich_inline(cell.get("children", [])), "is_header": cell.get("tag") == "th", "align": cell.get("attrs", {}).get("align", "left")})
                    if row_cells: table_rows.append(row_cells)
                if table_rows: blocks.append({"type": "table", "cells": table_rows, "is_bordered": True, "is_striped": True, "is_compact": True})
            elif tag == "details":
                summaries = child_nodes(node, "summary"); summary = rich_inline(summaries[0]["children"]) if summaries else "Detail"
                body = [x for x in children if not (isinstance(x, dict) and x.get("tag") == "summary")]
                blocks.append({"type": "details", "summary": summary, "blocks": html_nodes_to_blocks(body), "is_open": "open" in attrs})
            elif tag in ("ul", "ol"):
                items = []
                for li in child_nodes(node, "li"): items.append({"label": "•" if tag == "ul" else str(len(items)+1), "blocks": html_nodes_to_blocks(li["children"]) or [{"type": "paragraph", "text": rich_inline(li["children"])}]})
                blocks.append({"type": "list", "items": items})
            elif tag == "pre": blocks.append({"type": "pre", "text": plain_text(children)})
            elif tag == "footer": blocks.append({"type": "footer", "text": rich_inline(children)})
            else: blocks.append({"type": "paragraph", "text": rich_inline(children)})
        else: inline_acc.append(node)
    flush(); return blocks

BUTTON_LINE_RE = re.compile(r"^\s*(.+?)\s*-\s*(.+?)\s*$", re.S)

def normalize_button_url(value):
    value = (value or "").strip()
    if value.lower().startswith(("t.me/", "www.t.me/")): value = "https://" + value
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in ("https", "http", "tg") or not parsed.netloc: return None
    except ValueError: return None
    return value

def make_action_button(chat_id, label, action_type, action_text="", alert=False):
    s = get_session(chat_id); token = secrets.token_hex(4); actions = s.setdefault("button_actions", {})
    actions[token] = {"type": action_type, "text": action_text, "alert": bool(alert)}
    return {"text": label[:64], "callback_data": f"act_{chat_id}_{token}"}

def parse_button_spec(chat_id, label, spec):
    spec = spec.strip(); lower = spec.lower()
    if lower.startswith("popup:"): return make_action_button(chat_id, label, "popup", spec[6:].strip()) if 1 <= len(spec[6:].strip()) <= 200 else None
    if lower.startswith("alert:"): return make_action_button(chat_id, label, "popup", spec[6:].strip(), alert=True) if 1 <= len(spec[6:].strip()) <= 200 else None
    if lower == "rules":
        rules_target = normalize_button_url(get_session(chat_id).get("rules_text", ""))
        return {"text": label[:64], "url": rules_target} if rules_target else make_action_button(chat_id, label, "rules")
    if lower.startswith("copy:"):
        copied = spec[5:].strip(); return {"text": label[:64], "copy_text": {"text": copied}} if 1 <= len(copied) <= 256 else None
    if lower.startswith("share:"):
        share_text = spec[6:].strip(); return {"text": label[:64], "url": "https://t.me/share/url?text=" + quote(share_text, safe="")} if share_text else None
    normalized_url = normalize_button_url(spec)
    return {"text": label[:64], "url": normalized_url} if normalized_url else None

def parse_button_format(text, chat_id):
    errors = []; raw_rows = [line.strip() for line in text.splitlines() if line.strip()]
    if not raw_rows: return None, "Format tombol masih kosong."
    total = 0; normalized = []
    for row_number, line in enumerate(raw_rows, 1):
        parts = [part.strip() for part in line.split("&&")]
        if len(parts) > 8: errors.append(f"Baris {row_number}: maksimal 8 tombol."); continue
        row_specs = []
        for part in parts:
            match = BUTTON_LINE_RE.match(part)
            if not match: errors.append(f"Baris {row_number}: format tidak sesuai."); continue
            label, spec = match.group(1).strip(), match.group(2).strip()
            if not label or len(label) > 64: errors.append(f"Baris {row_number}: label 1-64 karakter."); continue
            lower_spec = spec.lower(); normalized_url = normalize_button_url(spec)
            if normalized_url: valid = True
            elif lower_spec == "rules": valid = True
            elif lower_spec.startswith(("popup:", "alert:")): valid = 1 <= len(spec.split(":", 1)[1].strip()) <= 200
            elif lower_spec.startswith("copy:"): valid = 1 <= len(spec.split(":", 1)[1].strip()) <= 256
            elif lower_spec.startswith("share:"): valid = bool(spec.split(":", 1)[1].strip())
            else: valid = False
            if not valid: errors.append(f"Baris {row_number}: tombol tidak valid."); continue
            row_specs.append((label, spec))
        if len(row_specs) != len(parts): continue
        normalized.append(row_specs); total += len(row_specs)
    if errors: return None, "Format error:\n" + "\n".join(errors)
    if total > 32: return None, "Maksimal 32 tombol."
    rows = []
    for row_specs in normalized:
        buttons = [parse_button_spec(chat_id, label, spec) for label, spec in row_specs]
        if any(b is None for b in buttons): return None, "Tombol tidak valid."
        rows.append({"type": "buttons", "buttons": buttons, "align": "center"})
    return rows, None

HTML_ALLOWED_TAGS = {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "tg-spoiler", "a", "code", "pre", "blockquote", "br", "p", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "details", "summary", "ul", "ol", "li", "footer", "table", "tr", "th", "td", "tg-math", "tg-math-block", "tg-emoji", "span", "mark", "sub", "sup"}
INLINE_ONLY_TAGS = {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "tg-spoiler", "a", "code", "tg-emoji", "span", "mark", "sub", "sup"}

class TelegramHTMLValidator(HTMLParser):
    VOID = {"br", "hr"}
    ATTRS = {"a": {"href"}, "blockquote": {"expandable"}, "span": {"class"}, "code": {"class"}, "tg-emoji": {"emoji-id"}, "td": {"align"}, "th": {"align"}, "details": {"open"}}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.stack = []; self.errors = []
    def handle_starttag(self, tag, attrs):
        tag = tag.lower(); attrs = dict(attrs)
        if tag not in HTML_ALLOWED_TAGS: self.errors.append(f"Tag <{tag}> tidak didukung."); return
        allowed = self.ATTRS.get(tag, set()); bad = [k for k in attrs if k not in allowed]
        if bad: self.errors.append(f"Atribut tidak valid pada <{tag}>.")
        if tag == "a" and not attrs.get("href"): self.errors.append("Tag <a> butuh href.")
        elif tag == "a" and attrs.get("href"):
            try:
                ph = urlsplit(str(attrs["href"]))
                if ph.scheme.lower() not in ("http", "https", "tg") or not ph.netloc: self.errors.append("href tidak valid.")
            except ValueError: self.errors.append("href error.")
        if tag == "span" and attrs.get("class") != "tg-spoiler": self.errors.append('Gunakan <span class="tg-spoiler">.')
        if tag == "code" and "class" in attrs and not re.fullmatch(r"language-[A-Za-z0-9_+-]+", str(attrs.get("class", ""))): self.errors.append("Class <code> harus language-... .")
        if tag == "details" and "open" in attrs and attrs.get("open") not in (None, ""): self.errors.append("Gunakan <details open>.")
        if tag in ("td", "th") and "align" in attrs and attrs.get("align") not in ("left", "center", "right"): self.errors.append("align harus left/center/right.")
        if tag == "tg-emoji" and not str(attrs.get("emoji-id", "")).isdigit(): self.errors.append("emoji-id numerik.")
        if tag == "blockquote" and any(k != "expandable" for k in attrs): self.errors.append("Atribut blockquote invalid.")
        if tag == "blockquote" and "expandable" in attrs and attrs.get("expandable") not in (None, ""): self.errors.append("Gunakan <blockquote expandable>.")
        if tag in ("tr", "th", "td") and "table" not in self.stack: self.errors.append(f"<{tag}> di dalam <table>.")
        if tag == "tg-math-block" and self.stack and self.stack[-1] in INLINE_ONLY_TAGS: self.errors.append("<tg-math-block> tidak di dalam tag inline.")
        if tag not in self.VOID: self.stack.append(tag)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs); tag = tag.lower()
        if tag not in self.VOID and self.stack and self.stack[-1] == tag: self.stack.pop()
    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.VOID: self.errors.append(f"<{tag}> tidak perlu penutup."); return
        if not self.stack: self.errors.append(f"</{tag}> tidak ada pasangan."); return
        if self.stack[-1] != tag: self.errors.append(f"Urutan </{tag}> salah."); return
        self.stack.pop()
    def close(self):
        super().close()
        if self.stack: self.errors.append("Tag belum ditutup: " + ", ".join(f"<{x}>" for x in self.stack) + ".")

def validate_telegram_html(text):
    p = TelegramHTMLValidator()
    try: p.feed(text); p.close()
    except Exception as exc: return False, f"HTML invalid: {exc}"
    if p.errors: return False, p.errors[0]
    return True, None

def format_uptime(seconds=None):
    total = max(0, int((time.time() - START_TIME) if seconds is None else seconds))
    days, rem = divmod(total, 86400); hours, rem = divmod(rem, 3600); minutes, secs = divmod(rem, 60)
    parts = []
    if days: parts.append(f"{days} hari")
    if hours or days: parts.append(f"{hours} jam")
    if minutes or hours or days: parts.append(f"{minutes} menit")
    parts.append(f"{secs} detik")
    return ", ".join(parts)

def parse_post_text(text, chat_id):
    blocks = []; content_lines = []
    def flush_content():
        nonlocal content_lines
        clean_text = "\n".join(content_lines).strip(); content_lines = []
        if not clean_text: return
        parser = RichHTMLTree()
        try: parser.feed(clean_text); parser.close(); blocks.extend(html_nodes_to_blocks(parser.root["children"]))
        except Exception: blocks.append({"type": "paragraph", "text": clean_text})
    for line in text.splitlines():
        if not line.strip(): content_lines.append(line); continue
        parsed, error = parse_button_format(line, chat_id)
        if parsed and not error: flush_content(); blocks.extend(parsed)
        else: content_lines.append(line)
    flush_content(); return blocks

def build_blocks(items, chat_id=None):
    blocks = []; photo_blocks = []
    def flush_photos():
        nonlocal photo_blocks
        if not photo_blocks: return
        if len(photo_blocks) == 1: blocks.append(photo_blocks[0])
        else: blocks.append({"type": "slideshow", "blocks": photo_blocks})
        photo_blocks = []
    for item in items:
        kind = item.get("type")
        if kind == "photo":
            ip = {"type": "photo", "media": item["file_id"]}
            if item.get("spoiler"): ip["has_spoiler"] = True
            pb = {"type": "photo", "photo": ip}
            if item.get("caption"): pb["caption"] = {"text": item["caption"]}
            photo_blocks.append(pb)
        else:
            flush_photos()
            if kind == "text":
                if chat_id is not None: blocks.extend(parse_post_text(item.get("text", ""), chat_id))
                else: blocks.append({"type": "paragraph", "text": item.get("text", "")})
            elif kind == "quote": blocks.append({"type": "blockquote", "blocks": [{"type": "paragraph", "text": item.get("text", "")}]})
            elif kind == "video":
                iv = {"type": "video", "media": item["file_id"]}
                if item.get("spoiler"): iv["has_spoiler"] = True
                vb = {"type": "video", "video": iv}
                if item.get("caption"): vb["caption"] = {"text": item["caption"]}
                blocks.append(vb)
            elif kind == "animation":
                ab = {"type": "animation", "animation": {"type": "animation", "media": item["file_id"]}}
                if item.get("caption"): ab["caption"] = {"text": item["caption"]}
                blocks.append(ab)
            elif kind == "audio":
                audio = {"type": "audio", "media": item["file_id"]}
                if item.get("title"): audio["title"] = item["title"]
                if item.get("performer"): audio["performer"] = item["performer"]
                blocks.append({"type": "audio", "audio": audio})
            elif kind == "button": blocks.append({"type": "buttons", "buttons": [{"text": item["label"], "url": item["url"]}]})
            elif kind == "button_row": blocks.append({"type": "buttons", "buttons": item.get("buttons", []), "align": "center"})
            elif kind == "board": blocks.append({"type": "paragraph", "text": item.get("prompt", "")})
            elif kind == "table": blocks.append({"type": "table", "cells": item.get("cells", []), "is_bordered": True, "is_striped": True, "is_compact": True})
    flush_photos(); return blocks

def bot_user_id():
    try: return int(BOT_TOKEN.split(":", 1)[0])
    except (ValueError, IndexError): return None

# ==================== CALLBACK HANDLER ====================
def handle_callback(q):
    msg_chat = q["message"]["chat"]; chat_id = msg_chat["id"]; message_id = q["message"]["message_id"]
    data = q.get("data", ""); from_id = q.get("from", {}).get("id")

    if data == "close_menu":
        try: api("deleteMessage", {"chat_id": chat_id, "message_id": message_id})
        except Exception: pass
        try: api("answerCallbackQuery", {"callback_query_id": q["id"]})
        except Exception: pass
        return

    if data.startswith("act_"):
        parts = data.split("_", 2)
        try: owner_id = int(parts[1]); token = parts[2]
        except (ValueError, IndexError): owner_id, token = from_id, ""
        owner_session = get_session(owner_id); action = owner_session.get("button_actions", {}).get(token, {})
        if action.get("type") == "popup": api("answerCallbackQuery", {"callback_query_id": q["id"], "text": action.get("text", "")[:200], "show_alert": bool(action.get("alert"))})
        elif action.get("type") == "rules": api("answerCallbackQuery", {"callback_query_id": q["id"], "text": (owner_session.get("rules_text") or "Peraturan belum diatur.")[:200], "show_alert": True})
        else: api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Aksi tidak ditemukan."})
        return

    if data.startswith("react_"):
        parts = data.split("_", 3)
        try: owner_id = int(parts[1]); token = parts[2]; idx = int(parts[3])
        except (ValueError, IndexError): return
        owner_session = get_session(owner_id); rdata = owner_session.get("reactions", {}).get(token)
        if not rdata: api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Reaction tidak ada."}); return
        votes = rdata.setdefault("votes", {}); current = votes.get(str(from_id))
        if current == idx: del votes[str(from_id)]
        else: votes[str(from_id)] = idx
        save_state()
        markup = q["message"].get("reply_markup", {}); ik = markup.get("inline_keyboard", [])
        for row in ik:
            for btn in row:
                cb = btn.get("callback_data", "")
                if cb.startswith(f"react_{owner_id}_{token}_"):
                    ei = int(cb.split("_")[-1]); cnt = sum(1 for v in votes.values() if v == ei)
                    btn["text"] = f"{rdata['emojis'][ei]} {cnt}"
        api("editMessageReplyMarkup", {"chat_id": msg_chat["id"], "message_id": message_id, "reply_markup": json.dumps(markup, ensure_ascii=False)})
        api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Vote tercatat!"})
        return

    if data.startswith("board_"):
        parts = data.split("_", 2)
        try: owner_id = int(parts[1]); token = parts[2]
        except (ValueError, IndexError): return
        target_channel = str(msg_chat.get("id")); target_message = int(message_id)
        owner_session = get_session(owner_id); bd = owner_session.get("boards", {}).get(token)
        if not bd: api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Board tidak ada.", "show_alert": True}); return
        res = send_message(from_id, "✍️ Ketik pesan anonim (maks 120 karakter).\n/cancel untuk batal.")
        if res.get("ok"):
            us = get_session(from_id); us["waiting"] = "board_msg"; us["board_token"] = token; us["board_owner_id"] = owner_id; us["board_channel_id"] = target_channel; us["board_message_id"] = target_message
            save_state(); api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Cek chat pribadi bot!"})
        else: api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Buka chat bot...", "url": f"https://t.me/{BOT_USERNAME}?start=board_{owner_id}_{token}_{target_channel}_{target_message}"})
        return

    if data.startswith("add_chan_direct_"):
        cid = data.replace("add_chan_direct_", ""); us = get_session(from_id); chans = us.setdefault("channels", [])
        if any(c["id"] == cid for c in chans): api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Channel sudah ada!"})
        else:
            res = api("getChat", {"chat_id": cid}); title = res["result"].get("title", cid) if res.get("ok") else cid
            chans.append({"id": cid, "name": title})
            if not us.get("channel_id"): us["channel_id"] = cid
            save_state(); api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "✅ Ditambahkan!"}); send_message(from_id, f"✅ Channel <b>{title}</b> berhasil ditambahkan!")
        return

    api("answerCallbackQuery", {"callback_query_id": q["id"]})
    if msg_chat.get("type") != "private" or from_id != chat_id: return
    s = get_session(chat_id)
    if data == "noop": return

    # Theme menu callbacks
    if data == "theme_menu":
        theme_menu(chat_id, message_id)
        return
    if data.startswith("theme_pick_"):
        theme_key = data[len("theme_pick_"):]
        theme_pick_prompt(chat_id, theme_key, message_id)
        return
    if data == "theme_add":
        s["waiting"] = "theme_add_name"
        send_message(chat_id, "➕ <b>TAMBAH CUSTOM THEME</b>\n\nLangkah 1: Kirim nama theme (contoh: my_aesthetic).\n\n/cancel batal.")
        return
    if data.startswith("theme_del_"):
        theme_key = data[len("theme_del_"):]
        if theme_key in DEFAULT_THEMES:
            send_message(chat_id, "❌ Default theme tidak bisa dihapus.")
            theme_menu(chat_id, message_id)
            return
        s["themes"].pop(theme_key, None)
        save_state()
        theme_menu(chat_id, message_id, f"🗑 Theme <code>{theme_key}</code> dihapus.")
        return

    # Monitor callbacks
    if data == "monitor_menu":
        if not is_owner(chat_id):
            send_message(chat_id, "❌ Khusus Owner."); return
        monitor_menu(chat_id, message_id)
        return
    if data == "monitor_add":
        if not is_owner(chat_id): return
        s["waiting"] = "monitor_add_url"
        send_message(chat_id, "➕ <b>TAMBAH MONITOR URL</b>\n\nKirim URL + nama (format: <code>nama | https://url.com</code>)\n\nContoh: <code>Channel Utama | https://t.me/mychannel</code>\n\n/cancel batal.")
        return
    if data.startswith("monitor_del_"):
        if not is_owner(chat_id): return
        try: idx = int(data.split("_")[-1])
        except ValueError: return
        monitors = s.get("monitors", [])
        if 0 <= idx < len(monitors):
            removed = monitors.pop(idx)
            save_state()
            monitor_menu(chat_id, message_id, f"🗑 Monitor <code>{removed.get('name','?')}</code> dihapus.")
        else: monitor_menu(chat_id, message_id)
        return
    if data.startswith("monitor_test_"):
        if not is_owner(chat_id): return
        try: idx = int(data.split("_")[-1])
        except ValueError: return
        monitors = s.get("monitors", [])
        if 0 <= idx < len(monitors):
            mon = monitors[idx]
            url = mon.get("url", "")
            try:
                r = requests.head(url, timeout=10, allow_redirects=True)
                status = "up" if 200 <= r.status_code < 400 else "down"
                code = r.status_code
            except Exception:
                status = "down"; code = 0
            emoji = "🟢" if status == "up" else "🔴"
            send_message(chat_id, f"{emoji} <b>{html.escape(mon.get('name','?'))}</b>\n🔗 {html.escape(url)}\n📊 Status: {status.upper()} (HTTP {code})")
        monitor_menu(chat_id, message_id)
        return

    # Owner log callbacks
    if data == "owner_logs":
        if not is_owner(chat_id): send_message(chat_id, "❌ Khusus Owner."); return
        owner_logs_menu(chat_id, message_id)
        return
    if data == "owner_log_test":
        if not is_owner(chat_id): return
        if not LOG_CHANNEL_ID:
            send_message(chat_id, "❌ Log channel belum diset. Pakai /setlogs -100xxx"); return
        send_log(f"🧪 <b>TEST LOG</b>\n━━━━━━━━━━━━━━━━━━━━\n👤 Dikirim oleh: Owner\n🕐 Waktu: {datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        owner_logs_menu(chat_id, message_id, "✅ Test log dikirim.")
        return
    if data == "owner_backup_now":
        if not is_owner(chat_id): return
        auto_backup_state()
        owner_logs_menu(chat_id, message_id, "💾 Backup dikirim ke log channel.")
        return

    if data == "vb_rich_same_row_yes": s["waiting"] = "vb_rich_label"; edit_message(chat_id, message_id, "Ketik Teks/Label tombol berikutnya:")
    elif data == "vb_rich_same_row_no":
        s["temp_vb_rows"].append(s["temp_vb_current_row"]); s["temp_vb_current_row"] = []
        rows = [[{"text": "➕ Ya, Tambah Baris", "callback_data": "vb_rich_new_row_yes"}], [{"text": "✅ Selesai", "callback_data": "vb_rich_new_row_no"}]]
        edit_message(chat_id, message_id, "Tambah BARIS baru?", inline_keyboard(rows))
    elif data == "vb_rich_new_row_yes": s["waiting"] = "vb_rich_label"; edit_message(chat_id, message_id, "Ketik Label di baris baru:")
    elif data == "vb_rich_new_row_no":
        if s["temp_vb_current_row"]: s["temp_vb_rows"].append(s["temp_vb_current_row"])
        for rb in s["temp_vb_rows"]:
            if rb: s["items"].append({"type": "button_row", "buttons": rb})
        s.pop("temp_vb_rows", None); s.pop("temp_vb_current_row", None); s["waiting"] = None
        send_message(chat_id, "✅ Tombol Rich ditambahkan."); main_menu(chat_id)

    elif data == "vb_inline_same_row_yes": s["waiting"] = "vb_inline_label"; edit_message(chat_id, message_id, "Ketik Label tombol Inline berikutnya:")
    elif data == "vb_inline_same_row_no":
        s["temp_vb_rows"].append(s["temp_vb_current_row"]); s["temp_vb_current_row"] = []
        rows = [[{"text": "➕ Ya, Tambah Baris", "callback_data": "vb_inline_new_row_yes"}], [{"text": "✅ Selesai", "callback_data": "vb_inline_new_row_no"}]]
        edit_message(chat_id, message_id, "Tambah BARIS Inline baru?", inline_keyboard(rows))
    elif data == "vb_inline_new_row_yes": s["waiting"] = "vb_inline_label"; edit_message(chat_id, message_id, "Ketik Label tombol Inline baru:")
    elif data == "vb_inline_new_row_no":
        if s["temp_vb_current_row"]: s["temp_vb_rows"].append(s["temp_vb_current_row"])
        s["items"].append({"type": "inline_keyboard", "buttons": s["temp_vb_rows"]})
        s.pop("temp_vb_rows", None); s.pop("temp_vb_current_row", None); s["waiting"] = None
        send_message(chat_id, "✅ Inline Keyboard ditambahkan."); main_menu(chat_id)

    elif data == "posts": post_log_menu(chat_id, message_id)
    elif data.startswith("post_view_"): post_detail(chat_id, data[len("post_view_"):], message_id)
    elif data.startswith("post_edit_buttons_"): edit_post_buttons_prompt(chat_id, data[len("post_edit_buttons_"):], message_id)
    elif data.startswith("post_delete_") and not data.startswith("post_delete_yes_"):
        log_id = data[len("post_delete_"):]; entry = find_post_log(s, log_id)
        if not entry: post_log_menu(chat_id, message_id, "Postingan tidak ada.")
        else:
            rows = [[{"text": "✅ Hapus", "callback_data": "post_delete_yes_" + log_id}], [{"text": "❌ Batal", "callback_data": "post_view_" + log_id}]]
            edit_message(chat_id, message_id, "Hapus dari log?", inline_keyboard(rows))
    elif data.startswith("post_delete_yes_"):
        log_id = data[len("post_delete_yes_"):]; s["post_log"] = [e for e in get_post_log(s) if e.get("id") != log_id]
        save_state(); post_log_menu(chat_id, message_id, "Log dihapus.")
    elif data == "manage_channels": channels_menu(chat_id, message_id)
    elif data.startswith("del_chan_"):
        idx = int(data.split("_")[2]); chans = s.get("channels", [])
        if 0 <= idx < len(chans): chans.pop(idx); save_state()
        channels_menu(chat_id, message_id, "Channel dihapus.")
    elif data == "add_channel": s["waiting"] = "add_channel"; send_message(chat_id, "Kirim @username_channel atau ID channel (-100...). /cancel batal.")
    elif data == "publish": publish_menu(chat_id, message_id)
    elif data.startswith("pub_pick_"):
        idx = int(data.split("_")[2]); selected = s.setdefault("temp_publish_selected", [])
        if idx in selected: selected.remove(idx)
        else: selected.append(idx)
        publish_menu(chat_id, message_id)
    elif data == "pub_do": execute_publish(chat_id, message_id)
    elif data.startswith("edit_caption_"):
        idx = int(data.rsplit("_", 1)[1])
        if 0 <= idx < len(s.get("items", [])) and s["items"][idx].get("type") in ("photo", "video", "animation"):
            s["edit_item_index"] = idx; s["waiting"] = "edit_caption"; send_message(chat_id, "Kirim caption baru. /cancel batal.")
    elif data.startswith("edit_"):
        idx = int(data.split("_", 1)[1])
        if 0 <= idx < len(s.get("items", [])):
            item = s["items"][idx]; kind = item.get("type"); s["edit_item_index"] = idx
            if kind == "text": s["waiting"] = "edit_text"; send_message(chat_id, "Kirim teks pengganti. /cancel batal.")
            elif kind in ("photo", "video", "animation"): s["waiting"] = "edit_media"; s["edit_media_type"] = kind; send_message(chat_id, "Kirim media pengganti + caption opsional. /cancel batal.")
            elif kind in ("button", "button_row"): s["waiting"] = "edit_button_row"; send_message(chat_id, "Kirim format tombol baru. && untuk satu baris. /cancel batal.")
            elif kind == "inline_keyboard": send_message(chat_id, "Hapus & buat ulang lewat Visual Builder.")
            elif kind == "audio": s["waiting"] = "edit_audio"; send_message(chat_id, "Kirim audio pengganti. /cancel batal.")
            else: send_message(chat_id, "Elemen ini belum bisa diedit langsung.")
    elif data == "home": main_menu(chat_id, message_id)
    elif data == "add_text": prompt(chat_id, "text", "➕ TEKS HTML:\n<b>Tebal</b>\n<i>Miring</i>\n<u>Garis</u>\n<code>Kode</code>\n<s>Coret</s>\n<tg-spoiler>Spoiler</tg-spoiler>\n<a href='...'>Link</a>\n<blockquote>Quote</blockquote>\n\nKirim teks sekarang.")
    elif data == "add_photo": send_message(chat_id, "Spoiler?", inline_keyboard([[{"text": "🖼🎬 Tanpa", "callback_data": "photo_spoiler_0"}, {"text": "🙈 Dengan", "callback_data": "photo_spoiler_1"}], [{"text": "⬅️", "callback_data": "home"}]]))
    elif data.startswith("photo_spoiler_"): s["temp_media_spoiler"] = data.endswith("1"); prompt(chat_id, "photo", "Kirim foto/video/GIF. Foto berurutan jadi slideshow.")
    elif data == "add_audio": prompt(chat_id, "audio", "🎵 Kirim file Audio (MP3).\n\nBot auto-detect judul & artis dari ID3 tag / nama file.")
    elif data == "add_custom_buttons": start_rich_builder(chat_id, message_id)
    elif data == "add_inline_keyboard": start_inline_builder(chat_id, message_id)
    elif data == "add_reaction": s["waiting"] = "add_reaction_emojis"; send_message(chat_id, "Ketik emoji (pisah spasi, maks 8). Contoh: 👍 ❤️ 🔥")
    elif data == "add_board": s["waiting"] = "add_board_prompt"; send_message(chat_id, "Ketik pertanyaan/instruksi Board:")
    elif data == "add_table": prompt(chat_id, "table_headers", "Kirim judul kolom (pisah koma).")
    elif data == "manage": manage_menu(chat_id, message_id)
    elif data == "preview":
        items = s["items"]
        if not items: send_message(chat_id, "Draft kosong.")
        else:
            pb = build_blocks(items, chat_id); ir = []
            for r in [i for i in items if i.get("type") == "reaction"]:
                row = [{"text": f"{e} 0", "callback_data": f"react_{chat_id}_{r['token']}_{i}"} for i, e in enumerate(r["emojis"])]
                if row: ir.append(row)
            for b in [i for i in items if i.get("type") == "board"]: ir.append([{"text": b["btn_text"], "callback_data": f"board_{chat_id}_{b['token']}"}])
            ex = next((i for i in items if i.get("type") == "inline_keyboard"), None)
            if ex:
                for row in ex["buttons"]: ir.append(row)
            payload = {"chat_id": chat_id, "rich_message": json.dumps({"blocks": pb}, ensure_ascii=False)}
            if ir: payload["reply_markup"] = json.dumps({"inline_keyboard": ir}, ensure_ascii=False)
            result = api("sendRichMessage", payload)
            if result.get("ok"):
                mid = result.get("result", {}).get("message_id")
                if mid:
                    ids = s.setdefault("bot_message_ids", [])
                    if mid not in ids: ids.append(mid)
                send_message(chat_id, "👁 Preview dikirim di atas.", inline_keyboard([[{"text": "⬅️ Kembali", "callback_data": "home"}], [{"text": "🚀 Terbitkan", "callback_data": "publish"}]]))
            else: send_message(chat_id, "Preview gagal:\n" + str(result.get("description", "?")))
    elif data == "clear": s["items"] = []; s["waiting"] = None; main_menu(chat_id, message_id)
    elif data.startswith("item_"): item_actions(chat_id, int(data.split("_", 1)[1]), message_id)
    elif data.startswith("up_"):
        i = int(data.split("_", 1)[1])
        if 0 < i < len(s["items"]): s["items"][i - 1], s["items"][i] = s["items"][i], s["items"][i - 1]
        manage_menu(chat_id)
    elif data.startswith("down_"):
        i = int(data.split("_", 1)[1])
        if 0 <= i < len(s["items"]) - 1: s["items"][i + 1], s["items"][i] = s["items"][i], s["items"][i + 1]
        manage_menu(chat_id)
    elif data.startswith("del_"):
        i = int(data.split("_", 1)[1])
        if 0 <= i < len(s["items"]): del s["items"][i]
        manage_menu(chat_id)

# ==================== MESSAGE HANDLER ====================
def handle_message(m):
    chat_id = m["chat"]["id"]; chat_type = m["chat"].get("type"); text = m.get("text", "")

    if text.startswith("/id") and chat_type in ("channel", "group", "supergroup"):
        title = m["chat"].get("title", "Channel")
        reply_text = f"🆔 ID untuk <b>{title}</b>:\n<code>{chat_id}</code>\n\nKlik tombol di bawah untuk menambahkannya ke DecoBot:"
        rows = [[{"text": "✅ Tambah Channel Ini", "callback_data": f"add_chan_direct_{chat_id}"}]]
        send_message(chat_id, reply_text, inline_keyboard(rows)); return

    if chat_type in ("group", "supergroup"):
        handle_group_notes(m, chat_id, text)
        return

    if chat_type != "private": return
    s = get_session(chat_id)

    if text.startswith("/start board_"):
        parts = text.split("_")
        if len(parts) >= 5:
            try:
                owner_id = int(parts[1]); token = parts[2]; tc = str(int(parts[3])); tm = int(parts[4])
                os_ = get_session(owner_id)
                if token not in os_.get("boards", {}): send_message(chat_id, "❌ Board tidak ditemukan."); return
                s["waiting"] = "board_msg"; s["board_token"] = token; s["board_owner_id"] = owner_id; s["board_channel_id"] = tc; s["board_message_id"] = tm
                save_state(); send_message(chat_id, "✍️ Ketik pesan anonim (maks 120 karakter).\n/cancel batal."); return
            except (ValueError, IndexError): pass

    if text and text.split()[0].split("@", 1)[0] == "/ping":
        send_message(chat_id, "PONG!\n\nStatus: ON\nUptime: " + format_uptime()); return

    if text.startswith("/setlogs"):
        if OWNER_ID == 0:
            send_message(chat_id, "❌ OWNER_ID belum diset di config — /setlogs diblokir. Isi dulu di decobot_config.json atau lewat setup wizard."); return
        if m["from"]["id"] != OWNER_ID:
            send_message(chat_id, "❌ Khusus Owner."); return
        parts = text.split(maxsplit=1)
        if len(parts) != 2:
            send_message(chat_id, "Format: <code>/setlogs -100123456789</code>"); return
        try:
            global LOG_CHANNEL_ID
            cid = int(parts[1])
            uid = bot_user_id()
            mem = api("getChatMember", {"chat_id": cid, "user_id": uid})
            if not mem.get("ok") or mem.get("result", {}).get("status") not in ("administrator", "creator"):
                send_message(chat_id, "❌ Bot belum admin di channel itu."); return
            LOG_CHANNEL_ID = cid
            save_config()
            send_message(chat_id, f"✅ Log Channel: <code>{cid}</code>")
            send_log("🔗 Log Channel terhubung.")
        except ValueError:
            send_message(chat_id, "❌ ID channel harus angka (-100...).")
        return

    if text.startswith("/backup"):
        if not is_owner(chat_id):
            send_message(chat_id, "❌ Khusus Owner."); return
        if not LOG_CHANNEL_ID:
            send_message(chat_id, "❌ Log channel belum diset. Pakai /setlogs -100xxx"); return
        auto_backup_state()
        send_message(chat_id, "💾 Backup dikirim ke log channel.")
        return

    if text.startswith("/start") or text.startswith("/menu"):
        if text.startswith("/start"):
            u = m.get("from", {})
            send_log(f"👤 <b>USER START</b>\n├ Nama: {u.get('first_name','User')} {u.get('last_name','')}\n├ ID: <code>{u.get('id')}</code>\n└ Username: @{u.get('username','-')}")
        main_menu(chat_id); return
    if text.startswith("/setrules"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip(): s["waiting"] = "rules_text"; send_message(chat_id, "Kirim isi peraturan pop-up, atau URL (https://...). /cancel batal.")
        else: s["rules_text"] = parts[1].strip()[:200]; save_state(); send_message(chat_id, "Peraturan rules disimpan.")
        return
    if text.startswith("/setchannel"):
        parts = text.split(maxsplit=1)
        if len(parts) != 2 or not parts[1].strip(): send_message(chat_id, "Format: /setchannel @username_channel"); return
        target = parts[1].strip(); res = api("getChat", {"chat_id": target})
        if res.get("ok"):
            cid = str(res["result"]["id"]); title = res["result"].get("title", target)
            chans = s.setdefault("channels", [])
            if not any(c["id"] == cid for c in chans): chans.append({"id": cid, "name": title})
            s["channel_id"] = cid; save_state(); send_message(chat_id, f"✅ Channel ditambahkan: {title}"); main_menu(chat_id)
        else:
            if target.startswith("@") or target.startswith("-100") or target.isdigit():
                s["channel_id"] = target; chans = s.setdefault("channels", [])
                if not any(c["id"] == target for c in chans): chans.append({"id": target, "name": target})
                save_state(); send_message(chat_id, f"✅ Channel disimpan: {target}"); main_menu(chat_id)
            else: send_message(chat_id, "Format channel tidak dikenali.")
        return
    if text == "/channel":
        chans = s.get("channels", [])
        if not chans: send_message(chat_id, "Channel: belum diatur")
        else: send_message(chat_id, "Channel:\n" + "\n".join([c["name"] for c in chans]))
        return
    if text == "/help":
        send_message(chat_id, "Panduan DecoBot V10.9:\n\n<b>PRIVATE (Editor):</b>\n/setchannel @channel — tambah channel\n/ping — cek status\n/backup — manual backup\n\n<b>GRUP (Notes):</b>\n/notes — list notes\n/save nama — reply pesan (khusus admin)\n/clear nama — hapus notes (khusus admin)\n/nama — trigger notes\n\n<b>Fitur baru:</b>\n🎨 Theme Preset (menu editor)\n🎵 Music Metadata (auto-extract)\n💾 Auto-Backup (tiap 6 jam)\n📈 Uptime Monitor (menu owner)\n\nGunakan /cancel untuk batal input.")
        main_menu(chat_id); return
    if text == "/cancel":
        s["waiting"] = None
        for k in ("edit_item_index", "edit_media_type", "edit_post_log_id", "temp_vb_rows", "temp_vb_current_row", "board_token", "board_owner_id", "board_channel_id", "board_message_id", "temp_media_spoiler", "temp_button_label", "temp_table_headers", "temp_table_rows", "temp_custom_label", "temp_theme_key", "temp_theme_fields", "temp_theme_field_idx", "temp_theme_name", "temp_theme_template", "temp_theme_fields_list", "temp_theme_step"):
            s.pop(k, None)
        send_message(chat_id, "Dibatalkan."); main_menu(chat_id); return

    waiting = s.get("waiting")
    if not waiting: return

    if waiting == "add_channel" and text:
        target = text.strip(); res = api("getChat", {"chat_id": target})
        if not res.get("ok"): send_message(chat_id, "❌ Channel tidak ditemukan."); return
        cid = str(res["result"]["id"]); title = res["result"].get("title", target)
        uid = bot_user_id(); mem = api("getChatMember", {"chat_id": cid, "user_id": uid})
        if not mem.get("ok") or mem.get("result", {}).get("status") not in ("administrator", "creator"): send_message(chat_id, "❌ Bot belum admin."); return
        chans = s.setdefault("channels", [])
        if not any(c["id"] == cid for c in chans):
            chans.append({"id": cid, "name": title})
            if not s.get("channel_id"): s["channel_id"] = cid
        s["waiting"] = None; save_state(); send_message(chat_id, f"✅ Channel {title} ditambahkan."); channels_menu(chat_id); return
    elif waiting == "theme_fill" and text:
        theme_fill_next(chat_id, text)
        return
    elif waiting == "theme_add_name" and text:
        name = text.strip().lower()
        if not re.fullmatch(r"[a-z0-9_]{1,24}", name):
            send_message(chat_id, "❌ Nama: huruf, angka, underscore (maks 24). Coba lagi.")
            return
        if name in DEFAULT_THEMES or name in s.get("themes", {}):
            send_message(chat_id, "❌ Nama sudah ada. Coba lagi.")
            return
        s["temp_theme_name"] = name
        s["waiting"] = "theme_add_template"
        send_message(chat_id, "Langkah 2: Kirim <b>template HTML</b>.\n\nGunakan placeholder {content}, {title}, {footer}, dll.\n\nContoh:\n<code><b>{title}</b>\n\n{content}\n\n<i>— {footer}</i></code>\n\nKetik /cancel batal.")
        return
    elif waiting == "theme_add_template" and text:
        ok, err = validate_telegram_html(text.replace("{title}", "x").replace("{content}", "x").replace("{footer}", "x").replace("{quote}", "x").replace("{author}", "x").replace("{time}", "x"))
        if not ok:
            send_message(chat_id, html.escape(f"❌ HTML invalid: {err}\nCoba lagi atau /cancel."))
            return
        placeholders = re.findall(r"\{([a-z_]+)\}", text)
        fields = list(dict.fromkeys(placeholders))
        if not fields:
            send_message(chat_id, "❌ Template harus punya minimal 1 placeholder, misal {content}.")
            return
        name = s.pop("temp_theme_name", "custom")
        s.setdefault("themes", {})[name] = {
            "name": f"🎨 {name}",
            "template": text,
            "fields": fields
        }
        s["waiting"] = None
        save_state()
        send_message(chat_id, f"✅ Custom theme <code>{name}</code> ditambahkan dengan fields: {', '.join(fields)}")
        theme_menu(chat_id)
        return
    elif waiting == "monitor_add_url" and text:
        if "|" in text:
            parts = text.split("|", 1)
            name = parts[0].strip() or "Monitor"
            url = parts[1].strip()
        else:
            name = text.strip()[:30]
            url = text.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            send_message(chat_id, "❌ URL harus mulai dengan http:// atau https://")
            return
        monitors = s.setdefault("monitors", [])
        monitors.append({"name": name, "url": url, "status": "unknown", "last_check": 0})
        s["waiting"] = None
        save_state()
        send_message(chat_id, f"✅ Monitor <b>{html.escape(name)}</b> ditambahkan.\nAkan dicek setiap 5 menit.")
        monitor_menu(chat_id)
        return
    elif waiting == "add_reaction_emojis" and text:
        emojis = text.split()
        if not emojis or len(emojis) > 8: send_message(chat_id, "❌ 1-8 emoji."); return
        token = secrets.token_hex(4); s["items"].append({"type": "reaction", "token": token, "emojis": emojis})
        s["waiting"] = None; send_message(chat_id, "✅ Reaction ditambahkan."); main_menu(chat_id); return
    elif waiting == "add_board_prompt" and text:
        s["temp_board_prompt"] = text.strip(); s["waiting"] = "add_board_btn"; send_message(chat_id, "Ketik teks tombol Board:"); return
    elif waiting == "add_board_btn" and text:
        token = secrets.token_hex(4); s["items"].append({"type": "board", "token": token, "prompt": s.pop("temp_board_prompt", ""), "btn_text": text.strip()[:64]})
        s["waiting"] = None; send_message(chat_id, "✅ Board ditambahkan."); main_menu(chat_id); return
    elif waiting == "board_msg" and text:
        if len(text) > 120: send_message(chat_id, "❌ Maks 120 karakter."); return
        token = s.get("board_token"); owner_id = s.get("board_owner_id"); tc = str(s.get("board_channel_id", "")); tm = s.get("board_message_id")
        os_ = get_session(owner_id) if owner_id is not None else {}
        pk = f"{tc}:{tm}"; pd = os_.get("board_posts", {}).get(pk)
        if not pd or token not in pd.get("tokens", []):
            send_message(chat_id, "❌ Board tidak ditemukan.")
            s["waiting"] = None
            for k in ("board_token", "board_owner_id", "board_channel_id", "board_message_id"): s.pop(k, None)
            save_state(); return
        ne = {"type": "paragraph", "text": "💬 Pesan anonim:\n" + html.escape(text.strip())}
        msgs = pd.setdefault("messages", [])
        if len(msgs) >= 30: send_message(chat_id, "❌ Board penuh."); return
        ub = json.loads(json.dumps(pd.get("base_blocks", []), ensure_ascii=False))
        ub.extend(json.loads(json.dumps(msgs, ensure_ascii=False))); ub.append(ne)
        ep = {"chat_id": tc, "message_id": int(tm), "rich_message": json.dumps({"blocks": ub}, ensure_ascii=False)}
        if pd.get("reply_markup"): ep["reply_markup"] = json.dumps(pd["reply_markup"], ensure_ascii=False)
        ed = api("editMessageText", ep)
        if not ed.get("ok"): send_message(chat_id, "❌ Gagal."); return
        msgs.append(ne)
        for le in os_.get("post_log", []):
            if str(le.get("channel_id")) == tc and int(le.get("message_id", 0)) == int(tm):
                le["blocks"] = json.loads(json.dumps(ub, ensure_ascii=False)); le["preview"] = summarize_blocks(ub); break
        save_state(); send_message(chat_id, "✅ Pesan ditambahkan!")
        s["waiting"] = None
        for k in ("board_token", "board_owner_id", "board_channel_id", "board_message_id"): s.pop(k, None)
        save_state(); return
    elif waiting == "vb_rich_label" and text:
        s["temp_vb_label"] = text.strip()[:64]; s["waiting"] = "vb_rich_action"; send_message(chat_id, "Langkah 2: Ketik URL atau Aksi:"); return
    elif waiting == "vb_rich_action" and text:
        label = s.get("temp_vb_label", "Tombol"); btn = parse_button_spec(chat_id, label, text)
        if not btn: send_message(chat_id, "❌ Format salah."); return
        s["temp_vb_current_row"].append(btn); s.pop("temp_vb_label", None); s["waiting"] = None
        rows = [[{"text": "➕ Ya", "callback_data": "vb_rich_same_row_yes"}], [{"text": "➡️ Baris Baru", "callback_data": "vb_rich_same_row_no"}]]
        send_message(chat_id, "Tambah tombol di BARIS sama?", inline_keyboard(rows)); return
    elif waiting == "vb_inline_label" and text:
        s["temp_vb_label"] = text.strip()[:64]; s["waiting"] = "vb_inline_url"; send_message(chat_id, "Langkah 2: Ketik URL:"); return
    elif waiting == "vb_inline_url" and text:
        url = normalize_button_url(text)
        if not url: send_message(chat_id, "❌ URL tidak valid."); return
        label = s.get("temp_vb_label", "Tombol"); btn = {"text": label, "url": url}
        s["temp_vb_current_row"].append(btn); s.pop("temp_vb_label", None); s["waiting"] = None
        rows = [[{"text": "➕ Ya", "callback_data": "vb_inline_same_row_yes"}], [{"text": "➡️ Baris Baru", "callback_data": "vb_inline_same_row_no"}]]
        send_message(chat_id, "Tambah tombol Inline lain di BARIS sama?", inline_keyboard(rows)); return
    elif waiting == "edit_post_buttons" and text:
        log_id = s.get("edit_post_log_id"); entry = find_post_log(s, log_id) if log_id else None
        if not entry: s["waiting"] = None; s.pop("edit_post_log_id", None); send_message(chat_id, "Log tidak ditemukan."); main_menu(chat_id); return
        if text.strip() in ("-", "/remove", "/clear", "/hapus"): nb = []
        else:
            nb, err = parse_button_format(text, chat_id)
            if err: send_message(chat_id, html.escape(err) + "\n\nKirim ulang atau /cancel."); return
        ob = entry.get("blocks", []); nb2 = [b for b in ob if b.get("type") != "buttons"]; nb2.extend(nb)
        result = api("editMessageText", {"chat_id": entry["channel_id"], "message_id": entry["message_id"], "rich_message": json.dumps({"blocks": nb2}, ensure_ascii=False)})
        s["waiting"] = None; s.pop("edit_post_log_id", None)
        if result.get("ok"):
            entry["blocks"] = json.loads(json.dumps(nb2, ensure_ascii=False)); entry["preview"] = summarize_blocks(nb2); save_state()
            send_message(chat_id, "✅ Tombol postingan diperbarui."); post_detail(chat_id, log_id)
        else:
            desc = str(result.get("description", ""))
            if "not found" in desc.lower() or "message to edit" in desc.lower() or "message_id_invalid" in desc.lower():
                entry["deleted"] = True; save_state(); send_message(chat_id, "❌ Postingan terhapus. Log ditandai."); post_log_menu(chat_id)
            else: send_message(chat_id, html.escape("❌ Gagal: " + desc))
        return
    elif waiting == "edit_caption" and text is not None:
        ok, err = validate_telegram_html(text)
        if not ok: send_message(chat_id, html.escape("HTML invalid: " + err)); return
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx]["caption"] = text; save_state()
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Caption diperbarui."); main_menu(chat_id)
    elif waiting == "edit_text" and text:
        ok, err = validate_telegram_html(text)
        if not ok: send_message(chat_id, html.escape("HTML invalid: " + err)); return
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx] = {"type": "text", "text": text}; save_state()
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Teks diperbarui."); main_menu(chat_id)
    elif waiting == "edit_button_row" and text:
        rows, err = parse_button_format(text, chat_id)
        if err: send_message(chat_id, html.escape(err)); return
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx:idx+1] = [{"type": "button_row", "buttons": r["buttons"]} for r in rows]; save_state()
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Tombol diperbarui."); main_menu(chat_id)
    elif waiting == "edit_media" and (m.get("photo") or m.get("video") or m.get("animation")):
        caption = m.get("caption", "")
        if caption:
            ok, err = validate_telegram_html(caption)
            if not ok: send_message(chat_id, html.escape("HTML invalid: " + err)); return
        if m.get("photo"): ni = {"type": "photo", "file_id": m["photo"][-1]["file_id"], "caption": caption, "spoiler": bool(s.get("temp_media_spoiler", False))}
        elif m.get("video"): ni = {"type": "video", "file_id": m["video"]["file_id"], "caption": caption, "spoiler": bool(s.get("temp_media_spoiler", False))}
        else: ni = {"type": "animation", "file_id": m["animation"]["file_id"], "caption": caption}
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx] = ni; save_state()
        s["waiting"] = None; s.pop("edit_item_index", None); s.pop("edit_media_type", None); send_message(chat_id, "Media diperbarui."); main_menu(chat_id)
    elif waiting == "edit_audio" and m.get("audio"):
        a = m["audio"]; idx = s.get("edit_item_index", -1)
        meta = parse_audio_metadata(a)
        if 0 <= idx < len(s.get("items", [])):
            s["items"][idx] = {"type": "audio", "file_id": a["file_id"], "title": meta["title"] or "Unknown", "performer": meta["performer"], "duration": meta["duration"]}
            save_state()
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Audio diperbarui."); main_menu(chat_id)
    elif waiting == "text" and text:
        ok, err = validate_telegram_html(text)
        if not ok: send_message(chat_id, html.escape("HTML invalid: " + err)); return
        s["items"].append({"type": "text", "text": text}); s["waiting"] = None; send_message(chat_id, "✅ Elemen ditambahkan."); main_menu(chat_id)
    elif waiting == "rules_text" and text:
        s["rules_text"] = text.strip()[:200]; s["waiting"] = None; save_state(); send_message(chat_id, "Rules disimpan."); main_menu(chat_id)
    elif waiting == "table_headers" and text:
        headers = [x for x in safe_csv_parse(text) if x]
        if len(headers) < 2 or len(headers) > 20: send_message(chat_id, "❌ 2-20 kolom."); return
        s["temp_table_headers"] = headers; s["waiting"] = "table_rows"
        send_message(chat_id, "Kirim baris tabel (pisah koma). /done selesai.")
    elif waiting == "table_rows" and text:
        if text.strip() == "/done":
            headers = s.pop("temp_table_headers", []); rows = s.pop("temp_table_rows", [])
            if not rows: send_message(chat_id, "❌ Belum ada baris."); s["temp_table_headers"] = headers; return
            cells = [[{"text": v, "is_header": True, "align": "center"} for v in headers]]
            for row in rows:
                norm = (row + [""] * len(headers))[:len(headers)]
                cells.append([{"text": v, "align": "left", "valign": "middle"} for v in norm])
            s["items"].append({"type": "table", "cells": cells}); s.pop("temp_table_rows", None); s["waiting"] = None
            send_message(chat_id, "✅ Tabel ditambahkan."); main_menu(chat_id); return
        row = safe_csv_parse(text)
        headers = s.get("temp_table_headers", [])
        if len(row) != len(headers): send_message(chat_id, f"❌ Butuh {len(headers)} sel."); return
        s.setdefault("temp_table_rows", []).append(row)
        send_message(chat_id, f"Baris ke-{len(s['temp_table_rows'])} ditambah. /done selesai.")
    elif waiting == "photo" and (m.get("photo") or m.get("video") or m.get("animation")):
        caption = m.get("caption", "")
        if caption:
            ok, err = validate_telegram_html(caption)
            if not ok: send_message(chat_id, html.escape("HTML invalid: " + err)); return
        if m.get("photo"): fid = m["photo"][-1]["file_id"]; mt = "photo"
        elif m.get("video"): fid = m["video"]["file_id"]; mt = "video"
        else: fid = m["animation"]["file_id"]; mt = "animation"
        mi = {"type": mt, "file_id": fid, "caption": caption}
        if mt in ("photo", "video"): mi["spoiler"] = bool(s.get("temp_media_spoiler", False))
        s["items"].append(mi); s["waiting"] = None; s.pop("temp_media_spoiler", None)
        send_message(chat_id, "✅ Media ditambahkan."); main_menu(chat_id)
    elif waiting == "audio" and m.get("audio"):
        a = m["audio"]
        meta = parse_audio_metadata(a)
        item = {
            "type": "audio",
            "file_id": a["file_id"],
            "title": meta["title"] or "Unknown",
            "performer": meta["performer"],
            "duration": meta["duration"],
        }
        s["items"].append(item); s["waiting"] = None
        # Show metadata preview
        info_lines = ["✅ <b>Lagu ditambahkan!</b>", ""]
        if meta["performer"]: info_lines.append(f"🎤 Artis: <b>{html.escape(meta['performer'])}</b>")
        info_lines.append(f"🎵 Judul: <b>{html.escape(meta['title'] or 'Unknown')}</b>")
        if meta["duration"]: info_lines.append(f"⏱ Durasi: {format_duration(meta['duration'])}")
        send_message(chat_id, "\n".join(info_lines)); main_menu(chat_id)
    else: send_message(chat_id, "Jenis kiriman tidak sesuai. /cancel batal.")

# ==================== MAIN ====================
def main():
    global offset, API, START_TIME, BOT_TOKEN, BOT_USERNAME, LOG_CHANNEL_ID, OWNER_ID, LAST_BACKUP, LAST_MONITOR
    BOT_TOKEN = (BOT_TOKEN or "").strip()

    if not BOT_TOKEN or BOT_TOKEN == "ISI_TOKEN_DI_SINI":
        print("=" * 55)
        print("   🤖  DECOBOT — SETUP PERTAMA")
        print("=" * 55)
        try:
            BOT_TOKEN = input("1) Token bot dari BotFather : ").strip()
            if not BOT_TOKEN:
                print("❌ Token kosong. Setup batal."); return
            if OWNER_ID == 0:
                owner_in = input("2) Owner ID Telegram kamu   : ").strip()
                if owner_in:
                    OWNER_ID = int(owner_in)
            log_in = input("3) Log Channel ID (opsional) : ").strip()
            if log_in:
                LOG_CHANNEL_ID = int(log_in)
        except (EOFError, KeyboardInterrupt):
            print("Setup batal."); return
        except ValueError:
            print("❌ ID harus angka. Setup batal."); return

        API = f"https://api.telegram.org/bot{BOT_TOKEN}"
        try:
            check = requests.get(f"{API}/getMe", timeout=20).json()
        except Exception as e:
            print("❌ Gagal konek:", e); return
        if not check.get("ok"):
            print("❌ Token invalid."); return

        save_config()
        print(f"✅ Token valid. Bot: @{check['result']['username']}")
        print(f"✅ Owner ID: {OWNER_ID or '(kosong)'}")
        print(f"✅ Log Channel: {LOG_CHANNEL_ID or '(kosong)'}")
        print("✅ Config tersimpan di decobot_config.json\n")

    if OWNER_ID == 0:
        print("⚠️  OWNER_ID = 0 → /setlogs akan diblokir sampai diisi lewat config.")

    API = f"https://api.telegram.org/bot{BOT_TOKEN}"
    START_TIME = time.time()
    load_state()
    me = api("getMe")
    if not me.get("ok"): print("Token bot invalid."); return
    BOT_USERNAME = me["result"]["username"]
    print(f"DecoBot V10.9 berjalan sebagai @{BOT_USERNAME}")
    print("Private: /start (Editor) | Grup: /notes (Notes)")
    print(f"Background tasks: Backup every {BACKUP_INTERVAL//3600}h, Monitor every {MONITOR_INTERVAL//60}m")

    notify_bot_online()
    LAST_BACKUP = time.time()
    LAST_MONITOR = time.time()

    while True:
        try:
            res = requests.get(f"{API}/getUpdates", params={"timeout": 25, "offset": offset}, timeout=35).json()
            if not res.get("ok"): print("getUpdates err:", res.get("description")); time.sleep(3); continue
            for update in res.get("result", []):
                offset = update["update_id"] + 1
                try:
                    if update.get("callback_query"): handle_callback(update["callback_query"])
                    elif update.get("message"): handle_message(update["message"])
                    elif update.get("channel_post"): handle_message(update["channel_post"])
                    elif update.get("my_chat_member"): handle_my_chat_member(update["my_chat_member"])
                    save_state()
                except Exception as e:
                    et = traceback.format_exc()
                    if len(et) > 3500: et = et[:3500] + "\n...(terpotong)"
                    send_log(f"🚨 <b>ERROR (update)</b>\n\n<pre>{html.escape(et)}</pre>")
                    print("Update Error:", e)
            # Background tasks (setelah getUpdates selesai)
            try:
                check_background_tasks()
            except Exception as e:
                print("Background task error:", e)
        except KeyboardInterrupt: print("Stopped."); break
        except Exception as e:
            et = traceback.format_exc()
            if len(et) > 3500: et = et[:3500] + "\n...(terpotong)"
            send_log(f"🚨 <b>ERROR (loop)</b>\n\n<pre>{html.escape(et)}</pre>")
            print("Loop error:", e); time.sleep(3)

if __name__ == "__main__":
    main()