"""Aksiya posti (har kuni 18:00): narx bazasidagi amaldagi aksiyalar.

- Mega chegirma faol bo'lsa: bazadagi Mega tovarlari ro'yxati (rasm-kartochka + matn), "faqat naqd" belgisi bilan. Har kuni.
- Alif Juma faol bo'lsa: e'lon (sanalar bazadan). Faqat boshlangan va oxirgi kuni.
Foiz yoki shartlarni o'zimizdan yozmaymiz: aniq hisob operatorda / do'konda.
"""
import html as h
import sys
from datetime import datetime

import requests

from narx_post import TOSHKENT, html_kartochka, katalog, model_nomi, rasm_yarat
from umumiy import ILDIZ, brend_tekshir, cta, holat_oqi, holat_yoz, log, secret, som, sozlamalar, tg


def aksiyalar(cfg, kalit):
    url = cfg["baza_url"].rsplit("/", 1)[0] + "/aksiyalar"
    j = requests.get(url, headers={"Authorization": f"Bearer {kalit}"}, params={"kompaniya": cfg["kompaniya"]}, timeout=60).json()
    if "xato" in j:
        raise RuntimeError(f"Aksiyalar: {j['xato']}")
    return j


def sana_uz(iso):
    return datetime.fromisoformat(iso).strftime("%d.%m")


def main():
    sinov = "--sinov" in sys.argv
    s = sozlamalar()
    cfg = s["narx_post"]
    kalit = secret("NARX_KALIT")
    bugun = datetime.now(TOSHKENT).strftime("%Y-%m-%d")
    holat = holat_oqi("aksiya", {})
    a = aksiyalar(cfg, kalit)
    postlar = []  # (kalit, sarlavha, modellar|None, matn)

    mega = a.get("mega") or {}
    if mega.get("holat") == "faol":
        guruh = {}
        for t in katalog(cfg, kalit):
            if t.get("mega") and t.get("mavjud") and (t.get("filialda") or 0) > 0 and t.get("narx"):
                m = model_nomi(t["nom"])
                if m not in guruh or t["narx"] < guruh[m]["narx"]:
                    guruh[m] = {"model": m, "narx": t["narx"]}
        modellar = sorted(guruh.values(), key=lambda x: x["narx"])[:8]
        if modellar:
            gacha = f" {sana_uz(mega['gacha'])} gacha" if mega.get("gacha") else ""
            matn = (f"🔥 <b>MEGA CHEGIRMA</b>{gacha}\n\n"
                    + "\n".join(f"▪️ {h.escape(m['model'])} — {som(m['narx'])}" for m in modellar)
                    + "\n\n💵 Mega narxlar faqat naqd to'lovda amal qiladi. Soni cheklangan.")
            postlar.append(("mega", "MEGA CHEGIRMA", modellar, matn))

    alif = a.get("alifJuma") or {}
    if alif.get("holat") == "faol" and bugun in (alif.get("boshi"), alif.get("oxiri")):
        oxirgi = bugun == alif.get("oxiri")
        matn = (f"💳 <b>{h.escape(alif.get('nom', 'Alif Juma'))}</b>: {sana_uz(alif['boshi'])}–{sana_uz(alif['oxiri'])}\n\n"
                + ("⏰ Bugun oxirgi kun!\n\n" if oxirgi else "")
                + f"{h.escape(alif.get('hamkor', 'Alif'))} orqali muddatli to'lovda maxsus shartlar. "
                  "Oylik to'lovni mutaxassislarimiz do'konda hisoblab berishadi.")
        postlar.append(("alif", None, None, matn))

    if not postlar:
        log("Bugun faol aksiya yo'q")
        return
    papka = ILDIZ / "chiqish"
    papka.mkdir(exist_ok=True)
    for kod, brend in s["brendlar"].items():
        token = secret(brend["bot_secret"], majburiy=not sinov)
        for pk, sarlavha, modellar, matn in postlar:
            hk = f"{kod}:{pk}"
            if holat.get(hk) == bugun and not sinov:
                continue
            toliq = matn + "\n\n" + h.escape(cta(brend, "qongiroq"), quote=False)
            if not brend_tekshir(toliq, brend):
                log(f"{kod}: {pk} matnida boshqa brend izi bor, yuborilmadi")
                continue
            if sinov:
                print(f"--- {kod}/{pk}\n{toliq}\n")
                continue
            if not token:
                continue
            if modellar:
                rasm = papka / f"aksiya_{kod}_{pk}.png"
                rasm_yarat(html_kartochka(kod, brend, sarlavha, modellar, datetime.now(TOSHKENT).strftime("%d.%m.%Y")), rasm)
                with open(rasm, "rb") as f:
                    ok = tg(token, "sendPhoto", {"chat_id": brend["kanal"], "caption": toliq[:1024], "parse_mode": "HTML"}, {"photo": f})
            else:
                ok = tg(token, "sendMessage", {"chat_id": brend["kanal"], "text": toliq, "parse_mode": "HTML"})
            if ok:
                holat[hk] = bugun
            log(f"{kod}: {pk} {'yuborildi' if ok else 'YUBORILMADI'}")
    if not sinov:
        holat_yoz("aksiya", holat)


if __name__ == "__main__":
    main()
