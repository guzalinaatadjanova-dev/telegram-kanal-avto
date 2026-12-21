// Kanal-avto Cloudflare Worker
// 1) Telegram webhook: ✅/❌ tugmalari darhol ishlaydi (copyMessages → kanal)
// 2) Mini App: Instagram reels/post/storislarni ko'rib, tanlanganini kanalga chiqarish
// 3) Og'ir ish (video, dumaloq) GitHub Actions'da: qolda.yml ishga tushiriladi
// Brendlar hech qachon aralashmaydi: har bot faqat o'z kanali va o'z akkauntlari bilan ishlaydi.

const BRENDLAR = {
  arja: {
    nom: "Arja", kanal: "@arjamobile", bot: "TG_BOT_ARJA",
    akkauntlar: [["arja.mobile", "IG_TOKEN_ARJA_MOBILE"], ["arja.xiva", "IG_TOKEN_ARJA_XIVA"], ["arja.hazorasp", "IG_TOKEN_ARJA_HAZORASP"]],
  },
  tb: {
    nom: "Texnobozor", kanal: "@texnobozor_mobile", bot: "TG_BOT_TB",
    akkauntlar: [["texnobozor.mobile", "IG_TOKEN_TB_MOBILE"], ["texnobozor.uz", "IG_TOKEN_TB_UZ"],
                 ["texnobozor.qoshkopir", "IG_TOKEN_TB_QOSHKOPIR"], ["texnobozor.mebel", "IG_TOKEN_TB_MEBEL"]],
  },
};
const GRAPH = "https://graph.instagram.com/v23.0";

const enc = new TextEncoder();
async function hmac(key, msg) {
  const k = await crypto.subtle.importKey("raw", typeof key === "string" ? enc.encode(key) : key,
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return new Uint8Array(await crypto.subtle.sign("HMAC", k, enc.encode(msg)));
}
const hex = (b) => [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
async function sha(s) { return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)))); }
export async function webhookSirri(token) { return (await sha("webhook:" + token)).slice(0, 48); }

async function tg(token, metod, body) {
  const r = await fetch(`https://api.telegram.org/bot${token}/${metod}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  return r.json();
}

// Telegram Mini App initData tekshiruvi
export async function initDataTekshir(initData, botToken, adminlar, maxSoniya = 86400) {
  const p = new URLSearchParams(initData || "");
  const hash = p.get("hash");
  if (!hash) return null;
  p.delete("hash");
  const qator = [...p.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => `${k}=${v}`).join("\n");
  const kalit = await hmac("WebAppData", botToken);
  if (hex(await hmac(kalit, qator)) !== hash) return null;
  if (Date.now() / 1000 - Number(p.get("auth_date") || 0) > maxSoniya) return null;
  const user = JSON.parse(p.get("user") || "{}");
  return [].concat(adminlar).map(String).includes(String(user.id)) ? user : null;
}

function json(d, status = 200) {
  return new Response(JSON.stringify(d), { status, headers: { "content-type": "application/json; charset=utf-8" } });
}

async function igRoyxat(env, b) {
  const natija = [];
  await Promise.all(b.akkauntlar.map(async ([akk, sec]) => {
    const token = env[sec];
    if (!token) return;
    const f = "id,media_type,media_product_type,thumbnail_url,media_url,caption,timestamp,permalink";
    const [m, s] = await Promise.all([
      fetch(`${GRAPH}/me/media?fields=${f}&limit=15&access_token=${token}`).then((r) => r.json()),
      fetch(`${GRAPH}/me/stories?fields=id,media_type,thumbnail_url,media_url,timestamp&access_token=${token}`).then((r) => r.json()),
    ]);
    for (const x of m.data || []) natija.push({ ...x, akkaunt: akk, tur: "post" });
    for (const x of s.data || []) natija.push({ ...x, akkaunt: akk, tur: "storis" });
  }));
  natija.sort((a, b) => (b.timestamp || "").localeCompare(a.timestamp || ""));
  return natija.map((x) => ({
    id: x.id, akkaunt: x.akkaunt, tur: x.tur, media_type: x.media_type, vaqt: x.timestamp,
    rasm: x.thumbnail_url || x.media_url, havola: x.permalink || null, matn: (x.caption || "").slice(0, 140),
  }));
}

async function ghIshga(env, inputs, wf = "qolda.yml") {
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/${wf}/dispatches`, {
    method: "POST",
    headers: { authorization: `Bearer ${env.GH_PAT}`, accept: "application/vnd.github+json", "user-agent": "kanal-avto" },
    body: JSON.stringify({ ref: "main", inputs }),
  });
  return r.status === 204;
}

