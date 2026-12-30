// kuyruk2.js - "Kuyruk 2" sekmesi (20 pozisyonlu portföy). index.html'deki data, nf, pct, sgn ve tab'ı kullanır.
(function () {
  const sec = document.getElementById("p-kuyruk2");
  if (!sec) return;
  sec.innerHTML = `
    <div class="good"><b>Kuyruk 2</b>: Büyük Hareket sinyali, <b>gerçek bir 20 pozisyonluk portföy</b> gibi yürür. Giriş = sinyalden <b>ertesi günün kapanışı</b>; o kapanış sinyal kapanışının <b>altındaysa alınmaz</b>. <b>Kapı</b>: giriş günü piyasa genişliği (50 günlük ortalamasının üstündeki hisse oranı) <b>%40'ın altındaysa yeni alım yapılmaz</b>; eldekiler, stop ve ek alım aynen devam eder. Her pozisyon o günkü portföy değerinin <b>1/20'si</b>. 20 yer doluysa yeni sinyal <b>atlanır</b>; aynı gün birden çok sinyal varsa 20 günlük medyan işlem hacmi (TL) <b>yüksek olan önce</b> alınır. <b>Piramit</b>: fiyat giriş fiyatının <b>1,5 katına</b> ilk çıktığı gün kapanıştan bir pay daha eklenir (nakit varsa). Çıkış: girişten sonraki en yüksek kapanıştan <b>%25 düşüş</b> ya da <b>252. işlem günü</b>, tüm pozisyon birden.</div>
    <div class="good"><b>Test (5 yıl, %0,8 maliyet, 20 pozisyon):</b> yıllık yaklaşık <b>+%152</b>, maks düşüş yaklaşık <b>−%23</b>, en kötü yıl +%69. 10 / 15 / 30 pozisyonda +%161 / +%154 / +%130; maliyet %1,5 olursa +%148; iki yarıda +%163 ve +%141. Kapısız aynı kuralda maks düşüş −%28. BIST 100 yaklaşık +%44.</div>
    <div class="warn"><b>Önce bunu bil.</b> Bu da bir <b>kuyruk</b> stratejisi: işlemlerin yaklaşık yarısı zararla kapanır, kazancı birkaç dev işlem getirir. Teyit ve kapı kuralları aynı veride bulundu, bu yüzden geçmiş sonuç iyimser olabilir; denenen kapı eşiklerinden yalnız %40 tüm sınavı geçti. Aşağıdaki portföy, sitedeki son ~3 yıllık veriden <b>geriye dönük hesaplanır</b> ve her gün baştan kurulur; yani geçmiş kısmı bir simülasyondur. Test TL nominal, güncel hisse listesiyle ve kapanış fiyatıyla yapıldı; tavan/taban yüzünden alıp satamama riski var. Asıl kanıt <b>"canlı"</b> işlemler (03.12.2026 sonrası). Yatırım tavsiyesi değildir.</div>
    <div id="k2stats"></div>
    <div class="chips" id="k2chips"></div>
    <div id="k2list"></div>
    <button class="more" id="k2more" hidden>Daha fazla göster</button>
    <div class="msg" id="k2msg">Yükleniyor…</div>`;

  const K = { st: "Bugün", shown: 30, last: null };
  const dmy = s => s ? s.split("-").reverse().join(".") : "";
  const el = id => document.getElementById(id);
  // Sinyalden sonraki ilk işlem günü (hafta sonu ve sabit resmi tatiller atlanır; dini bayramlar hesaba katılmaz).
  const TATIL = ["01-01", "04-23", "05-01", "05-19", "07-15", "08-30", "10-29"];
  const ertesi = s => {
    const d = new Date(s + "T12:00:00Z");
    do d.setUTCDate(d.getUTCDate() + 1);
    while (d.getUTCDay() === 0 || d.getUTCDay() === 6 || TATIL.includes(d.toISOString().slice(5, 10)));
    return dmy(d.toISOString().slice(0, 10));
  };
  const mn = v => v == null ? "—" : nf(v, 1) + " mn TL";
  const tag = e => e.live ? '<span class="tag">canlı</span>' : "";

  const dn = e => e.dn == null ? "" : `<span class="tag">${e.yildiz ? "⭐ " : ""}dayanıklılık ${e.dn}</span>`;

  const fn = e => !e.fon ? "" : `<span class="tag">🏦 Fon alıyor +${e.fon_net}${e.fon_seri >= 2 ? " · " + e.fon_seri + (e.fon_seri >= 3 ? "+" : "") + " ay" : ""}</span>`;

  function rowWatch(e) {
    const lbl = e.st === "açık" ? "İzlemede" : e.st === "stop" ? "İzleyen stop" : "Süre doldu";
    return `<details class="row"><summary>
      <div><span class="badge ${e.st === "açık" ? "BEKLE" : "SAT"}">${lbl}</span><span class="sym">${e.symbol}</span>${dn(e)}${fn(e)}${e.yeni ? '<span class="tag">yeni veri</span>' : '<span class="tag">geçmiş</span>'}
        <div class="meta">giriş ${dmy(e.edate)} ${nf(e.entry)} · ${e.st === "açık" ? "şimdi" : "çıkış " + dmy(e.xdate)} ${nf(e.cur)} · ${e.days} gün</div></div>
      <div class="px"><span class="${sgn(e.pnl)}">${pct(e.pnl, 1)}</span><div class="meta">${e.st === "açık" ? "stop " + nf(e.stop_px) : "kapandı"}</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Sinyal ${dmy(e.date)}. Giriş günü piyasa genişliği %${e.genislik == null ? "—" : nf(e.genislik, 0)} olduğu için kapı kapalıydı: <b>portföye alınmadı</b>.</li>
      <li>Burada sadece "alınsaydı ne olurdu" diye izlenir (%25 izleyen stop, 252 gün, ek alım yok).</li></ul></div></details>`;
  }

  function chart(a, b) {
    if (!a || a.length < 2) return "";
    const all = a.concat(b || []).filter(v => v != null && v > 0);
    const lo = Math.log(Math.min(...all)), hi = Math.log(Math.max(...all)), sp = hi - lo || 1;
    const line = (v, col, w) => `<polyline fill="none" stroke="${col}" stroke-width="${w}" points="${v.map((x, i) =>
      `${(i / (v.length - 1) * 300).toFixed(1)},${(96 - (Math.log(x) - lo) / sp * 90).toFixed(1)}`).join(" ")}"/>`;
    return `<svg viewBox="0 0 300 100" style="width:100%;height:auto;display:block;margin:6px 0">
      ${b ? line(b, "#999", 1.2) : ""}${line(a, "#1a9e5a", 2)}</svg>
      <div class="meta"><span style="color:#1a9e5a">━</span> portföy ${b ? '· <span style="color:#999">━</span> BIST 100' : ""} (log ölçek)</div>`;
  }

  function rowOpen(e, P) {
    const ek = e.ek_date ? `<span class="tag">ek alındı</span>` : "";
    const ekLi = e.ek_date
      ? `<li>Piramit: ${dmy(e.ek_date)} günü ${nf(e.ek_px)} kapanıştan bir pay daha eklendi (portföyün %${nf(e.ek_w, 1)}'i).</li>`
      : e.ek_miss ? `<li>Fiyat ${dmy(e.ek_miss)} günü 1,5 kata çıktı ama nakit yetmediği için ek alım yapılamadı.</li>`
      : `<li>Ek alım seviyesi: kapanış <b>${nf(e.ek_px_hedef)}</b> ve üstü (giriş × 1,5). O gün kapanıştan bir pay daha eklenir.</li>`;
    return `<details class="row"><summary>
      <div><span class="badge BEKLE">Portföyde</span><span class="sym">${e.symbol}</span>${tag(e)}${dn(e)}${fn(e)}${ek}
        <div class="meta">giriş ${dmy(e.edate)} ${nf(e.entry)} · şimdi ${nf(e.cur)} · ağırlık %${nf(e.now_w, 1)}</div></div>
      <div class="px"><span class="${sgn(e.pnl)}">${pct(e.pnl, 1)}</span><div class="meta">stop ${nf(e.stop_px)}</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Gün ${e.days}/${P.hold}. Zirve kapanış ${nf(e.peak_px)}, stop seviyesi <b>${nf(e.stop_px)}</b>: kapanış bunun altına inerse ertesi gün değil, <b>o günün kapanışında</b> tümü satılır (zirve çıktıkça stop da yukarı çıkar).</li>
      ${ekLi}
      <li>Sinyal ${dmy(e.date)} (kapanış ${nf(e.sig_px)}), girişte portföyün %${nf(e.w, 1)}'i. Sinyal günü 20 günlük medyan hacim ${mn(e.vol_mn)}.</li>
      <li>Kâr/zarar, yatırılan toplam tutara göre (ek alım dahil, maliyet düşülmüş).</li></ul></div></details>`;
  }

  // G: son kapanıştaki kapı durumu. Kural giriş gününe bakar; bu yüzden kapalıyken "şimdiki duruma göre alınmaz" denir.
  function rowWait(e, free, G) {
    const gun = ertesi(e.date);
    const badge = G.kapali ? "Kapı kapalı" : e.slot ? "Giriş " + gun : "Yer yok";
    const cls = !G.kapali && e.slot ? "AL" : "BEKLE";
    const uyari = G.kapali
      ? `<div class="meta"><b>${gun} kapanışında genişlik %${nf(G.esik, 0)}'ın altında kalırsa ALINMAZ</b> (son: %${nf(G.g, 0)})</div>` : "";
    const durum = G.kapali
      ? `Kapı şu an kapalı: ${dmy(G.gun)} kapanışında piyasa genişliği %${nf(G.g, 0)}. Kural giriş gününe bakar; ${gun} kapanışında genişlik %${nf(G.esik, 0)} ve üstüne çıkmazsa bu sinyal "Atlanan" listesine "Kapı kapalı" olarak geçer.`
      : e.slot ? `Şu an portföyde ${free} boş yer var. Aynı gün birden çok sinyal varsa işlem hacmi yüksek olan önce alınır; liste o sırayla dizildi. ${gun} günü stopla çıkan olursa yer açılabilir, olmazsa boş yer sayısı kadar sinyal alınır.`
      : `Portföy dolu (20/20). ${gun} kapanışında stop ya da süre dolumuyla bir pozisyon kapanmazsa bu sinyal atlanır.`;
    return `<details class="row"><summary>
      <div><span class="badge ${cls}">${badge}</span><span class="sym">${e.symbol}</span>${tag(e)}${dn(e)}${fn(e)}
        <div class="meta">sinyal ${dmy(e.date)} · kapanış ${nf(e.sig_px)} · hacim ${mn(e.vol_mn)}</div>${uyari}</div>
      <div class="px">—<div class="meta">${free} boş yer</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Sinyal son kapanmış günde çıktı. Giriş günü <b>${gun} kapanışı</b>, portföyün 1/20'si kadar.</li>
      <li>Şart: ${gun} kapanışı <b>${nf(e.teyit_px == null ? e.sig_px : e.teyit_px)}</b> ve üstünde olmalı.</li>
      <li>${durum}</li></ul></div></details>`;
  }

  function rowDone(e) {
    const lbl = e.st === "stop" ? "İzleyen stop" : "Süre doldu";
    return `<details class="row"><summary>
      <div><span class="badge SAT">${lbl}</span><span class="sym">${e.symbol}</span>${tag(e)}${dn(e)}${fn(e)}${e.ek_date ? '<span class="tag">ek alındı</span>' : ""}
        <div class="meta">giriş ${dmy(e.edate)} ${nf(e.entry)} · çıkış ${dmy(e.xdate)} ${nf(e.xpx)} · ${e.days} gün</div></div>
      <div class="px"><span class="${sgn(e.pnl)}">${pct(e.pnl, 1)}</span><div class="meta">%${nf(e.w, 1)} ağırlık</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Sinyal ${dmy(e.date)}, giriş ${dmy(e.edate)} kapanışı ${nf(e.entry)}, çıkış ${dmy(e.xdate)} kapanışı ${nf(e.xpx)} (${lbl.toLowerCase()}).</li>
      ${e.ek_date ? `<li>Piramit: ${dmy(e.ek_date)} günü ${nf(e.ek_px)} kapanıştan bir pay daha eklenmişti.</li>` : ""}
      <li>Kâr/zarar yatırılan toplam tutara göre, maliyet düşülmüş. Sinyal günü hacim ${mn(e.vol_mn)}.</li></ul></div></details>`;
  }

  function rowSkip(e) {
    const z = e.st === "zaten", k = e.st === "kapı kapalı";
    return `<details class="row"><summary>
      <div><span class="badge BEKLE">${z ? "Zaten portföyde" : k ? "Kapı kapalı" : "Atlandı"}</span><span class="sym">${e.symbol}</span>${tag(e)}${dn(e)}${fn(e)}
        <div class="meta">sinyal ${dmy(e.date)} · kapanış ${nf(e.sig_px)} · hacim ${mn(e.vol_mn)}</div></div>
      <div class="px">—<div class="meta">${dmy(e.edate)}</div></div>
    </summary><div class="detail"><ul class="why"><li>${z
      ? "Bu hisse zaten portföyde olduğu için ikinci kez alınmadı."
      : k ? `Giriş günü (${dmy(e.edate)}) piyasa genişliği eşiğin altındaydı; kural gereği yeni alım yapılmadı.`
      : `Giriş günü (${dmy(e.edate)}) portföy doluydu ya da nakit kalmamıştı; aynı gün daha yüksek hacimli sinyaller önce alındı. Kural gereği bu sinyal atlandı.`}</li></ul></div></details>`;
  }

  function render() {
    if (!data) return;
    const D = data.kuyruk2;
    if (!D) { el("k2msg").style.display = "block"; el("k2msg").textContent = "Kuyruk 2 verisi şu an yok. Birkaç dakika sonra tekrar dene."; return; }
    const P = D.params, S = D.stats, B = S.bist;
    const G = { kapali: S.kapi === "KAPALI", g: S.genislik, esik: S.genislik_esik, gun: D.last_bar };
    const lastEv = D.events.length ? D.events[0].date : null;
    const today = D.events.filter(e => e.date === lastEv);
    const F = [
      ["Bugün", D.waiting.length + (lastEv === D.last_bar ? today.length : 0)],
      ["Portföy", D.open.length], ["Ek alım", D.open.filter(e => e.ek_date).length + D.closed.filter(e => e.ek_date).length],
      ["Kapanan", D.closed.length], ["Atlanan", D.skipped.length],
      ["İzlemede", (D.izleme || []).length],
      ["Canlı", D.open.concat(D.closed, D.skipped, D.waiting).filter(e => e.live).length]];
    el("k2chips").innerHTML = F.map(([t, n]) => `<button aria-pressed="${t === K.st}" data-s="${t}">${t} (${n})</button>`).join("");

    let html = "", list = [];
    if (K.st === "Bugün") {
      const evs = lastEv === D.last_bar ? today : [];
      const kapiLi = G.esik == null || G.g == null ? ""
        : `<li><b>Kapı ${G.kapali ? "KAPALI" : "açık"}</b>: piyasa genişliği ${dmy(D.last_bar)} kapanışında %${nf(G.g, 0)} (eşik %${nf(G.esik, 0)}).${G.kapali ? " Giriş günü eşik aşılmazsa yeni alım yapılmaz." : ""}</li>`;
      html = `<div class="card"><b>${dmy(D.last_bar)} kapanışında yapılacaklar</b><ul class="why">
        ${evs.length ? evs.map(v => `<li><b>${v.type}</b> ${v.symbol}${v.pnl != null ? ` (<span class="${sgn(v.pnl)}">${pct(v.pnl, 1)}</span>)` : ""}</li>`).join("")
          : "<li>Bu kapanışta portföyde alım, satım ya da ek alım yok.</li>"}
        <li>${ertesi(D.last_bar)} kapanışı için: ${D.waiting.length ? D.waiting.length + " yeni sinyal, portföyde " + D.free + " boş yer." : "yeni sinyal yok."}</li>
        ${kapiLi}</ul></div>`;
      list = D.waiting.map(e => rowWait(e, D.free, G));
    } else if (K.st === "Portföy") list = D.open.map(e => rowOpen(e, P));
    else if (K.st === "Ek alım") list = D.open.filter(e => e.ek_date).map(e => rowOpen(e, P)).concat(D.closed.filter(e => e.ek_date).map(rowDone));
    else if (K.st === "Kapanan") list = D.closed.map(rowDone);
    else if (K.st === "Atlanan") list = D.skipped.map(rowSkip);
    else if (K.st === "İzlemede") {
      const R = D.karne, o = x => x && x.n ? `${x.n} işlem, ort. ${pct(x.avg, 1)}` : "henüz yok";
      html = `<div class="warn"><b>Bu liste alım sinyali değil.</b> Kapı kapalıyken gelen, dayanıklılığı 90 ve üstü (⭐) sinyaller. Testlerde geçemedi; 08.12.2026'dan sonraki yeni veriyle izleniyor. "Geçmiş" etiketliler fikri bulduğumuz veriden, kanıt sayılmaz.</div>
        ${R ? `<div class="card"><b>08.12.2026'dan beri karne</b><ul class="why">
          <li>Portföye alınan ⭐: ${o(R.yildiz)}</li><li>Portföye alınan diğerleri: ${o(R.diger)}</li>
          <li>İzlemedeki ⭐ (alınmayan): ${o(R.izleme)}</li></ul></div>` : ""}`;
      list = (D.izleme || []).map(rowWatch);
    }
    else list = D.waiting.filter(e => e.live).map(e => rowWait(e, D.free, G)).concat(
      D.open.filter(e => e.live).map(e => rowOpen(e, P)), D.closed.filter(e => e.live).map(rowDone), D.skipped.filter(e => e.live).map(rowSkip));

    if (K.st === "Bugün") {
      const R = D.fon_karne, o = x => x && x.n ? `${x.n} sinyal, ort. ${pct(x.avg, 1)}` : "henüz yok";
      html += D.fon_son
        ? `<div class="card"><b>🏦 Fon alıyor karnesi</b> (29.12.2026'dan beri)<ul class="why">
            <li>Fonların aldığı: ${o(R && R.var)}</li><li>Diğerleri: ${o(R && R.yok)}</li>
            <li>Sadece bilgi: alım kuralını değiştirmez, henüz kanıtlanmadı. Son fon listesi: ${dmy(D.fon_son.kayit)}.</li></ul></div>`
        : `<div class="warn">Fon listesi okunamadı (fon_radar.json), "Fon alıyor" işareti şu an gösterilemiyor.</div>`;
    }

    el("k2list").innerHTML = html + list.slice(0, K.shown).join("");
    el("k2more").hidden = list.length <= K.shown;
    el("k2msg").style.display = (list.length || html) ? "none" : "block";
    el("k2msg").textContent = "Bu filtrede kayıt yok.";

    const yr = Object.entries(D.yearly).map(([y, v]) => `<tr><td>${y}</td><td><b class="${sgn(v.p)}">${pct(v.p, 1)}</b></td><td>${pct(v.b, 1)}</td></tr>`).join("");
    const live = S.live_ret == null ? "" : `<div>Canlı dönem (03.12.2026'dan beri)<b class="${sgn(S.live_ret)}">${pct(S.live_ret, 1)}</b>BIST 100: ${pct(S.live_bist, 1)}</div>`;
    const part = D.dropped_partial ? " Bugünün mumu henüz kapanmadığı için son kapanmış güne (" + dmy(D.last_bar) + ") bakıldı." : "";
    el("k2stats").innerHTML = `<div class="card"><div class="grid2">
        <div>Portföy (${dmy(S.start)}'den beri)<b class="${sgn(S.total)}">${pct(S.total, 1)}</b>yıllık ${pct(S.cagr, 1)} · maks düşüş ${pct(S.dd, 1)}</div>
        <div>BIST 100 aynı dönem<b class="${B ? sgn(B.total) : ""}">${B ? pct(B.total, 1) : "—"}</b>${B ? `yıllık ${pct(B.cagr, 1)} · maks düşüş ${pct(B.dd, 1)}` : "alınamadı"}</div>
        <div>Portföyde<b>${S.n_open}/${P.K}</b>nakit %${nf(S.cash, 1)} · boş yer ${D.free}</div>
        <div>Kapanan işlem<b>${S.n_done}</b>${S.n_done ? `ort. ${pct(S.avg, 1)} · medyan ${pct(S.median, 1)} · kazanan %${nf(S.win, 0)}` : ""}</div>
        <div>Atlanan sinyal<b>${S.n_skip}</b>ek alım: ${S.n_ek}${S.n_done ? ` · +%100 üstü: ${S.big}` : ""}</div>
        ${live}</div>
      ${chart(D.path, D.bpath)}
      <table><tr><th>Yıl</th><th>Portföy</th><th>BIST 100</th></tr>${yr}</table>
      <div class="edge">Portföy eldeki verideki ilk sinyalden 1 TL nakitle başlatılır; ilk yıl portföy yavaş dolduğu için getiri düşük görünebilir. Aynı hissede tek pozisyon tutulur. Kâr/zarar ve getiriler %0,8 alım-satım maliyeti düşülmüş, kapanış fiyatıyla.${part}</div></div>`;
  }

  el("k2chips").addEventListener("click", e => { const t = e.target.dataset.s; if (t) { K.st = t; K.shown = 30; render(); } });
  el("k2more").onclick = () => { K.shown += 30; render(); };

  const _tab = window.tab;
  window.tab = function (which) {
    _tab(which);
    el("p-kuyruk2").hidden = which !== "kuyruk2";
    el("t-kuyruk2").setAttribute("aria-selected", which === "kuyruk2");
  };
  el("t-kuyruk2").onclick = () => window.tab("kuyruk2");

  setInterval(() => { if (data && data !== K.last) { K.last = data; render(); } }, 500);
})();
