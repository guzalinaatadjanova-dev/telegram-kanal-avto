"""Har kuni narx bazasidan post: rasm-kartochka + matn + CTA, ikkala kanalga (har biri o'z kontaktlari bilan).

Narxlar FAQAT bazadan olinadi. Bazada yo'q yoki mavjud bo'lmagan tovar chiqmaydi.
Ishlatish: python avto/narx_post.py [--sinov]  (--sinov: Telegramga yubormaydi, rasm/matnni chiqish/ ga yozadi)
"""
import base64
import os
import html as h
import re
import sys
from datetime import datetime, timedelta, timezone

import requests

from umumiy import ILDIZ, brend_tekshir, cta, holat_oqi, holat_yoz, log, secret, som, sozlamalar, tg

TOSHKENT = timezone(timedelta(hours=5))
MIN_NARX = 500_000  # g'ilof, oyna kabi aksessuarlar telefon ro'yxatiga tushmasin


def baza_get(url, kalit, params, urinish=4):
    """Narx bazasiga so'rov; tarmoq/SSL uzilishida qayta urinadi."""
    import time
    for i in range(urinish):
        try:
            return requests.get(url, headers={"Authorization": f"Bearer {kalit}"}, params=params, timeout=60)
        except requests.RequestException as e:
            log(f"Narx bazasi ulanmadi ({type(e).__name__}), {i + 1}-urinish")
            time.sleep(10 * (i + 1))
    raise RuntimeError("Narx bazasiga ulanib bo'lmadi")


def katalog(cfg, kalit):
    tovarlar, offset = [], 0
    while True:
        r = baza_get(cfg["baza_url"], kalit, {"kompaniya": cfg["kompaniya"], "mavjud": "true", "limit": 200, "offset": offset})
        j = r.json()
        if "tovarlar" not in j:
            raise RuntimeError(f"Narx bazasi javobi: {str(j)[:200]}")
        tovarlar += j["tovarlar"]
        offset += len(j["tovarlar"])
        if not j["tovarlar"] or offset >= j.get("soni", 0):
            return tovarlar


def model_nomi(nom):
    nom = re.sub(r"\s*\(.*?\)", "", nom)  # "(B/U, batareya 90%)" kabi izohlar
    nom = nom.split(",")[0].strip()       # ", qizil" kabi rang
    return re.sub(r"^Apple\s+(?=iPhone|iPad|MacBook)", "", nom)


def tanla(tovarlar, kun):
    kat = "B/U" if kun.get("bu") else "Smartfon"
    brendlar = [b.lower() for b in kun.get("brendlar", [])]
    guruh = {}
    for t in tovarlar:
        if not t.get("mavjud") or (t.get("filialda") or 0) <= 0 or not t.get("narx"):
            continue
        if kat not in (t.get("kategoriya") or "") or not t.get("brend") or t["narx"] < MIN_NARX:
            continue
        if t.get("faqatNaqd") or t.get("mega"):
            continue  # aksiya shartlari alohida tushuntirilishi kerak, avto postga qo'shilmaydi
        matn = f"{t['brend']} {t['nom']}".lower()
        if brendlar and not any(b in matn for b in brendlar):
            continue
        m = model_nomi(t["nom"])
        if m not in guruh or t["narx"] < guruh[m]["narx"]:
            guruh[m] = {"model": m, "narx": t["narx"], "brend": t["brend"]}
    royxat = list(guruh.values())
    if kun.get("arzonlari"):
        return sorted(royxat, key=lambda x: x["narx"])
    royxat.sort(key=lambda x: -x["narx"])
    if len(brendlar) > 1:  # aralash kun: har brenddan navbatma-navbat
        qatorlar = {b: [x for x in royxat if b in f"{x['brend']} {x['model']}".lower()] for b in brendlar}
        aralash = []
        while any(qatorlar.values()):
            for b in brendlar:
                if qatorlar[b]:
                    x = qatorlar[b].pop(0)
                    if x not in aralash:
                        aralash.append(x)
        return aralash
    return royxat