// Adminlar: ADMIN_IDS = "bosh_admin,ikkinchi,..." (birinchisi bosh admin: yangi admin qo'shishni u tasdiqlaydi)
export function adminlar(env) {
  return String(env.ADMIN_IDS || env.ADMIN_ID || "").split(",").map((x) => Number(x.trim())).filter(Boolean);
}
const ism = (f) => [f?.first_name, f?.last_name].filter(Boolean).join(" ") || "Admin";

// Tasdiq tugmasi: "ok:<birinchi>:<soni>[:<adminIdx>.<tugmaXabarId>,...]" — boshqa adminlardagi nusxa tugmalari ham yopiladi
async function sheriklarniYop(token, env, qism, matn) {
  const ad = adminlar(env);
  for (const juft of (qism || "").split(",").filter(Boolean)) {
    const [i, xid] = juft.split(".").map(Number);
    if (ad[i] && xid) await tg(token, "editMessageText", { chat_id: ad[i], message_id: xid, text: matn });
  }
}

async function webhook(req, env, kod) {
  const b = BRENDLAR[kod];
  const token = env[b.bot];
  if (req.headers.get("x-telegram-bot-api-secret-token") !== (await webhookSirri(token))) return new Response("no", { status: 403 });
  const u = await req.json();
  const ad = adminlar(env);
  const cb = u.callback_query;
  if (cb) {
    const chat = cb.message?.chat?.id;
    if (!ad.includes(chat)) { await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: "Ruxsat yo'q" }); return new Response("ok"); }
    const [amal, birinchi, soni, sheriklar] = (cb.data || "").split(":");
    if (amal === "adm" || amal === "admno") {  // yangi adminni faqat bosh admin qo'shadi
      if (chat !== ad[0]) { await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: "Faqat bosh admin" }); return new Response("ok"); }
      let matn = "❌ Admin qilinmadi";
      if (amal === "adm") {
        const ok = await ghIshga(env, { id: String(birinchi) }, "admin_qosh.yml");
        matn = ok ? "⏳ Admin qo'shilmoqda (1–2 daqiqa). Tayyor bo'lgach unga xabar keladi." : "⚠️ GitHub ishga tushmadi";
      }
      await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: matn.slice(0, 190) });
      await tg(token, "editMessageText", { chat_id: chat, message_id: cb.message.message_id, text: (cb.message.text || "") + "\n\n" + matn });
      return new Response("ok");
    }
    if (amal === "ig") {  // botga tashlangan videoni Instagram'ga reels qilib joylash
      const v = cb.message.reply_to_message;
      const akk = b.akkauntlar[Number(birinchi)];
      if (!v?.video || !akk) { await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: "Video topilmadi" }); return new Response("ok"); }
      const ok = await ghIshga(env, { brend: kod === "tb" ? "texnobozor" : "arja", akkaunt: akk[0], file_id: v.video.file_id,
        izoh: v.caption || "", xabar_id: String(cb.message.message_id), chat_id: String(chat) }, "ig_joyla.yml");
      const matn = ok ? `⏳ ${akk[0]} ga reels joylanmoqda… (2–5 daqiqa)` : "⚠️ GitHub ishga tushmadi";
      await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: matn });
      await tg(token, "editMessageText", { chat_id: chat, message_id: cb.message.message_id, text: matn });
      return new Response("ok");
    }
    if (amal === "igno") {
      await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: "Bekor qilindi" });
      await tg(token, "editMessageText", { chat_id: chat, message_id: cb.message.message_id, text: "❌ Instagram'ga joylanmadi" });
      return new Response("ok");
    }
    let matn = "❌ Bekor qilindi";
    if (amal === "ok") {
      const boshi = Number(birinchi) || cb.message.reply_to_message?.message_id;
      const ids = Array.from({ length: Number(soni) || 1 }, (_, i) => boshi + i);
      const r = await tg(token, "copyMessages", { chat_id: b.kanal, from_chat_id: chat, message_ids: ids });
      matn = r.ok ? `✅ ${b.kanal} kanaliga chiqdi` : `⚠️ Chiqmadi: ${r.description || ""}`.slice(0, 190);
    }
    await tg(token, "answerCallbackQuery", { callback_query_id: cb.id, text: matn });
    if (!matn.startsWith("⚠️")) {
      await tg(token, "editMessageText", { chat_id: chat, message_id: cb.message.message_id, text: matn });
      await sheriklarniYop(token, env, sheriklar, `${matn} (${ism(cb.from)})`);
    }
    return new Response("ok");
  }
  const m = u.message;
  const admin = m?.chat?.id;
  if (m?.chat?.type === "private" && !ad.includes(admin)) {  // begona odam: bosh admindan ruxsat so'raladi
    if (/^\/start/.test(m.text || "") && ad[0]) {
      const f = m.from || {};
      await tg(token, "sendMessage", { chat_id: admin, text: "Assalomu alaykum! So'rovingiz adminga yuborildi. Ruxsat berilgach shu yerga xabar keladi." });
      await tg(token, "sendMessage", { chat_id: ad[0],
        text: `👤 ${ism(f)}${f.username ? " (@" + f.username + ")" : ""} ${b.nom} botiga kirdi.\nID: ${f.id}\n\nUni ham admin qilaymi? (tasdiqlash so'rovlari unga ham keladi)`,
        reply_markup: { inline_keyboard: [[{ text: "➕ Admin qilish", callback_data: `adm:${f.id}` }, { text: "❌ Yo'q", callback_data: "admno" }]] } });
    }
    return new Response("ok");
  }
  if (m?.chat?.type === "private" && m.video) {
    const mb = m.video.file_size ? (m.video.file_size / 1048576).toFixed(1) : "?";
    if (m.video.file_size > 20 * 1048576) {
      await tg(token, "sendMessage", { chat_id: admin, reply_to_message_id: m.message_id,
        text: `⚠️ Video ${mb} MB. Bot 20 MB gacha qabul qiladi: videoni siqib (oddiy video qilib, "fayl" emas) qayta yuboring.` });
      return new Response("ok");
    }
    const tugmalar = b.akkauntlar.map(([a], i) => [{ text: "📸 " + a, callback_data: `ig:${i}` }]);
    tugmalar.push([{ text: "❌ Bekor", callback_data: "igno" }]);
    await tg(token, "sendMessage", { chat_id: admin, reply_to_message_id: m.message_id,
      text: `🎬 Reels (${mb} MB). Izoh: ${m.caption ? "bor" : "yo'q"}.\nQaysi Instagram akkauntga joylaymiz?`,
      reply_markup: { inline_keyboard: tugmalar } });
    return new Response("ok");
  }
  if (m?.chat?.type === "private") {
    const url = new URL(req.url);
    await tg(token, "sendMessage", {
      chat_id: admin,
      text: `${b.nom}: kontent boshqaruvi.\n\n📲 «Kontent» tugmasi orqali Instagram reels, post va storislarni ko'rib, keraklisini ${b.kanal} kanaliga chiqarasiz.\nAvto postlar ham shu yerga tasdiqlash uchun keladi.\n🎬 Instagram'ga reels joylash: shu yerga video tashlang, ostiga izoh yozing.`,
      reply_markup: { inline_keyboard: [[{ text: "📲 Kontent tanlash", web_app: { url: `${url.origin}/app?b=${kod}` } }]] },
    });
  }
  return new Response("ok");
}

