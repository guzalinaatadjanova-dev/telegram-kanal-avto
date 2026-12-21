"""Umumiy yordamchilar: sozlamalar, holat fayllari, Telegram yuborish."""
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

ILDIZ = Path(__file__).resolve().parent.parent
HOLAT = ILDIZ / "holat"
HOLAT.mkdir(exist_ok=True)


def sozlamalar():
    return json.loads((ILDIZ / "sozlamalar.json").read_text(encoding="utf-8"))


def holat_oqi(nom, default):
    f = HOLAT / f"{nom}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return default


def holat_yoz(nom, data):
    (HOLAT / f"{nom}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def secret(nom, majburiy=True):
    v = os.environ.get(nom, "").strip()
    if not v and majburiy:
        log(f"OGOHLANTIRISH: {nom} secret topilmadi")
    return v


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------- Telegram ----------

def tg(bot_token, metod, data=None, files=None, urinish=3):
    """Telegram so'rovi. Tasdiq rejimida kanalga yuborish o'rniga admin'ga ko'rib chiqishga yuboradi."""
    kanal = str((data or {}).get("chat_id", ""))
    if metod.startswith("send") and kanal.startswith("@") and not (data or {}).get("_togri") \
            and os.environ.get("TASDIQSIZ") != "1":
        t = sozlamalar().get("tasdiq", {})
        if t.get("yoqilgan"):
            return tasdiqqa_yubor(bot_token, kanal, metod, data, files, t)
    data = {k: v for k, v in (data or {}).items() if k != "_togri"}
    return _tg(bot_token, metod, data, files, urinish)


def tasdiq_adminlari(t):
    return [int(x) for x in (t.get("adminlar") or [t.get("admin_id")]) if x]


def tasdiqqa_yubor(bot_token, kanal, metod, data, files, t):
    """Postni har bir adminga yuboradi; tugmalar bir-biriga bog'langan: biri bossa, boshqalarida ham yopiladi."""
    holat = holat_oqi("tasdiq", {"admin": {}, "kutmoqda": {}, "offset": {}})
    adminlar = tasdiq_adminlari(t)
    if not adminlar:
        log(f"{kanal}: tasdiq adminlari belgilanmagan — post kutib turadi")
        return None
    yuborildi = []  # (admin_idx, admin, ids, tugma_xabar_id)
    for i, admin in enumerate(adminlar):
        natija = _tg(bot_token, metod, {**data, "chat_id": admin}, files)
        if not natija:
            log(f"{kanal}: admin #{i} ga yuborilmadi (botga /start bosmagan bo'lishi mumkin)")
            continue
        ids = [m["message_id"] for m in natija] if isinstance(natija, list) else [natija["message_id"]]
        tx = _tg(bot_token, "sendMessage", {"chat_id": admin, "text": f"⬆️ {kanal} kanaliga chiqaraymi?",
                                            "reply_to_message_id": ids[0]})
        yuborildi.append((i, admin, ids, tx["message_id"] if tx else None))
    for i, admin, ids, txid in yuborildi:
        if not txid:
            continue
        sher = ",".join(f"{j}.{x}" for j, _, _, x in yuborildi if j != i and x)
        dum = f"{ids[0]}:{len(ids)}" + (f":{sher}" if sher else "")
        tugma = {"inline_keyboard": [[{"text": "✅ Kanalga chiqarish", "callback_data": f"ok:{dum}"[:64]},
                                      {"text": "❌ Bekor", "callback_data": f"no:{dum}"[:64]}]]}
        _tg(bot_token, "editMessageReplyMarkup", {"chat_id": admin, "message_id": txid, "reply_markup": json.dumps(tugma)})
        holat["kutmoqda"][f"{kanal}|{admin}|{ids[0]}"] = {"ids": ids, "vaqt": int(time.time())}
    holat_yoz("tasdiq", holat)
    if not yuborildi:
        return None
    ids = yuborildi[0][2]
    return [{"message_id": x} for x in ids] if len(ids) > 1 else {"message_id": ids[0]}


def _tg(bot_token, metod, data=None, files=None, urinish=3):
    url = f"https://api.telegram.org/bot{bot_token}/{metod}"
    for i in range(urinish):
        try:
            if files:
                for f in files.values():
                    f.seek(0)
            r = requests.post(url, data=data, files=files, timeout=120)
        except requests.RequestException as e:
            log(f"Telegram {metod} tarmoq xatosi: {type(e).__name__}")
            time.sleep(5)
            continue
        j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"ok": False, "description": r.text[:200]}
        if j.get("ok"):
            return j["result"]
        retry = (j.get("parameters") or {}).get("retry_after")
        if retry:
            time.sleep(int(retry) + 1)
            continue
        log(f"Telegram {metod} xato: {j.get('description')}")
        time.sleep(3)
    return None


# ---------- Matn ----------

def cta(brend, tur=None):
    """Har postga qo'shiladigan CTA: qo'ng'iroq yoki do'konga kelish (navbatma-navbat)."""
    if tur is None:
        tur = "qongiroq" if int(time.time() // 86400) % 2 == 0 else "dokon"
    qosh = f"\n\n{brend['qoshimcha']}" if brend.get("qoshimcha") else ""
    if tur == "qongiroq":
        return f"📞 Batafsil ma'lumot va buyurtma uchun qo'ng'iroq qiling: {brend['telefon']}" + qosh
    return f"📍 Do'konimizga keling, mutaxassislarimiz tanlashga yordam beradi.\n{brend['manzil']}\n📞 {brend['telefon']}" + qosh


TELEFON_RE = re.compile(r"(\+?998[\s\-]?)?\(?\d{2}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}")


def _taqiq_bor(matn, brend):
    """Boshqa brend nomi yoki telefoni bormi. Raqamli taqiqlar faqat raqamlar bo'yicha solishtiriladi."""
    past = matn.lower().replace(" ", "")
    raqamlar = re.sub(r"\D", "", matn)
    for t in brend["taqiqlangan"]:
        if t.isdigit():
            if t in raqamlar:
                return True
        elif " " in t:  # "77 79" kabi qisqa raqam: bo'shliqlari bilan
            if t in re.sub(r"\s+", " ", matn.lower()):
                return True
        elif t in past:
            return True
    return False


def toza_caption(matn, brend, limit=700):
    """Instagram captionni kanalga moslash: hashtag va boshqa brend izlarini olib tashlash."""
    if not matn:
        return ""
    qatorlar = []
    for q in matn.splitlines():
        if _taqiq_bor(q, brend):
            continue  # boshqa brend nomi yoki telefoni bor qator — tashlanadi
        q = re.sub(r"#\S+", "", q)
        q = re.sub(r"@\S+", "", q)
        q = TELEFON_RE.sub("", q)  # telefonni CTA'da o'zimiz beramiz
        q = q.strip(" .,-–|")
        if q:
            qatorlar.append(q)
    t = "\n".join(qatorlar).strip()
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def brend_tekshir(matn, brend):
    """Yakuniy matnda boshqa brend izi qolmaganini tekshiradi."""
    return not _taqiq_bor(matn, brend)


def som(n):
    return f"{int(round(n)):,}".replace(",", " ") + " so'm"
