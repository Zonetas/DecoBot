# DecoBot V08.9 — Japanese Aesthetic UI, Font Generator & Bug Fixes
# Telegram Rich Message editor for channel decoration.
# Requirements: pip install requests

import json
import csv
import os
import time
import html
import re
import secrets
import sys
import subprocess
from urllib.parse import quote, urlsplit
from html.parser import HTMLParser

try:
    import requests
except ImportError:
    print("Library requests belum ada. Mencoba memasang otomatis...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

# ====== SETUP ======
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "decobot_config.json")

BOT_TOKEN = "ISI_TOKEN_DI_SINI"
if not BOT_TOKEN and os.path.exists(CONFIG_FILE):
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as _f:
            BOT_TOKEN = str(json.load(_f).get("bot_token", "")).strip()
    except Exception:
        BOT_TOKEN = ""

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
STATE_FILE = os.path.join(BASE_DIR, "decobot_v02_state.json")

sessions = {}
offset = 0
START_TIME = time.time()
BOT_USERNAME = "" 

MAX_BUTTON_ACTIONS = 2000
MAX_DRAFTS = 4
MAX_TEMPLATES = 5
MAX_POST_LOG = 50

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

def prune_button_actions(session):
    actions = session.get("button_actions")
    if not isinstance(actions, dict):
        session["button_actions"] = {}
        return
    if len(actions) <= MAX_BUTTON_ACTIONS:
        return
    excess = len(actions) - MAX_BUTTON_ACTIONS
    for key in list(actions.keys())[:excess]:
        actions.pop(key, None)

def save_state():
    try:
        for s in sessions.values():
            prune_button_actions(s)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sessions, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        print("State save error:", e)

def get_session(chat_id):
    s = sessions.setdefault(chat_id, {"items": [], "waiting": None, "channel_id": ""})
    if "channels" not in s:
        s["channels"] = []
        if s.get("channel_id"):
            s["channels"].append({"id": s["channel_id"], "name": s["channel_id"]})
    return s

def api(method, data=None, files=None, timeout=60, _retry=2):
    try:
        r = requests.post(f"{API}/{method}", data=data or {}, files=files, timeout=timeout)
        try:
            result = r.json()
        except ValueError:
            return {"ok": False, "description": f"HTTP {r.status_code}: respons bukan JSON"}

        if not result.get("ok"):
            description = str(result.get("description", ""))
            if method in ("editMessageText", "editMessageReplyMarkup") and "message is not modified" in description.lower():
                return {"ok": True, "result": {"message_id": (data or {}).get("message_id")}}
            if r.status_code == 429 and _retry > 0:
                retry_after = int(result.get("parameters", {}).get("retry_after", 3))
                print(f"Rate limited ({method}), tunggu {retry_after}s...")
                time.sleep(retry_after + 1)
                return api(method, data, files, timeout, _retry - 1)
            print(f"Telegram API {method}: {description}")
        return result
    except Exception as e:
        print(f"Request error ({method}): {e}")
        return {"ok": False, "description": str(e)}

