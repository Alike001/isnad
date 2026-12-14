"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const EXAMPLES = {
  forward: {
    en: "A message going round: three “sayings”, each with a source. Seek knowledge “even in China” (said to be in Bukhari), whoever guides to good gets the same reward (said to be in Muslim), and a verse about asking for more knowledge (said to be Surah Taha, verse 114).",
    text: "انشرها تؤجر 🌙\nقال رسول الله ﷺ: «اطلبوا العلم ولو بالصين فإن طلب العلم فريضة على كل مسلم» (رواه البخاري)\nوقال ﷺ: «من دل على خير فله مثل أجر فاعله» (رواه مسلم)\nقال الله تعالى: ﴿وَقُل رَّبِّ زِدْنِي عِلْمًا﴾ (سورة طه: 114)",
  },
  chatbot: {
    en: "A chatbot answering “What does Islam say about honesty?”, with two verses and two hadith, each with a source.",
    text: "الصدق من أهم الأخلاق في الإسلام. قال الله تعالى: ﴿يَا أَيُّهَا الَّذِينَ آمَنُوا اتَّقُوا اللَّهَ وَكُونُوا مَعَ الصَّادِقِينَ﴾ (سورة التوبة: 119).\nوقال تعالى: ﴿وَتَعَاوَنُوا عَلَى الْبِرِّ وَالتَّقْوَى﴾ (سورة البقرة: 2).\nوعن عبد الله بن مسعود رضي الله عنه قال: قال رسول الله ﷺ: «إن الصدق يهدي إلى البر، وإن البر يهدي إلى الجنة» (رواه البخاري ومسلم).\nوقال ﷺ: «الصدق منجاة والكذب مهلكة» (رواه الترمذي).",
  },
  good: {
    en: "The famous first hadith of Bukhari (“actions are judged by intentions”) with its narrator, and a verse (“with hardship comes ease”).",
    text: "عن عمر بن الخطاب رضي الله عنه قال: سمعت رسول الله ﷺ يقول: «إنما الأعمال بالنيات، وإنما لكل امرئ ما نوى» (متفق عليه).\nقال الله تعالى: ﴿إِنَّ مَعَ الْعُسْرِ يُسْرًا﴾ (الشرح: 6)",
  },
};

const PART = { Ayah: "Verse wording", matn: "Hadith wording", claimed_source: "Claimed source", isnad: "Narrator" };
let currentNote = "";

document.querySelectorAll("[data-ex]").forEach((b) =>
  b.addEventListener("click", () => {
    const ex = EXAMPLES[b.dataset.ex];
    $("#text").value = ex.text;
    currentNote = ex.en;
    run();
  })
);
$("#text").addEventListener("input", () => (currentNote = ""));
$("#form").addEventListener("submit", (e) => { e.preventDefault(); run(); });

