"""Instagram tokenlarini yangilash (60 kunlik token, haftada bir yangilanadi).

GH_PAT berilgan bo'lsa, yangi token GitHub secret'ga avtomatik yoziladi.
Berilmagan bo'lsa, token muddati baribir uzayadi (Instagram eski satrni qaytarsa) yoki logda ogohlantirish chiqadi.
"""
import os
import subprocess

import requests

from umumiy import log, secret, sozlamalar


def main():
    s = sozlamalar()
    xato = 0
    for brend in s["brendlar"].values():
        for a in brend["akkauntlar"]:
            eski = secret(a["token_secret"], majburiy=False)
            if not eski:
                log(f"{a['nom']}: token yo'q, o'tkazib yuborildi")
                continue
            r = requests.get("https://graph.instagram.com/refresh_access_token",
                             params={"grant_type": "ig_refresh_token", "access_token": eski}, timeout=60).json()
            yangi = r.get("access_token")
            if not yangi:
                xato += 1
                log(f"{a['nom']}: yangilanmadi: {(r.get('error') or {}).get('message')}")
                continue
            kun = int(r.get("expires_in", 0)) // 86400
            if yangi == eski:
                log(f"{a['nom']}: muddat uzaydi ({kun} kun)")
                continue
            if os.environ.get("GH_TOKEN"):
                subprocess.run(["gh", "secret", "set", a["token_secret"], "--repo", os.environ["GITHUB_REPOSITORY"]],
                               input=yangi.encode(), check=True)
                log(f"{a['nom']}: yangi token secret'ga yozildi ({kun} kun)")
            else:
                xato += 1
                log(f"{a['nom']}: yangi token keldi, lekin GH_PAT yo'q — secret'ni qo'lda yangilang")
    if xato:
        raise SystemExit(1)  # GitHub ish muvaffaqiyatsiz deb belgilaydi va email yuboradi


if __name__ == "__main__":
    main()