def tanla_texnika(tovarlar, kun, kutilgan):
    """Texnika: kategoriya bo'yicha, har brenddan bittadan, arzonidan qimmatiga. Naqd narx + 12 oylik to'lov."""
    kats = [k.lower() for k in kun["kategoriyalar"]]
    tanlov, brendlar = [], set()
    for t in sorted(tovarlar, key=lambda x: x.get("narx") or 0):
        if t.get("kompaniya") != kutilgan:
            raise RuntimeError(f"Baza boshqa kompaniya tovarini qaytardi: {t.get('kompaniya')} (kalit texnikaga ruxsat bermayapti)")
        if not t.get("mavjud") or (t.get("filialda") or 0) <= 0 or not t.get("narx") or t.get("mega") or t.get("faqatNaqd"):
            continue
        if not any((t.get("kategoriya") or "").lower().startswith(k) for k in kats):
            continue
        b = (t.get("brend") or "").lower()
        if b in brendlar:
            continue
        brendlar.add(b)
        oy12 = (t.get("bolibTolash") or {}).get("oy12")
        nom = re.sub(r"^(" + "|".join(re.escape(k) for k in kun["kategoriyalar"] + [t.get("kategoriya") or "-"]) + r")\w*\s+",
                     "", t["nom"], flags=re.I)
        tanlov.append({"model": nom, "narx": t["narx"], "brend": t.get("brend"), "oy12": oy12,
                       "izoh": f"12 oyga {som(oy12)}dan" if oy12 else ""})
    return tanlov


def data_uri(yol):
    p = ILDIZ / yol
    tur = "image/png" if p.suffix == ".png" else "image/jpeg"
    return f"data:{tur};base64," + base64.b64encode(p.read_bytes()).decode()


def html_kartochka(kod, brend, sarlavha, modellar, sana, pastki="muddatli to'lov mavjud"):
    r = brend["rang"]
    if kod == "arja":  # rasmiy brendbuk: Arja Horizon gradienti, oq logo
        fon = "linear-gradient(165deg,#0A0A0A 0%,#0F1F33 35%,#4A86C5 65%,#C5E3FE 100%)"
        logo = f'<img src="{data_uri(brend["logo"])}" style="height:72px;align-self:flex-start">'
        narx_rang = "#FFFFFF"
    else:
        fon = f"linear-gradient(165deg,{r['fon']} 0%,{r['fon2']} 75%,#5a1416 100%)"
        logo = (f'<div style="display:flex;align-items:center;gap:20px"><img src="{data_uri(brend["logo"])}" '
                f'style="height:88px;border-radius:20px"><b style="font-size:42px;letter-spacing:3px">TEXNOBOZOR</b></div>')
        narx_rang = r["urgu"]
    def qator(m):
        if m.get("eski"):  # Mega: eski narx chizilgan + chegirma foizi (bazadan)
            return (f'<div class="q"><span class="m">{h.escape(m["model"])}</span><span class="n">'
                    f'<small class="e"><s>{som(m["eski"])}</s> <b class="f">-{m["foiz"]}%</b></small>{som(m["narx"])}</span></div>')
        return (f'<div class="q"><span class="m">{h.escape(m["model"])}</span>'
                f'<span class="n">{som(m["narx"])}' + (f'<small class="b">{m["izoh"]}</small>' if m.get("izoh") else '<small> dan</small>')
                + '</span></div>')
    qatorlar = "".join(qator(m) for m in modellar)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;800&display=swap" rel="stylesheet">