def send_message(chat_id, text, markup=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if markup:
        payload["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    result = api("sendMessage", payload)
    if result.get("ok") and isinstance(chat_id, int):
        try:
            s = get_session(chat_id)
            ids = s.setdefault("bot_message_ids", [])
            mid = result["result"]["message_id"]
            if mid not in ids:
                ids.append(mid)
        except Exception:
            pass
    return result

def edit_message(chat_id, message_id, text, markup=None):
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}
    if markup:
        payload["reply_markup"] = json.dumps(markup, ensure_ascii=False)
    return api("editMessageText", payload)

def inline_keyboard(rows):
    return {"inline_keyboard": rows}

# ==== FONT GENERATOR (NEW) ====
def convert_font(text, mode):
    res = ""
    for c in text:
        if mode == "bold":
            if 'A' <= c <= 'Z': res += chr(ord(c) - ord('A') + 0x1D400)
            elif 'a' <= c <= 'z': res += chr(ord(c) - ord('a') + 0x1D41A)
            elif '0' <= c <= '9': res += chr(ord(c) - ord('0') + 0x1D7CE)
            else: res += c
        elif mode == "italic":
            if 'A' <= c <= 'Z': res += chr(ord(c) - ord('A') + 0x1D434)
            elif 'a' <= c <= 'z': res += chr(ord(c) - ord('a') + 0x1D44E)
            else: res += c
        elif mode == "mono":
            if 'A' <= c <= 'Z': res += chr(ord(c) - ord('A') + 0x1D670)
            elif 'a' <= c <= 'z': res += chr(ord(c) - ord('a') + 0x1D68A)
            elif '0' <= c <= '9': res += chr(ord(c) - ord('0') + 0x1D7F6)
            else: res += c
        elif mode == "fullwidth":
            if 'A' <= c <= 'Z': res += chr(ord(c) - ord('A') + 0xFF21)
            elif 'a' <= c <= 'z': res += chr(ord(c) - ord('a') + 0xFF41)
            elif '0' <= c <= '9': res += chr(ord(c) - ord('0') + 0xFF10)
            else: res += c
        elif mode == "circled":
            if 'A' <= c <= 'Z': res += chr(ord(c) - ord('A') + 0x24B6)
            elif 'a' <= c <= 'z': res += chr(ord(c) - ord('a') + 0x24D0)
            elif '1' <= c <= '9': res += chr(ord(c) - ord('1') + 0x2460)
            elif c == '0': res += '⓪'
            else: res += c
        elif mode == "squared":
            if 'A' <= c <= 'Z': res += chr(ord(c) - ord('A') + 0x1F130)
            else: res += c
        elif mode == "smallcaps":
            mapping = {"a":"ᴀ","b":"ʙ","c":"ᴄ","d":"ᴅ","e":"ᴇ","f":"ꜰ","g":"ɢ","h":"ʜ","i":"ɪ","j":"ᴊ","k":"ᴋ","l":"ʟ","m":"ᴍ","n":"ɴ","o":"ᴏ","p":"ᴘ","q":"ǫ","r":"ʀ","s":"ꜱ","t":"ᴛ","u":"ᴜ","v":"ᴠ","w":"ᴡ","x":"x","y":"ʏ","z":"ᴢ"}
            res += mapping.get(c.lower(), c)
        else:
            res += c
    return res

# ==== TEMPLATE HELPERS ====
def get_templates(session):
    tmpls = session.setdefault("saved_templates", [])
    if not isinstance(tmpls, list):
        tmpls = []
        session["saved_templates"] = tmpls
    return tmpls

def find_template(session, tmpl_id):
    return next((t for t in get_templates(session) if t.get("id") == tmpl_id), None)

# ==== POST LOG ====
def get_post_log(session):
    log = session.setdefault("post_log", [])
    if not isinstance(log, list):
        log = []
        session["post_log"] = log
    return log

def find_post_log(session, log_id):
    return next((p for p in get_post_log(session) if p.get("id") == log_id), None)

def add_post_log(session, entry):
    log = get_post_log(session)
    log.insert(0, entry)
    while len(log) > MAX_POST_LOG:
        log.pop()

def summarize_blocks(blocks):
    for block in blocks:
        btype = block.get("type")
        if btype in ("paragraph", "heading"):
            text_val = block.get("text", "")
            if isinstance(text_val, list):
                parts = []
                for x in text_val:
                    if isinstance(x, str): parts.append(x)
                    elif isinstance(x, dict): parts.append(str(x.get("text", "")))
                text_val = "".join(parts)
            if text_val:
                return str(text_val)[:40].replace("\n", " ").strip()
    return "(postingan)"

def extract_buttons_text(blocks, session):
    lines = []
    actions = session.get("button_actions", {})
    for block in blocks:
        if block.get("type") != "buttons": continue
        parts = []
        for btn in block.get("buttons", []):
            label = btn.get("text", "?")
            if "url" in btn: spec = btn["url"]
            elif "callback_data" in btn:
                cb = btn["callback_data"]
                if cb.startswith("act_"):
                    cb_parts = cb.split("_", 2)
                    token = cb_parts[2] if len(cb_parts) == 3 else ""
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
        if parts:
            lines.append(" && ".join(parts))
    return "\n".join(lines) if lines else "(tidak ada tombol)"

# ==== MENUS ====
def main_menu(chat_id, message_id=None):
    s = get_session(chat_id)
    if s.get("active_draft_id"): persist_active_draft(s)
    count = len(s["items"])
    chans = s.get("channels", [])
    tmpls = get_templates(s)
    
    text = (
        f"⛩️ <b>𝐃𝐄𝐂𝐎𝐁𝐎𝐓 𝐒𝐓𝐔𝐃𝐈𝐎</b> ⛩️\n"
        f"<i>東京 — Tokyo Aesthetic Edition</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Elemen Draft:</b> <code>{count}</code>\n"
        f"📺 <b>Channel:</b> <code>{len(chans)}</code>\n"
        f"📋 <b>Template:</b> <code>{len(tmpls)}/{MAX_TEMPLATES}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Pilih menu di bawah untuk mulai mendekorasi:</i>"
    )
    
    rows = [
        [{"text": "📝 Teks", "callback_data": "add_text"}, {"text": "🖼 Media", "callback_data": "add_photo"}, {"text": "🎵 Lagu", "callback_data": "add_audio"}],
        [{"text": "✨ Font", "callback_data": "add_font"}, {"text": "📊 Tabel", "callback_data": "add_table"}, {"text": "🔗 Rich", "callback_data": "add_custom_buttons"}],
        [{"text": "⌨️ Inline", "callback_data": "add_inline_keyboard"}, {"text": "👍 Reaction", "callback_data": "add_reaction"}, {"text": "📋 Board", "callback_data": "add_board"}],
        [{"text": "↕️ Urutkan", "callback_data": "manage"}, {"text": "📁 Draft", "callback_data": "drafts"}, {"text": "📋 Template", "callback_data": "menu_templates"}],
        [{"text": "📜 Riwayat", "callback_data": "posts"}, {"text": "📺 Channel", "callback_data": "manage_channels"}],
        [{"text": "👁 Preview", "callback_data": "preview"}, {"text": "🚀 Terbitkan", "callback_data": "publish"}],
        [{"text": "🗑 Kosongkan Draft", "callback_data": "clear"}]
    ]
    if s.get("suspended_editor"):
        rows.insert(-1, [{"text": "↩️ Kembali ke pekerjaan sebelumnya", "callback_data": "draft_restore_editor"}])
        
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def template_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id)
    tmpls = get_templates(s)
    
    text = (
        f"📋 <b>TEMPLATE SAYA</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Simpan format favoritmu di sini.\n\n"
        f"<i>Tersimpan: {len(tmpls)}/{MAX_TEMPLATES}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n" if note else "")
    )
    
    rows = []
    for t in tmpls:
        name = str(t.get("name", "Template"))[:36]
        rows.append([{"text": f"📄 {name}", "callback_data": "tmpl_open_" + str(t.get("id", ""))}])
        
    if len(tmpls) < MAX_TEMPLATES:
        rows.append([{"text": "➕ Simpan Editor Skrg sbg Template", "callback_data": "tmpl_save_current"}])
        
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def template_detail(chat_id, tmpl_id, message_id=None):
    s = get_session(chat_id)
    t = find_template(s, tmpl_id)
    if not t:
        template_menu(chat_id, message_id, "❌ Template tidak ditemukan.")
        return
        
    text = (
        f"📄 <b>DETAIL TEMPLATE</b>\n\n"
        f"📝 <b>Nama:</b> {t.get('name')}\n"
        f"📦 <b>Elemen:</b> {len(t.get('items', []))}\n\n"
        f"Pilih tindakan:"
    )
    rows = [
        [{"text": "📂 Muat ke Editor", "callback_data": "tmpl_load_" + tmpl_id}],
        [{"text": "🗑 Hapus Template", "callback_data": "tmpl_delete_" + tmpl_id}],
        [{"text": "⬅️ Kembali", "callback_data": "menu_templates"}]
    ]
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def post_log_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id)
    log = get_post_log(s)
    active = [e for e in log if not e.get("deleted")]
    rows = []
    for entry in active:
        dt = time.strftime("%d/%m %H:%M", time.localtime(entry.get("published_at", 0)))
        label = str(entry.get("preview", "Postingan"))[:35]
        rows.append([{"text": f"📄 {dt} | {label}", "callback_data": "post_view_" + entry["id"]}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    text = (
        f"📜 <b>RIWAYAT POSTING</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n\n" if note else "")
        + f"<i>Tersimpan: {len(active)}/{MAX_POST_LOG}</i>\n"
        f"Pilih postingan untuk melihat detail atau edit tombol."
    )
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def post_detail(chat_id, log_id, message_id=None):
    s = get_session(chat_id)
    entry = find_post_log(s, log_id)
    if not entry:
        post_log_menu(chat_id, message_id, "Postingan tidak ditemukan."); return
    rows = [
        [{"text": "✏️ Edit Tombol", "callback_data": "post_edit_buttons_" + log_id}],
        [{"text": "🗑 Hapus dari log", "callback_data": "post_delete_" + log_id}],
        [{"text": "⬅️ Daftar Postingan", "callback_data": "posts"}],
    ]
    dt = time.strftime("%d/%m/%Y %H:%M", time.localtime(entry.get("published_at", 0)))
    btn_text = extract_buttons_text(entry.get("blocks", []), s)
    text = (
        f"📄 <b>DETAIL POSTINGAN</b>\n\n"
        f"📺 <b>Channel:</b> {entry.get('channel_id', '?')}\n"
        f"🕐 <b>Waktu:</b> {dt}\n"
        f"🆔 <b>Message ID:</b> {entry.get('message_id', '?')}\n"
        f"📌 <b>Status:</b> {'❌ Terhapus' if entry.get('deleted') else '✅ Aktif'}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>Tombol saat ini:</b>\n{btn_text}"
    )
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def edit_post_buttons_prompt(chat_id, log_id, message_id=None):
    s = get_session(chat_id)
    entry = find_post_log(s, log_id)
    if not entry:
        post_log_menu(chat_id, message_id, "Postingan tidak ditemukan."); return
    s["waiting"] = "edit_post_buttons"
    s["edit_post_log_id"] = log_id
    current = extract_buttons_text(entry.get("blocks", []), s)
    send_message(chat_id,
        f"✏️ <b>EDIT TOMBOL POSTINGAN</b>\n\n"
        f"Tombol saat ini:\n<code>{current}</code>\n\n"
        f"Kirim format tombol BARU (akan MENGGANTIKAN semua tombol).\n"
        f"Contoh: Judul - https://t.me/xxx\n"
        f"Baris baru = baris tombol baru. Gunakan && untuk tombol sebaris.\n"
        f"Jenis: popup:, alert:, rules, share:, copy:.\n\n"
        f"Ketik - (tanda minus) untuk menghapus semua tombol.\n"
        f"/cancel untuk batal.")

def channels_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id)
    chans = s.get("channels", [])
    text = (
        f"📺 <b>KELOLA CHANNEL</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n\n" if note else "")
    )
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
    s = get_session(chat_id)
    chans = s.get("channels", [])
    if not chans:
        send_message(chat_id, "❌ Belum ada channel. Atur channel dulu di menu 📺 Kelola Channel."); return
    if not s.get("items"):
        send_message(chat_id, "Postingan masih kosong."); return
        
    if "temp_publish_selected" not in s:
        s["temp_publish_selected"] = []
        
    selected = [i for i in s["temp_publish_selected"] if i < len(chans)]
    s["temp_publish_selected"] = selected

    text = (
        f"🚀 <b>PILIH CHANNEL TUJUAN</b>\n\n"
        f"Pilih channel yang ingin di-upload (bisa centang lebih dari satu):\n"
    )
    rows = []
    for i, c in enumerate(chans):
        mark = "☑️ " if i in selected else "▫️ "
        rows.append([{"text": f"{mark}{c['name']}", "callback_data": f"pub_pick_{i}"}])
    rows.append([{"text": f"🚀 Terbitkan ke {len(selected)} Channel", "callback_data": "pub_do"}])
    rows.append([{"text": "❌ Batal", "callback_data": "home"}])
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def execute_publish(chat_id, message_id=None):
    s = get_session(chat_id)
    chans = s.get("channels", [])
    selected = s.get("temp_publish_selected", [])
    if not selected:
        msg = "❌ Tidak ada channel yang dipilih. Batal."
        if message_id: edit_message(chat_id, message_id, msg)
        else: send_message(chat_id, msg)
        main_menu(chat_id); return
        
    items = s["items"]
    blocks = build_blocks(items, chat_id)
    rich_json = json.dumps({"blocks": blocks}, ensure_ascii=False)
    
    inline_rows = []
    reaction_items = [i for i in items if i.get("type") == "reaction"]
    for r in reaction_items:
        row = []
        for idx, emoji in enumerate(r["emojis"]):
            row.append({"text": f"{emoji} 0", "callback_data": f"react_{chat_id}_{r['token']}_{idx}"})
        if row: inline_rows.append(row)
        
    board_items = [i for i in items if i.get("type") == "board"]
    for b in board_items:
        inline_rows.append([{"text": b["btn_text"], "callback_data": f"board_{chat_id}_{b['token']}"}])
        
    existing_inline = next((i for i in items if i.get("type") == "inline_keyboard"), None)
    if existing_inline:
        for row in existing_inline["buttons"]:
            inline_rows.append(row)

    inline_markup = {"inline_keyboard": inline_rows} if inline_rows else None
    
    uid = bot_user_id()
    if uid is None: send_message(chat_id, "❌ Token bot tidak valid."); return
        
    success = 0
    failed = []
    
    for idx in selected:
        if idx >= len(chans): continue
        chan = chans[idx]
        channel_id = chan["id"]
        
        member = api("getChatMember", {"chat_id": channel_id, "user_id": uid})
        if not member.get("ok") or member.get("result", {}).get("status") not in ("administrator", "creator"):
            failed.append(f"{chan['name']} (Bot bukan admin)"); continue
            
        payload = {"chat_id": channel_id, "rich_message": rich_json}
        if inline_markup:
            payload["reply_markup"] = json.dumps(inline_markup, ensure_ascii=False)
            
        result = api("sendRichMessage", payload)
        if result.get("ok"):
            success += 1
            sent_mid = result.get("result", {}).get("message_id")
            if sent_mid:
                for r in reaction_items:
                    s.setdefault("reactions", {})[r["token"]] = {
                        "votes": {}, "channel_id": channel_id, "message_id": sent_mid, "emojis": r["emojis"]
                    }
                if board_items:
                    post_key = f"{channel_id}:{sent_mid}"
                    board_posts = s.setdefault("board_posts", {})
                    board_posts[post_key] = {
                        "channel_id": str(channel_id), "message_id": sent_mid,
                        "base_blocks": json.loads(json.dumps(blocks, ensure_ascii=False)),
                        "messages": [], "tokens": [b["token"] for b in board_items],
                        "reply_markup": json.loads(json.dumps(inline_markup, ensure_ascii=False)) if inline_markup else None,
                    }
                    for b in board_items:
                        s.setdefault("boards", {})[b["token"]] = {
                            "post_key": post_key, "channel_id": str(channel_id), "message_id": sent_mid,
                        }
                
                log_entry = {
                    "id": secrets.token_hex(5), "channel_id": channel_id, "message_id": sent_mid,
                    "blocks": json.loads(json.dumps(blocks, ensure_ascii=False)),
                    "preview": summarize_blocks(blocks), "published_at": int(time.time()), "deleted": False,
                }
                add_post_log(s, log_entry)
        else:
            failed.append(f"{chan['name']} ({result.get('description', 'Error')})")
            
    s.pop("temp_publish_selected", None)
    
    if success > 0:
        old_session = sessions.get(chat_id, {})
        sessions[chat_id] = {
            "items": [], "waiting": None, "channel_id": old_session.get("channel_id", ""),
            "saved_drafts": old_session.get("saved_drafts", []), "active_draft_id": None,
            "suspended_editor": old_session.get("suspended_editor"), "bot_message_ids": old_session.get("bot_message_ids", []),
            "button_actions": old_session.get("button_actions", {}), "rules_text": old_session.get("rules_text", ""),
            "post_log": old_session.get("post_log", []), "channels": old_session.get("channels", []),
            "reactions": old_session.get("reactions", {}), "boards": old_session.get("boards", {}),
            "board_posts": old_session.get("board_posts", {}), "saved_templates": old_session.get("saved_templates", [])
        }
        msg = f"✅ Berhasil diterbitkan ke {success} channel."
        if failed: msg += f"\n❌ Gagal di {len(failed)} channel:\n" + "\n".join(failed)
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
    s = get_session(chat_id)
    s["temp_vb_rows"] = []
    s["temp_vb_current_row"] = []
    s["waiting"] = "vb_rich_label"
    text = "🔗 <b>VISUAL BUILDER (Rich)</b>\n\nLangkah 1: Ketik Teks/Label untuk tombol (contoh: Gabung Channel):\n\nKetik /cancel untuk batal."
    if message_id: edit_message(chat_id, message_id, text)
    else: send_message(chat_id, text)

def start_inline_builder(chat_id, message_id=None):
    s = get_session(chat_id)
    s["temp_vb_rows"] = []
    s["temp_vb_current_row"] = []
    s["waiting"] = "vb_inline_label"
    text = "⌨️ <b>VISUAL BUILDER (Inline)</b>\n\nLangkah 1: Ketik Teks/Label untuk tombol (contoh: Buka Website):\n\nKetik /cancel untuk batal."
    if message_id: edit_message(chat_id, message_id, text)
    else: send_message(chat_id, text)

def item_label(item, index):
    labels = {"text": "📝 Teks", "photo": "🖼 Foto", "video": "🎬 Video", "animation": "🎞 GIF", "audio": "🎵 Lagu", "quote": "❝ Blockquote Expanded", "button": "🔗 Tombol Link", "button_row": "🔗 Baris Tombol Link", "table": "📊 Tabel", "inline_keyboard": "⌨️ Inline Keyboard", "reaction": "👍 Reaction", "board": "📋 Board"}
    title = labels.get(item.get("type"), item.get("type", "Elemen"))
    preview = item.get("text", item.get("caption", ""))
    if item.get("type") in ("photo", "audio"): preview = item.get("caption", "")
    if item.get("type") == "reaction": preview = " ".join(item.get("emojis", []))
    if item.get("type") == "board": preview = item.get("prompt", "")
    
    if preview:
        preview = preview.replace("\n", " ")[:34]
        return f"{index + 1}. {title}: {preview}"
    return f"{index + 1}. {title}"

