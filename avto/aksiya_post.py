"""Aksiya posti (har kuni 18:00): narx bazasidagi amaldagi aksiyalar, har brendga O'Z kompaniyasidan (arja / texnika).

- Mega chegirma faol bo'lsa: bazadagi Mega tovarlari ro'yxati (rasm-kartochka + matn), "faqat naqd" belgisi bilan. Har kuni.
- Alif Juma faol bo'lsa: e'lon (sanalar bazadan). Faqat boshlangan va oxirgi kuni.
Foiz yoki shartlarni o'zimizdan yozmaymiz: aniq hisob operatorda / do'konda.
"""
import html as h
import re
import sys
from datetime import datetime

import requests

from narx_post import TOSHKENT, baza_get, html_kartochka, katalog, model_nomi, rasm_yarat
from umumiy import ILDIZ, brend_tekshir, cta, holat_oqi, holat_yoz, log, secret, som, sozlamalar, tg


def aksiyalar(cfg, kalit):
    url = cfg["baza_url"].rsplit("/", 1)[0] + "/aksiyalar"
    j = baza_get(url, kalit, {"kompaniya": cfg["kompaniya"]}).json()
    if "xato" in j:
        raise RuntimeError(f"Aksiyalar: {j['xato']}")
    return j


def sana_uz(iso):
    return datetime.fromisoformat(iso).strftime("%d.%m")


BREND_BAZA = {"arja": "narx_post", "texnobozor": "texnika_post"}  # har brend FAQAT o'z kompaniyasi ma'lumoti


def nom_toza(t):
    """Mega ro'yxati aralash kategoriyali: to'liq nom (kategoriya bilan) qoladi, telefonlarda izohlar olinadi."""
    nom = re.sub(r"\s+", " ", t.get("nom") or "").strip()
    return model_nomi(nom) if (t.get("kategoriya") or "").lower().startswith(("smartfon", "b/u")) else nom


def mega_tanla(mega, tovarlar, kun_kats, oldingi, soni):
    """Mega ro'yxati (aksiyalar) x katalog (mavjud, filialda>0). Bugungi kategoriya avval, har brenddan bittadan,
    eng katta chegirmadan; oxirgi kunlarda chiqqanlar takrorlanmaydi. Narx/foiz faqat bazadan."""
    kat = {t["id"]: t for t in tovarlar if t.get("id")}
    nomzod = []
    for m in mega.get("tovarlar") or []:
        t = kat.get(m.get("id"))
        if not t or not t.get("mavjud") or (t.get("filialda") or 0) <= 0 or not m.get("yangi") or not m.get("eski"):
            continue
        nomzod.append({"id": m["id"], "model": nom_toza(t), "narx": m["yangi"], "eski": m["eski"], "foiz": m.get("foiz") or 0,
                       "brend": (t.get("brend") or "").lower(), "kat": (t.get("kategoriya") or "").lower()})
    if not mega.get("tovarlar"):  # eski format: katalogdagi mega belgisi
        for t in tovarlar:
            if t.get("mega") and t.get("mavjud") and (t.get("filialda") or 0) > 0 and t.get("narx"):
                nomzod.append({"id": t.get("id"), "model": nom_toza(t), "narx": t["narx"], "brend": (t.get("brend") or "").lower(),
                               "kat": (t.get("kategoriya") or "").lower(), "foiz": 0})
    yangi = [n for n in nomzod if n["id"] not in oldingi] or nomzod
    kats = [k.lower() for k in kun_kats]
    tartib = lambda n: (bool(re.search("[А-Яа-яЁё]", n["model"])), -n["foiz"])  # lotin nomlar avval
    bugungi = sorted([n for n in yangi if any(n["kat"].startswith(k) for k in kats)], key=tartib)
    qolgan = sorted([n for n in yangi if n not in bugungi], key=tartib)
    tanlov, brendlar = [], set()
    for n in bugungi + qolgan:
        sozlar = set(re.findall(r"\w+", n["model"].lower()))
        if n["brend"] in brendlar or brendlar & sozlar:
            continue
        brendlar.add(n["brend"] or next(iter(sozlar), ""))
        tanlov.append(n)
        if len(tanlov) == soni:
            break
    return tanlov


