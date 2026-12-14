"""Admin tasdig'i: botga kelgan tugma bosishlarini o'qib, tasdiqlangan postlarni kanalga ko'chiradi.

- Admin botga "/start KOD" yozsa (KOD sozlamalar.json → tasdiq.kod), o'sha chat shu kanal uchun admin bo'ladi.
- "✅ Kanalga chiqarish" → copyMessages (rasm/video/dumaloq/albom o'zgarishsiz) kanalga.
- "❌ Bekor" → hech narsa chiqmaydi.
"""
import json
import time

from umumiy import _tg, holat_oqi, holat_yoz, log, secret, sozlamalar


def main():
    import os
    tugash = time.time() + 60 * float(os.environ.get("TINGLASH_DAQIQA") or 0)
    while True:
        bir_aylana(long=tugash > time.time())
        if time.time() >= tugash:
            break


def bir_aylana(long=False):
    s = sozlamalar()
    t = s.get("tasdiq", {})
    holat = holat_oqi("tasdiq", {"admin": {}, "kutmoqda": {}, "offset": {}})
    for kod, brend in s["brendlar"].items():
        bot = secret(brend["bot_secret"], majburiy=False)
        if not bot:
            continue
        kanal = brend["kanal"]
        wh = _tg(bot, "getWebhookInfo") or {}
        if wh.get("url"):
            log(f"{kanal}: tugmalarni Cloudflare webhook bajaradi, bu yerda o'qilmaydi")
            continue
        log(f"{kanal}: webhook={'BOR ' + wh.get('url','')[:30] if wh.get('url') else 'yoq'}, kutayotgan={wh.get('pending_update_count')}, oxirgi_xato={wh.get('last_error_message')}")
        if kanal not in holat["admin"]:
            me = _tg(bot, "getMe") or {}
            log(f"{kanal}: tasdiqlovchi hali yo'q. Botga yozing: @{me.get('username')} → /start {t.get('kod')}")
        yangilar = _tg(bot, "getUpdates", {"offset": holat["offset"].get(kod, 0), "timeout": 25 if long else 0,
                                           "allowed_updates": json.dumps(["message", "callback_query"])}) or []
        for u in yangilar:
            log(f"{kanal}: update {u['update_id']}: {[k for k in u if k != 'update_id']}")
            holat["offset"][kod] = u["update_id"] + 1
            msg = u.get("message") or {}
            if msg.get("chat", {}).get("type") == "private":
                log(f"{kanal}: shaxsiy xabar: {(msg.get('text') or '')[:40]!r}")
            if msg.get("chat", {}).get("type") == "private" and t.get("kod") in (msg.get("text") or "") \
                    and holat["admin"].get(kanal) in (None, msg["chat"]["id"]):  # admin bir marta belgilanadi
                holat["admin"][kanal] = msg["chat"]["id"]
                _tg(bot, "sendMessage", {"chat_id": msg["chat"]["id"],
                                         "text": f"✅ Siz {kanal} uchun tasdiqlovchisiz. Har bir post avval shu yerga keladi."})
                log(f"{kanal}: admin ro'yxatdan o'tdi")
                continue
            cb = u.get("callback_query")
            if not cb:
                continue
            chat = cb["message"]["chat"]["id"]
            if chat != holat["admin"].get(kanal):
                _tg(bot, "answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Ruxsat yo'q"})
                continue
            amal, kalit = cb["data"].split(":")[:2]
            k = holat["kutmoqda"].pop(f"{kanal}|{kalit}", None)
            if not k:
                _tg(bot, "answerCallbackQuery", {"callback_query_id": cb["id"], "text": "Bu post allaqachon ko'rib chiqilgan yoki eskirgan"})
                continue
            if amal == "ok":
                ok = _tg(bot, "copyMessages", {"chat_id": kanal, "from_chat_id": chat, "message_ids": json.dumps(k["ids"])})
                matn = f"✅ {kanal} kanaliga chiqdi" if ok else "⚠️ Kanalga chiqmadi, botning kanal huquqlarini tekshiring"
                if not ok:
                    holat["kutmoqda"][f"{kanal}|{kalit}"] = k
            else:
                matn = "❌ Bekor qilindi"
            _tg(bot, "answerCallbackQuery", {"callback_query_id": cb["id"], "text": matn})
            _tg(bot, "editMessageText", {"chat_id": chat, "message_id": cb["message"]["message_id"], "text": matn})
            log(f"{kanal}: {kalit} → {matn}")
    # eskirganlarni tozalash
    chegara = time.time() - t.get("kutish_soat", 48) * 3600
    holat["kutmoqda"] = {k: v for k, v in holat["kutmoqda"].items() if v["vaqt"] > chegara}
    holat_yoz("tasdiq", holat)


if __name__ == "__main__":
    main()