async function api(req, env, url) {
  const kod = url.searchParams.get("b");
  const b = BRENDLAR[kod];
  if (!b) return json({ xato: "brend" }, 400);
  const user = await initDataTekshir(req.headers.get("x-init-data"), env[b.bot], adminlar(env));
  if (!user) return json({ xato: "Ruxsat yo'q" }, 403);
  if (url.pathname === "/api/royxat") return json({ brend: b.nom, kanal: b.kanal, elementlar: await igRoyxat(env, b) });
  if (url.pathname === "/api/yubor" && req.method === "POST") {
    const d = await req.json();
    if (!b.akkauntlar.some(([a]) => a === d.akkaunt)) return json({ xato: "akkaunt" }, 400);
    if (!/^\d+$/.test(String(d.id)) || !["post", "storis"].includes(d.tur)) return json({ xato: "malumot" }, 400);
    const ok = await ghIshga(env, { brend: kod === "tb" ? "texnobozor" : "arja", akkaunt: d.akkaunt, media_id: String(d.id), tur: d.tur,
                                    tasdiqsiz: d.tasdiqsiz ? "1" : "0" });
    return json(ok ? { ok: true } : { xato: "GitHub ishga tushmadi (GH_PAT?)" }, ok ? 200 : 502);
  }
  return json({ xato: "topilmadi" }, 404);
}

