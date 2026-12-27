// fon.js - "Fon Radarı" sekmesi. index.html'deki nf, pct, sgn ve tab'ı kullanır.
(function () {
  const sec = document.getElementById("p-fon");
  if (!sec) return;
  sec.innerHTML = `
    <div class="good"><b>Fon Radarı</b>: KAP'a aylık portföy raporu veren hisse fonlarından, bir önceki aya göre hisseyi <b>artıran fon sayısı eksi azaltan fon sayısı 5 ve üstü</b> olanlar. Giriş, liste görülebilir olduktan sonraki ilk kapanış; süre <b>21 işlem günü</b>. Liste ayda bir yenilenir (ayın 12'si civarı).</div>
    <div class="warn"><b>Deneme aşamasında.</b> Geçmiş test yalnız 12 ay: liste, benzer yükselmiş ama fonların almadığı hisselerden 1 ayda yaklaşık 2 puan iyi çıktı. Bu kural birkaç denemenin içinden sonuçlara bakılarak seçildi, yani geçmiş sonuç iyimser olabilir. Asıl kanıt <b>"canlı"</b> listeler. Raporlar geç yayınlanır; fonlar bu arada satmış olabilir. Her rapor okunamıyor. Yatırım tavsiyesi değildir.</div>
    <div id="fonStats"></div>
    <div class="chips" id="fonChips"></div>
    <div id="fonList"></div>
    <div class="msg" id="fonMsg">Yükleniyor…</div>`;

  const el = id => document.getElementById(id);
  const dmy = s => s ? s.split("-").reverse().join(".") : "";
  const AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
  const ad = d => AY[Number(d.slice(5)) - 1] + " " + d.slice(0, 4);
  const yz = v => v == null ? "—" : `<b class="${sgn(v)}">${pct(v, 1)}</b>`;
  let D = null, sec_ay = null;

  function row(h) {
    return `<details class="row"><summary>
      <div><span class="badge AL">net +${h.net}</span><span class="sym">${h.s}</span>
        <div class="meta">${h.artiran} fon artırdı · ${h.azaltan} azalttı</div></div>
      <div class="px">${yz(h.ret)}<div class="meta">girişten beri</div></div>
    </summary><div class="detail"><ul class="why">
      <li>Hisseyi tutan (ya da bu ay çıkan) fon: ${h.tutan}. İlk kez alan fon: ${h.giren}.</li></ul></div></details>`;
  }

  function render() {
    const L = D.lists.find(x => x.donem === sec_ay) || D.lists[0];
    if (!L) { el("fonMsg").textContent = "Henüz liste yok."; return; }
    el("fonMsg").style.display = "none";
    const oz = (o, t) => `<div>${t}<b class="${o.fark == null ? "" : sgn(o.fark)}">${o.fark == null ? "—" : (o.fark > 0 ? "+" : "") + nf(o.fark, 1) + " puan"}</b>${o.n} ay${o.n ? `, ${o.arti} tanesi artıda` : ""}</div>`;
    const durum = !L.giris ? "Giriş bir sonraki kapanışta" : `Giriş ${dmy(L.giris)} · ${L.bitti ? "21 gün doldu" : "gün " + L.gun + "/21"}`;
    el("fonStats").innerHTML = `<div class="card"><b style="font-size:14px">Piyasaya göre ortalama fark (biten aylar)</b>
        <div class="grid2">${oz(D.ozet.canli, "Canlı")}${oz(D.ozet.gecmis, "Geçmiş (test)")}</div>
        <div class="edge">Kıyas: aynı günlerde tüm hisselerin ortalaması. Listeden %0,8 maliyet düşülür. Veri: ${dmy(D.updated)}.</div></div>
      <div class="card"><b>${ad(L.donem)} portföyleri</b> ${L.canli ? '<span class="tag">canlı</span>' : '<span class="tag">geçmiş</span>'}
        <div class="meta">${durum} · ${L.n_fon} fon karşılaştırıldı</div>
        <table><tr><th></th><th>Liste</th><th>Piyasa</th><th>Fark</th></tr>
          <tr><td>${L.hisseler.length} hisse</td><td>${yz(L.getiri)}</td><td>${yz(L.piyasa)}</td><td>${yz(L.fark)}</td></tr></table></div>`;
    el("fonChips").innerHTML = D.lists.map(x =>
      `<button aria-pressed="${x.donem === L.donem}" data-d="${x.donem}">${ad(x.donem)}</button>`).join("");
    el("fonList").innerHTML = L.hisseler.map(row).join("") || '<div class="msg">Bu ay şartı sağlayan hisse yok.</div>';
  }

  el("fonChips").addEventListener("click", e => { const d = e.target.dataset.d; if (d) { sec_ay = d; render(); } });
  fetch("fon_radar.json", { cache: "no-store" })
    .then(r => r.json())
    .then(d => { D = d; render(); })
    .catch(() => { el("fonMsg").textContent = "Fon verisi yüklenemedi."; });

  const _tab = window.tab;
  window.tab = function (which) {
    _tab(which);
    el("p-fon").hidden = which !== "fon";
    el("t-fon").setAttribute("aria-selected", which === "fon");
  };
  el("t-fon").onclick = () => window.tab("fon");
})();
