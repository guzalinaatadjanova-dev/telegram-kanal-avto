"""Deploydan keyin: webhook va bot menyu tugmasini o'rnatish (GitHub Actions ichida ishlaydi)."""
import hashlib
import json
import os
import re
import sys
import urllib.request

URL = sys.argv[1].rstrip("/")
_toml = open(os.path.join(os.path.dirname(__file__), "wrangler.toml")).read()
ADMINLAR = [int(x) for x in re.search(r'ADMIN_IDS\s*=\s*"([^"]*)"', _toml).group(1).split(",") if x.strip()]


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
    for admin in ADMINLAR:
        try:
            print(nom, admin, "menyu:", tg(token, "setChatMenuButton", {"chat_id": admin, "menu_button": {
                "type": "web_app", "text": "📲 Kontent", "web_app": {"url": f"{URL}/app?b={kod}"}}}).get("ok"))
        except Exception as e:  # admin hali botga kirmagan bo'lishi mumkin
            print(nom, admin, "menyu xato:", e)