def main():
    sinov = "--sinov" in sys.argv
    s = sozlamalar()
    kalit = secret("NARX_KALIT")
    hozir = datetime.now(TOSHKENT)
    bugun = hozir.strftime("%Y-%m-%d")
    holat = holat_oqi("aksiya", {})
    papka = ILDIZ / "chiqish"
    papka.mkdir(exist_ok=True)
    for kod, brend in s["brendlar"].items():
        cfg = s[BREND_BAZA[kod]]
        a = aksiyalar(cfg, kalit)
        postlar = []  # (kalit, sarlavha, modellar|None, matn)
        pastki = "faqat naqd to'lovda"

        mega = a.get("mega") or {}
        if mega.get("holat") == "faol":
            tovarlar = katalog(cfg, kalit)
            if cfg.get("kutilgan_kompaniya") and any(t.get("kompaniya") != cfg["kutilgan_kompaniya"] for t in tovarlar):
                raise RuntimeError(f"{kod}: baza boshqa kompaniya tovarini qaytardi")
            kun = (cfg.get("hafta_kunlari") or {}).get(str(hozir.weekday())) or {}
            oldingi = set(holat.get(f"{kod}:mega_idlar", []))
            modellar = mega_tanla(mega, tovarlar, kun.get("kategoriyalar", []), oldingi, cfg.get("modellar_soni", 5))
            if len(modellar) >= 3:
                gacha = f" {sana_uz(mega['gacha'])} gacha" if mega.get("gacha") else ""
                qatorlar = []
                for m in modellar:
                    if m.get("eski"):
                        qatorlar.append(f"▪️ {h.escape(m['model'])}\n     <s>{som(m['eski'])}</s> → <b>{som(m['narx'])}</b> (-{m['foiz']}%)")
                    else:
                        qatorlar.append(f"▪️ {h.escape(m['model'])} — {som(m['narx'])}")
                matn = (f"🔥 <b>MEGA CHEGIRMA</b>{gacha}\n\n" + "\n".join(qatorlar)
                        + "\n\n💵 Mega narxlar faqat naqd to'lovda amal qiladi. Soni cheklangan.")
                postlar.append(("mega", "MEGA CHEGIRMA", modellar, matn))
                pastki = (f"{gacha.strip()} · " if gacha else "") + "faqat naqd to'lovda"
            else:
                log(f"{kod}: Mega faol, lekin mavjud tovar yetarli emas ({len(modellar)})")

        alif = a.get("alifJuma") or {}
        if alif.get("holat") == "faol" and bugun in (alif.get("boshi"), alif.get("oxiri")):
            oxirgi = bugun == alif.get("oxiri")
            matn = (f"💳 <b>{h.escape(alif.get('nom', 'Alif Juma'))}</b>: {sana_uz(alif['boshi'])}–{sana_uz(alif['oxiri'])}\n\n"
                    + ("⏰ Bugun oxirgi kun!\n\n" if oxirgi else "")
                    + f"{h.escape(alif.get('hamkor', 'Alif'))} orqali muddatli to'lovda maxsus shartlar. "
                      "Oylik to'lovni mutaxassislarimiz do'konda hisoblab berishadi.")
            postlar.append(("alif", None, None, matn))

        if not postlar:
            log(f"{kod}: bugun faol aksiya yo'q")
            continue
        token = secret(brend["bot_secret"], majburiy=not sinov)
        for pk, sarlavha, modellar, matn in postlar:
            hk = f"{kod}:{pk}"
            if holat.get(hk) == bugun and not sinov:
                continue
            toliq = matn + "\n\n" + h.escape(cta(brend, "qongiroq"), quote=False)
            if not brend_tekshir(toliq, brend):
                log(f"{kod}: {pk} matnida boshqa brend izi bor, yuborilmadi")
                continue
            rasm = None
            if modellar:
                rasm = papka / f"aksiya_{kod}_{pk}.png"
                rasm_yarat(html_kartochka(kod, brend, sarlavha, modellar, hozir.strftime("%d.%m.%Y"),
                                          pastki=pastki), rasm)
            if sinov:
                print(f"--- {kod}/{pk} {rasm or ''}\n{toliq}\n")
                continue
            if not token:
                continue
            if rasm:
                with open(rasm, "rb") as f:
                    ok = tg(token, "sendPhoto", {"chat_id": brend["kanal"], "caption": toliq[:1024], "parse_mode": "HTML"}, {"photo": f})
            else:
                ok = tg(token, "sendMessage", {"chat_id": brend["kanal"], "text": toliq, "parse_mode": "HTML"})
            if ok:
                holat[hk] = bugun
                if modellar:
                    holat[f"{kod}:mega_idlar"] = ([m["id"] for m in modellar] + holat.get(f"{kod}:mega_idlar", []))[:40]
            log(f"{kod}: {pk} {'yuborildi' if ok else 'YUBORILMADI'}")
    if not sinov:
        holat_yoz("aksiya", holat)


if __name__ == "__main__":
    main()
