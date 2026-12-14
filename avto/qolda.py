"""Mini App'da tanlangan bitta Instagram kontentini kanalga (yoki tasdiqqa) yuborish.

Env: BREND, AKKAUNT, MEDIA_ID, TUR (post|storis), TASDIQSIZ (1 = to'g'ridan-to'g'ri kanalga).
"""
import os
import tempfile

from ig_sync import MEDIA_FIELDS, ig_get, yubor_post, yubor_storis
from umumiy import log, secret, sozlamalar


def main():
    s = sozlamalar()
    brend = s["brendlar"][os.environ["BREND"]]
    akk = next(a for a in brend["akkauntlar"] if a["nom"] == os.environ["AKKAUNT"])  # boshqa brend akkaunti bo'lsa xato
    token = secret(akk["token_secret"])
    bot = secret(brend["bot_secret"])
    tur = os.environ["TUR"]
    fields = MEDIA_FIELDS if tur == "post" else "id,media_type,media_url,timestamp"
    m = ig_get(token, os.environ["MEDIA_ID"], fields=fields)
    with tempfile.TemporaryDirectory() as papka:
        ok = yubor_post(bot, brend["kanal"], brend, m, papka) if tur == "post" else yubor_storis(bot, brend["kanal"], m, papka)
    log(f"{akk['nom']} {tur} {m['id']}: {'yuborildi' if ok else 'YUBORILMADI'}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
