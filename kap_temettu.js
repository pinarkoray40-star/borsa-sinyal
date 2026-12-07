// kap_temettu.js - "Temettü" sekmesi. index.html'deki data, nf, pct, sgn ve tab'ı kullanır.
(function () {
  const sec = document.getElementById("p-temettu");
  if (!sec) return;
  sec.innerHTML = `
    <div class="good"><b>Temettü</b>: Bir şirket yılın <b>ilk nakit kâr payı</b> duyurusunu KAP'ta yapınca (ex tarihi duyuruda yazar) <b>ertesi işlem günü kapanışında</b> al, <b>ex gününden bir önceki kapanışta</b> sat. Şartlar: KAP brüt kâr payı / giriş fiyatı <b>≥ %4</b>, ex'e <b>≥ 20 gün</b>, duyuru <b>10 Şubat – 10 Temmuz</b> arası. Boştaki pay BIST 100'de (ETF/fon) bekler. Her pozisyon portföyün 1/10'u; hisse hacmine göre azami tutar aşağıda.</div>
    <div class="good" id="tmBt"></div>
    <div class="warn"><b>Önce bunu bil.</b> Test 2022-2026 Şubat-Temmuz duyurularında yapıldı, bugünün hisse listesiyle (batmış şirketler yok) ve %0,4/yön maliyetle. Aralık/ara temettü duyuruları <b>test edilmedi</b>, o yüzden listeye alınmaz. Yılda yaklaşık 28 olay çıkar, kısmen tek hisseye yığılırsın. Ex tarihi duyurudan sonra değişebilir (~%13), tarayıcı her gün kontrol eder ama çıkış gününü <b>KAP'tan teyit et</b>. Verim hesabında duyurudan sonra bölünme olduysa fiyat bozulabilir. Yatırım tavsiyesi değildir.</div>
    <div class="card" style="margin:8px 0"><label>Portföy büyüklüğü (TL): <input id="tmS" type="number" min="0" step="100000" value="1000000" style="width:9em"></label>
      <div class="meta">Pozisyon = portföy / 10. Hissenin 20 günlük medyan TL hacminin %10'unu aşan pozisyon "çok büyük" işaretlenir.</div></div>
    <div id="tmStats"></div>
    <div class="chips" id="tmChips"></div>
    <div id="tmList"></div>
    <button class="more" id="tmMore" hidden>Daha fazla göster</button>
    <div class="msg" id="tmMsg">Yükleniyor…</div>`;

  const T = { chip: "Giriş yarın", shown: 30, S: 1e6 };
  const el = id => document.getElementById(id);
  const dmy = s => s ? s.split("-").reverse().join(".") : "";
  const ST = { yarin: ["Giriş yarın", "AL"], portfoyde: ["Portföyde", "BEKLE"], kapandi: ["Kapandı", "BEKLE"], elenen: ["Elenen", "BEKLE"] };
  const mnfmt = v => v == null ? "—" : (v >= 10 ? nf(v, 0) : nf(v, 2)) + " mn TL";

  function row(e, D) {
    const [lab, cls] = ST[e.status];
    const poz = T.S / 10, mx = e.max_pos_mn == null ? null : e.max_pos_mn * 1e6;
    const buyuk = mx != null && poz > mx;
    const poztxt = e.status === "elenen" ? "" : (mx == null ? "<li>Hacim verisi yok.</li>" :
      `<li>Pozisyon ${mnfmt(poz / 1e6)} · azami (hacmin %${D.params.adv_pct}'u) ${mnfmt(e.max_pos_mn)} ${buyuk ? '<b class="down">→ çok büyük, en fazla ' + mnfmt(e.max_pos_mn) + " al</b>" : "→ uygun"}</li>`);
    let right = "";
    if (e.status === "kapandi") right = `<span class="${sgn(e.ret_net)}">${pct(e.ret_net, 1)}</span><div class="meta">net (brüt ${pct(e.ret, 1)})</div>`;
    else if (e.status === "portfoyde") right = `<span class="${sgn(e.ret)}">${pct(e.ret, 1)}</span><div class="meta">gün ${e.gun}</div>`;
    else if (e.status === "yarin") right = `<b>%${nf(e.verim, 1)}</b><div class="meta">verim</div>`;
    else right = `<div class="meta">%${e.verim == null ? "—" : nf(e.verim, 1)}</div>`;
    const tag = e.live ? '<span class="tag">canlı</span>' : "";
    return `<details class="row"><summary>
      <div><span class="badge ${cls}">${lab}</span><span class="sym">${e.symbol}</span>${tag}
        <div class="meta">duyuru ${dmy(e.ann)} · ex ${dmy(e.ex)} · verim %${e.verim == null ? "—" : nf(e.verim, 1)}</div></div>
      <div class="px">${right}</div></summary>
      <div class="detail"><ul class="why">
        <li>${e.name}</li>
        <li>KAP brüt kâr payı ${nf(e.brut, 3)} TL/pay · giriş ${dmy(e.entry_date)} kapanış ${e.entry_px == null ? "—" : nf(e.entry_px)}${e.px_proxy ? " (son kapanış, giriş fiyatı yarın belli olur)" : ""}</li>
        ${e.status === "elenen" ? `<li><b>Neden elendi:</b> ${e.why}</li>` :
          `<li>Çıkış: <b>${dmy(e.exit_date)}</b> kapanış (ex ${dmy(e.ex)} öncesi) · ex'e ${e.lead} gün vardı</li>${poztxt}`}
        <li><a href="https://www.kap.org.tr/tr/Bildirim/${e.no}" target="_blank" rel="noopener">KAP bildirimi</a></li></ul></div></details>`;
  }

  function render() {
    const D = data && data.temettu;
    if (!D) { el("tmMsg").style.display = "block"; el("tmMsg").textContent = "Temettü verisi şu an yok."; return; }
    const B = D.backtest;
    el("tmBt").innerHTML = `<b>Geçmiş test (N=10 dilim, boştaki dilim BIST 100'de):</b> yıllık yaklaşık <b>+%${B.yillik}</b> vs BIST 100 +%${B.xu} (fark ≈ +${B.fark} puan; %1 maliyetle +${B.fark_pahali}; hacim sınırıyla +${nf(B.fark_tavan, 1)}). ${B.yil_yil_ustte}, en büyük düşüş ${B.mdd}. Kapasite: ${B.kapasite}.`;
    const cnt = { "Giriş yarın": D.n_yarin, "Portföyde": D.n_portfoy, "Kapandı": D.n_kapandi, "Elenen": D.n_elenen };
    const map = { "Giriş yarın": "yarin", "Portföyde": "portfoyde", "Kapandı": "kapandi", "Elenen": "elenen" };
    el("tmChips").innerHTML = Object.keys(cnt).map(t => `<button aria-pressed="${t === T.chip}" data-t="${t}">${t} (${cnt[t]})</button>`).join("");
    const list = D.entries.filter(e => e.status === map[T.chip]);
    el("tmList").innerHTML = list.slice(0, T.shown).map(e => row(e, D)).join("");
    el("tmMore").hidden = list.length <= T.shown;
    el("tmMsg").style.display = list.length ? "none" : "block";
    el("tmMsg").textContent = T.chip === "Giriş yarın" && !D.sezon_ici ? "Şu an sezon dışı (duyurular 10 Şubat – 10 Temmuz arası değerlendirilir). Sezon açılınca yarın girilecekler burada çıkar."
      : "Bu filtrede kayıt yok.";
    const o = D.kapanan_ozet;
    el("tmStats").innerHTML = `<div class="card"><div class="grid2">
        <div>Veri tarihi<b>${dmy(D.data_date)}</b>${D.has_live ? "canlı tarama açık" : "canlı tarama dosyası yok"}</div>
        <div>Kapanan işlemler${o ? `<b class="${sgn(o.ort)}">${pct(o.ort, 1)}</b>ortalama net, ${o.n} işlem, kazanan %${nf(o.kaz, 0)}` : "<b>—</b>5'ten az işlem"}</div></div>
      <div class="edge">Kapanan işlemler son ~400 günün KAP kayıtlarından geriye dönük hesaplanır (simülasyon); "canlı" etiketli olanlar ${dmy(D.params.canli_baslangic)} sonrası gerçek duyurulardır. Az işlemde (10'dan az) ortalamaya güvenme: asıl kanıt tüm olaylarda yıllık fark.</div></div>`;
  }

  el("tmChips").addEventListener("click", e => { const t = e.target.dataset.t; if (t) { T.chip = t; T.shown = 30; render(); } });
  el("tmMore").onclick = () => { T.shown += 30; render(); };
  el("tmS").addEventListener("input", e => { T.S = Math.max(0, Number(e.target.value) || 0); render(); });

  const _tab = window.tab;
  window.tab = function (which) {
    _tab(which);
    el("p-temettu").hidden = which !== "temettu";
    el("t-temettu").setAttribute("aria-selected", which === "temettu");
  };
  el("t-temettu").onclick = () => window.tab("temettu");
  let seen = null;
  setInterval(() => { if (data !== seen) { seen = data; if (data) render(); } }, 400);
})();
