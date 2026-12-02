// deger.js - "Değer" sekmesi (ucuz + kaliteli, 20 hisse). index.html'deki data, $, nf, pct, sgn, spark ve tab'ı kullanır. onay.js'den SONRA yüklenmeli.
(function () {
  const sec = document.getElementById("p-deger");
  if (!sec || !document.getElementById("t-deger")) return;
  sec.innerHTML = `
    <div class="good"><b>Değer</b> (bilanço verisi): <b>ucuz ve kaliteli şirketler.</b> Her bilanço döneminden sonra hisseler üç ölçüye göre sıralanır: <b>PD/DD</b> (piyasa değeri / özkaynak, düşük iyi), <b>F/K</b> (yıllıklandırılmış net kâra göre, düşük iyi) ve <b>ROE</b> (özkaynak kârlılığı, yüksek iyi). Üçünün ortalama sırası en iyi olan <b>20 hisse</b> eşit ağırlıkla alınır, bir sonraki bilanço dönemine kadar tutulur (yılda yaklaşık 4 kez değişir). Hızlı al-sat sinyali değil, <b>aylar süren bir portföy</b>.</div>
    <div class="good"><b>Geçmiş test</b> (Mayıs 2020 - Aralık 2026, 27 liste değişimi, işlem maliyeti %0,8): bu 20 hisselik portföy yılda ortalama yaklaşık <b>%61</b> kazandırdı; aynı dönemde tüm likit hisseler %45, BIST 100 %44. Dönemlerin %70'inde tüm hisselerin ortalamasını geçti. Fark iki yarı dönemde de görüldü.</div>
    <div class="warn"><b>Önce bunu bil.</b> (1) Getirinin büyük kısmı <b>2022'den</b> geldi (+%276); 2022 çıkarılınca yıllık getiri yaklaşık %34'e düşüyor, evren ise %23. Yine önde ama fark küçülüyor. (2) <b>Düşüşü azaltmıyor:</b> en kötü dönemde portföy yaklaşık %41 geriledi, tüm hisseler %47. 2026'da portföy şu ana kadar -%23, BIST 100 ise -%1; yani endeksin gerisinde kaldığı yıllar da var. (3) Test, hisse sayılarını <b>bugünkü haliyle</b> geriye uyguladı ve bugün işlem gören hisselerle yapıldı (batanlar yok), bu yüzden iyimser. (4) Çok düşük PD/DD'li hisselerin bir kısmı holding ve gayrimenkul şirketleri; bunların özkaynağı defter değeriyle şişkin olabilir, "ucuz" görünmesi gerçek ucuzluk olmayabilir. (5) Asıl kanıt <b>bundan sonrası</b>: liste ilk kez 02.12.2026'da yayımlandı, sekme o günden itibaren canlı takip eder. Birkaç bilanço dönemi izlenmeden sonuca güvenme. Komisyonsuz, kapanışlara göredir. Yatırım tavsiyesi değildir.</div>
    <div id="dgnow"></div>
    <div id="dgbt"></div>
    <div id="dgarsiv"></div>
    <div id="dglist"></div>
    <div class="msg" id="dgmsg">Yükleniyor…</div>`;

  const B = { last: null };
  const dmy = s => s ? s.split("-").reverse().join(".") : "";
  const el = id => document.getElementById(id);

  function chart(D) {
    const S = [[D.port, "var(--buy)", "20 hisse"], [D.evren, "#9aa0a6", "Tüm likit hisseler"], [D.xu100, "#d9a441", "BIST 100"]]
      .filter(s => s[0] && s[0].length > 1);
    if (!S.length) return "";
    const all = S.flatMap(s => s[0].map(v => v == null ? 0 : v));
    const mn = Math.min(0, ...all), mx = Math.max(0, ...all), span = mx - mn || 1;
    const y = v => (46 - ((v == null ? 0 : v) - mn) / span * 42).toFixed(1);
    const zero = y(0);
    const lines = S.map(([p, c]) => {
      const pts = p.map((v, i) => `${(i / (p.length - 1) * 200).toFixed(1)},${y(v)}`).join(" ");
      return `<polyline points="${pts}" fill="none" stroke="${c}" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>`;
    }).join("");
    const leg = S.map(([p, c, n]) => `<span style="color:${c}">&#9632;</span> ${n} ${pct(p[p.length - 1], 1)}`).join(" &nbsp; ");
    return `<svg class="spark" viewBox="0 0 200 50" preserveAspectRatio="none" aria-hidden="true" style="width:100%;height:90px">
      <line x1="0" y1="${zero}" x2="200" y2="${zero}" stroke="#888" stroke-width="1" stroke-dasharray="3 3" vector-effect="non-scaling-stroke" opacity="0.5"/>${lines}</svg>
      <div class="meta">${leg}</div>`;
  }

  function row(r) {
    return `<details class="row"><summary>
      <div><span class="badge BEKLE">Listede</span><span class="sym">${r.symbol}</span>
        <div class="meta">PD/DD ${nf(r.pddd, 2)} · F/K ${nf(r.fk, 1)} · ROE %${nf(r.roe, 1)} · giriş ${nf(r.entry)}</div></div>
      <div class="px"><span class="${sgn(r.ret)}">${pct(r.ret, 1)}</span><div class="meta">${nf(r.price)}</div></div>
    </summary>
    <div class="detail">${r.spark && r.spark.length > 1 ? spark(r.spark) : ""}
      <ul class="why"><li>Giriş fiyatı ${nf(r.entry)} (liste yayım günü kapanışı), şu an ${nf(r.price)}, getiri ${pct(r.ret, 1)}.</li>
      <li>PD/DD ${nf(r.pddd, 2)}: piyasa değeri özkaynağın yaklaşık %${nf(r.pddd * 100, 0)}'ı. F/K ${nf(r.fk, 1)}. ROE %${nf(r.roe, 1)}.</li>
      <li>Çok düşük PD/DD ve F/K, şirketin gerçekten ucuz olduğu anlamına gelmeyebilir (bilanço kalemleri, holding/GYO etkisi). Bilançoyu kendin de kontrol et.</li></ul></div></details>`;
  }

  function render() {
    const D = data && data.deger;
    if (!data) return;
    if (!D) { el("dgmsg").style.display = "block"; el("dgmsg").textContent = "Değer verisi şu an yok. Birkaç dakika sonra tekrar dene."; return; }
    el("dgmsg").style.display = "none";
    const N = D.now || {};
    const fark = (N.port == null || N.evren == null) ? null : Math.round((N.port - N.evren) * 100) / 100;
    el("dgnow").innerHTML = `<div class="card"><b>Güncel liste</b> (${D.donem} bilançosu, liste tarihi ${dmy(D.rebalance_date)}). Giriş: <b>${dmy(D.giris)}</b> kapanışı, ${D.days} işlem günü geçti.
      <div class="grid2">
        <div>20 hisse<b class="${sgn(N.port)}">${pct(N.port, 1)}</b>giriş gününden beri</div>
        <div>Tüm likit hisseler<b class="${sgn(N.evren)}">${pct(N.evren, 1)}</b>fark <span class="${sgn(fark)}">${pct(fark, 1)}</span> puan</div>
        <div>BIST 100<b class="${sgn(N.xu100)}">${pct(N.xu100, 1)}</b>aynı sürede</div></div>
      ${chart(D)}
      <div class="edge">İlk günlerde fark çok oynak olur ve bir şey anlatmaz. Sonraki bilanço dönemine kadar tutulur, liste yeni dönemde değişir. Güncelleme: ${dmy((D.updated || "").slice(0, 10))}.</div></div>`;

    const T = D.backtest;
    if (T && T.uk20) {
      const yrs = Object.keys(T.uk20.yil || {});
      const cell = v => v == null ? "—" : `<span class="${sgn(v)}">${pct(v, 0)}</span>`;
      el("dgbt").innerHTML = `<div class="card"><b>Geçmiş test özeti</b> (${dmy(T.baslangic)} - ${dmy(T.bitis)}, ${T.rebalance} liste, ${T.n} hisse, maliyet %${nf(T.maliyet * 100, 1)})
        <table><tr><th></th><th>20 hisse</th><th>Evren</th><th>BIST 100</th></tr>
        <tr><td>Yıllık getiri</td><td><b>${pct(T.uk20.yillik, 1)}</b></td><td>${pct(T.evren.yillik, 1)}</td><td>${pct(T.xu100.yillik, 1)}</td></tr>
        <tr><td>2022 hariç yıllık</td><td><b>${pct(T.uk20.ex2022, 1)}</b></td><td>${pct(T.evren.ex2022, 1)}</td><td>${pct(T.xu100.ex2022, 1)}</td></tr>
        <tr><td>En derin düşüş</td><td>${pct(T.uk20.dd, 1)}</td><td>${pct(T.evren.dd, 1)}</td><td>${pct(T.xu100.dd, 1)}</td></tr>
        <tr><td>Toplam katsayı</td><td>${nf(T.uk20.x, 1)}x</td><td>${nf(T.evren.x, 1)}x</td><td>${nf(T.xu100.x, 1)}x</td></tr>
        ${yrs.map(y => `<tr><td>${y}</td><td>${cell(T.uk20.yil[y])}</td><td>${cell((T.evren.yil || {})[y])}</td><td>${cell((T.xu100.yil || {})[y])}</td></tr>`).join("")}</table>
        <div class="edge">Evreyi geçen dönem oranı: %${nf(T.gecen_donem, 0)}. Test bugünkü hisse sayılarını ve bugün işlem gören hisseleri kullanır (iyimser). 2022 olağanüstü yıl, tek başına sonucu çok etkiliyor.</div></div>`;
    } else el("dgbt").innerHTML = "";

    const A = D.arsiv || [];
    el("dgarsiv").innerHTML = A.length ? `<div class="card"><b>Önceki listeler (canlı)</b>
      <table><tr><th>Giriş</th><th>20 hisse</th><th>Evren</th><th>BIST 100</th></tr>
      ${A.map(a => `<tr><td>${dmy(a.giris)}${a.bitis ? " - " + dmy(a.bitis) : ""}</td><td><b class="${sgn(a.port)}">${pct(a.port, 1)}</b></td><td>${pct(a.evren, 1)}</td><td>${pct(a.xu100, 1)}</td></tr>`).join("")}</table></div>` : "";

    el("dglist").innerHTML = `<div class="card"><b>Listedeki ${(D.rows || []).length} hisse</b> (getiriye göre sıralı, giriş gününden beri). Detay için dokun.</div>` + (D.rows || []).map(row).join("");
  }

  const _tab = window.tab;
  window.tab = function (which) {
    _tab(which);
    el("p-deger").hidden = which !== "deger";
    el("t-deger").setAttribute("aria-selected", which === "deger");
  };
  el("t-deger").onclick = () => window.tab("deger");

  // data her yenilemede yeni nesne olur; değişince yeniden çiz
  setInterval(() => { if (data && data !== B.last) { B.last = data; render(); } }, 500);
})();
