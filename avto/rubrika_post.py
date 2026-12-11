"""Rubrika posti: rubrikalar/YYYY-MM-DD-<brend>.md faylidan matn olib, CTA qo'shib kanalga yuboradi.

Fayl formati: 1-qator ixtiyoriy "rasm: shablon/xxx.png"; qolgani post matni (Telegram HTML: <b>, <i>).
Fayl bo'lmasa, o'sha kuni rubrika posti chiqmaydi.
"""
import sys
from datetime import datetime, timedelta, timezone

from umumiy import ILDIZ, brend_tekshir, cta, holat_oqi, holat_yoz, log, secret, sozlamalar, tg

TOSHKENT = timezone(timedelta(hours=5))


def main():
    sinov = "--sinov" in sys.argv
    s = sozlamalar()
    bugun = datetime.now(TOSHKENT).strftime("%Y-%m-%d")
    holat = holat_oqi("rubrika", {})
    for kod, brend in s["brendlar"].items():
        f = ILDIZ / "rubrikalar" / f"{bugun}-{kod}.md"
        if not f.exists() or (holat.get(kod) == bugun and not sinov):
            continue
        qatorlar = f.read_text(encoding="utf-8").strip().splitlines()
        rasm = None
        if qatorlar and qatorlar[0].lower().startswith("rasm:"):
            rasm = ILDIZ / qatorlar.pop(0).split(":", 1)[1].strip()
        matn = "\n".join(qatorlar).strip() + "\n\n" + cta(brend)
        if not brend_tekshir(matn, brend):
            log(f"{kod}: rubrika matnida boshqa brend izi bor, yuborilmadi")
            continue
        if sinov:
            print(f"--- {kod} ({rasm})\n{matn}\n")
            continue
        token = secret(brend["bot_secret"])
        if not token:
            continue
        if rasm and rasm.exists() and len(matn) <= 1024:
            with open(rasm, "rb") as fh:
                ok = tg(token, "sendPhoto", {"chat_id": brend["kanal"], "caption": matn, "parse_mode": "HTML"}, {"photo": fh})
        else:
            ok = tg(token, "sendMessage", {"chat_id": brend["kanal"], "text": matn, "parse_mode": "HTML",
                                           "disable_web_page_preview": "true"})
        if ok:
            holat[kod] = bugun
        log(f"{kod}: rubrika {'yuborildi' if ok else 'YUBORILMADI'}")
    if not sinov:
        holat_yoz("rubrika", holat)


if __name__ == "__main__":
    main()
