// kuyruk3.js - "Kuyruk 3" sekmesi (Kuyruk 2'nin kapısız hali + güç 60g filtresi, 20 pozisyonlu portföy). index.html'deki data, nf, pct, sgn ve tab'ı kullanır.
(function () {
  const sec = document.getElementById("p-kuyruk3");
  if (!sec) return;
  sec.innerHTML = `
    <div class="good"><b>Kuyruk 3</b>: <b>Kuyruk 2'nin kapısız hali + güç filtresi</b>. Sinyal, giriş (sinyalden <b>ertesi günün kapanışı</b>; ertesi gün kapanış sinyal kapanışının altındaysa alınmaz), pozisyon büyüklüğü (portföy değerinin <b>1/20'si</b>), öncelik (20 günlük medyan işlem hacmi yüksek olan önce), <b>piramit</b> (1,5 katta bir pay daha) ve çıkış (en yüksek kapanıştan <b>%25 düşüş</b> ya da <b>252. işlem günü</b>) Kuyruk 2 ile aynıdır. <b>İki fark:</b> (1) Kuyruk 2, piyasa genişliği (50 günlük ortalamasının üstündeki hisse oranı) %40'ın altındayken yeni alım yapmaz; Kuyruk 3 <b>her zaman</b> alır. (2) Sinyal gününde 60 günlük gücü, tüm hisselerin <b>en az %70'ini geçmeyen</b> sinyaller alınmaz (sinyallerin yaklaşık %12'si elenir). 20 yer doluysa yeni sinyal atlanır.</div>
    <div class="good"><b>Test (5 yıl, %0,8 maliyet, 20 pozisyon, kapısız):</b> güç filtresiyle yıllık yaklaşık <b>+%167</b>, maks düşüş <b>−%26</b>, en kötü yıl +%105; filtresiz kapısızda +%152, −%28, +%82. Son ~2,7 yılda (25.03.2024'ten beri): +%122 ve +%110, maks düşüş −%27 ve −%28. Yıl yıl 5 yılın 4'ünde filtreli sürüm daha iyi (2026'da −2 puan). Kuyruk 2 (kapılı, filtresiz): yıllık +%152, maks düşüş −%23. BIST 100 yaklaşık +%44.</div>
    <div class="warn"><b>Önce bunu bil.</b> Güç filtresi aynı veride bulundu, bu yüzden geçmiş sonucu iyimser olabilir. Aynı sayıda sinyali rastgele eleyen kontrolü iki ayarda 20/20 geçti, diğerlerinde 13-16/20; yani fark tesadüfi olabilir, kanıt değil. Kapı olmadığı için zayıf piyasada da alır: testte giriş günü genişlik %40'ın altındayken sinyallerin 1,5 kata ulaşma oranı %33-39'du (üstünde %47-49). Bu da bir <b>kuyruk</b> stratejisi: işlemlerin yaklaşık yarısı zararla kapanır, kazancı birkaç dev işlem getirir. Aşağıdaki portföy, sitedeki son ~3 yıllık veriden <b>geriye dönük hesaplanır</b> ve her gün baştan kurulur; geçmiş kısmı bir simülasyondur. Test TL nominal, güncel hisse listesiyle ve kapanış fiyatıyla yapıldı; tavan/taban yüzünden alıp satamama riski var. Asıl kanıt <b>"canlı"</b> işlemler (17.12.2026 sonrası, kural bu tarihte değişti); Kuyruk 2 ile yan yana izlenir. Yatırım tavsiyesi değildir.</div>
    <div id="k3stats"></div>
    <div class="chips" id="k3chips"></div>
    <div id="k3list"></div>
    <button class="more" id="k3more" hidden>Daha fazla göster</button>
    <div class="msg" id="k3msg">Yükleniyor…</div>`;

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
      <div><span class="badge BEKLE">Portföyde</span><span class="sym">${e.symbol}</span>${tag(e)}${ek}
        <div class="meta">giriş ${dmy(e.edate)} ${nf(e.entry)} · şimdi ${nf(e.cur)} · ağırlık %${nf(e.now_w, 1)}</div></div>
      <div class="px"><span class="${sgn(e.pnl)}">${pct(e.pnl, 1)}</span><div class="meta">stop ${nf(e.stop_px)}</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Gün ${e.days}/${P.hold}. Zirve kapanış ${nf(e.peak_px)}, stop seviyesi <b>${nf(e.stop_px)}</b>: kapanış bunun altına inerse ertesi gün değil, <b>o günün kapanışında</b> tümü satılır (zirve çıktıkça stop da yukarı çıkar).</li>
      ${ekLi}
      <li>Sinyal ${dmy(e.date)} (kapanış ${nf(e.sig_px)}), girişte portföyün %${nf(e.w, 1)}'i. Sinyal günü 20 günlük medyan hacim ${mn(e.vol_mn)}.</li>
      <li>Kâr/zarar, yatırılan toplam tutara göre (ek alım dahil, maliyet düşülmüş).</li></ul></div></details>`;
  }

  function rowWait(e, free) {
    return `<details class="row"><summary>
      <div><span class="badge ${e.slot ? "AL" : "BEKLE"}">${e.slot ? "Giriş " + ertesi(e.date) : "Yer yok"}</span><span class="sym">${e.symbol}</span>${tag(e)}
        <div class="meta">sinyal ${dmy(e.date)} · kapanış ${nf(e.sig_px)} · hacim ${mn(e.vol_mn)}</div></div>
      <div class="px">—<div class="meta">${free} boş yer</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Sinyal son kapanmış günde çıktı ve güç filtresini geçti. Kurala göre giriş <b>${ertesi(e.date)} kapanışında</b>, portföyün 1/20'si kadar.</li>
      ${e.not ? `<li><b>${e.not.replace(/yarın/gi, ertesi(e.date))}</b></li>` : ""}
      <li>${e.slot ? `Şu an portföyde ${free} boş yer var. Aynı gün birden çok sinyal varsa işlem hacmi yüksek olan önce alınır; liste o sırayla dizildi. ${ertesi(e.date)} günü stopla çıkan olursa yer açılabilir, olmazsa boş yer sayısı kadar sinyal alınır.` : "Portföy dolu (20/20). " + ertesi(e.date) + " kapanışında stop ya da süre dolumuyla bir pozisyon kapanmazsa bu sinyal atlanır."}</li></ul></div></details>`;
  }

  function rowDone(e) {
    const lbl = e.st === "stop" ? "İzleyen stop" : "Süre doldu";
    return `<details class="row"><summary>
      <div><span class="badge SAT">${lbl}</span><span class="sym">${e.symbol}</span>${tag(e)}${e.ek_date ? '<span class="tag">ek alındı</span>' : ""}
        <div class="meta">giriş ${dmy(e.edate)} ${nf(e.entry)} · çıkış ${dmy(e.xdate)} ${nf(e.xpx)} · ${e.days} gün</div></div>
      <div class="px"><span class="${sgn(e.pnl)}">${pct(e.pnl, 1)}</span><div class="meta">%${nf(e.w, 1)} ağırlık</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Sinyal ${dmy(e.date)}, giriş ${dmy(e.edate)} kapanışı ${nf(e.entry)}, çıkış ${dmy(e.xdate)} kapanışı ${nf(e.xpx)} (${lbl.toLowerCase()}).</li>
      ${e.ek_date ? `<li>Piramit: ${dmy(e.ek_date)} günü ${nf(e.ek_px)} kapanıştan bir pay daha eklenmişti.</li>` : ""}
      <li>Kâr/zarar yatırılan toplam tutara göre, maliyet düşülmüş. Sinyal günü hacim ${mn(e.vol_mn)}.</li></ul></div></details>`;
  }

  function rowSkip(e) {
    const z = e.st === "zaten";
    return `<details class="row"><summary>
      <div><span class="badge BEKLE">${z ? "Zaten portföyde" : "Atlandı"}</span><span class="sym">${e.symbol}</span>${tag(e)}
        <div class="meta">sinyal ${dmy(e.date)} · kapanış ${nf(e.sig_px)} · hacim ${mn(e.vol_mn)}</div></div>
      <div class="px">—<div class="meta">${dmy(e.edate)}</div></div>
    </summary><div class="detail"><ul class="why"><li>${z
      ? "Bu hisse zaten portföyde olduğu için ikinci kez alınmadı."
      : `Giriş günü (${dmy(e.edate)}) portföy doluydu ya da nakit kalmamıştı; aynı gün daha yüksek hacimli sinyaller önce alındı. Kural gereği bu sinyal atlandı.`}</li></ul></div></details>`;
  }

  function render() {
    if (!data) return;
    const D = data.kuyruk3;
    if (!D) { el("k3msg").style.display = "block"; el("k3msg").textContent = "Kuyruk 3 verisi şu an yok. Birkaç dakika sonra tekrar dene."; return; }
    const P = D.params, S = D.stats, B = S.bist, G = D.guc;
    const lastEv = D.events.length ? D.events[0].date : null;
    const today = D.events.filter(e => e.date === lastEv);
    const F = [
      ["Bugün", D.waiting.length + (lastEv === D.last_bar ? today.length : 0)],
      ["Portföy", D.open.length], ["Ek alım", D.open.filter(e => e.ek_date).length + D.closed.filter(e => e.ek_date).length],
      ["Kapanan", D.closed.length], ["Atlanan", D.skipped.length],
      ["Canlı", D.open.concat(D.closed, D.skipped, D.waiting).filter(e => e.live).length]];
    el("k3chips").innerHTML = F.map(([t, n]) => `<button aria-pressed="${t === K.st}" data-s="${t}">${t} (${n})</button>`).join("");

    const guc = G && G.uyari ? `<div class="warn"><b>Uyarı:</b> ${G.uyari}</div>` : "";
    let html = guc, list = [];
    if (K.st === "Bugün") {
      const evs = lastEv === D.last_bar ? today : [];
      html += `<div class="card"><b>${dmy(D.last_bar)} kapanışında yapılacaklar</b><ul class="why">
        ${evs.length ? evs.map(v => `<li><b>${v.type}</b> ${v.symbol}${v.pnl != null ? ` (<span class="${sgn(v.pnl)}">${pct(v.pnl, 1)}</span>)` : ""}</li>`).join("")
          : "<li>Bu kapanışta portföyde alım, satım ya da ek alım yok.</li>"}
        <li>${ertesi(D.last_bar)} kapanışı için: ${D.waiting.length ? D.waiting.length + " yeni sinyal, portföyde " + D.free + " boş yer." : "yeni sinyal yok."}</li>
        ${S.genislik != null ? `<li>Bilgi: piyasa genişliği ${dmy(D.last_bar)} kapanışında %${nf(S.genislik, 0)}. Kuyruk 2'nin kapısı %40'ın altında kapalı olur; Kuyruk 3'te kapı yok.</li>` : ""}
        ${G && G.min != null && !G.uyari ? `<li>Güç filtresi: sinyal gününde 60 günlük gücü hisselerin %${nf(G.min * 100, 0)}'ini geçmeyen ${G.elenen} sinyal (tüm geçmişte) alınmadı.</li>` : ""}</ul></div>`;
      list = D.waiting.map(e => rowWait(e, D.free));
    } else if (K.st === "Portföy") list = D.open.map(e => rowOpen(e, P));
    else if (K.st === "Ek alım") list = D.open.filter(e => e.ek_date).map(e => rowOpen(e, P)).concat(D.closed.filter(e => e.ek_date).map(rowDone));
    else if (K.st === "Kapanan") list = D.closed.map(rowDone);
    else if (K.st === "Atlanan") list = D.skipped.map(rowSkip);
    else list = D.waiting.filter(e => e.live).map(e => rowWait(e, D.free)).concat(
      D.open.filter(e => e.live).map(e => rowOpen(e, P)), D.closed.filter(e => e.live).map(rowDone), D.skipped.filter(e => e.live).map(rowSkip));

    el("k3list").innerHTML = html + list.slice(0, K.shown).join("");
    el("k3more").hidden = list.length <= K.shown;
    el("k3msg").style.display = (list.length || html) ? "none" : "block";
    el("k3msg").textContent = "Bu filtrede kayıt yok.";

    const yr = Object.entries(D.yearly).map(([y, v]) => `<tr><td>${y}</td><td><b class="${sgn(v.p)}">${pct(v.p, 1)}</b></td><td>${pct(v.b, 1)}</td></tr>`).join("");
    const live = S.live_ret == null ? "" : `<div>Canlı dönem (${dmy(P.live_from)}'den beri)<b class="${sgn(S.live_ret)}">${pct(S.live_ret, 1)}</b>BIST 100: ${pct(S.live_bist, 1)}</div>`;
    const part = D.dropped_partial ? " Bugünün mumu henüz kapanmadığı için son kapanmış güne (" + dmy(D.last_bar) + ") bakıldı." : "";
    el("k3stats").innerHTML = `<div class="card"><div class="grid2">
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

  el("k3chips").addEventListener("click", e => { const t = e.target.dataset.s; if (t) { K.st = t; K.shown = 30; render(); } });
  el("k3more").onclick = () => { K.shown += 30; render(); };

  const _tab = window.tab;
  window.tab = function (which) {
    _tab(which);
    el("p-kuyruk3").hidden = which !== "kuyruk3";
    el("t-kuyruk3").setAttribute("aria-selected", which === "kuyruk3");
  };
  el("t-kuyruk3").onclick = () => window.tab("kuyruk3");

  setInterval(() => { if (data && data !== K.last) { K.last = data; render(); } }, 500);
})();