// Instagram videoni shu manzildan oladi (Telegram fayl manzilida bot token bor, uni tashqariga bermaymiz)
export async function videoImzo(token, filePath) { return (await sha("video:" + token + ":" + filePath)).slice(0, 40); }
async function video(req, env, url) {
  const kod = url.searchParams.get("b"), fp = url.searchParams.get("f") || "";
  const b = BRENDLAR[kod];
  if (!b || !/^videos\/[\w.\-]+$/.test(fp)) return new Response("no", { status: 400 });
  const token = env[b.bot];
  if (url.searchParams.get("s") !== (await videoImzo(token, fp))) return new Response("no", { status: 403 });
  const h = {};
  if (req.headers.get("range")) h.range = req.headers.get("range");
  const r = await fetch(`https://api.telegram.org/file/bot${token}/${fp}`, { headers: h });
  const out = new Headers({ "content-type": "video/mp4", "accept-ranges": "bytes" });
  for (const k of ["content-length", "content-range"]) if (r.headers.get(k)) out.set(k, r.headers.get(k));
  return new Response(r.body, { status: r.status, headers: out });
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/v") return video(req, env, url);
    if (url.pathname === "/tg/arja") return webhook(req, env, "arja");
    if (url.pathname === "/tg/tb") return webhook(req, env, "tb");
    if (url.pathname.startsWith("/api/")) return api(req, env, url);
    if (url.pathname === "/app") return new Response(APP_HTML, { headers: { "content-type": "text/html; charset=utf-8" } });
    return new Response("kanal-avto ishlayapti");
  },
};