def manage_menu(chat_id, message_id=None):
    session = get_session(chat_id)
    persist_active_draft(session)
    items = session["items"]
    if not items:
        send_message(chat_id, "Belum ada elemen untuk diatur."); main_menu(chat_id); return
    rows = []
    for i, item in enumerate(items):
        rows.append([{"text": item_label(item, i), "callback_data": f"item_{i}"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "home"}])
    text = "Pilih elemen untuk memindahkan posisi atau menghapusnya:"
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def item_actions(chat_id, index, message_id=None):
    items = sessions[chat_id]["items"]
    if index < 0 or index >= len(items):
        main_menu(chat_id, message_id); return
    rows = []
    move = []
    if index > 0: move.append({"text": "⬆️ Naik", "callback_data": f"up_{index}"})
    if index < len(items) - 1: move.append({"text": "⬇️ Turun", "callback_data": f"down_{index}"})
    if move: rows.append(move)
    rows.append([{"text": "✏️ Edit", "callback_data": f"edit_{index}"}])
    if items[index].get("type") in ("photo", "video", "animation"):
        rows.append([{"text": "📝 Edit caption", "callback_data": f"edit_caption_{index}"}])
    rows.append([{"text": "🗑 Hapus", "callback_data": f"del_{index}"}])
    rows.append([{"text": "⬅️ Kembali", "callback_data": "manage"}])
    text = item_label(items[index], index) + "\nPilih tindakan:"
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

# ==== HTML PARSERS & BLOCKS ====
class RichHTMLTree(HTMLParser):
    VOID = {"br", "hr", "img", "input"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = {"tag": "root", "attrs": {}, "children": []}
        self.stack = [self.root]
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
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]; break
    def handle_data(self, data):
        if data: self.stack[-1]["children"].append(data)

INLINE_TAGS = {"b": "bold", "strong": "bold", "i": "italic", "em": "italic", "u": "underline", "ins": "underline", "s": "strikethrough", "strike": "strikethrough", "del": "strikethrough", "tg-spoiler": "spoiler", "code": "code"}

def rich_inline(nodes):
    out = []
    for node in nodes:
        if isinstance(node, str):
            out.append(node); continue
        tag, attrs, children = node["tag"], node["attrs"], node["children"]
        inner = rich_inline(children)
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

def child_nodes(node, tag):
    return [x for x in node.get("children", []) if isinstance(x, dict) and x.get("tag") == tag]

def html_nodes_to_blocks(nodes):
    blocks = []
    inline_acc = []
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
                quote_blocks = html_nodes_to_blocks(children)
                if not quote_blocks: quote_blocks = [{"type": "paragraph", "text": ""}]
                blocks.append({"type": "expandable_blockquote" if "expandable" in attrs else "blockquote", "blocks": quote_blocks})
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
                summaries = child_nodes(node, "summary")
                summary = rich_inline(summaries[0]["children"]) if summaries else "Detail"
                body = [x for x in children if not (isinstance(x, dict) and x.get("tag") == "summary")]
                blocks.append({"type": "details", "summary": summary, "blocks": html_nodes_to_blocks(body), "is_open": "open" in attrs})
            elif tag in ("ul", "ol"):
                items = []
                for li in child_nodes(node, "li"):
                    items.append({"label": "•" if tag == "ul" else str(len(items)+1), "blocks": html_nodes_to_blocks(li["children"]) or [{"type": "paragraph", "text": rich_inline(li["children"])}]})
                blocks.append({"type": "list", "items": items})
            elif tag == "pre": blocks.append({"type": "pre", "text": plain_text(children)})
            elif tag == "footer": blocks.append({"type": "footer", "text": rich_inline(children)})
            else: blocks.append({"type": "paragraph", "text": rich_inline(children)})
        else:
            inline_acc.append(node)
    flush()
    return blocks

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
    s = get_session(chat_id)
    token = secrets.token_hex(4)
    actions = s.setdefault("button_actions", {})
    actions[token] = {"type": action_type, "text": action_text, "alert": bool(alert)}
    return {"text": label[:64], "callback_data": f"act_{chat_id}_{token}"}

def parse_button_spec(chat_id, label, spec):
    spec = spec.strip()
    lower = spec.lower()
    if lower.startswith("popup:"):
        message = spec[6:].strip()
        return make_action_button(chat_id, label, "popup", message) if 1 <= len(message) <= 200 else None
    if lower.startswith("alert:"):
        message = spec[6:].strip()
        return make_action_button(chat_id, label, "popup", message, alert=True) if 1 <= len(message) <= 200 else None
    if lower == "rules":
        rules_target = normalize_button_url(get_session(chat_id).get("rules_text", ""))
        if rules_target: return {"text": label[:64], "url": rules_target}
        return make_action_button(chat_id, label, "rules")
    if lower.startswith("copy:"):
        copied = spec[5:].strip()
        return {"text": label[:64], "copy_text": {"text": copied}} if 1 <= len(copied) <= 256 else None
    if lower.startswith("share:"):
        share_text = spec[6:].strip()
        return {"text": label[:64], "url": "https://t.me/share/url?text=" + quote(share_text, safe="")} if share_text else None
    normalized_url = normalize_button_url(spec)
    if normalized_url: return {"text": label[:64], "url": normalized_url}
    return None

def parse_button_format(text, chat_id):
    errors = []
    raw_rows = [line.strip() for line in text.splitlines() if line.strip()]
    if not raw_rows: return None, "Format tombol masih kosong."
    total = 0
    normalized = []
    for row_number, line in enumerate(raw_rows, 1):
        parts = [part.strip() for part in line.split("&&")]
        if len(parts) > 8:
            errors.append(f"Baris {row_number}: maksimal 8 tombol dalam satu baris."); continue
        row_specs = []
        for part in parts:
            match = BUTTON_LINE_RE.match(part)
            if not match:
                errors.append(f"Baris {row_number}: format '{part[:45]}' tidak sesuai. Gunakan Judul Tombol - jenis/URL."); continue
            label, spec = match.group(1).strip(), match.group(2).strip()
            if not label or len(label) > 64:
                errors.append(f"Baris {row_number}: judul tombol harus 1–64 karakter."); continue
            lower_spec = spec.lower()
            normalized_url = normalize_button_url(spec)
            if normalized_url: valid = True
            elif lower_spec == "rules": valid = True
            elif lower_spec.startswith(("popup:", "alert:")): valid = 1 <= len(spec.split(":", 1)[1].strip()) <= 200
            elif lower_spec.startswith("copy:"): valid = 1 <= len(spec.split(":", 1)[1].strip()) <= 256
            elif lower_spec.startswith("share:"): valid = bool(spec.split(":", 1)[1].strip())
            else: valid = False
            if not valid:
                errors.append(f"Baris {row_number}: jenis tombol '{spec[:40]}' tidak dikenal, URL tidak valid, atau panjang isi tidak sesuai."); continue
            row_specs.append((label, spec))
        if len(row_specs) != len(parts): continue
        normalized.append(row_specs)
        total += len(row_specs)
    if errors: return None, "Format belum bisa diproses:\n" + "\n".join(errors)
    if total > 32: return None, "Maksimal 32 tombol dalam satu pesan."
    rows = []
    for row_specs in normalized:
        buttons = [parse_button_spec(chat_id, label, spec) for label, spec in row_specs]
        if any(button is None for button in buttons): return None, "Ada tombol dengan isi yang kosong atau tidak valid. Periksa formatnya."
        rows.append({"type": "buttons", "buttons": buttons, "align": "center"})
    return rows, None

HTML_ALLOWED_TAGS = {
    "b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "tg-spoiler", "a", "code", "pre", "blockquote", "br", "p",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "details", "summary", "ul", "ol", "li", "footer", "table", "tr", "th", "td",
    "tg-math", "tg-math-block", "tg-emoji", "span"
}
INLINE_ONLY_TAGS = {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "tg-spoiler", "a", "code", "tg-emoji", "span"}

class TelegramHTMLValidator(HTMLParser):
    VOID = {"br", "hr"}
    ATTRS = {"a": {"href"}, "blockquote": {"expandable"}, "span": {"class"}, "code": {"class"}, "tg-emoji": {"emoji-id"}, "td": {"align"}, "th": {"align"}, "details": {"open"}}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
    def handle_starttag(self, tag, attrs):
        tag = tag.lower(); attrs = dict(attrs)
        if tag not in HTML_ALLOWED_TAGS: self.errors.append(f"Tag <{tag}> tidak didukung."); return
        allowed = self.ATTRS.get(tag, set())
        bad = [k for k in attrs if k not in allowed]
        if bad: self.errors.append(f"Atribut {', '.join(bad)} tidak valid pada <{tag}>.")
        if tag == "a" and not attrs.get("href"): self.errors.append("Tag <a> harus memiliki href.")
        elif tag == "a" and attrs.get("href"):
            try:
                parsed_href = urlsplit(str(attrs["href"]))
                if parsed_href.scheme.lower() not in ("http", "https", "tg") or not parsed_href.netloc:
                    self.errors.append("href harus berupa URL http://, https://, atau tg:// yang valid.")
            except ValueError: self.errors.append("href tidak valid.")
        if tag == "span" and attrs.get("class") != "tg-spoiler": self.errors.append('Gunakan <span class="tg-spoiler"> jika memakai span.')
        if tag == "code" and "class" in attrs and not re.fullmatch(r"language-[A-Za-z0-9_+-]+", str(attrs.get("class", ""))):
            self.errors.append("Class pada <code> harus berupa language-... .")
        if tag == "details" and "open" in attrs and attrs.get("open") not in (None, ""): self.errors.append("Gunakan <details open> tanpa nilai atribut.")
        if tag in ("td", "th") and "align" in attrs and attrs.get("align") not in ("left", "center", "right"): self.errors.append("align pada sel tabel harus left, center, atau right.")
        if tag == "tg-emoji" and not str(attrs.get("emoji-id", "")).isdigit(): self.errors.append("emoji-id harus berupa ID numerik.")
        if tag == "blockquote" and any(k != "expandable" for k in attrs): self.errors.append("Atribut blockquote tidak valid.")
        if tag == "blockquote" and "expandable" in attrs and attrs.get("expandable") not in (None, ""): self.errors.append("Gunakan <blockquote expandable> tanpa nilai atribut.")
        if tag in ("tr", "th", "td") and "table" not in self.stack: self.errors.append(f"<{tag}> harus berada di dalam <table>.")
        if tag == "tg-math-block" and self.stack and self.stack[-1] in INLINE_ONLY_TAGS: self.errors.append("<tg-math-block> tidak boleh di dalam tag inline.")
        if tag not in self.VOID: self.stack.append(tag)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        tag = tag.lower()
        if tag not in self.VOID and self.stack and self.stack[-1] == tag: self.stack.pop()
    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.VOID: self.errors.append(f"Tag <{tag}> tidak perlu penutup."); return
        if not self.stack: self.errors.append(f"Tag penutup </{tag}> tidak memiliki pasangan."); return
        if self.stack[-1] != tag: self.errors.append(f"Urutan tag tidak sesuai: </{tag}>."); return
        self.stack.pop()
    def close(self):
        super().close()
        if self.stack: self.errors.append("Tag belum ditutup: " + ", ".join(f"<{x}>" for x in self.stack) + ".")

