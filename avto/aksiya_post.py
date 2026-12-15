"""Aksiya posti (har kuni 18:00): narx bazasidagi amaldagi aksiyalar, har brendga O'Z kompaniyasidan (arja / texnika).

- Mega chegirma faol bo'lsa: bazadagi Mega tovarlari ro'yxati (rasm-kartochka + matn), "faqat naqd" belgisi bilan. Har kuni.
- Alif Juma faol bo'lsa: e'lon (sanalar bazadan). Faqat boshlangan va oxirgi kuni.
Foiz yoki shartlarni o'zimizdan yozmaymiz: aniq hisob operatorda / do'konda.
"""
import html as h
import os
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
                       "brend": (t.get("brend") or "").lower(), "brend_nom": t.get("brend"), "kat": (t.get("kategoriya") or "").lower()})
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


BAZA_ASOS = "https://texnobozor-hr.tailcb8686.ts.net/smm"


_SAYT_RASM = None


def sayt_rasmlari():
    """Zaxira: SMM markazi sayti ro'yxatidagi rasm yo'llari (ochiq bo'lsa). id -> rasm."""
    global _SAYT_RASM
    if _SAYT_RASM is None:
        _SAYT_RASM = {}
        try:
            r = requests.get(BAZA_ASOS + "/api/royxat", timeout=60)
            if r.ok:
                for t in r.json().get("tovarlar", []):
                    u = t.get("rasm") or ((t.get("rasmlar") or [{}])[0] or {}).get("url")
                    if t.get("id") and u:
                        _SAYT_RASM[t["id"]] = u
            log(f"Sayt rasmlari: {r.status_code}, {len(_SAYT_RASM)} ta")
        except Exception as e:
            log(f"Sayt rasmlari olinmadi: {type(e).__name__}")
    return _SAYT_RASM


def rasm_url(t, mega, tid, cfg):
    """Tovarning haqiqiy rasmi (bazada bo'lsa): rasm / rasmlar[0].url, nisbiy yo'l SMM markazi asosiga ulanadi."""
    mi = next((x for x in mega.get("tovarlar") or [] if x.get("id") == tid), {})
    r = t.get("rasm") or mi.get("rasm") or ((t.get("rasmlar") or [{}])[0] or {}).get("url") or sayt_rasmlari().get(tid)
    if not r:
        return None
    return r if r.startswith("http") else BAZA_ASOS + ("" if r.startswith("/") else "/") + r


def rasm_data(url, kalit):
    import base64
    try:
        r = requests.get(url, headers={"Authorization": f"Bearer {kalit}"}, timeout=60)
        if r.ok and r.headers.get("content-type", "").startswith("image/"):
            return f"data:{r.headers['content-type'].split(';')[0]};base64," + base64.b64encode(r.content).decode()
        log(f"Rasm olinmadi: {r.status_code}")
    except requests.RequestException as e:
        log(f"Rasm olinmadi: {type(e).__name__}")
    return None


def mega_kartochka(kod, brend, m, gacha, kalit):
    """Bitta tovar: haqiqiy rasm (bo'lsa) + nom + eski/yangi narx + foiz. Narx va foiz faqat bazadan."""
    from narx_post import data_uri
    rasm = rasm_data(m["rasm_url"], kalit) if m.get("rasm_url") else None
    r = brend["rang"]
    if kod == "arja":
        fon = "linear-gradient(165deg,#0A0A0A 0%,#0F1F33 35%,#4A86C5 65%,#C5E3FE 100%)"
        logo = f'<img src="{data_uri(brend["logo"])}" style="height:64px">'
    else:
        fon = f"linear-gradient(165deg,{r['fon']} 0%,{r['fon2']} 75%,#5a1416 100%)"
        logo = (f'<div style="display:flex;align-items:center;gap:18px"><img src="{data_uri(brend["logo"])}" '
                f'style="height:72px;border-radius:18px"><b style="font-size:36px;letter-spacing:3px">TEXNOBOZOR</b></div>')
    urgu = "#E53935"
    surat = f'<img src="{rasm}">' if rasm else f'<span>{h.escape(m.get("brend_nom") or m["model"].split(" ")[0])}</span>'
    rasm_klass = "rasm" if rasm else "rasm yoq"
    foiz = f'<div class="foiz">−{m["foiz"]}%</div>' if m.get("foiz") else ""
    eski = f'<div class="eski">{som(m["eski"])}</div>' if m.get("eski") else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;800&display=swap" rel="stylesheet">