<style>
*{{margin:0;box-sizing:border-box}}
body{{width:1080px;height:1350px;background:{fon};color:#fff;font-family:'Plus Jakarta Sans',sans-serif;padding:80px 72px;display:flex;flex-direction:column}}
h1{{font-size:68px;line-height:1.08;font-weight:800;margin:64px 0 14px}}
.sana{{font-size:30px;opacity:.75;margin-bottom:44px}}
.q{{display:flex;justify-content:space-between;align-items:baseline;gap:24px;padding:24px 30px;margin-bottom:14px;border-radius:22px;background:rgba(255,255,255,.09)}}
.m{{font-size:34px;font-weight:600}}
.n{{font-size:36px;font-weight:800;white-space:nowrap;color:{narx_rang}}}
.n small{{font-size:24px;font-weight:400}}
.n .b{{display:block;text-align:right;font-size:26px;color:#fff;opacity:.85;margin-top:6px}}
.n .e{{display:block;text-align:right;font-size:26px;color:#fff;opacity:.85;margin-bottom:4px}}
.n .f{{background:#E53935;color:#fff;border-radius:10px;padding:2px 10px;font-size:24px}}
.pas{{margin-top:auto;font-size:36px;font-weight:800;background:rgba(10,10,10,.6);padding:26px 30px;border-radius:22px}}
</style></head><body>
{logo}
<h1>{h.escape(sarlavha)}</h1><div class="sana">{sana} holatiga · {h.escape(pastki)}</div>
{qatorlar}
<div class="pas">📞 {brend['telefon']}</div>
</body></html>"""


def rasm_yarat(html, chiqish):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": os.environ["CHROME_YOLI"]} if os.environ.get("CHROME_YOLI") else {}))
        s = b.new_page(viewport={"width": 1080, "height": 1350})
        s.set_content(html, wait_until="networkidle")
        s.screenshot(path=str(chiqish))
        b.close()


def main_texnika(sinov):
    s = sozlamalar()
    cfg = s["texnika_post"]
    brend = s["brendlar"]["texnobozor"]  # faqat Texnobozor kanali
    bugun = datetime.now(TOSHKENT)
    kun = cfg["hafta_kunlari"][str(bugun.weekday())]
    holat = holat_oqi("narx", {})
    if holat.get("oxirgi_texnika") == bugun.strftime("%Y-%m-%d") and not sinov:
        log("Bugun texnika posti allaqachon chiqqan")
        return
    tovarlar = katalog(cfg, secret("NARX_KALIT"))
    import collections
    log("Texnika kategoriyalari:", dict(collections.Counter(t.get("kategoriya") for t in tovarlar).most_common(40)))
    modellar = tanla_texnika(tovarlar, kun, cfg["kutilgan_kompaniya"])[: cfg["modellar_soni"]]
    if len(modellar) < 3:
        log(f"Bugungi texnika ro'yxati uchun tovar yetarli emas ({len(modellar)})")
        return
    sana = bugun.strftime("%d.%m.%Y")
    matn = (f"<b>{h.escape(kun['sarlavha'])}</b> ({sana})\n\n"
            + "\n".join(f"▪️ {h.escape(m['model'])} — {som(m['narx'])}" + (f"\n     12 oyga {som(m['oy12'])}dan" if m["oy12"] else "")
                        for m in modellar)
            + "\n\nNarxlar kun davomida o'zgarishi mumkin. 6 va 12 oyga muddatli to'lov mavjud.\n\n" + h.escape(cta(brend), quote=False))
    if not brend_tekshir(matn, brend):
        log("texnika: matnda boshqa brend izi bor, yuborilmadi")
        return
    papka = ILDIZ / "chiqish"
    papka.mkdir(exist_ok=True)
    rasm = papka / "texnika.png"
    rasm_yarat(html_kartochka("texnobozor", brend, kun["sarlavha"], modellar, sana), rasm)
    if sinov:
        print(f"--- texnika: {rasm}\n{matn}\n")
        return
    with open(rasm, "rb") as f:
        ok = tg(secret(brend["bot_secret"]), "sendPhoto", {"chat_id": brend["kanal"], "caption": matn[:1024], "parse_mode": "HTML"}, {"photo": f})
    log(f"texnika posti {'yuborildi' if ok else 'YUBORILMADI'}")
    if ok:
        holat["oxirgi_texnika"] = bugun.strftime("%Y-%m-%d")
        holat_yoz("narx", holat)


def main():
    sinov = "--sinov" in sys.argv
    if "--texnika" in sys.argv:
        return main_texnika(sinov)
    s = sozlamalar()
    cfg = s["narx_post"]
    bugun = datetime.now(TOSHKENT)
    kun = cfg["hafta_kunlari"][str(bugun.weekday())]
    holat = holat_oqi("narx", {})
    if holat.get("oxirgi") == bugun.strftime("%Y-%m-%d") and not sinov:
        log("Bugun narx posti allaqachon chiqqan")
        return
    modellar = tanla(katalog(cfg, secret("NARX_KALIT")), kun)[: cfg["modellar_soni"]]
    if len(modellar) < 3:
        log(f"Bugungi ro'yxat uchun bazada yetarli tovar yo'q ({len(modellar)}), post chiqmaydi")
        return
    sana = bugun.strftime("%d.%m.%Y")
    papka = ILDIZ / "chiqish"
    papka.mkdir(exist_ok=True)
    for kod, brend in s["brendlar"].items():
        matn = (f"<b>{h.escape(kun['sarlavha'])}</b> ({sana})\n\n"
                + "\n".join(f"▪️ {h.escape(m['model'])} — {som(m['narx'])} dan" for m in modellar)
                + "\n\nNarxlar kun davomida o'zgarishi mumkin. Muddatli to'lov mavjud.\n\n" + h.escape(cta(brend), quote=False))
        if not brend_tekshir(matn, brend):
            log(f"{kod}: matnda boshqa brend izi bor, yuborilmadi")
            continue
        rasm = papka / f"narx_{kod}.png"
        rasm_yarat(html_kartochka(kod, brend, kun["sarlavha"], modellar, sana), rasm)
        if sinov:
            print(f"--- {kod}: {rasm}\n{matn}\n")
            continue
        token = secret(brend["bot_secret"])
        if not token:
            continue
        with open(rasm, "rb") as f:
            natija = tg(token, "sendPhoto", {"chat_id": brend["kanal"], "caption": matn, "parse_mode": "HTML"},
                        {"photo": f})
        log(f"{kod}: narx posti {'yuborildi' if natija else 'YUBORILMADI'}")
    if not sinov:
        holat["oxirgi"] = bugun.strftime("%Y-%m-%d")
        holat_yoz("narx", holat)


if __name__ == "__main__":
    main()