def validate_telegram_html(text):
    parser = TelegramHTMLValidator()
    try:
        parser.feed(text); parser.close()
    except Exception as exc: return False, f"HTML tidak valid: {exc}"
    if parser.errors: return False, parser.errors[0]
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

def get_drafts(session):
    drafts = session.setdefault("saved_drafts", [])
    if not isinstance(drafts, list):
        drafts = []; session["saved_drafts"] = drafts
    return drafts

def find_draft(session, draft_id):
    return next((d for d in get_drafts(session) if d.get("id") == draft_id), None)

def persist_active_draft(session):
    draft_id = session.get("active_draft_id")
    if not draft_id: return False
    draft = find_draft(session, draft_id)
    if not draft:
        session["active_draft_id"] = None; return False
    draft["items"] = json.loads(json.dumps(session.get("items", []), ensure_ascii=False))
    draft["updated_at"] = int(time.time())
    save_state(); return True

def draft_menu(chat_id, message_id=None, note=""):
    s = get_session(chat_id)
    drafts = get_drafts(s)
    rows = []
    for d in drafts:
        name = str(d.get("name", "Draft"))[:36]
        rows.append([{"text": "📄 " + name, "callback_data": "draft_open_" + str(d.get("id", ""))}])
    if len(drafts) < MAX_DRAFTS:
        rows.append([{"text": "💾 Simpan / perbarui pekerjaan", "callback_data": "draft_save"}])
        rows.append([{"text": "➕ Simpan sebagai draft baru", "callback_data": "draft_save_new"}])
    rows.append([{"text": "⬅️ Kembali ke editor", "callback_data": "home"}])
    
    text = (
        f"📁 <b>DRAFT TERSIMPAN</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        + (note + "\n\n" if note else "")
        + f"Draft: {len(drafts)}/{MAX_DRAFTS}\nPilih draft untuk membuka, atau simpan pekerjaan editor saat ini."
    )
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def draft_detail(chat_id, draft_id, message_id=None):
    s = get_session(chat_id); d = find_draft(s, draft_id)
    if not d:
        draft_menu(chat_id, message_id, "Draft tidak ditemukan."); return
    rows = [
        [{"text": "📂 Buka di editor", "callback_data": "draft_load_" + draft_id}],
        [{"text": "🗑 Hapus draft", "callback_data": "draft_delete_" + draft_id}],
        [{"text": "⬅️ Daftar draft", "callback_data": "drafts"}],
    ]
    text = f"📁 <b>{d.get('name', 'Draft')}</b>\n\nElemen: {len(d.get('items', []))}\nDraft tetap tersimpan setelah posting."
    if message_id: edit_message(chat_id, message_id, text, inline_keyboard(rows))
    else: send_message(chat_id, text, inline_keyboard(rows))

def parse_post_text(text, chat_id):
    blocks = []
    content_lines = []
    def flush_content():
        nonlocal content_lines
        clean_text = "\n".join(content_lines).strip()
        content_lines = []
        if not clean_text: return
        parser = RichHTMLTree()
        try:
            parser.feed(clean_text); parser.close()
            blocks.extend(html_nodes_to_blocks(parser.root["children"]))
        except Exception: blocks.append({"type": "paragraph", "text": clean_text})
    for line in text.splitlines():
        if not line.strip(): content_lines.append(line); continue
        parsed, error = parse_button_format(line, chat_id)
        if parsed and not error: flush_content(); blocks.extend(parsed)
        else: content_lines.append(line)
    flush_content()
    return blocks

def build_blocks(items, chat_id=None):
    blocks = []
    photo_blocks = []
    def flush_photos():
        nonlocal photo_blocks
        if not photo_blocks: return
        if len(photo_blocks) == 1: blocks.append(photo_blocks[0])
        else: blocks.append({"type": "slideshow", "blocks": photo_blocks})
        photo_blocks = []
    for item in items:
        kind = item.get("type")
        if kind == "photo":
            input_photo = {"type": "photo", "media": item["file_id"]}
            if item.get("spoiler"): input_photo["has_spoiler"] = True
            photo_block = {"type": "photo", "photo": input_photo}
            if item.get("caption"): photo_block["caption"] = {"text": item["caption"]}
            photo_blocks.append(photo_block)
        else:
            flush_photos()
            if kind == "text":
                if chat_id is not None: blocks.extend(parse_post_text(item.get("text", ""), chat_id))
                else: blocks.append({"type": "paragraph", "text": item.get("text", "")})
            elif kind == "quote":
                blocks.append({"type": "blockquote", "blocks": [{"type": "paragraph", "text": item.get("text", "")}]})
            elif kind == "video":
                input_video = {"type": "video", "media": item["file_id"]}
                if item.get("spoiler"): input_video["has_spoiler"] = True
                video_block = {"type": "video", "video": input_video}
                if item.get("caption"): video_block["caption"] = {"text": item["caption"]}
                blocks.append(video_block)
            elif kind == "animation":
                animation_block = {"type": "animation", "animation": {"type": "animation", "media": item["file_id"]}}
                if item.get("caption"): animation_block["caption"] = {"text": item["caption"]}
                blocks.append(animation_block)
            elif kind == "audio":
                audio = {"type": "audio", "media": item["file_id"]}
                if item.get("title"): audio["title"] = item["title"]
                blocks.append({"type": "audio", "audio": audio})
            elif kind == "button":
                blocks.append({"type": "buttons", "buttons": [{"text": item["label"], "url": item["url"]}]})
            elif kind == "button_row":
                blocks.append({"type": "buttons", "buttons": item.get("buttons", []), "align": "center"})
            elif kind == "board":
                blocks.append({"type": "paragraph", "text": item.get("prompt", "")})
            elif kind == "table":
                blocks.append({"type": "table", "cells": item.get("cells", []), "is_bordered": True, "is_striped": True, "is_compact": True})
    flush_photos()
    return blocks

def bot_user_id():
    try: return int(BOT_TOKEN.split(":", 1)[0])
    except (ValueError, IndexError): return None

