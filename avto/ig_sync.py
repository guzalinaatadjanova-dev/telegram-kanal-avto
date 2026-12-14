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
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from takror import repostmi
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


def video_olchami(fayl):
    """width/height/duration: Telegram videoni to'g'ri nisbatda ko'rsatishi uchun (aks holda kvadrat chiqadi)."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(fayl)],
                             capture_output=True, check=True, text=True).stdout
        import json
        j = json.loads(out)
        st = j["streams"][0]
        w, h = int(st["width"]), int(st["height"])
        rot = next((abs(int(d.get("rotation", 0))) for d in st.get("side_data_list", []) if "rotation" in d), 0)
        if rot in (90, 270):
            w, h = h, w
        return {"width": str(w), "height": str(h), "duration": str(int(float(j["format"]["duration"])))}
    except Exception as e:  # noqa: BLE001
        log(f"ffprobe xato: {e}")
        return {}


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
        data = {"chat_id": kanal, "caption": caption, "supports_streaming": "true", **video_olchami(f)}
        fayllar = {"video": open(f, "rb")}
        try:  # muqova: Telegram videoni kvadrat emas, asl 9:16 ko'rinishida ko'rsatishi uchun
            muqova = Path(papka) / "muqova.jpg"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.5", "-i", str(f), "-frames:v", "1",
                            "-vf", "scale=-2:320", "-q:v", "4", str(muqova)], check=True)
            fayllar["thumbnail"] = open(muqova, "rb")
        except Exception as e:  # noqa: BLE001
            log(f"muqova chiqmadi: {e}")
        try:
            return tg(bot, "sendVideo", data, fayllar) is not None
        finally:
            for fh in fayllar.values():
                fh.close()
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


def post_fayllari(postlar, storis_vaqti, papka):
    """Storisdan oldingi 7 kun ichidagi (eng ko'pi 4 ta) post/reels fayllari: repost tekshiruvi uchun."""
    natija = []
    for m in sorted(postlar, key=lambda x: x.get("timestamp", ""), reverse=True):
        if m.get("timestamp", "") > storis_vaqti or m.get("timestamp", "") < (
                datetime.fromisoformat(storis_vaqti.replace("+0000", "+00:00")) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S"):
            continue
        try:
            if m.get("media_type") == "VIDEO":
                f = yuklab_ol(m["media_url"], papka, f"p{m['id']}.mp4")
                natija.append((f, False, m["id"]))
            else:
                url = m.get("media_url") or ((m.get("children") or {}).get("data") or [{}])[0].get("media_url")
                if url:
                    natija.append((yuklab_ol(url, papka, f"p{m['id']}.jpg"), True, m["id"]))
        except Exception as e:  # noqa: BLE001
            log(f"  post {m['id']} yuklanmadi: {e}")
        if len(natija) >= 4:
            break
    return natija


def yubor_storis(bot, kanal, s, papka, postlar=(), faqat_tekshir=False):
    rasm = s.get("media_type") == "IMAGE"
    manba = yuklab_ol(s["media_url"], papka, "s.jpg" if rasm else "s.mp4")
    pid = repostmi(manba, rasm, post_fayllari(postlar, s.get("timestamp", ""), papka), log=log)
    if pid:
        log(f"  storis {s['id']} = post {pid} reposti, kanalga tashlanmaydi")
        return "repost"
    if faqat_tekshir:
        return "repost emas"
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
        # 1) brendning barcha akkauntlaridan o'qish (storis boshqa filial reelsining reposti bo'lishi mumkin)
        yuklangan = {}
        for akk in brend["akkauntlar"]:
            token = secret(akk["token_secret"], majburiy=False)
            if not token:
                log(f"{akk['nom']}: token yo'q, o'tkazildi")
                continue
            try:
                el = [("post", m) for m in ig_get(token, "me/media", fields=MEDIA_FIELDS, limit=10).get("data", [])]
                if ig_soz["storis_dumaloq"]:
                    el += [("storis", s) for s in ig_get(token, "me/stories", fields="id,media_type,media_url,timestamp").get("data", [])]
                yuklangan[akk["nom"]] = el
            except Exception as e:  # noqa: BLE001
                log(f"{akk['nom']}: Instagram xato: {e}")
        brend_postlar = [m for el in yuklangan.values() for t, m in el if t == "post"]
        tekshir = os.environ.get("SINOV_TEKSHIR", "")

        # 2) yangilarini kanalga yuborish
        for akk in brend["akkauntlar"]:
            if akk["nom"] not in yuklangan:
                continue
            birinchi = akk["nom"] not in holat["korilgan"]
            korilgan = set(holat["korilgan"].get(akk["nom"], []))
            elementlar = [x for x in yuklangan[akk["nom"]] if x[0] == "storis" or ig_soz["reels_va_postlar"]]
            if tekshir == akk["nom"]:  # faqat oxirgi storisni repostga tekshirish, hech narsa yubormaydi
                for t, m in sorted(elementlar, key=lambda x: x[1].get("timestamp", ""))[::-1]:
                    if t == "storis":
                        with tempfile.TemporaryDirectory() as papka:
                            log(f"TEKSHIRUV {m['id']}: {yubor_storis(bot, kanal, m, papka, brend_postlar, faqat_tekshir=True)}")
                        break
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
                        ok = yubor_post(bot, kanal, brend, m, papka) if tur == "post" else yubor_storis(bot, kanal, m, papka, brend_postlar)
                    except Exception as e:  # noqa: BLE001
                        log(f"{akk['nom']}: {m['id']} yuborishda xato: {e}")
                        korilgan.discard(m["id"])  # keyingi safar qayta urinadi
                        continue
                if not ok:
                    korilgan.discard(m["id"])  # Telegram qabul qilmadi: keyingi safar qayta urinadi
                    continue
                if ok == "repost":
                    continue  # ko'rildi deb qoladi, kanalga chiqmaydi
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
