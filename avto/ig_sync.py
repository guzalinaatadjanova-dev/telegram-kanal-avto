"""Instagram reels/post/storislarini Telegram kanallarga ko'chirish.

- Reels -> sendVideo (caption + CTA)
- Rasm -> sendPhoto, karusel -> sendMediaGroup
- Storis (video yoki rasm) -> dumaloq video-xabar (sendVideoNote, 640x640, <=60 s)

Holat holat/ig.json da saqlanadi (qaysi media allaqachon yuborilgan).
Birinchi ishga tushganda mavjud kontent faqat "ko'rildi" deb belgilanadi, kanalga tashlanmaydi.
"""
import hashlib
import os
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from umumiy import brend_tekshir, cta, holat_oqi, holat_yoz, log, secret, sozlamalar, tg, toza_caption

GRAPH = "https://graph.instagram.com/v23.0"
MEDIA_FIELDS = "id,media_type,media_product_type,media_url,thumbnail_url,caption,timestamp,permalink,children{media_type,media_url}"


def ig_get(token, yol, **params):
    params["access_token"] = token
    r = requests.get(f"{GRAPH}/{yol}", params=params, timeout=60)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"].get("message"))
    return j


def yuklab_ol(url, papka, nom):
    p = Path(papka) / nom
    with requests.get(url, stream=True, timeout=180) as r:
        r.raise_for_status()
        with open(p, "wb") as f:
            for c in r.iter_content(1 << 16):
                f.write(c)
    return p


def dumaloq_video(manba, papka, rasm=False):
    """Storisni 640x640 kvadrat, 60 s gacha video-xabarga aylantiradi (markazdan kesib)."""
    chiqish = Path(papka) / "dumaloq.mp4"
    filtr = "crop='min(iw,ih)':'min(iw,ih)',scale=640:640,setsar=1,fps=30"
    if rasm:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(manba), "-t", "6",
               "-vf", filtr, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(chiqish)]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(manba), "-t", "59.5",
               "-vf", filtr, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(chiqish)]
    subprocess.run(cmd, check=True)
    return chiqish


def kalit(m):
    """Bir xil kontent bir nechta akkauntda (filiallar) chiqsa, kanalga bir marta tushsin."""
    asos = (m.get("caption") or "")[:120].strip().lower()
    return hashlib.sha1(f"{m.get('media_type')}|{asos}".encode()).hexdigest()[:16] if asos else m["id"]


def yubor_post(bot, kanal, brend, m, papka):
    matn = toza_caption(m.get("caption"), brend)
    caption = (matn + "\n\n" if matn else "") + cta(brend)
    if not brend_tekshir(caption, brend):
        log("Brend aralashuvi topildi, post o'tkazib yuborildi", m["id"])
        return False
    caption = caption[:1024]
    t = m.get("media_type")
    if t == "VIDEO":
        f = yuklab_ol(m["media_url"], papka, "v.mp4")
        with open(f, "rb") as fh:
            return tg(bot, "sendVideo", {"chat_id": kanal, "caption": caption, "supports_streaming": "true"}, {"video": fh}) is not None
    if t == "IMAGE":
        return tg(bot, "sendPhoto", {"chat_id": kanal, "photo": m["media_url"], "caption": caption}) is not None
    if t == "CAROUSEL_ALBUM":
        import json
        bolalar = (m.get("children") or {}).get("data", [])[:10]
        media = []
        for i, b in enumerate(bolalar):
            el = {"type": "video" if b["media_type"] == "VIDEO" else "photo", "media": b["media_url"]}
            if i == 0:
                el["caption"] = caption
            media.append(el)
        return tg(bot, "sendMediaGroup", {"chat_id": kanal, "media": json.dumps(media)}) is not None
    return False


def yubor_storis(bot, kanal, s, papka):
    rasm = s.get("media_type") == "IMAGE"
    manba = yuklab_ol(s["media_url"], papka, "s.jpg" if rasm else "s.mp4")
    v = dumaloq_video(manba, papka, rasm=rasm)
    with open(v, "rb") as fh:
        return tg(bot, "sendVideoNote", {"chat_id": kanal, "length": "640"}, {"video_note": fh}) is not None


