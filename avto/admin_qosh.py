"""Botdagi "➕ Admin qilish" tugmasidan: yangi adminni ikkala botning tasdiq ro'yxatiga qo'shadi.
sozlamalar.json → tasdiq.adminlar va worker/wrangler.toml → ADMIN_IDS yangilanadi, so'ng worker qayta deploy qilinadi."""
import json
import os
import re
import sys

from umumiy import ILDIZ, _tg, log, secret

yangi = int(os.environ["YANGI_ADMIN"])
p = ILDIZ / "sozlamalar.json"
s = json.loads(p.read_text())
ad = [int(x) for x in s["tasdiq"].get("adminlar") or [s["tasdiq"]["admin_id"]]]
if yangi in ad:
    log("Bu odam allaqachon admin")
    sys.exit(0)
ad.append(yangi)
s["tasdiq"]["adminlar"] = ad
p.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n")
w = ILDIZ / "worker" / "wrangler.toml"
w.write_text(re.sub(r'ADMIN_IDS\s*=\s*"[^"]*"', f'ADMIN_IDS = "{",".join(map(str, ad))}"', w.read_text()))
for kod, b in s["brendlar"].items():
    t = secret(b["bot_secret"], majburiy=False)
    if t:
        _tg(t, "sendMessage", {"chat_id": yangi, "text": f"✅ Siz {b['kanal']} kanali postlarini tasdiqlovchi admin bo'ldingiz. "
                                                         "Yangi postlar shu yerga ✅/❌ tugmalari bilan keladi."})
log(f"Admin qo'shildi, jami {len(ad)} ta")