async function run() {
  const text = $("#text").value.trim();
  const out = $("#out");
  if (!text) { $("#text").focus(); return; }
  const go = $("#go");
  go.disabled = true; go.innerHTML = '<span class="spin"></span>Checking';
  try {
    const r = await fetch("/api/check", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    if (!r.ok) throw new Error(r.status);
    render(await r.json());
  } catch (err) {
    out.innerHTML = `<p class="empty">Something went wrong reaching the checker. Please try again.</p>`;
  } finally {
    go.disabled = false; go.textContent = "Check the quotes";
  }
}

function status(c) {
  const main = c.checks.find((x) => x.part === "Ayah" || x.part === "matn");
  const rest = c.checks.filter((x) => x !== main);
  if (main && main.label !== "correct") {
    if (c.outside) return ["unk", "Not in the six books we check"];
    return ["bad", c.kind === "Ayah" ? "Not the Quran's wording" : "Not found in the six books"];
  }
  if (rest.some((x) => x.label === "incorrect")) return ["warn", "Real text, wrong source"];
  return ["ok", c.kind === "Ayah" ? "Found in the Quran" : "Found in the books"];
}

function render(data) {
  const out = $("#out");
  const cs = data.citations;
  if (!cs.length) {
    out.innerHTML = `<p class="empty">No quoted verse or hadith found. Isnad looks for text in quotation marks («…», “…”, ﴿…﴾). Paste the full message, including the quotes.</p>`;
    return;
  }
  const n = { ok: 0, warn: 0, bad: 0, unk: 0 };
  cs.forEach((c) => n[status(c)[0]]++);
  let html = "";
  if (currentNote) html += `<p class="meta">${esc(currentNote)}</p>`;
  html += `<div class="summary"><b>${cs.length} quote${cs.length > 1 ? "s" : ""}</b>
    <span class="ok">✓ ${n.ok} found</span><span class="warn">${n.warn} wrong source</span><span class="bad">${n.bad} not found</span>${n.unk ? `<span>${n.unk} outside our books</span>` : ""}</div>`;
  html += cs.map(card).join("");
  html += replyPanel(cs);
  html += `<details class="means"><summary>What a result means</summary>
    <p><b>Found</b> means these words are in the Quran or in one of the six hadith books (Bukhari, Muslim, Abu Dawud, Tirmidhi, Nasa'i, Ibn Majah). It does <b>not</b> grade a hadith as authentic or weak; that is a scholar's judgement.</p>
    <p><b>Not found</b> means not in these six books with this wording. It may be a misquote, a made-up saying, or a narration from another collection (Musnad Ahmad, Muwatta Malik…). Isnad never calls a saying fabricated.</p>
    <p>On expert-labelled tests, Isnad's verdicts agree with the experts about 94% of the time. Mistakes are possible: open the source and read it.</p></details>`;
  out.innerHTML = html;
  out.scrollIntoView({ behavior: "smooth", block: "start" });
}

function card(c) {
  const [cls, text] = status(c);
  const checks = c.checks.map((x) => {
    const ok = x.label === "correct", unk = x.label === "unverified";
    const what = x.part === "claimed_source" ? ` <span class="claim" dir="rtl">${esc(c.claimed_source)}</span>` :
                 x.part === "isnad" ? ` <span class="claim" dir="rtl">${esc(Object.keys(c.narrators || {}).join("، ") || c.isnad)}</span>` : "";
    return `<li><span class="ic ${ok ? "ok" : unk ? "unk" : "bad"}" aria-hidden="true">${ok ? "✓" : unk ? "?" : "✕"}</span>
      <span><b>${PART[x.part]}</b>${what}<br><span class="meta">${esc(sentence(x))}</span></span></li>`;
  }).join("");
  return `<article class="cite ${cls}">
    <div class="head"><span class="kind">${c.kind === "Ayah" ? "Quran verse" : "Hadith"}</span><span class="pill ${cls}">${text}</span></div>
    <p class="quote" dir="rtl" lang="ar">${esc(c.quote)}</p>
    <ul class="checks">${checks}</ul>
    ${c.kind === "Ayah" ? ayahPath(c) : hadithPath(c)}
  </article>`;
}

function replyPanel(cs) {
  const lines = cs.map((c) => c.reply).filter(Boolean);
  if (!lines.length) return "";
  const link = location.origin + "/?q=" + encodeURIComponent($("#text").value.slice(0, 1500));
  const msg = "تحقّقنا من الاقتباسات في الرسالة (Isnad):\n" + lines.join("\n") + "\n" + link;
  window.__reply = msg;
  return `<section class="reply" aria-label="Reply to the group">
    <div class="label">Reply to the group</div>
    <p class="meta">A message you can send back to the chat it came from: what each quote really is, and where it is.</p>
    <pre dir="rtl" lang="ar">${esc(lines.join("\n"))}</pre>
    <div class="row2"><button type="button" class="btn2" onclick="copyReply(this)">Copy</button>
    <a class="btn2 wa" href="https://wa.me/?text=${encodeURIComponent(msg)}" target="_blank" rel="noopener">Share on WhatsApp</a></div>
  </section>`;
}

function copyReply(b) {
  const done = () => { b.textContent = "Copied ✓"; setTimeout(() => (b.textContent = "Copy"), 1800); };
  if (navigator.clipboard) navigator.clipboard.writeText(window.__reply).then(done, () => fallbackCopy(done));
  else fallbackCopy(done);
}
function fallbackCopy(done) {
  const t = document.createElement("textarea"); t.value = window.__reply; document.body.appendChild(t);
  t.select(); try { document.execCommand("copy"); done(); } catch (e) {} t.remove();
}

function sentence(x) {
  const r = x.reason || "";
  return r.charAt(0).toUpperCase() + r.slice(1) + ".";
}

function ayahPath(c) {
  if (!c.verses.length) return "";
  const v = c.verses[0];
  const range = v.from === v.to ? `${v.from}` : `${v.from}–${v.to}`;
  const exact = c.checks.find((x) => x.part === "Ayah")?.label === "correct";
  return `<div class="label">${exact ? "Where it is" : "Closest real verse, compare the words"}</div>
    <div class="path"><span class="node ar">سورة ${esc(v.surah_name)}</span><span class="arrow">→</span>
    <span class="node hit">Surah ${v.surah}, verse ${range}</span></div>
    <details class="src"><summary>Read the verse</summary>
      <p class="real" dir="rtl" lang="ar">${esc(v.text)}</p>
      <p class="meta"><a href="${v.url}" target="_blank" rel="noopener">Open on quran.com</a></p></details>`;
}

function hadithPath(c) {
  if (!c.records.length) return "";
  const books = Object.entries(c.books || {});
  const nar = c.narrators ? Object.entries(c.narrators) : [];
  let path = "";
  nar.forEach(([q, m]) => { path += `<span class="node ar ${m ? "hit" : "miss"}">${esc(q)}</span><span class="arrow">→</span>`; });
  path += `<span class="node">this saying</span><span class="arrow">→</span>`;
  path += books.map(([b, nums]) => `<span class="node hit">${esc(c.books_en[b])}${nums[0] ? " #" + nums[0] : ""}</span>`).join("");
  const r = c.records[0];
  return `<div class="label">${c.exact ? "Found in" : "Closest real hadith, a different wording to compare"}</div>
    <div class="path">${path}</div>
    <details class="src"><summary>Read it in ${esc(r.book_en)}${r.number ? " #" + r.number : ""}</summary>
      <p class="real" dir="rtl" lang="ar">${esc(r.text)}</p>
      <p class="meta" dir="rtl" lang="ar">${esc(r.chain.join(" ← "))}</p>
      <p class="meta">${esc(r.book_en)}, ${esc(r.chapter)}</p></details>`;
}

// shareable links: ?ex=forward|chatbot|good runs an example, ?q=<text> checks that text
(() => {
  const p = new URLSearchParams(location.search);
  if (p.get("ex") && EXAMPLES[p.get("ex")]) { $("#text").value = EXAMPLES[p.get("ex")].text; currentNote = EXAMPLES[p.get("ex")].en; run(); }
  else if (p.get("q")) { $("#text").value = p.get("q"); run(); }
})();