def handle_callback(q):
    msg_chat = q["message"]["chat"]
    chat_id = msg_chat["id"]
    message_id = q["message"]["message_id"]
    data = q.get("data", "")
    from_id = q.get("from", {}).get("id")

    if data.startswith("act_"):
        parts = data.split("_", 2)
        try: owner_id = int(parts[1]); token = parts[2]
        except (ValueError, IndexError): owner_id, token = from_id, ""
        owner_session = get_session(owner_id)
        action = owner_session.get("button_actions", {}).get(token, {})
        if action.get("type") == "popup":
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": action.get("text", "")[:200], "show_alert": bool(action.get("alert"))})
        elif action.get("type") == "rules":
            rules = owner_session.get("rules_text") or "Peraturan belum diatur. Pemilik bot dapat mengaturnya dengan /setrules."
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": rules[:200], "show_alert": True})
        else: api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Aksi tombol tidak ditemukan."})
        return

    if data.startswith("react_"):
        parts = data.split("_", 3)
        try: owner_id = int(parts[1]); token = parts[2]; idx = int(parts[3])
        except (ValueError, IndexError): return
        
        owner_session = get_session(owner_id)
        rdata = owner_session.get("reactions", {}).get(token)
        if not rdata:
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Data reaction tidak ditemukan."})
            return
            
        votes = rdata.setdefault("votes", {})
        current_vote = votes.get(str(from_id))
        
        if current_vote == idx: del votes[str(from_id)]
        else: votes[str(from_id)] = idx
            
        save_state()
        
        current_markup = q["message"].get("reply_markup", {})
        inline_keyboard_data = current_markup.get("inline_keyboard", [])
        
        for row in inline_keyboard_data:
            for btn in row:
                cb = btn.get("callback_data", "")
                if cb.startswith(f"react_{owner_id}_{token}_"):
                    emoji_idx = int(cb.split("_")[-1])
                    count = sum(1 for v in votes.values() if v == emoji_idx)
                    emoji = rdata["emojis"][emoji_idx]
                    btn["text"] = f"{emoji} {count}"
                    
        api("editMessageReplyMarkup", {
            "chat_id": msg_chat["id"], "message_id": message_id, "reply_markup": json.dumps(current_markup, ensure_ascii=False)
        })
        api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Vote tercatat!"})
        return

    if data.startswith("board_"):
        parts = data.split("_", 2)
        try: owner_id = int(parts[1]); token = parts[2]
        except (ValueError, IndexError): return
        
        target_channel = str(msg_chat.get("id"))
        target_message = int(message_id)
        owner_session = get_session(owner_id)
        board_data = owner_session.get("boards", {}).get(token)
        if not board_data:
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Board tidak ditemukan.", "show_alert": True})
            return

        res = send_message(from_id, "✍️ Silakan ketik pesan Anda secara anonim (maksimal 120 karakter).\nKetik /cancel untuk batal.")
        if res.get("ok"):
            user_s = get_session(from_id)
            user_s["waiting"] = "board_msg"
            user_s["board_token"] = token
            user_s["board_owner_id"] = owner_id
            user_s["board_channel_id"] = target_channel
            user_s["board_message_id"] = target_message
            save_state()
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Cek chat pribadi bot!"})
        else:
            api("answerCallbackQuery", {
                "callback_query_id": q["id"],
                "text": "Membuka chat bot...",
                "url": f"https://t.me/{BOT_USERNAME}?start=board_{owner_id}_{token}_{target_channel}_{target_message}"
            })
        return

    if data.startswith("add_chan_direct_"):
        cid = data.replace("add_chan_direct_", "")
        user_session = get_session(from_id)
        chans = user_session.setdefault("channels", [])
        
        if any(c["id"] == cid for c in chans):
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "Channel ini sudah ada di daftar kamu!"})
        else:
            res = api("getChat", {"chat_id": cid})
            title = res["result"].get("title", cid) if res.get("ok") else cid
            chans.append({"id": cid, "name": title})
            if not user_session.get("channel_id"): user_session["channel_id"] = cid
            save_state()
            
            api("answerCallbackQuery", {"callback_query_id": q["id"], "text": "✅ Berhasil ditambahkan!"})
            send_message(from_id, f"✅ Channel <b>{title}</b> berhasil ditambahkan ke daftar DecoBot kamu!")
        return

    api("answerCallbackQuery", {"callback_query_id": q["id"]})

    if msg_chat.get("type") != "private" or from_id != chat_id: return
    s = get_session(chat_id)

    if data == "noop": return

    if data == "menu_templates":
        template_menu(chat_id, message_id)
    elif data.startswith("tmpl_open_"):
        template_detail(chat_id, data[len("tmpl_open_"):], message_id)
    elif data == "tmpl_save_current":
        if not s.get("items"):
            template_menu(chat_id, message_id, "❌ Editor kosong; tidak ada yang bisa disimpan sebagai template.")
        elif len(get_templates(s)) >= MAX_TEMPLATES:
            template_menu(chat_id, message_id, f"❌ Kapasitas penuh ({MAX_TEMPLATES}/{MAX_TEMPLATES}). Hapus template lama terlebih dahulu.")
        else:
            s["waiting"] = "tmpl_name"
            send_message(chat_id, "Ketik nama untuk template ini (maksimal 50 karakter).\n/cancel untuk batal.")
    elif data.startswith("tmpl_load_"):
        tmpl_id = data[len("tmpl_load_"):]
        t = find_template(s, tmpl_id)
        if not t:
            template_menu(chat_id, message_id, "❌ Template tidak ditemukan.")
        else:
            if s.get("active_draft_id"): persist_active_draft(s)
            s["items"] = json.loads(json.dumps(t.get("items", [])))
            s["active_draft_id"] = None
            save_state()
            main_menu(chat_id, message_id)
            send_message(chat_id, f"✅ Template <b>{t.get('name')}</b> berhasil dimuat ke editor.")
    elif data.startswith("tmpl_delete_") and not data.startswith("tmpl_delete_yes_"):
        tmpl_id = data[len("tmpl_delete_"):]
        t = find_template(s, tmpl_id)
        if not t:
            template_menu(chat_id, message_id, "❌ Template tidak ditemukan.")
        else:
            rows = [[{"text": "✅ Ya, hapus", "callback_data": "tmpl_delete_yes_" + tmpl_id}], [{"text": "❌ Batal", "callback_data": "tmpl_open_" + tmpl_id}]]
            edit_message(chat_id, message_id, f"Hapus template ‘<b>{t.get('name')}</b>’? Penghapusan tidak bisa dibatalkan.", inline_keyboard(rows))
    elif data.startswith("tmpl_delete_yes_"):
        tmpl_id = data[len("tmpl_delete_yes_"):]
        tmpls = get_templates(s)
        s["saved_templates"] = [t for t in tmpls if t.get("id") != tmpl_id]
        save_state()
        template_menu(chat_id, message_id, "✅ Template berhasil dihapus.")

    elif data == "vb_rich_same_row_yes":
        s["waiting"] = "vb_rich_label"
        edit_message(chat_id, message_id, "Ketik Teks/Label untuk tombol berikutnya di BARIS yang sama:")
    elif data == "vb_rich_same_row_no":
        s["temp_vb_rows"].append(s["temp_vb_current_row"])
        s["temp_vb_current_row"] = []
        rows = [
            [{"text": "➕ Ya, Tambah Baris", "callback_data": "vb_rich_new_row_yes"}],
            [{"text": "✅ Selesai, Simpan Tombol", "callback_data": "vb_rich_new_row_no"}]
        ]
        edit_message(chat_id, message_id, "Mau tambah BARIS tombol baru lagi?", inline_keyboard(rows))
    elif data == "vb_rich_new_row_yes":
        s["waiting"] = "vb_rich_label"
        edit_message(chat_id, message_id, "Ketik Teks/Label untuk tombol di baris baru:")
    elif data == "vb_rich_new_row_no":
        if s["temp_vb_current_row"]: s["temp_vb_rows"].append(s["temp_vb_current_row"])
        for row_btns in s["temp_vb_rows"]:
            if row_btns: s["items"].append({"type": "button_row", "buttons": row_btns})
        s.pop("temp_vb_rows", None); s.pop("temp_vb_current_row", None); s["waiting"] = None
        send_message(chat_id, "✅ Tombol Rich berhasil ditambahkan ke draft.")
        main_menu(chat_id)

    elif data == "vb_inline_same_row_yes":
        s["waiting"] = "vb_inline_label"
        edit_message(chat_id, message_id, "Ketik Teks/Label untuk tombol Inline berikutnya di BARIS yang sama:")
    elif data == "vb_inline_same_row_no":
        s["temp_vb_rows"].append(s["temp_vb_current_row"])
        s["temp_vb_current_row"] = []
        rows = [
            [{"text": "➕ Ya, Tambah Baris", "callback_data": "vb_inline_new_row_yes"}],
            [{"text": "✅ Selesai, Simpan Tombol", "callback_data": "vb_inline_new_row_no"}]
        ]
        edit_message(chat_id, message_id, "Mau tambah BARIS Inline Keyboard baru lagi?", inline_keyboard(rows))
    elif data == "vb_inline_new_row_yes":
        s["waiting"] = "vb_inline_label"
        edit_message(chat_id, message_id, "Ketik Teks/Label untuk tombol Inline di baris baru:")
    elif data == "vb_inline_new_row_no":
        if s["temp_vb_current_row"]: s["temp_vb_rows"].append(s["temp_vb_current_row"])
        s["items"].append({"type": "inline_keyboard", "buttons": s["temp_vb_rows"]})
        s.pop("temp_vb_rows", None); s.pop("temp_vb_current_row", None); s["waiting"] = None
        send_message(chat_id, "✅ Inline Keyboard berhasil ditambahkan ke draft.")
        main_menu(chat_id)

    elif data == "posts":
        post_log_menu(chat_id, message_id)
    elif data.startswith("post_view_"):
        post_detail(chat_id, data[len("post_view_"):], message_id)
    elif data.startswith("post_edit_buttons_"):
        edit_post_buttons_prompt(chat_id, data[len("post_edit_buttons_"):], message_id)
    elif data.startswith("post_delete_") and not data.startswith("post_delete_yes_"):
        log_id = data[len("post_delete_"):]
        entry = find_post_log(s, log_id)
        if not entry: post_log_menu(chat_id, message_id, "Postingan tidak ditemukan.")
        else:
            rows = [
                [{"text": "✅ Ya, hapus", "callback_data": "post_delete_yes_" + log_id}],
                [{"text": "❌ Batal", "callback_data": "post_view_" + log_id}],
            ]
            edit_message(chat_id, message_id, "Hapus postingan ini dari log?\n(Postingan di channel TIDAK ikut terhapus)", inline_keyboard(rows))
    elif data.startswith("post_delete_yes_"):
        log_id = data[len("post_delete_yes_"):]
        s["post_log"] = [e for e in get_post_log(s) if e.get("id") != log_id]
        save_state()
        post_log_menu(chat_id, message_id, "Log dihapus.")
    
    elif data == "manage_channels":
        channels_menu(chat_id, message_id)
    elif data.startswith("del_chan_"):
        idx = int(data.split("_")[2])
        chans = s.get("channels", [])
        if 0 <= idx < len(chans):
            chans.pop(idx); save_state()
        channels_menu(chat_id, message_id, "Channel dihapus.")
    elif data == "add_channel":
        s["waiting"] = "add_channel"
        send_message(chat_id, "Kirim @username_channel atau ID channel (-100...). /cancel untuk batal.")

    elif data == "publish":
        publish_menu(chat_id, message_id)
    elif data.startswith("pub_pick_"):
        idx = int(data.split("_")[2])
        selected = s.setdefault("temp_publish_selected", [])
        if idx in selected: selected.remove(idx)
        else: selected.append(idx)
        publish_menu(chat_id, message_id)
    elif data == "pub_do":
        execute_publish(chat_id, message_id)

    elif data == "drafts":
        draft_menu(chat_id, message_id)
    elif data == "draft_save":
        if not s.get("items"): draft_menu(chat_id, message_id, "Editor kosong; tidak ada yang bisa disimpan.")
        elif s.get("active_draft_id") and find_draft(s, s["active_draft_id"]):
            persist_active_draft(s); draft_menu(chat_id, message_id, "Perubahan disimpan ke draft aktif.")
        elif len(get_drafts(s)) >= MAX_DRAFTS: draft_menu(chat_id, message_id, f"Kapasitas penuh ({MAX_DRAFTS}/{MAX_DRAFTS}). Hapus draft lama untuk menyimpan draft baru.")
        else:
            s["waiting"] = "draft_name"; s["draft_force_new"] = False
            send_message(chat_id, "Kirim nama draft (maksimal 50 karakter). /cancel untuk batal.")
    elif data == "draft_save_new":
        if not s.get("items"): draft_menu(chat_id, message_id, "Editor kosong; tidak ada yang bisa disimpan.")
        elif len(get_drafts(s)) >= MAX_DRAFTS: draft_menu(chat_id, message_id, f"Kapasitas penuh ({MAX_DRAFTS}/{MAX_DRAFTS}). Hapus draft lama untuk membuat draft baru.")
        else:
            s["waiting"] = "draft_name"; s["draft_force_new"] = True
            send_message(chat_id, "Kirim nama untuk draft baru (maksimal 50 karakter). /cancel untuk batal.")
    elif data.startswith("draft_open_"):
        draft_detail(chat_id, data[len("draft_open_"):], message_id)
    elif data.startswith("draft_load_"):
        draft_id = data[len("draft_load_"):]
        d = find_draft(s, draft_id)
        if not d: draft_menu(chat_id, message_id, "Draft tidak ditemukan.")
        else:
            if s.get("active_draft_id"): persist_active_draft(s)
            elif s.get("items"): s["suspended_editor"] = {"items": json.loads(json.dumps(s["items"])), "active_draft_id": None}
            s["items"] = json.loads(json.dumps(d.get("items", [])))
            s["active_draft_id"] = draft_id; s["waiting"] = None
            save_state(); main_menu(chat_id, message_id)
    elif data.startswith("draft_delete_") and not data.startswith("draft_delete_yes_"):
        draft_id = data[len("draft_delete_"):]
        d = find_draft(s, draft_id)
        if not d: draft_menu(chat_id, message_id, "Draft tidak ditemukan.")
        else:
            rows = [[{"text": "✅ Ya, hapus", "callback_data": "draft_delete_yes_" + draft_id}], [{"text": "❌ Batal", "callback_data": "draft_open_" + draft_id}]]
            edit_message(chat_id, message_id, "Hapus draft ‘" + str(d.get("name", "Draft"))[:50] + "’? Penghapusan tidak bisa dibatalkan.", inline_keyboard(rows))
    elif data.startswith("draft_delete_yes_"):
        draft_id = data[len("draft_delete_yes_"):]
        drafts = get_drafts(s)
        s["saved_drafts"] = [d for d in drafts if d.get("id") != draft_id]
        if s.get("active_draft_id") == draft_id: s["active_draft_id"] = None
        save_state(); draft_menu(chat_id, message_id, "Draft dihapus.")
    elif data == "draft_restore_editor":
        backup = s.pop("suspended_editor", None)
        if backup:
            s["items"] = backup.get("items", []); s["active_draft_id"] = backup.get("active_draft_id"); save_state()
        main_menu(chat_id, message_id)

    elif data.startswith("edit_caption_"):
        idx = int(data.rsplit("_", 1)[1])
        if 0 <= idx < len(s.get("items", [])) and s["items"][idx].get("type") in ("photo", "video", "animation"):
            s["edit_item_index"] = idx; s["waiting"] = "edit_caption"
            send_message(chat_id, "Kirim caption baru (boleh kosong untuk menghapus caption). /cancel untuk batal.")
    elif data.startswith("edit_"):
        idx = int(data.split("_", 1)[1])
        if 0 <= idx < len(s.get("items", [])):
            item = s["items"][idx]
            kind = item.get("type")
            s["edit_item_index"] = idx
            if kind == "text":
                s["waiting"] = "edit_text"
                send_message(chat_id, "Kirim teks pengganti. HTML Telegram tetap didukung. /cancel untuk batal.")
            elif kind in ("photo", "video", "animation"):
                s["waiting"] = "edit_media"; s["edit_media_type"] = kind
                send_message(chat_id, "Kirim media pengganti (foto, video, atau GIF) dengan caption opsional. /cancel untuk batal.")
            elif kind in ("button", "button_row"):
                s["waiting"] = "edit_button_row"
                send_message(chat_id, "Kirim ulang definisi tombol baris ini dengan format Judul - URL atau popup:/alert:/rules/share:/copy:. && untuk satu baris. /cancel untuk batal.")
            elif kind == "inline_keyboard":
                send_message(chat_id, "Untuk mengedit Inline Keyboard, silakan hapus elemen ini lalu buat ulang lewat menu Visual Builder.")
            elif kind == "audio":
                s["waiting"] = "edit_audio"
                send_message(chat_id, "Kirim file audio pengganti. /cancel untuk batal.")
            else: send_message(chat_id, "Elemen ini belum mendukung edit langsung. Hapus lalu buat ulang jika perlu.")

    elif data == "home":
        main_menu(chat_id, message_id)
    elif data == "add_text":
        prompt(chat_id, "text", "➕ TEKS — FORMAT HTML TELEGRAM\n\n<b>Tebal</b>\n<i>Miring</i>\n<u>Garis bawah</u>\n<code>Monospace</code>\n<s>Coretan</s>\n<tg-spoiler>Spoiler</tg-spoiler>\n<a href=\"https://t.me/contoh\">Hyperlink</a>\n<blockquote>Kutipan standar</blockquote>\n<blockquote expandable>Kutipan panjang yang bisa dilipat</blockquote>\n\nFormat dapat digabung dalam satu teks. Tag harus ditulis berpasangan dan atribut sesuai contoh.\n\nKirim teks postingan di pesan berikutnya.")
    elif data == "add_font":
        s["waiting"] = "font_text"
        send_message(chat_id, "✨ <b>FONT GENERATOR</b>\n\nSilakan ketik teks biasa yang ingin diubah (contoh: Promo Hari Ini).\n\n/cancel untuk batal.")
    elif data == "add_photo":
        send_message(chat_id, "Pilih apakah foto atau video memakai spoiler. GIF juga bisa dikirim setelah memilih salah satu opsi:", inline_keyboard([
            [{"text": "🖼🎬 Tanpa Spoiler", "callback_data": "photo_spoiler_0"}, {"text": "🙈 Dengan Spoiler", "callback_data": "photo_spoiler_1"}],
            [{"text": "⬅️ Kembali", "callback_data": "home"}]
        ]))
    elif data.startswith("photo_spoiler_"):
        spoiler = data.endswith("1")
        s["temp_media_spoiler"] = spoiler
        prompt(chat_id, "photo", "Kirim foto, video, atau GIF. Foto berurutan akan dibuat slideshow. GIF tetap dianimasikan." + (" Spoiler aktif untuk foto/video." if spoiler else " Spoiler tidak aktif."))
    elif data == "add_audio":
        prompt(chat_id, "audio", "Kirim file lagu sebagai Audio (MP3), bukan sebagai voice note:")
    elif data == "add_custom_buttons":
        start_rich_builder(chat_id, message_id)
    elif data == "add_inline_keyboard":
        start_inline_builder(chat_id, message_id)
    elif data == "add_reaction":
        s["waiting"] = "add_reaction_emojis"
        send_message(chat_id, "Ketik emoji yang ingin digunakan (pisahkan dengan spasi, maks 8).\nContoh: 👍 ❤️ 🔥 😂")
    elif data == "add_board":
        s["waiting"] = "add_board_prompt"
        send_message(chat_id, "Ketik pertanyaan atau instruksi untuk Board ini:\nContoh: Tinggalkan pesan & kesan kamu di channel ini!")
    elif data == "add_table":
        prompt(chat_id, "table_headers", "Kirim judul kolom dipisahkan koma (,).\nContoh: Profil, Detail, Status\nJika isi kolom mengandung koma, gunakan tanda kutip: \"Kota, Provinsi\", Keterangan")
    elif data == "manage":
        manage_menu(chat_id, message_id)
    elif data == "preview":
        items = s["items"]
        if not items: send_message(chat_id, "Draft masih kosong.")
        else:
            preview_blocks = build_blocks(items, chat_id)
            
            inline_rows = []
            for r in [i for i in items if i.get("type") == "reaction"]:
                row = [{"text": f"{e} 0", "callback_data": f"react_{chat_id}_{r['token']}_{i}"} for i, e in enumerate(r["emojis"])]
                if row: inline_rows.append(row)
            for b in [i for i in items if i.get("type") == "board"]:
                inline_rows.append([{"text": b["btn_text"], "callback_data": f"board_{chat_id}_{b['token']}"}])
            existing = next((i for i in items if i.get("type") == "inline_keyboard"), None)
            if existing:
                for row in existing["buttons"]: inline_rows.append(row)

            payload = {"chat_id": chat_id, "rich_message": json.dumps({"blocks": preview_blocks}, ensure_ascii=False)}
            if inline_rows: payload["reply_markup"] = json.dumps({"inline_keyboard": inline_rows}, ensure_ascii=False)
            
            result = api("sendRichMessage", payload)
            if result.get("ok"):
                mid = result.get("result", {}).get("message_id")
                if mid:
                    ids = s.setdefault("bot_message_ids", [])
                    if mid not in ids: ids.append(mid)
                send_message(chat_id, "👁 Preview asli dikirim di atas. Draft tetap tersimpan.", inline_keyboard([
                    [{"text": "⬅️ Kembali ke editor", "callback_data": "home"}], [{"text": "🚀 Terbitkan", "callback_data": "publish"}]
                ]))
            else: send_message(chat_id, "Preview gagal dirender oleh Telegram:\n" + str(result.get("description", "Unknown error")))
    elif data == "clear":
        s["items"] = []; s["active_draft_id"] = None; s["waiting"] = None; main_menu(chat_id, message_id)
    elif data.startswith("item_"):
        item_actions(chat_id, int(data.split("_", 1)[1]), message_id)
    elif data.startswith("up_"):
        i = int(data.split("_", 1)[1])
        if 0 < i < len(s["items"]): s["items"][i - 1], s["items"][i] = s["items"][i], s["items"][i - 1]
        manage_menu(chat_id, message_id)
    elif data.startswith("down_"):
        i = int(data.split("_", 1)[1])
        if 0 <= i < len(s["items"]) - 1: s["items"][i + 1], s["items"][i] = s["items"][i], s["items"][i + 1]
        manage_menu(chat_id, message_id)
    elif data.startswith("del_"):
        i = int(data.split("_", 1)[1])
        if 0 <= i < len(s["items"]): del s["items"][i]
        manage_menu(chat_id, message_id)

