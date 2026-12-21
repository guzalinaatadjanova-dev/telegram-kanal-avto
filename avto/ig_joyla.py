"""Botga tashlangan videoni Instagram'ga reels qilib joylash (Content Publishing API).

Env: BREND, AKKAUNT, FILE_ID, IZOH, XABAR_ID. Video Instagram'ga Worker orqali beriladi (bot token tashqariga chiqmaydi).
Token'da instagram_business_content_publish ruxsati bo'lishi kerak.
"""
import hashlib
import os
import time
from urllib.parse import urlencode

import requests

from umumiy import _tg, log, secret, sozlamalar

GRAPH = "https://graph.instagram.com/v23.0"


def ig(metod, yol, token, **p):
    p["access_token"] = token
    r = (requests.post if metod == "post" else requests.get)(f"{GRAPH}/{yol}", data=p if metod == "post" else None,
                                                            params=None if metod == "post" else p, timeout=60)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"].get("error_user_msg") or j["error"].get("message"))
    return j


def main():
    s = sozlamalar()
    kod = os.environ["BREND"]
    brend = s["brendlar"][kod]
    akk = next(a for a in brend["akkauntlar"] if a["nom"] == os.environ["AKKAUNT"])  # boshqa brend bo'lsa to'xtaydi
    bot = secret(brend["bot_secret"])
    admin = os.environ.get("CHAT_ID") or s["tasdiq"]["admin_id"]
    xabar = os.environ.get("XABAR_ID")

    def holat(matn):
        log(matn)
        if xabar:
            _tg(bot, "editMessageText", {"chat_id": admin, "message_id": xabar, "text": matn, "disable_web_page_preview": "true"})
        else:
            _tg(bot, "sendMessage", {"chat_id": admin, "text": matn})

    try:
        token = secret(akk["token_secret"])
        if not token:
            raise RuntimeError(f"{akk['nom']} uchun Instagram token qo'shilmagan")
        f = _tg(bot, "getFile", {"file_id": os.environ["FILE_ID"]})
        if not f:
            raise RuntimeError("Telegram faylni bermadi (20 MB dan katta bo'lishi mumkin)")
        fp = f["file_path"]
        imzo = hashlib.sha256(f"video:{bot}:{fp}".encode()).hexdigest()[:40]
        url = f"{s['worker_url']}/v?" + urlencode({"b": "arja" if kod == "arja" else "tb", "f": fp, "s": imzo})
        uid = ig("get", "me", token, fields="user_id")["user_id"]
        kont = ig("post", f"{uid}/media", token, media_type="REELS", video_url=url,
                  caption=os.environ.get("IZOH", ""), share_to_feed="true")["id"]
        holat(f"⏳ {akk['nom']}: Instagram videoni qayta ishlayapti…")
        for _ in range(60):  # 10 daqiqagacha
            st = ig("get", kont, token, fields="status_code,status")
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Instagram videoni qabul qilmadi: {st.get('status')}")
            time.sleep(10)
        else:
            raise RuntimeError("Instagram 10 daqiqada tayyorlay olmadi")
        mid = ig("post", f"{uid}/media_publish", token, creation_id=kont)["id"]
        link = ig("get", mid, token, fields="permalink").get("permalink", "")
        holat(f"✅ {akk['nom']} ga reels joylandi\n{link}")
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "permission" in msg.lower() or "(#10)" in msg or "(#200)" in msg:
            msg += "\n\nToken'da joylash ruxsati yo'q: instagram_business_content_publish kerak."
        holat(f"⚠️ {akk['nom']}: joylanmadi.\n{msg}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