const APP_HTML = `<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<title>Kontent</title>
<style>
:root{--bg:var(--tg-theme-bg-color,#0f1115);--tx:var(--tg-theme-text-color,#fff);--hint:var(--tg-theme-hint-color,#8a8f98);--btn:var(--tg-theme-button-color,#3b82f6);--btx:var(--tg-theme-button-text-color,#fff);--card:var(--tg-theme-secondary-bg-color,#1b1e24)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.35 -apple-system,system-ui,sans-serif}
header{position:sticky;top:0;background:var(--bg);padding:12px 12px 8px;z-index:2}
h1{font-size:18px;margin:0 0 8px}
.tabs{display:flex;gap:6px;overflow:auto}.tabs button{flex:none;border:0;border-radius:16px;padding:6px 12px;background:var(--card);color:var(--tx)}
.tabs button.on{background:var(--btn);color:var(--btx)}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;padding:6px 12px 90px}
.el{position:relative;border-radius:10px;overflow:hidden;background:var(--card);aspect-ratio:9/16}
.el img{width:100%;height:100%;object-fit:cover;display:block}
.el .t{position:absolute;left:4px;top:4px;font-size:11px;background:#000a;color:#fff;border-radius:6px;padding:1px 5px}
.el .a{position:absolute;left:4px;bottom:4px;right:4px;font-size:10px;color:#fff;text-shadow:0 1px 2px #000;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.el.sel{outline:3px solid var(--btn)}.el.sel::after{content:"✓";position:absolute;right:6px;top:4px;background:var(--btn);color:var(--btx);border-radius:50%;width:22px;height:22px;text-align:center;line-height:22px}
.el.done{opacity:.45}
.hint{color:var(--hint);padding:20px;text-align:center}
label{display:flex;gap:8px;align-items:center;color:var(--hint);font-size:13px;margin-top:8px}
</style></head><body>
<header><h1 id="h">Kontent</h1><div class="tabs" id="tabs"></div>
<label><input type="checkbox" id="tq"> Avval menga ko'rsat (tasdiqlash bilan)</label></header>
<div class="grid" id="g"><div class="hint">Yuklanmoqda…</div></div>
<script>
const W=Telegram.WebApp;W.ready();W.expand();
const b=new URLSearchParams(location.search).get("b");
let hamma=[],filtr="hammasi",tanlangan=new Set(),yuborilgan=new Set(JSON.parse(localStorage.getItem("y_"+b)||"[]"));
const TUR={post:"Post",storis:"Storis"};
async function so(p,o={}){const r=await fetch(p+(p.includes("?")?"&":"?")+"b="+b,{...o,headers:{"x-init-data":W.initData,"content-type":"application/json"}});const j=await r.json();if(!r.ok)throw new Error(j.xato||r.status);return j}
function chiz(){
  const tabs=["hammasi","reels","post","storis",...new Set(hamma.map(x=>x.akkaunt))];
  document.getElementById("tabs").innerHTML=tabs.map(t=>'<button class="'+(t===filtr?"on":"")+'" data-t="'+t+'">'+(t==="hammasi"?"Hammasi":t==="reels"?"Reels":t==="post"?"Post":t==="storis"?"Storis":t)+"</button>").join("");
  const r=hamma.filter(x=>filtr==="hammasi"||(filtr==="reels"&&x.media_type==="VIDEO"&&x.tur==="post")||(filtr==="post"&&x.tur==="post"&&x.media_type!=="VIDEO")||(filtr==="storis"&&x.tur==="storis")||x.akkaunt===filtr);
  document.getElementById("g").innerHTML=r.length?r.map(x=>'<div class="el '+(tanlangan.has(x.id)?"sel ":"")+(yuborilgan.has(x.id)?"done":"")+'" data-id="'+x.id+'"><img loading="lazy" src="'+(x.rasm||"")+'"><span class="t">'+(x.tur==="storis"?"⭕ Storis":x.media_type==="VIDEO"?"🎬 Reels":x.media_type==="CAROUSEL_ALBUM"?"🖼 Karusel":"🖼 Post")+'</span><span class="a">'+x.akkaunt+'</span></div>').join(""):'<div class="hint">Bo\\'sh</div>';
  if(tanlangan.size){W.MainButton.setText("Kanalga chiqarish ("+tanlangan.size+")");W.MainButton.show()}else W.MainButton.hide();
}
document.getElementById("tabs").onclick=e=>{const t=e.target.dataset.t;if(t){filtr=t;chiz()}};
document.getElementById("g").onclick=e=>{const el=e.target.closest(".el");if(!el)return;const id=el.dataset.id;tanlangan.has(id)?tanlangan.delete(id):tanlangan.add(id);W.HapticFeedback?.selectionChanged();chiz()};
W.MainButton.onClick(async()=>{
  W.MainButton.showProgress();let ok=0,xato="";
  for(const id of tanlangan){const x=hamma.find(y=>y.id===id);try{await so("/api/yubor",{method:"POST",body:JSON.stringify({id:x.id,akkaunt:x.akkaunt,tur:x.tur,tasdiqsiz:!document.getElementById("tq").checked})});ok++;yuborilgan.add(id)}catch(e){xato=e.message}}
  localStorage.setItem("y_"+b,JSON.stringify([...yuborilgan].slice(-300)));
  W.MainButton.hideProgress();tanlangan.clear();chiz();
  W.showAlert(ok+" ta yuborildi. 1–3 daqiqada "+(document.getElementById("tq").checked?"botga tasdiqlash uchun keladi.":"kanalda chiqadi.")+(xato?"\\nXato: "+xato:""));
});
so("/api/royxat").then(d=>{document.getElementById("h").textContent=d.brend+" → "+d.kanal;hamma=d.elementlar;chiz()}).catch(e=>{document.getElementById("g").innerHTML='<div class="hint">'+e.message+"</div>"});
</script></body></html>`;