def handle_message(m):
    chat_id = m["chat"]["id"]
    chat_type = m["chat"].get("type")
    text = m.get("text", "")
    
    if text.startswith("/id") and chat_type in ("channel", "group", "supergroup"):
        title = m["chat"].get("title", "Channel")
        reply_text = (
            f"🆔 ID untuk <b>{title}</b>:\n"
            f"<code>{chat_id}</code>\n\n"
            f"Klik tombol di bawah untuk menambahkannya ke DecoBot:"
        )
        rows = [[{"text": "✅ Tambah Channel Ini", "callback_data": f"add_chan_direct_{chat_id}"}]]
        send_message(chat_id, reply_text, inline_keyboard(rows))
        return

    if chat_type != "private": return
    
    s = get_session(chat_id)

    if text.startswith("/start board_"):
        parts = text.split("_")
        if len(parts) >= 5:
            try:
                owner_id = int(parts[1])
                token = parts[2]
                target_channel = str(int(parts[3]))
                target_message = int(parts[4])
                owner_session = get_session(owner_id)
                if token not in owner_session.get("boards", {}):
                    send_message(chat_id, "❌ Board tidak ditemukan atau sudah tidak aktif.")
                    return
                s["waiting"] = "board_msg"
                s["board_token"] = token
                s["board_owner_id"] = owner_id
                s["board_channel_id"] = target_channel
                s["board_message_id"] = target_message
                save_state()
                send_message(chat_id, "✍️ Silakan ketik pesan Anda secara anonim (maksimal 120 karakter).\nKetik /cancel untuk batal.")
                return
            except (ValueError, IndexError):
                pass

    if text and text.split()[0].split("@", 1)[0] == "/ping":
        send_message(chat_id, "PONG!\n\nStatus: ON\nUptime: " + format_uptime()); return
    if text.startswith("/start") or text.startswith("/menu"):
        welcome = "Selamat datang di DecoBot V08.9! Bot gratis untuk membuat postingan dekoratif."
        if not s.get("channels"): welcome += "\n\nTambahkan channel tujuan dulu di menu 📺 Kelola Channel. Bot harus menjadi admin channel dan punya izin Posting Messages."
        send_message(chat_id, welcome); main_menu(chat_id); return
    if text.startswith("/setrules"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            s["waiting"] = "rules_text"; send_message(chat_id, "Kirim isi peraturan untuk pop-up, atau URL peraturan (https://...). /cancel untuk batal.")
        else:
            s["rules_text"] = parts[1].strip()[:200]; save_state(); send_message(chat_id, "Peraturan tombol rules disimpan.")
        return
    if text.startswith("/setchannel"):
        parts = text.split(maxsplit=1)
        if len(parts) != 2 or not parts[1].strip(): send_message(chat_id, "Format: /setchannel @username_channel\nUntuk channel privat, gunakan ID channel -100... jika kamu mengetahuinya."); return
        target = parts[1].strip()
        res = api("getChat", {"chat_id": target})
        if res.get("ok"):
            cid = str(res["result"]["id"]); title = res["result"].get("title", target)
            chans = s.setdefault("channels", [])
            if not any(c["id"] == cid for c in chans): chans.append({"id": cid, "name": title})
            s["channel_id"] = cid; save_state(); send_message(chat_id, f"✅ Channel ditambahkan: {title}"); main_menu(chat_id)
        else:
            if target.startswith("@") or target.startswith("-100") or target.isdigit():
                s["channel_id"] = target; chans = s.setdefault("channels", [])
                if not any(c["id"] == target for c in chans): chans.append({"id": target, "name": target})
                save_state(); send_message(chat_id, f"✅ Channel disimpan (unverified): {target}\nPastikan bot sudah menjadi admin channel dengan izin posting."); main_menu(chat_id)
            else: send_message(chat_id, "Format channel tidak dikenali. Gunakan @username_channel atau ID numerik.")
        return
    if text == "/channel":
        chans = s.get("channels", [])
        if not chans: send_message(chat_id, "Channel saat ini: belum diatur")
        else: send_message(chat_id, "Channel saat ini:\n" + "\n".join([c["name"] for c in chans]))
        return
    if text == "/help":
        send_message(chat_id, "Panduan DecoBot V08.9:\n/setchannel @channel — tambah channel tujuan\n/ping — cek status dan uptime\nTambahkan elemen lewat menu, preview, lalu terbitkan. Draft editor tersimpan otomatis; gunakan 📁 Draft Tersimpan untuk menyimpan pekerjaan sebagai draft yang bisa dipakai ulang (maksimal 4).\n📜 Postingan Terbit — lihat log & edit tombol postingan yang sudah tayang.\nHTML Telegram: <b>, <i>, <u>, <code>, <s>, <tg-spoiler>, <a href=...>, <blockquote>, dan <blockquote expandable>.\nVisual Builder memudahkan pembuatan tombol tanpa ngetik format panjang.\n/cancel membatalkan input yang sedang berlangsung.")
        main_menu(chat_id); return
    if text == "/cancel":
        s["waiting"] = None
        s.pop("edit_item_index", None); s.pop("edit_media_type", None); s.pop("edit_post_log_id", None)
        s.pop("temp_vb_rows", None); s.pop("temp_vb_current_row", None)
        s.pop("board_token", None); s.pop("board_owner_id", None)
        s.pop("board_channel_id", None); s.pop("board_message_id", None)
        for key in ("temp_media_spoiler", "temp_button_label", "temp_table_headers", "temp_table_rows", "temp_grid_labels", "temp_custom_buttons", "temp_layout_rows", "temp_layout_selected", "temp_custom_label"):
            s.pop(key, None)
        send_message(chat_id, "Dibatalkan."); main_menu(chat_id); return

    waiting = s.get("waiting")
    if not waiting: return
        
    if waiting == "add_channel" and text:
        target = text.strip()
        res = api("getChat", {"chat_id": target})
        if not res.get("ok"): send_message(chat_id, "❌ Channel tidak ditemukan. Pastikan bot sudah masuk/admin."); return
        cid = str(res["result"]["id"]); title = res["result"].get("title", target)
        uid = bot_user_id()
        mem = api("getChatMember", {"chat_id": cid, "user_id": uid})
        if not mem.get("ok") or mem.get("result", {}).get("status") not in ("administrator", "creator"):
            send_message(chat_id, "❌ Bot belum menjadi admin di channel tersebut. Tambahkan bot sebagai admin lalu coba lagi."); return
        chans = s.setdefault("channels", [])
        if not any(c["id"] == cid for c in chans):
            chans.append({"id": cid, "name": title})
            if not s.get("channel_id"): s["channel_id"] = cid
        s["waiting"] = None; save_state(); send_message(chat_id, f"✅ Channel {title} berhasil ditambahkan."); channels_menu(chat_id); return

    elif waiting == "font_text" and text:
        s["waiting"] = None
        bold = convert_font(text, "bold")
        italic = convert_font(text, "italic")
        mono = convert_font(text, "mono")
        full = convert_font(text, "fullwidth")
        circ = convert_font(text, "circled")
        sq = convert_font(text, "squared")
        sc = convert_font(text, "smallcaps")
        
        result_text = (
            f"✨ <b>HASIL FONT</b> ✨\n\n"
            f"<b>Bold Serif:</b>\n<code>{bold}</code>\n\n"
            f"<b>Italic Serif:</b>\n<code>{italic}</code>\n\n"
            f"<b>Monospace:</b>\n<code>{mono}</code>\n\n"
            f"<b>Fullwidth:</b>\n<code>{full}</code>\n\n"
            f"<b>Circled:</b>\n<code>{circ}</code>\n\n"
            f"<b>Squared:</b>\n<code>{sq}</code>\n\n"
            f"<b>Small Caps:</b>\n<code>{sc}</code>\n\n"
            f"<i>Klik teks di atas untuk copy, lalu paste ke menu Teks.</i>"
        )
        send_message(chat_id, result_text)
        main_menu(chat_id)

    elif waiting == "tmpl_name" and text:
        name = text.strip()[:50]
        if not name: send_message(chat_id, "Nama template tidak boleh kosong. Kirim nama atau /cancel."); return
        tmpls = get_templates(s)
        if len(tmpls) >= MAX_TEMPLATES:
            s["waiting"] = None; template_menu(chat_id, note=f"Kapasitas penuh ({MAX_TEMPLATES}/{MAX_TEMPLATES})."); return
        tmpl_id = secrets.token_hex(5)
        tmpls.append({"id": tmpl_id, "name": name, "items": json.loads(json.dumps(s.get("items", []))), "created_at": int(time.time())})
        s["waiting"] = None; save_state()
        send_message(chat_id, f"✅ Template ‘{name}’ berhasil disimpan!")
        template_menu(chat_id)

    elif waiting == "add_reaction_emojis" and text:
        emojis = text.split()
        if not emojis or len(emojis) > 8:
            send_message(chat_id, "❌ Harap masukkan 1 sampai 8 emoji (pisahkan dengan spasi). Coba lagi atau /cancel."); return
        token = secrets.token_hex(4)
        s["items"].append({"type": "reaction", "token": token, "emojis": emojis})
        s["waiting"] = None
        send_message(chat_id, "✅ Elemen Reaction ditambahkan ke draft.")
        main_menu(chat_id)
        return
        
    elif waiting == "add_board_prompt" and text:
        s["temp_board_prompt"] = text.strip()
        s["waiting"] = "add_board_btn"
        send_message(chat_id, "Ketik teks untuk tombol Board (contoh: ✍️ Tulis Pesan):")
        return

    elif waiting == "add_board_btn" and text:
        token = secrets.token_hex(4)
        s["items"].append({"type": "board", "token": token, "prompt": s.pop("temp_board_prompt", ""), "btn_text": text.strip()[:64]})
        s["waiting"] = None
        send_message(chat_id, "✅ Elemen Board ditambahkan ke draft.")
        main_menu(chat_id)
        return

    elif waiting == "board_msg" and text:
        if len(text) > 120:
            send_message(chat_id, "❌ Pesan terlalu panjang (maksimal 120 karakter). Coba lagi atau /cancel.")
            return

        token = s.get("board_token")
        owner_id = s.get("board_owner_id")
        target_channel = str(s.get("board_channel_id", ""))
        target_message = s.get("board_message_id")
        owner_session = get_session(owner_id) if owner_id is not None else {}
        bdata = owner_session.get("boards", {}).get(token)
        post_key = f"{target_channel}:{target_message}"
        post_data = owner_session.get("board_posts", {}).get(post_key)

        if not bdata or not post_data or token not in post_data.get("tokens", []):
            send_message(chat_id, "❌ Board tidak ditemukan atau sudah tidak aktif.")
            s["waiting"] = None
            for key in ("board_token", "board_owner_id", "board_channel_id", "board_message_id"):
                s.pop(key, None)
            save_state()
            return

        new_entry = {"type": "paragraph", "text": "💬 Pesan anonim:\n" + html.escape(text.strip())}
        messages = post_data.setdefault("messages", [])
        if len(messages) >= 30:
            send_message(chat_id, "❌ Board sudah mencapai batas 30 pesan. Hubungi pemilik Board.")
            return

        updated_blocks = json.loads(json.dumps(post_data.get("base_blocks", []), ensure_ascii=False))
        updated_blocks.extend(json.loads(json.dumps(messages, ensure_ascii=False)))
        updated_blocks.append(new_entry)
        edit_payload = {
            "chat_id": target_channel,
            "message_id": int(target_message),
            "rich_message": json.dumps({"blocks": updated_blocks}, ensure_ascii=False),
        }
        if post_data.get("reply_markup"):
            edit_payload["reply_markup"] = json.dumps(post_data["reply_markup"], ensure_ascii=False)

        edited = api("editMessageText", edit_payload)
        if not edited.get("ok"):
            send_message(chat_id, "❌ Pesan gagal ditambahkan ke Board. Postingan mungkin sudah tidak bisa diedit. Coba lagi nanti.")
            return

        messages.append(new_entry)
        for log_entry in owner_session.get("post_log", []):
            if str(log_entry.get("channel_id")) == target_channel and int(log_entry.get("message_id", 0)) == int(target_message):
                log_entry["blocks"] = json.loads(json.dumps(updated_blocks, ensure_ascii=False))
                log_entry["preview"] = summarize_blocks(updated_blocks)
                break
        save_state()
        send_message(chat_id, "✅ Pesan anonim berhasil ditambahkan ke postingan Board!")
        s["waiting"] = None
        for key in ("board_token", "board_owner_id", "board_channel_id", "board_message_id"):
            s.pop(key, None)
        save_state()
        return

    elif waiting == "vb_rich_label" and text:
        s["temp_vb_label"] = text.strip()[:64]
        s["waiting"] = "vb_rich_action"
        send_message(chat_id, "Langkah 2: Ketik URL atau Aksi (contoh: https://t.me/xxx, atau popup: Teks, alert: Teks, rules):"); return
        
    elif waiting == "vb_rich_action" and text:
        label = s.get("temp_vb_label", "Tombol")
        btn = parse_button_spec(chat_id, label, text)
        if not btn:
            send_message(chat_id, "❌ Format URL/Aksi tidak valid. Pastikan pakai https://, http://, t.me/, atau popup:/alert:/rules. Coba lagi atau /cancel."); return
        s["temp_vb_current_row"].append(btn)
        s.pop("temp_vb_label", None)
        s["waiting"] = None
        rows = [
            [{"text": "➕ Ya, Tambah Lagi", "callback_data": "vb_rich_same_row_yes"}],
            [{"text": "➡️ Tidak, Baris Baru", "callback_data": "vb_rich_same_row_no"}]
        ]
        send_message(chat_id, "Mau tambah tombol lain di BARIS yang sama?", inline_keyboard(rows)); return

    elif waiting == "vb_inline_label" and text:
        s["temp_vb_label"] = text.strip()[:64]
        s["waiting"] = "vb_inline_url"
        send_message(chat_id, "Langkah 2: Ketik URL (contoh: https://t.me/xxx atau t.me/xxx):"); return
        
    elif waiting == "vb_inline_url" and text:
        url = normalize_button_url(text)
        if not url:
            send_message(chat_id, "❌ URL tidak valid. Harus berupa http://, https://, atau t.me/. Coba lagi atau /cancel."); return
        label = s.get("temp_vb_label", "Tombol")
        btn = {"text": label, "url": url}
        s["temp_vb_current_row"].append(btn)
        s.pop("temp_vb_label", None)
        s["waiting"] = None
        rows = [
            [{"text": "➕ Ya, Tambah Lagi", "callback_data": "vb_inline_same_row_yes"}],
            [{"text": "➡️ Tidak, Baris Baru", "callback_data": "vb_inline_same_row_no"}]
        ]
        send_message(chat_id, "Mau tambah tombol Inline lain di BARIS yang sama?", inline_keyboard(rows)); return

    elif waiting == "edit_post_buttons" and text:
        log_id = s.get("edit_post_log_id")
        entry = find_post_log(s, log_id) if log_id else None
        if not entry:
            s["waiting"] = None; s.pop("edit_post_log_id", None); send_message(chat_id, "Postingan tidak ditemukan di log."); main_menu(chat_id); return
        if text.strip() in ("-", "/remove", "/clear", "/hapus"): new_button_blocks = []
        else:
            new_button_blocks, err = parse_button_format(text, chat_id)
            if err: send_message(chat_id, html.escape(err) + "\n\nKirim ulang atau /cancel."); return
        old_blocks = entry.get("blocks", [])
        new_blocks = [b for b in old_blocks if b.get("type") != "buttons"]
        new_blocks.extend(new_button_blocks)
        result = api("editMessageText", {"chat_id": entry["channel_id"], "message_id": entry["message_id"], "rich_message": json.dumps({"blocks": new_blocks}, ensure_ascii=False)})
        s["waiting"] = None; s.pop("edit_post_log_id", None)
        if result.get("ok"):
            entry["blocks"] = json.loads(json.dumps(new_blocks, ensure_ascii=False))
            entry["preview"] = summarize_blocks(new_blocks)
            save_state(); send_message(chat_id, "✅ Tombol postingan berhasil diperbarui."); post_detail(chat_id, log_id)
        else:
            desc = str(result.get("description", ""))
            desc_lower = desc.lower()
            if "not found" in desc_lower or "message to edit" in desc_lower or "message_id_invalid" in desc_lower:
                entry["deleted"] = True; save_state(); send_message(chat_id, "❌ Postingan tidak ditemukan di channel (mungkin sudah dihapus manual). Log ditandai terhapus."); post_log_menu(chat_id)
            else: send_message(chat_id, html.escape("❌ Gagal mengedit tombol:\n" + desc + "\n\nCatatan: Telegram harus mendukung editMessageText dengan parameter rich_message untuk postingan ini."))
        return

    elif waiting == "draft_name" and text:
        name = text.strip()[:50]
        if not name: send_message(chat_id, "Nama draft tidak boleh kosong. Kirim nama atau /cancel."); return
        drafts = get_drafts(s)
        if len(drafts) >= MAX_DRAFTS:
            s["waiting"] = None; draft_menu(chat_id, note=f"Kapasitas penuh ({MAX_DRAFTS}/{MAX_DRAFTS}). Hapus draft lama terlebih dahulu."); return
        draft_id = secrets.token_hex(5)
        drafts.append({"id": draft_id, "name": name, "items": json.loads(json.dumps(s.get("items", []))), "created_at": int(time.time()), "updated_at": int(time.time())})
        s["active_draft_id"] = draft_id; s["waiting"] = None; s.pop("draft_force_new", None); save_state()
        send_message(chat_id, "Draft ‘" + name + "’ tersimpan. Perubahan berikutnya bisa disimpan ke draft yang sama."); main_menu(chat_id)
    elif waiting == "edit_caption" and text is not None:
        ok, err = validate_telegram_html(text)
        if not ok: send_message(chat_id, html.escape("HTML tidak valid di caption: " + err + "\nPerbaiki lalu kirim ulang, atau /cancel.")); return
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx]["caption"] = text; persist_active_draft(s)
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Caption diperbarui."); main_menu(chat_id)
    elif waiting == "edit_text" and text:
        ok, err = validate_telegram_html(text)
        if not ok: send_message(chat_id, html.escape("HTML tidak valid: " + err + "\nPerbaiki lalu kirim ulang, atau /cancel.")); return
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx] = {"type": "text", "text": text}; persist_active_draft(s)
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Teks diperbarui."); main_menu(chat_id)
    elif waiting == "edit_button_row" and text:
        rows, err = parse_button_format(text, chat_id)
        if err: send_message(chat_id, html.escape(err) + "\nKirim ulang atau /cancel."); return
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx:idx+1] = [{"type": "button_row", "buttons": row["buttons"]} for row in rows]; persist_active_draft(s)
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Tombol diperbarui."); main_menu(chat_id)
    elif waiting == "edit_media" and (m.get("photo") or m.get("video") or m.get("animation")):
        caption = m.get("caption", "")
        if caption:
            ok, err = validate_telegram_html(caption)
            if not ok: send_message(chat_id, html.escape("HTML tidak valid di caption: " + err + "\nKirim ulang atau /cancel.")); return
        if m.get("photo"): new_item = {"type": "photo", "file_id": m["photo"][-1]["file_id"], "caption": caption, "spoiler": bool(s.get("temp_media_spoiler", False))}
        elif m.get("video"): new_item = {"type": "video", "file_id": m["video"]["file_id"], "caption": caption, "spoiler": bool(s.get("temp_media_spoiler", False))}
        else: new_item = {"type": "animation", "file_id": m["animation"]["file_id"], "caption": caption}
        idx = s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx] = new_item; persist_active_draft(s)
        s["waiting"] = None; s.pop("edit_item_index", None); s.pop("edit_media_type", None); send_message(chat_id, "Media diperbarui."); main_menu(chat_id)
    elif waiting == "edit_audio" and m.get("audio"):
        a=m["audio"]; idx=s.get("edit_item_index", -1)
        if 0 <= idx < len(s.get("items", [])): s["items"][idx] = {"type":"audio", "file_id":a["file_id"], "title":a.get("title", "")}; persist_active_draft(s)
        s["waiting"] = None; s.pop("edit_item_index", None); send_message(chat_id, "Audio diperbarui."); main_menu(chat_id)
    elif waiting == "text" and text:
        ok, err = validate_telegram_html(text)
        if not ok: send_message(chat_id, html.escape("HTML tidak valid: " + err + "\nPerbaiki lalu kirim ulang, atau /cancel.")); return
        s["items"].append({"type": "text", "text": text}); s["waiting"] = None; send_message(chat_id, "✅ Elemen ditambahkan."); main_menu(chat_id)
    elif waiting == "rules_text" and text:
        s["rules_text"] = text.strip()[:200]; s["waiting"] = None; save_state(); send_message(chat_id, "Peraturan tombol rules disimpan."); main_menu(chat_id)
    elif waiting == "table_headers" and text:
        headers = [x.strip() for x in next(csv.reader([text], skipinitialspace=True)) if x.strip()]
        if len(headers) < 2 or len(headers) > 20: send_message(chat_id, "Tabel harus punya 2 sampai 20 kolom. Pisahkan judul kolom dengan koma (,)."); return
        s["temp_table_headers"] = headers; s["waiting"] = "table_rows"
        send_message(chat_id, "Sekarang kirim isi baris tabel. Satu baris per pesan; pisahkan sel dengan koma (,).\nContoh:\n@username, Andragoraz, Aktif\nID, 123456, Member\nKetik /done untuk selesai. Jika isi sel mengandung koma, bungkus dengan tanda kutip. Contoh: \"Sragen, Jawa Tengah\", Indonesia, Aktif")
    elif waiting == "table_rows" and text:
        if text.strip() == "/done":
            headers = s.pop("temp_table_headers", [])
            rows = s.pop("temp_table_rows", [])
            if not rows: send_message(chat_id, "Tabel belum punya baris data. Kirim baris data atau /cancel."); s["temp_table_headers"] = headers; return
            cells = [[{"text": value, "is_header": True, "align": "center"} for value in headers]]
            for row in rows:
                normalized = (row + [""] * len(headers))[:len(headers)]
                cells.append([{"text": value, "align": "left", "valign": "middle"} for value in normalized])
            s["items"].append({"type": "table", "cells": cells}); s.pop("temp_table_rows", None); s["waiting"] = None
            send_message(chat_id, "✅ Tabel ditambahkan (border + striped + compact)."); main_menu(chat_id); return
        row = [x.strip() for x in next(csv.reader([text], skipinitialspace=True))]
        headers = s.get("temp_table_headers", [])
        if len(row) != len(headers): send_message(chat_id, f"Baris ini harus berisi {len(headers)} sel, dipisahkan dengan koma (,)."); return
        s.setdefault("temp_table_rows", []).append(row)
        send_message(chat_id, f"Baris ditambahkan ({len(s['temp_table_rows'])}). Kirim baris lagi atau /done.")
    elif waiting == "photo" and (m.get("photo") or m.get("video") or m.get("animation")):
        caption = m.get("caption", "")
        if caption:
            ok, err = validate_telegram_html(caption)
            if not ok: send_message(chat_id, html.escape("HTML tidak valid di caption: " + err + "\nKirim ulang media dengan caption yang benar atau /cancel.")); return
            
        if m.get("photo"): file_id = m["photo"][-1]["file_id"]; media_type = "photo"
        elif m.get("video"): file_id = m["video"]["file_id"]; media_type = "video"
        else: file_id = m["animation"]["file_id"]; media_type = "animation"
        media_item = {"type": media_type, "file_id": file_id, "caption": caption}
        if media_type in ("photo", "video"): media_item["spoiler"] = bool(s.get("temp_media_spoiler", False))
        s["items"].append(media_item); s["waiting"] = None; s.pop("temp_media_spoiler", None)
        media_names = {"photo": "Foto", "video": "Video", "animation": "GIF"}
        send_message(chat_id, f"✅ {media_names[media_type]} ditambahkan."); main_menu(chat_id)
    elif waiting == "audio" and m.get("audio"):
        a = m["audio"]; s["items"].append({"type": "audio", "file_id": a["file_id"], "title": a.get("title", "")}); s["waiting"] = None
        send_message(chat_id, "✅ Lagu ditambahkan."); main_menu(chat_id)
    else:
        send_message(chat_id, "Jenis kiriman tidak sesuai. Coba lagi, atau ketik /cancel untuk batal.")

