// fon.js - "Fon Radarı" ve "Sürekli Alınan" sekmeleri. index.html'deki nf, pct, sgn ve tab'ı kullanır.
(function () {
  const AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
  const el = id => document.getElementById(id);
  const dmy = s => s ? s.split("-").reverse().join(".") : "";
  const ad = d => AY[Number(d.slice(5)) - 1] + " " + d.slice(0, 4);
  const yz = v => v == null ? "—" : `<b class="${sgn(v)}">${pct(v, 1)}</b>`;
  const veri = fetch("fon_radar.json", { cache: "no-store" }).then(r => r.json());

  const oz = (o, t) => !o ? "" : `<div>${t}<b class="${o.fark == null ? "" : sgn(o.fark)}">${o.fark == null ? "—" : (o.fark > 0 ? "+" : "") + nf(o.fark, 1) + " puan"}</b>${o.n} ay${o.n ? `, ${o.arti} tanesi artıda` : ""}</div>`;

  function row(h) {
    const s = h.seri >= 2 ? `<span class="tag">${h.seri >= 3 ? "3+ aydır" : "2 aydır"} alınıyor</span>` : "";
    return `<details class="row"><summary>
      <div><span class="badge AL">net +${h.net}</span><span class="sym">${h.s}</span>${s}
        <div class="meta">${h.artiran} fon artırdı · ${h.azaltan} azalttı</div></div>
      <div class="px">${yz(h.ret)}<div class="meta">girişten beri</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Hisseyi tutan (ya da bu ay çıkan) fon: ${h.tutan}. İlk kez alan fon: ${h.giren}.</li></ul></div></details>`;
  }

  // kimlik: "fon" (net >= 5 listesinin tamamı) ya da "seri" (bunlardan üst üste alınanlar)
  function sekme(kimlik, seriMi, aciklama, uyari) {
    const sec = el("p-" + kimlik);
    if (!sec) return;
    sec.innerHTML = `
      <div class="good">${aciklama}</div>
      <div class="warn">${uyari}</div>
      <div id="${kimlik}Stats"></div>
      <div class="chips" id="${kimlik}Chips"></div>
      <div id="${kimlik}List"></div>
      <div class="msg" id="${kimlik}Msg">Yükleniyor…</div>`;
    let D = null, secAy = null;

    function render() {
      const L = D.lists.find(x => x.donem === secAy) || D.lists[0];
      if (!L) { el(kimlik + "Msg").textContent = "Henüz liste yok."; return; }
      el(kimlik + "Msg").style.display = "none";
      const hisseler = seriMi ? L.hisseler.filter(h => h.seri >= 2).sort((a, b) => b.seri - a.seri || b.net - a.net) : L.hisseler;
      const durum = !L.giris ? "Giriş bir sonraki kapanışta" : `Giriş ${dmy(L.giris)} · ${L.bitti ? "21 gün doldu" : "gün " + L.gun + "/21"}`;
      const o = D.ozet;
      const genel = seriMi
        ? `<div class="grid2">${oz(o.canli2, "Canlı · 2+ ay")}${oz(o.canli3, "Canlı · 3+ ay")}${oz(o.gecmis2, "Geçmiş · 2+ ay")}${oz(o.gecmis3, "Geçmiş · 3+ ay")}</div>`
        : `<div class="grid2">${oz(o.canli, "Canlı")}${oz(o.gecmis, "Geçmiş (test)")}</div>`;
      const satir = (t, g) => g ? `<tr><td>${t}</td><td>${yz(g.getiri)}</td><td>${yz(L.piyasa)}</td><td>${yz(g.fark)}</td></tr>` : "";
      const G = L.gruplar || {};
      const satirlar = seriMi
        ? satir(G["2"] ? `2+ ay (${G["2"].n})` : "", G["2"]) + satir(G["3"] ? `3+ ay (${G["3"].n})` : "", G["3"])
        : satir(`${L.hisseler.length} hisse`, L);
      el(kimlik + "Stats").innerHTML = `<div class="card"><b style="font-size:14px">Piyasaya göre ortalama fark (biten aylar)</b>
          ${genel}
          <div class="edge">Kıyas: aynı günlerde tüm hisselerin ortalaması. Listeden %0,8 maliyet düşülür. Veri: ${dmy(D.updated)}.</div></div>
        <div class="card"><b>${ad(L.donem)} portföyleri</b> ${L.canli ? '<span class="tag">canlı</span>' : '<span class="tag">geçmiş</span>'}
          <div class="meta">${durum} · ${L.n_fon} fon karşılaştırıldı</div>
          ${satirlar ? `<table><tr><th></th><th>Liste</th><th>Piyasa</th><th>Fark</th></tr>${satirlar}</table>` : '<div class="meta">Bu ay için seri ölçecek geçmiş yok.</div>'}</div>`;
      el(kimlik + "Chips").innerHTML = D.lists.map(x =>
        `<button aria-pressed="${x.donem === L.donem}" data-d="${x.donem}">${ad(x.donem)}</button>`).join("");
      el(kimlik + "List").innerHTML = hisseler.map(row).join("") || '<div class="msg">Bu ay şartı sağlayan hisse yok.</div>';
    }

    el(kimlik + "Chips").addEventListener("click", e => { const d = e.target.dataset.d; if (d) { secAy = d; render(); } });
    veri.then(d => { D = d; render(); }).catch(() => { el(kimlik + "Msg").textContent = "Fon verisi yüklenemedi."; });

    const _tab = window.tab;
    window.tab = function (which) {
      _tab(which);
      el("p-" + kimlik).hidden = which !== kimlik;
      el("t-" + kimlik).setAttribute("aria-selected", which === kimlik);
    };
    el("t-" + kimlik).onclick = () => window.tab(kimlik);
  }

  sekme("fon", false,
    `<b>Fon Radarı</b>: KAP'a aylık portföy raporu veren hisse fonlarından, bir önceki aya göre hisseyi <b>artıran fon sayısı eksi azaltan fon sayısı 5 ve üstü</b> olanlar. Giriş, liste görülebilir olduktan sonraki ilk kapanış; süre <b>21 işlem günü</b>. Liste ayda bir yenilenir (ayın 12'si civarı).`,
    `<b>Deneme aşamasında.</b> Geçmiş test yalnız 12 ay: liste, benzer yükselmiş ama fonların almadığı hisselerden 1 ayda yaklaşık 2 puan iyi çıktı. Bu kural birkaç denemenin içinden sonuçlara bakılarak seçildi, yani geçmiş sonuç iyimser olabilir. Asıl kanıt <b>"canlı"</b> listeler. Raporlar geç yayınlanır; fonlar bu arada satmış olabilir. Her rapor okunamıyor. Yatırım tavsiyesi değildir.`);

  sekme("seri", true,
    `<b>Sürekli Alınan</b>: Fon Radarı listesinde olup (bu ay net +5 ve üstü) <b>önceki ayda da net alınan</b> hisseler. "2 aydır": bu ay ve geçen ay; "3+ aydır": en az üç aydır üst üste (önceki aylarda net +1 yeter). Giriş ve süre Fon Radarı ile aynı.`,
    `<b>Deneme aşamasında, kanıt zayıf.</b> Geçmiş testte benzer hisselere göre 1 ayda: 2+ ay yaklaşık +2 puan (Fon Radarı'nın tamamından belirgin iyi değil), 3+ ay yaklaşık +5 puan. Ama 3+ ay listesi ayda ortalama yalnız <b>3 hisse</b>; tek bir hisse sonucu çok oynatır ve sonuç istatistik olarak kesin değil. Birkaç kural denendikten sonra seçildi. Yatırım tavsiyesi değildir.`);
})();
