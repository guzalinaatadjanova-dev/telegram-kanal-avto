"""Storis reels/postning reposti emasligini tekshirish (ovoz va tasvir bo'yicha).

- Ovoz: ikkala videoning ovoz konverti (50 ms bo'laklar energiyasi) solishtiriladi, siljish hisobga olinadi.
- Tasvir: post rasmi/muqovasi storis kadrlari ichidan turli o'lchamda qidiriladi (repost ichida kichraygan bo'ladi).
"""
import subprocess
from pathlib import Path

import numpy as np

SR = 8000
BOLAK = 400  # 50 ms


def ovoz_konvert(fayl, sekund=40):
    try:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(fayl), "-t", str(sekund), "-vn", "-ac", "1",
                              "-ar", str(SR), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    n = len(a) // BOLAK
    if n < 40:  # 2 soniyadan kam yoki ovoz yo'q
        return None
    e = np.log1p(np.sqrt((a[: n * BOLAK].reshape(n, BOLAK) ** 2).mean(1)))
    if e.std() < 1e-3:
        return None
    return (e - e.mean()) / e.std()


def ovoz_oxshashligi(a, b, max_siljish=200):
    """Eng yaxshi siljishdagi korrelyatsiya (0..1). max_siljish 200 = 10 s."""
    if a is None or b is None:
        return 0.0
    eng = 0.0
    for s in range(-max_siljish, max_siljish + 1, 2):
        x, y = (a[s:], b) if s >= 0 else (a, b[-s:])
        n = min(len(x), len(y))
        if n < 40:
            continue
        x, y = x[:n], y[:n]
        if x.std() < 1e-6 or y.std() < 1e-6:
            continue
        eng = max(eng, float(np.corrcoef(x, y)[0, 1]))
    return eng


def kadrlar(fayl, rasm=False, soni=4):
    import cv2
    if rasm:
        k = cv2.imread(str(fayl), cv2.IMREAD_GRAYSCALE)
        return [k] if k is not None else []
    cap = cv2.VideoCapture(str(fayl))
    jami = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    natija = []
    for i in range(soni):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(jami * (i + 0.5) / soni))
        ok, k = cap.read()
        if ok:
            natija.append(cv2.cvtColor(k, cv2.COLOR_BGR2GRAY))
    cap.release()
    return natija


def tasvir_oxshashligi(storis_kadrlari, post_kadrlari):
    """Post kadri storis kadri ichida (kichraytirilgan holda) bormi. 0..1"""
    import cv2
    eng = 0.0
    for s in storis_kadrlari:
        s = cv2.resize(s, (360, int(360 * s.shape[0] / s.shape[1])))
        for p in post_kadrlari:
            for masshtab in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4):
                w = int(s.shape[1] * masshtab)
                h = int(w * p.shape[0] / p.shape[1])
                if h >= s.shape[0] or w < 60:
                    continue
                t = cv2.resize(p, (w, h))
                r = cv2.matchTemplate(s, t, cv2.TM_CCOEFF_NORMED)
                eng = max(eng, float(r.max()))
    return eng


def repostmi(storis_fayl, storis_rasm, postlar, log=print):
    """postlar: [(fayl, rasm_mi, id)]. Repost topilsa post id qaytaradi."""
    s_ovoz = None if storis_rasm else ovoz_konvert(storis_fayl)
    s_kadr = kadrlar(storis_fayl, storis_rasm)
    for fayl, rasm, pid in postlar:
        o = 0.0 if (s_ovoz is None or rasm) else ovoz_oxshashligi(s_ovoz, ovoz_konvert(fayl))
        t = tasvir_oxshashligi(s_kadr, kadrlar(fayl, rasm))
        log(f"  storis vs {pid}: ovoz {o:.2f}, tasvir {t:.2f}")
        if o >= 0.75 or t >= 0.80:
            return pid
    return None
