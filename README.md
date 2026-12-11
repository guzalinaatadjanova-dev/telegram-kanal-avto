# Telegram kanallar avtomatikasi (Arja va Texnobozor)

| Ish | Qachon | Nima qiladi |
|---|---|---|
| `ig-sync.yml` | har 20 daqiqada | Instagram reels/post → kanalga video/rasm + CTA; storis → dumaloq video |
| `narx.yml` | har kuni 09:30 (Toshkent) | Narx bazasidan kunning ro'yxati: rasm-kartochka + matn + CTA |
| `rubrika.yml` | har kuni 13:00 | `rubrikalar/YYYY-MM-DD-<arja|texnobozor>.md` bo'lsa, shu postni chiqaradi |
| `token.yml` | har dushanba | Instagram tokenlarini yangilaydi (60 kunlik) |

Brendlar aralashmaydi: Arja akkauntlari faqat @arjamobile'ga (77 99), Texnobozor akkauntlari faqat @texnobozor_mobile'ga (77 79).
Boshqa brend nomi yoki raqami bor qator olib tashlanadi; baribir qolsa, post yuborilmaydi.

## Secrets (Settings → Secrets and variables → Actions → New repository secret)

| Nomi | Qayerdan |
|---|---|
| `TG_BOT_ARJA` | Arja boti tokeni (BotFather). Bot @arjamobile'da admin, "Post messages" huquqi bilan |
| `TG_BOT_TB` | Texnobozor boti tokeni. Bot @texnobozor_mobile'da admin |
| `NARX_KALIT` | Narx bazasi kaliti (dasturchidan) |
| `IG_TOKEN_ARJA_MOBILE`, `IG_TOKEN_ARJA_XIVA`, `IG_TOKEN_ARJA_HAZORASP` | Meta → Hamroh AI SMM → API setup with Instagram login → Generate token |
| `IG_TOKEN_TB_MOBILE`, `IG_TOKEN_TB_UZ`, `IG_TOKEN_TB_QOSHKOPIR`, `IG_TOKEN_TB_MEBEL` | xuddi shu joydan |
| `GH_PAT` (ixtiyoriy) | GitHub fine-grained token, shu repo uchun "Secrets: write". Yangilangan IG tokenni avtomatik saqlaydi |

Token yo'q akkaunt shunchaki o'tkazib yuboriladi, qolganlari ishlayveradi.

## Birinchi ishga tushirish
Har akkauntning birinchi tekshiruvida eski postlar kanalga TASHLANMAYDI, faqat "ko'rildi" deb belgilanadi.
Shundan keyin qo'yilgan har yangi reels/post/storis kanalga tushadi.

Qo'lda sinash: Actions → kerakli ish → Run workflow.
Mahalliy sinov (Telegramga yubormaydi): `python avto/narx_post.py --sinov`, `python avto/rubrika_post.py --sinov`.

## Sozlash
`sozlamalar.json`: kanallar, telefonlar, manzillar, kuniga nechta dumaloq (storis_kuniga_max), haftaning har kuni uchun narx ro'yxati.
Narxlar faqat bazadan olinadi; mavjud bo'lmagan, aksiyadagi (faqat naqd / Mega) va 500 000 so'mdan arzon tovarlar ro'yxatga kirmaydi.