def main():
    global offset, API, START_TIME, BOT_TOKEN, BOT_USERNAME
    BOT_TOKEN = BOT_TOKEN.strip()
    if not BOT_TOKEN:
        print("DecoBot V08.9 — setup pertama")
        try: BOT_TOKEN = input("Masukkan token bot dari BotFather: ").strip()
        except (EOFError, KeyboardInterrupt): print("Setup dibatalkan."); return
        if not BOT_TOKEN: print("Token kosong. Jalankan ulang dan masukkan token."); return
        API = f"https://api.telegram.org/bot{BOT_TOKEN}"
        try: check = requests.get(f"{API}/getMe", timeout=20).json()
        except Exception as e: print("Gagal terhubung ke Telegram:", e); return
        if not check.get("ok"): print("Token tidak valid. Periksa token BotFather lalu jalankan ulang."); return
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as _f: json.dump({"bot_token": BOT_TOKEN}, _f, ensure_ascii=False, indent=2)
            try: os.chmod(CONFIG_FILE, 0o600)
            except OSError: pass
            print("Token tersimpan. Setup berikutnya tidak perlu memasukkan token lagi.")
        except Exception as e: print("Token valid, tetapi gagal menyimpan konfigurasi:", e); return
    API = f"https://api.telegram.org/bot{BOT_TOKEN}"
    START_TIME = time.time()
    load_state()
    me = api("getMe")
    if not me.get("ok"): print("Token bot tidak valid atau koneksi gagal. Periksa BOT_TOKEN."); return
    
    BOT_USERNAME = me["result"]["username"]
    
    print(f"DecoBot V08.9 berjalan sebagai @{BOT_USERNAME}")
    print("Kirim /start ke bot Telegram.")

    while True:
        try:
            res = requests.get(f"{API}/getUpdates", params={"timeout": 25, "offset": offset}, timeout=35).json()
            if not res.get("ok"): print("getUpdates error:", res.get("description")); time.sleep(3); continue
            for update in res.get("result", []):
                offset = update["update_id"] + 1
                if update.get("callback_query"): handle_callback(update["callback_query"])
                elif update.get("message"): handle_message(update["message"])
                elif update.get("channel_post"): handle_message(update["channel_post"])
                save_state()
        except KeyboardInterrupt: print("DecoBot dihentikan."); break
        except Exception as e: print("Loop error:", e); time.sleep(3)

if __name__ == "__main__":
    main()#00C8FF