def main():
    soz = sozlamalar()
    ig_soz = soz["instagram"]
    holat = holat_oqi("ig", {"korilgan": {}, "kalitlar": {}, "storis_kunlik": {}})
    bugun = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    for bnom, brend in soz["brendlar"].items():
        bot = secret(brend["bot_secret"])
        if not bot:
            continue
        kanal = brend["kanal"]
        for akk in brend["akkauntlar"]:
            token = secret(akk["token_secret"], majburiy=False)
            if not token:
                log(f"{akk['nom']}: token yo'q, o'tkazildi")
                continue
            birinchi = akk["nom"] not in holat["korilgan"]
            korilgan = set(holat["korilgan"].get(akk["nom"], []))
            elementlar = []
            try:
                if ig_soz["reels_va_postlar"]:
                    elementlar += [("post", m) for m in ig_get(token, "me/media", fields=MEDIA_FIELDS, limit=10).get("data", [])]
                if ig_soz["storis_dumaloq"]:
                    elementlar += [("storis", s) for s in ig_get(token, "me/stories", fields="id,media_type,media_url,timestamp").get("data", [])]
            except Exception as e:  # noqa: BLE001
                log(f"{akk['nom']}: Instagram xato: {e}")
                continue

            elementlar.sort(key=lambda x: x[1].get("timestamp", ""))
            if os.environ.get("SINOV_AKKAUNT") == akk["nom"]:
                # Qo'lda sinov: eng oxirgi storis va eng oxirgi reels qayta yuboriladi
                oxirgi_storis = [m for t, m in elementlar if t == "storis"][-1:]
                oxirgi_reels = [m for t, m in elementlar if t == "post" and m.get("media_type") == "VIDEO"][-1:]
                for m in oxirgi_storis + oxirgi_reels:
                    korilgan.discard(m["id"])
                    holat["kalitlar"].pop(f"{bnom}:{kalit(m)}", None)
                birinchi = False
            for tur, m in elementlar:
                if m["id"] in korilgan:
                    continue
                korilgan.add(m["id"])
                if birinchi and ig_soz["birinchi_ishga_tushganda_eskilarini_tashlamaslik"]:
                    continue
                k = f"{bnom}:{kalit(m)}"
                if tur == "post" and k in holat["kalitlar"]:
                    log(f"{akk['nom']}: {m['id']} boshqa filialda allaqachon yuborilgan")
                    continue
                kun_kalit = f"{bnom}:{bugun}"
                if tur == "storis" and holat["storis_kunlik"].get(kun_kalit, 0) >= ig_soz["storis_kuniga_max"]:
                    log(f"{kanal}: bugungi dumaloq limiti to'ldi")
                    continue
                with tempfile.TemporaryDirectory() as papka:
                    try:
                        ok = yubor_post(bot, kanal, brend, m, papka) if tur == "post" else yubor_storis(bot, kanal, m, papka)
                    except Exception as e:  # noqa: BLE001
                        log(f"{akk['nom']}: {m['id']} yuborishda xato: {e}")
                        korilgan.discard(m["id"])  # keyingi safar qayta urinadi
                        continue
                if not ok:
                    korilgan.discard(m["id"])  # Telegram qabul qilmadi: keyingi safar qayta urinadi
                    continue
                if ok:
                    log(f"{akk['nom']} -> {kanal}: {tur} {m['id']} yuborildi")
                    if tur == "post":
                        holat["kalitlar"][k] = bugun
                    else:
                        holat["storis_kunlik"][kun_kalit] = holat["storis_kunlik"].get(kun_kalit, 0) + 1
                time.sleep(2)
            holat["korilgan"][akk["nom"]] = sorted(korilgan)[-300:]

    # eski yozuvlarni tozalash
    holat["storis_kunlik"] = {k: v for k, v in holat["storis_kunlik"].items() if k.endswith(bugun)}
    holat["kalitlar"] = dict(list(holat["kalitlar"].items())[-500:])
    holat_yoz("ig", holat)


if __name__ == "__main__":
    main()