<style>
*{{margin:0;box-sizing:border-box}}
body{{width:1080px;height:1350px;background:{fon};color:#fff;font-family:'Plus Jakarta Sans',sans-serif;padding:64px 72px;display:flex;flex-direction:column}}
.ust{{display:flex;justify-content:space-between;align-items:center}}
.teg{{background:{urgu};font-weight:800;font-size:34px;padding:14px 26px;border-radius:18px;letter-spacing:1px}}
.rasm{{position:relative;margin:40px 0 28px;height:720px;border-radius:36px;background:#fff;display:flex;align-items:center;justify-content:center;overflow:hidden}}
.rasm img{{max-width:90%;max-height:92%;object-fit:contain}}
.rasm.yoq{{background:rgba(255,255,255,.08)}}
.rasm.yoq span{{font-size:120px;font-weight:800;opacity:.25}}
.foiz{{position:absolute;top:28px;right:28px;background:{urgu};font-size:64px;font-weight:800;padding:10px 26px;border-radius:24px}}
h1{{font-size:50px;line-height:1.15;font-weight:800}}
.narx{{display:flex;align-items:baseline;gap:28px;margin-top:22px}}
.eski{{font-size:40px;opacity:.7;text-decoration:line-through}}
.yangi{{font-size:76px;font-weight:800;color:{urgu}}}
.izoh{{font-size:30px;opacity:.85;margin-top:10px}}
.pas{{margin-top:auto;font-size:36px;font-weight:800;background:rgba(10,10,10,.6);padding:24px 30px;border-radius:22px}}
</style></head><body>
<div class="ust">{logo}<div class="teg">MEGA CHEGIRMA</div></div>
<div class="{rasm_klass}">{surat}{foiz}</div>
<h1>{h.escape(m["model"])}</h1>
<div class="narx">{eski}<div class="yangi">{som(m["narx"])}</div></div>
<div class="izoh">💵 faqat naqd to'lovda{(' · ' + h.escape(gacha)) if gacha else ''}</div>
<div class="pas">📞 {brend['telefon']}</div>
</body></html>"""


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

        mega = a.get("mega") or {}
        if mega.get("holat") == "faol":
            tovarlar = katalog(cfg, kalit)
            if cfg.get("kutilgan_kompaniya") and any(t.get("kompaniya") != cfg["kutilgan_kompaniya"] for t in tovarlar):
                raise RuntimeError(f"{kod}: baza boshqa kompaniya tovarini qaytardi")
            kun = (cfg.get("hafta_kunlari") or {}).get(str(hozir.weekday())) or {}
            oldingi = set(holat.get(f"{kod}:mega_idlar", []))
            byid = {t.get("id"): t for t in tovarlar}
            modellar = []
            for m in mega_tanla(mega, tovarlar, kun.get("kategoriyalar", []), oldingi, 1000):
                m["rasm_url"] = rasm_url(byid.get(m["id"], {}), mega, m["id"], cfg)
                if m["rasm_url"] or os.environ.get("MEGA_RASMSIZ") == "1" or not s.get("mega_post", {}).get("faqat_rasmli", True):
                    modellar = [m]
                    break
            if not modellar:
                log(f"{kod}: Mega tovarlarida haqiqiy rasm yo'q (bazada rasm maydoni chiqmayapti), post chiqmadi")
            if modellar:
                m = modellar[0]
                gacha = f"{sana_uz(mega['gacha'])} gacha" if mega.get("gacha") else ""
                narx_qator = (f"❌ Oldingi narx: <s>{som(m['eski'])}</s>\n✅ Mega narx: <b>{som(m['narx'])}</b>"
                              if m.get("eski") else f"✅ Mega narx: <b>{som(m['narx'])}</b>")
                matn = (f"🔥 <b>MEGA CHEGIRMA{f' −{m['foiz']}%' if m.get('foiz') else ''}</b>\n\n"
                        f"<b>{h.escape(m['model'])}</b>\n\n{narx_qator}\n"
                        "💵 Faqat naqd to'lov uchun" + (f"\n⏳ Aksiya {gacha}" if gacha else "") + "\nSoni cheklangan.")
                postlar.append(("mega", gacha, modellar, matn))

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
            if pk != "mega" and holat.get(hk) == bugun and not sinov:
                continue
            toliq = matn + "\n\n" + h.escape(cta(brend, "qongiroq"), quote=False)
            if not brend_tekshir(toliq, brend):
                log(f"{kod}: {pk} matnida boshqa brend izi bor, yuborilmadi")
                continue
            rasm = None
            if modellar:
                rasm = papka / f"aksiya_{kod}_{pk}.png"
                rasm_yarat(mega_kartochka(kod, brend, modellar[0], sarlavha, kalit), rasm)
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
                    holat[f"{kod}:mega_idlar"] = ([m["id"] for m in modellar] + holat.get(f"{kod}:mega_idlar", []))[:200]
            log(f"{kod}: {pk} {'yuborildi' if ok else 'YUBORILMADI'}")
    if not sinov:
        holat_yoz("aksiya", holat)


if __name__ == "__main__":
    main()
