"""Deploydan keyin: webhook va bot menyu tugmasini o'rnatish (GitHub Actions ichida ishlaydi)."""
import hashlib
import json
import os
import sys
import urllib.request

URL = sys.argv[1].rstrip("/")
ADMIN = 1743789419


def tg(token, metod, data):
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{metod}", data=json.dumps(data).encode(),
                                 headers={"content-type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))


for kod, sec, nom in (("arja", "TG_BOT_ARJA", "Arja"), ("tb", "TG_BOT_TB", "Texnobozor")):
    token = os.environ.get(sec)
    if not token:
        continue
    sirr = hashlib.sha256(f"webhook:{token}".encode()).hexdigest()[:48]
    print(nom, "webhook:", tg(token, "setWebhook", {"url": f"{URL}/tg/{kod}", "secret_token": sirr,
                                                  "allowed_updates": ["message", "callback_query"]}).get("ok"))
    print(nom, "menyu:", tg(token, "setChatMenuButton", {"chat_id": ADMIN, "menu_button": {
        "type": "web_app", "text": "📲 Kontent", "web_app": {"url": f"{URL}/app?b={kod}"}}}).get("ok"))
