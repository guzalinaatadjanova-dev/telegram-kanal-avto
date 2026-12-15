"""Bir martalik tekshiruv: bot/v1 javoblarida rasm maydoni bormi (kalit chop etilmaydi)."""
import json, os, requests
B = "https://texnobozor-hr.tailcb8686.ts.net/smm/bot/v1"
H = {"Authorization": "Bearer " + os.environ["NARX_KALIT"]}
def kor(nom, r):
    try:
        j = r.json()
    except Exception:
        print(nom, r.status_code, r.text[:200]); return None
    print(f"== {nom} {r.status_code}"); print(json.dumps(j, ensure_ascii=False)[:1500]); return j
kor("tovar", requests.get(B + "/tovar", headers=H, params={"id": "t-e1e350b1d0"}, timeout=60))
kor("tovar rasm=1", requests.get(B + "/tovar", headers=H, params={"id": "t-e1e350b1d0", "rasm": "1"}, timeout=60))
j = kor("aksiyalar", requests.get(B + "/aksiyalar", headers=H, params={"kompaniya": "texnika"}, timeout=60))
k = requests.get(B + "/katalog", headers=H, params={"kompaniya": "texnika", "limit": 200, "rasm": "1"}, timeout=60).json()
ks = set(); [ks.update(t.keys()) for t in k.get("tovarlar", [])]
print("katalog kalitlar:", sorted(ks))
