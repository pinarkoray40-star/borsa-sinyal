// kuyruk.js - "Kuyruk" sekmesi. index.html'deki data, $, nf, pct, sgn, spark ve tab'ı kullanır.
(function () {
  const sec = document.getElementById("p-kuyruk");
  if (!sec) return;
  sec.innerHTML = `
    <div class="good"><b>Kuyruk</b>: sinyal Büyük Hareket ile aynı, işlem kuralı farklı. Giriş = sinyalden <b>ertesi günün kapanışı</b>. Kapanış, girişten sonraki en yüksek kapanıştan <b>%25 aşağı</b> inerse izleyen stopla çıkılır; olmazsa <b>252. işlem gününde</b> (yaklaşık 1 yıl) süre doldu. Aynı hissede açık işlem varken yeni sinyal gelirse o da <b>ayrı işlem</b> olarak alınır (aynı hissede iki sinyal arası en az 21 gün). Sinyaller, sinyal günündeki 20 günlük medyan günlük işlem hacmine (TL) göre <b>4 kategoriye</b> ayrılır.</div>
    <div class="good"><b>Test (5 yıl, 600 hisse, %0,8 maliyet, ertesi gün giriş):</b> 20 eşit pozisyonlu portföy yıllık <b>+%134</b>, maks düşüş −%30; aynı dönemde BIST 100 yıllık +%44. En iyi 5 işlem çıkarılınca yıllık +%96. 10 pozisyonda sonuç girişin bir gün gecikmesine çok duyarlı (yıllık %147'den %98'e), 20 pozisyon daha sağlam.</div>
    <div class="warn"><b>Önce bunu bil.</b> Bu bir <b>kuyruk</b> stratejisi: işlemlerin yaklaşık yarısı zararla kapanır, kazancın büyük kısmı birkaç dev işlemden gelir (+%300..+%650). Bu yüzden tek tek sinyale değil, aynı anda ~20 sinyale eşit bölerek girmek gerekir. Getiri 2022 ve 2025 ağırlıklı; 2023 ve 2026 zayıftı. Test TL nominal (enflasyon dahil), güncel hisse listesiyle (batanlar yok) ve kapanış fiyatıyla yapıldı; düşük hacimli hisselerde tavan/taban yüzünden alıp satamama riski yüksek. Asıl kanıt <b>"canlı"</b> sinyaller (03.12.2026 sonrası). Yatırım tavsiyesi değildir.</div>
    <div id="kstats"></div>
    <div class="chips" id="kchips"></div>
    <div class="chips" id="kchips2"></div>
    <div id="klist"></div>
    <button class="more" id="kmore" hidden>Daha fazla göster</button>
    <div class="msg" id="kmsg">Yükleniyor…</div>`;

  const K = { cat: "Hepsi", st: "Hepsi", shown: 30, last: null };
  const ST = { "bekliyor": ["Giriş yarın", "AL"], "açık": ["Açık", "BEKLE"], "stop": ["İzleyen stop", "SAT"], "süre": ["Süre doldu", "BEKLE"] };
  const dmy = s => s ? s.split("-").reverse().join(".") : "";
  const el = id => document.getElementById(id);
  const mn = v => v == null ? "—" : nf(v, 1) + " mn TL";

  function row(e, P, labels) {
    const [lbl, c] = ST[e.st];
    const cat = labels[e.cat] || "kategori yok";
    if (e.st === "bekliyor") {
      return `<details class="row"><summary>
        <div><span class="badge ${c}">${lbl}</span><span class="sym">${e.symbol}</span>${e.live ? '<span class="tag">canlı</span>' : ""}
          <div class="meta">sinyal ${dmy(e.date)} · kapanış ${nf(e.sig_px)} · hacim ${mn(e.vol_mn)}</div></div>
        <div class="px">—<div class="meta">${cat.split(" (")[0]}</div></div>
      </summary><div class="detail"><ul class="why"><li>Sinyal bugün çıktı. Kurala göre giriş bir sonraki işlem gününün <b>kapanışında</b> yapılır.</li><li>Kategori: ${cat}.</li></ul></div></details>`;
    }
    const kv = e.bench == null ? "" : ` · fark <span class="${sgn(e.diff)}">${pct(e.diff, 1)}</span>`;
    const why = e.st === "açık"
      ? `Takip sürüyor: gün ${e.days}/${P.hold}. Zirve kapanış ${nf(e.peak_px)}, stop seviyesi ${nf(e.stop_px)} (zirve çıktıkça stop da yukarı çıkar, kapanışla kontrol edilir).`
      : `Çıkış: ${dmy(e.xdate)} (${e.days}. gün), ${lbl.toLowerCase()}, kapanışla ${pct(e.pnl, 1)}.`;
    return `<details class="row"><summary>
      <div><span class="badge ${c}">${lbl}</span><span class="sym">${e.symbol}</span>${e.live ? '<span class="tag">canlı</span>' : ""}
        <div class="meta">sinyal ${dmy(e.date)} · giriş ${dmy(e.edate)} ${nf(e.entry)} · hacim ${mn(e.vol_mn)}${kv}</div></div>
      <div class="px"><span class="${sgn(e.pnl)}">${pct(e.pnl, 1)}</span><div class="meta">${cat.split(" (")[0]}</div></div>
    </summary>
    <div class="detail">${e.path.length > 1 ? spark(e.path.map(x => x == null ? 0 : x)) : ""}
      <ul class="why"><li>${why}</li><li>Kategori: ${cat}. Sinyal günü 20 günlük medyan işlem hacmi ${mn(e.vol_mn)}.</li><li>Bu süredeki en yüksek ${pct(e.max, 1)}, en düşük ${pct(e.min, 1)} (giriş: sinyalden ertesi gün kapanışı).</li>${e.bench == null ? "" : `<li>Kıyas: aynı gün giriş yapılsa likit hisselerin ortalaması ${pct(e.bench, 1)} olurdu; bu işlem ondan ${pct(e.diff, 1)} puan ${e.diff >= 0 ? "iyi" : "kötü"}.</li>`}</ul></div></details>`;
  }

  function statTable(D) {
    const rows = [["Tümü", D.stats], ...D.cats.map(c => [c.label.split(" (")[0].replace(" hacim", ""), c.stats])];
    const td = (s, f) => s.n_done ? f(s) : "—";
    return `<table><tr><th>Kategori</th><th>Sinyal</th><th>Ort.</th><th>Medyan</th><th>Kaz.</th><th>Açık</th></tr>
      ${rows.map(([n, s]) => `<tr><td>${n}</td><td>${s.n}</td>
        <td>${td(s, x => `<b class="${sgn(x.avg)}">${pct(x.avg, 1)}</b>`)}</td>
        <td>${td(s, x => pct(x.median, 1))}</td>
        <td>${td(s, x => "%" + nf(x.win, 0))}</td>
        <td>${s.n_open ? `<span class="${sgn(s.open_avg)}">${pct(s.open_avg, 1)}</span>` : "—"}</td></tr>`).join("")}
      </table>
      <table><tr><th>Kategori</th><th>Kapanan</th><th>Evren</th><th>Fark</th><th>+%100 üstü</th></tr>
      ${rows.map(([n, s]) => `<tr><td>${n}</td><td>${s.n_done}</td>
        <td>${s.bench_avg == null ? "—" : pct(s.bench_avg, 1)}</td>
        <td>${s.diff_avg == null ? "—" : `<b class="${sgn(s.diff_avg)}">${pct(s.diff_avg, 1)}</b>`}</td>
        <td>${s.n_done ? "%" + nf(s.big, 0) : "—"}</td></tr>`).join("")}
      </table>`;
  }

  function render() {
    const D = data && data.kuyruk;
    if (!data) return;
    if (!D) { el("kmsg").style.display = "block"; el("kmsg").textContent = "Kuyruk verisi şu an yok. Birkaç dakika sonra tekrar dene."; return; }
    const P = D.params, S = D.stats;
    const labels = Object.fromEntries(D.cats.map(c => [c.key, c.label]));
    const catF = [["Hepsi", () => true], ...D.cats.map(c => [c.label.split(" (")[0], e => e.cat === c.key])];
    const stF = [["Hepsi", () => true], ["Giriş yarın", e => e.st === "bekliyor"], ["Açık", e => e.st === "açık"],
      ["Kapanan", e => e.st === "stop" || e.st === "süre"], ["Canlı", e => e.live]];
    const fc = (catF.find(c => c[0] === K.cat) || catF[0])[1];
    const fs = (stF.find(c => c[0] === K.st) || stF[0])[1];
    el("kchips").innerHTML = catF.map(([t, f]) => `<button aria-pressed="${t === K.cat}" data-c="${t}">${t} (${D.entries.filter(f).length})</button>`).join("");
    el("kchips2").innerHTML = stF.map(([t, f]) => `<button aria-pressed="${t === K.st}" data-s="${t}">${t} (${D.entries.filter(e => fc(e) && f(e)).length})</button>`).join("");
    const list = D.entries.filter(e => fc(e) && fs(e));
    el("klist").innerHTML = list.slice(0, K.shown).map(e => row(e, P, labels)).join("");
    el("kmore").hidden = list.length <= K.shown;
    el("kmsg").style.display = list.length ? "none" : "block";
    el("kmsg").textContent = D.n ? "Bu filtrede sinyal yok." : "Henüz sinyal yok.";
    const part = D.dropped_partial ? " Bugünün mumu henüz kapanmadığı için son kapanmış güne (" + dmy(D.last_bar) + ") bakıldı." : "";
    el("kstats").innerHTML = `<div class="card"><div class="grid2">
        <div>Son ~1,5 yılda sinyal<b>${D.n}</b>canlı: ${D.n_live} · kapanan: ${S.n_done}</div>
        <div>Açık işlemler<b class="${sgn(S.open_avg)}">${S.n_open ? pct(S.open_avg, 1) : "—"}</b>${S.n_open ? S.n_open + " işlem" + (S.n_wait ? ` · ${S.n_wait} giriş yarın` : "") : "açık işlem yok"}</div></div>
      ${statTable(D)}
      <div class="edge">Kategori = sinyal günündeki 20 günlük medyan günlük işlem hacmi (kapanış × adet, TL). Kapanan işlemler izleyen stop ya da 252. günle bitenlerdir; süre uzun olduğu için son 1 yılın sinyallerinin çoğu henüz açık. Evren = işlem hacmi en düşük %30 hariç tüm hisselerin aynı gün girişle aynı sürede ortalaması. Az işlemde (30'dan az) kategori sonuçlarına güvenme.${part}</div></div>`;
  }

  el("kchips").addEventListener("click", e => { const t = e.target.dataset.c; if (t) { K.cat = t; K.shown = 30; render(); } });
  el("kchips2").addEventListener("click", e => { const t = e.target.dataset.s; if (t) { K.st = t; K.shown = 30; render(); } });
  el("kmore").onclick = () => { K.shown += 30; render(); };

  const _tab = window.tab;
  window.tab = function (which) {
    _tab(which);
    el("p-kuyruk").hidden = which !== "kuyruk";
    el("t-kuyruk").setAttribute("aria-selected", which === "kuyruk");
  };
  el("t-kuyruk").onclick = () => window.tab("kuyruk");

  setInterval(() => { if (data && data !== K.last) { K.last = data; render(); } }, 500);
})();
