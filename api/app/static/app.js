// Ndërfaqja: JavaScript i thjeshtë që thërret API-në me fetch(). Pa framework, pa build.

let perdoruesi = JSON.parse(sessionStorage.getItem("perdoruesi") || "null");
let grafiket = [];

// ---------- Ndihmëse ----------

// Çdo tekst nga serveri kalon nga esc() para se të futet në HTML (mbrojtje nga XSS).
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const euro = (v) => Number(v).toLocaleString("sq-AL", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " €";
const numer = (v) => Number(v).toLocaleString("sq-AL");
const data = (v) => v ? new Date(v).toLocaleString("sq-AL", {dateStyle: "short", timeStyle: "short"}) : "";
// Të drejtat sipas rolit (auth.py). Këtu vetëm fshehin butonat. Kontrolli bëhet në server.
const ka = (...rolet) => rolet.includes(perdoruesi?.roli);
const mundMenaxhoje = () => ka("admin", "menaxher");
const mundFurnizoje = () => ka("admin", "menaxher", "depoist");
const mundShese = () => ka("admin", "menaxher", "punonjes");

async function api(rruga, {metoda = "GET", trupi} = {}) {
  const r = await fetch("/api" + rruga, {
    method: metoda,
    headers: {"Content-Type": "application/json", ...(perdoruesi ? {Authorization: "Bearer " + perdoruesi.token} : {})},
    body: trupi ? JSON.stringify(trupi) : undefined,
  });
  if (r.status === 401 && perdoruesi) { dil(); throw new Error("Sesioni skadoi"); }
  if (r.status === 204) return null;
  if (r.ok && r.headers.get("Content-Type")?.startsWith("text/csv")) return r.blob();
  const json = await r.json().catch(() => ({gabim: `Serveri ktheu një përgjigje të papritur (${r.status})`}));
  if (!r.ok) {
    const fushat = json.fushat ? ": " + Object.entries(json.fushat).map(([k, v]) => `${k} – ${v}`).join("; ") : "";
    throw new Error(json.gabim + fushat);
  }
  return json;
}

async function shkarkoCsv(butoni, emri, filtrat = {}) {
  butoni.disabled = true;
  try {
    const skedari = await api("/" + emri + "?" + new URLSearchParams({...filtrat, eksporto: true}));
    const lidhja = document.createElement("a");
    lidhja.href = URL.createObjectURL(skedari);
    lidhja.download = emri + ".csv";
    lidhja.click();
    setTimeout(() => URL.revokeObjectURL(lidhja.href), 1000);
  } catch (err) {
    njofto(err.message, true);
  } finally {
    butoni.disabled = false;
  }
}

function njofto(teksti, gabim = false) {
  const el = document.getElementById("njoftimi");
  el.textContent = teksti;
  el.className = "njoftim" + (gabim ? " gabim" : "");
  el.hidden = false;
  clearTimeout(njofto.t);
  njofto.t = setTimeout(() => (el.hidden = true), 3500);
}

// ---------- Kyçja ----------

document.getElementById("forma-hyrjes").onsubmit = async (e) => {
  e.preventDefault();
  document.getElementById("gabimi-hyrjes").textContent = "";
  try {
    perdoruesi = await api("/hyrje", {metoda: "POST", trupi: Object.fromEntries(new FormData(e.target))});
    sessionStorage.setItem("perdoruesi", JSON.stringify(perdoruesi));
    nis();
  } catch (err) {
    document.getElementById("gabimi-hyrjes").textContent = err.message;
  }
};

function dil() {
  document.getElementById("dritarja").close();
  perdoruesi = null;
  sessionStorage.removeItem("perdoruesi");
  location.hash = "";
  nis();
}
document.getElementById("dil").onclick = dil;

// ---------- Navigimi ----------

// Faqet dhe rolet që i shohin
const FAQET = {
  paneli:      {titulli: "Paneli",      rolet: ["admin", "menaxher"], shfaq: faqjaPaneli},
  produktet:   {titulli: "Produktet",   rolet: ["admin", "menaxher", "punonjes", "depoist"], shfaq: faqjaProduktet},
  furnizimet:  {titulli: "Furnizimet",  rolet: ["admin", "menaxher", "depoist"], shfaq: faqjaFurnizimet},
  furnitoret:  {titulli: "Furnitorët",  rolet: ["admin", "menaxher"], shfaq: faqjaFurnitoret},
  shitjet:     {titulli: "Shitjet",     rolet: ["admin", "menaxher", "punonjes"], shfaq: faqjaShitjet},
  alarmet:     {titulli: "Alarmet",     rolet: ["admin", "menaxher", "punonjes", "depoist"], shfaq: faqjaAlarmet},
  parashikimi: {titulli: "Parashikimi", rolet: ["admin", "menaxher"], shfaq: faqjaParashikimi},
  importet:    {titulli: "Importet",    rolet: ["admin", "menaxher"], shfaq: faqjaImportet},
  perdoruesit: {titulli: "Përdoruesit", rolet: ["admin"], shfaq: faqjaPerdoruesit},
};
const lejohet = (id) => FAQET[id]?.rolet.includes(perdoruesi?.roli);

function nis() {
  document.getElementById("hyrja").hidden = !!perdoruesi;
  document.getElementById("aplikacioni").hidden = !perdoruesi;
  if (!perdoruesi) return;
  document.getElementById("perdoruesi").textContent = `${perdoruesi.username} (${perdoruesi.roli})`;
  document.getElementById("menyja").innerHTML = Object.entries(FAQET)
    .filter(([id]) => lejohet(id))
    .map(([id, f]) => `<a href="#${id}" data-id="${id}">${f.titulli}</a>`).join("");
  shfaqFaqen();
}

async function shfaqFaqen() {
  if (!perdoruesi) return;
  document.getElementById("dritarja").close();
  let id = location.hash.slice(1);
  if (!lejohet(id)) id = mundMenaxhoje() ? "paneli" : "produktet";
  document.querySelectorAll("#menyja a").forEach((a) => a.classList.toggle("aktiv", a.dataset.id === id));
  grafiket.forEach((g) => g.destroy());
  grafiket = [];
  // Çdo faqe merr hapësirën e vet, edhe kur një kërkesë e mëparshme ende po ngarkohet.
  const faqja = document.createElement("div");
  document.getElementById("faqja").replaceChildren(faqja);
  faqja.innerHTML = "<p class='zbehur'>Duke u ngarkuar…</p>";
  try {
    await FAQET[id].shfaq(faqja);
  } catch (err) {
    faqja.innerHTML = `<p class="gabim">${esc(err.message)}</p>`;
  }
}
window.onhashchange = shfaqFaqen;

// ---------- Paneli ----------

// Një alarm mund të ndryshojë pak pasi është hapur paneli.
setInterval(async () => {
  const treguesi = document.getElementById("nr-alarme");
  if (!treguesi || !mundMenaxhoje() || document.hidden) return;
  try {
    const r = await api("/alarmet/numri");
    treguesi.textContent = r.numri;
  } catch {
    treguesi.textContent = "–";
  }
}, 5000);

async function faqjaPaneli(el, filtrat = {}) {
  const kategorite = await api("/kategorite");
  const p = await api("/paneli?" + new URLSearchParams(Object.entries(filtrat).filter(([, v]) => v)));
  if (!el.isConnected) return;
  grafiket.forEach((g) => g.destroy());
  grafiket = [];
  el.innerHTML = `
    <h2>Gjendja e stokut</h2>
    <div class="tregues" id="gjendja-stokut">
      <div class="karta">Numri i produkteve<b>${numer(p.stoku.produkte)}</b></div>
      <div class="karta">Sasia totale në stok<b>${numer(p.stoku.njesite)}</b></div>
      <div class="karta">Vlera totale e stokut<b>${euro(p.stoku.vlera)}</b></div>
      <div class="karta">Produktet jashtë stokut<b class="${p.stoku.jashte ? "mungese" : ""}">${numer(p.stoku.jashte)}</b></div>
    </div>
    <div class="karta">
      <h3>Stoku sipas kategorive</h3>
      <div class="grafiku-stokut"><canvas id="g-stoku" role="img" aria-label="${esc(p.stoku.kategorite.map((k) => k.emri + ' ' + k.njesite).join(', '))}"></canvas></div>
    </div>
    <h2>Shitjet</h2>
    <form class="rresht" id="filtrat">
      <label>Nga <input type="date" name="nga" value="${esc(filtrat.nga)}"></label>
      <label>Deri <input type="date" name="deri" value="${esc(filtrat.deri)}"></label>
      <label>Kategoria <select name="kategoria_id"><option value="">Të gjitha</option>
        ${kategorite.map((k) => `<option value="${k.id}" ${k.id == filtrat.kategoria_id ? "selected" : ""}>${esc(k.emri)}</option>`).join("")}
      </select></label>
      <button>Filtro</button>
      <span class="zbehur">Periudha fillestare është 30 ditë · ${p.ms} ms${p.nga_cache ? " · nga cache" : ""}</span>
    </form>
    <div class="tregues">
      <div class="karta">Të ardhurat<b>${euro(p.totali.te_ardhurat)}</b></div>
      <div class="karta">Njësi të shitura<b>${numer(p.totali.njesite)}</b></div>
      <div class="karta">Fatura<b>${numer(p.totali.faturat)}</b></div>
      <div class="karta">Alarme të hapura<b id="nr-alarme" aria-live="polite">${p.alarme_te_hapura}</b></div>
    </div>
    <div class="dy">
      <div class="karta"><h3>Të ardhurat ditore</h3><canvas id="g-ditet" height="120"></canvas></div>
      <div class="karta"><h3>Sipas kategorisë</h3><canvas id="g-kategorite" height="240"></canvas></div>
    </div>
    <div class="karta"><h3>10 produktet më të shitura</h3>
      <table><tr><th>Produkti</th><th class="num">Njësi</th><th class="num">Të ardhura</th></tr>
      ${p.top_produktet.map((r) => `<tr><td>${esc(r.emri)}</td><td class="num">${numer(r.njesite)}</td><td class="num">${euro(r.te_ardhurat)}</td></tr>`).join("")}
      </table></div>`;
  document.getElementById("filtrat").onsubmit = (e) => {
    e.preventDefault();
    faqjaPaneli(el, Object.fromEntries(new FormData(e.target))).catch((err) => njofto(err.message, true));
  };
  grafiket.push(new Chart(el.querySelector("#g-stoku"), {
    type: "bar",
    data: {labels: p.stoku.kategorite.map((k) => k.emri), datasets: [{
      label: "Njësi në stok", data: p.stoku.kategorite.map((k) => k.njesite),
      backgroundColor: "#3265cb", borderRadius: 4, maxBarThickness: 68,
    }]},
    options: {maintainAspectRatio: false, plugins: {legend: {display: false}},
      scales: {y: {beginAtZero: true, ticks: {precision: 0}}, x: {grid: {display: false}}}},
  }));
  grafiket.push(new Chart(document.getElementById("g-ditet"), {
    type: "line",
    data: {labels: p.ditet.map((d) => d.dita), datasets: [{data: p.ditet.map((d) => d.te_ardhurat), borderColor: "#2457d6", pointRadius: 0}]},
    options: {plugins: {legend: {display: false}}},
  }));
  grafiket.push(new Chart(document.getElementById("g-kategorite"), {
    type: "bar",
    data: {labels: p.kategorite.map((k) => k.emri), datasets: [{data: p.kategorite.map((k) => k.te_ardhurat), backgroundColor: "#2457d6"}]},
    options: {indexAxis: "y", plugins: {legend: {display: false}}},
  }));
}

// ---------- Produktet ----------

async function faqjaProduktet(el, kerko = "") {
  const [produktet, kategorite] = await Promise.all([api("/produktet"), api("/kategorite")]);
  if (!el.isConnected) return;
  el.innerHTML = `
    <h2>Produktet</h2>
    <div class="rresht">
      <label>Kërko <input id="kerko" value="${esc(kerko)}" placeholder="emri ose SKU"></label>
      ${mundMenaxhoje() ? `<button id="shto">+ Produkt i ri</button>` : ""}
      <button class="dyte" id="csv">Eksporto CSV</button>
    </div>
    <div id="forma"></div>
    <div class="karta historiku" id="lista-produkteve"><table>
      <thead><tr><th>SKU</th><th>Emri</th><th>Kategoria</th><th class="num">Çmimi</th><th class="num">Stoku</th><th class="num">Pragu</th><th class="num">Veprimet</th></tr></thead>
      <tbody>${produktet.map((p) => `<tr>
        <td data-etiketa="SKU">${esc(p.sku)}</td><td data-etiketa="Emri">${esc(p.emri)}</td><td data-etiketa="Kategoria">${esc(p.kategoria)}</td>
        <td data-etiketa="Çmimi" class="num">${euro(p.cmimi)}</td>
        <td data-etiketa="Stoku" class="num">${p.stoku <= p.pragu_min ? `<span class="etiketa kuq">${p.stoku}</span>` : p.stoku}</td>
        <td data-etiketa="Pragu" class="num">${p.pragu_min}</td>
        <td class="num"><div class="butonat">
          ${mundShese() ? `<button class="vogel" data-shit="${p.id}" ${!p.stoku ? "disabled" : ""}>Shit</button>` : ""}
          ${mundFurnizoje() ? `<button class="vogel dyte" data-furnizo="${p.id}">Furnizo</button>` : ""}
          ${mundMenaxhoje() ? `<button class="vogel dyte" data-ndrysho="${p.id}">Ndrysho</button>
             <button class="vogel rrezik" data-fshij="${p.id}">Fshij</button>` : ""}
        </div></td></tr>`).join("")}</tbody>
    </table></div>`;

  const rifresko = () => faqjaProduktet(el, el.querySelector("#kerko").value);
  el.querySelector("#csv").onclick = (e) => shkarkoCsv(e.currentTarget, "produktet", {kerko: el.querySelector("#kerko").value.trim()});
  const veprim = async (fn, mesazhi) => {
    try { await fn(); njofto(mesazhi); rifresko(); } catch (err) { njofto(err.message, true); }
  };
  el.querySelector("#kerko").oninput = (e) => {
    const kerkimi = e.target.value.trim().toLowerCase();
    el.querySelectorAll("#lista-produkteve tr").forEach((r) => {
      if (r.rowIndex) r.hidden = ![r.cells[0], r.cells[1]].some((q) => q.textContent.toLowerCase().includes(kerkimi));
    });
  };
  if (kerko) el.querySelector("#kerko").dispatchEvent(new Event("input"));
  if (mundMenaxhoje()) document.getElementById("shto").onclick = () => formaProduktit(kategorite, null, rifresko);

  el.querySelectorAll("[data-shit]").forEach((b) => (b.onclick = () => formaShitjes(rifresko, b.dataset.shit)));
  el.querySelectorAll("[data-furnizo]").forEach((b) => (b.onclick = () => formaFurnizimit(rifresko, b.dataset.furnizo)));
  el.querySelectorAll("[data-ndrysho]").forEach((b) => (b.onclick = () =>
    formaProduktit(kategorite, produktet.find((p) => p.id == b.dataset.ndrysho), rifresko)));
  el.querySelectorAll("[data-fshij]").forEach((b) => (b.onclick = () => {
    if (confirm("Ta fshij produktin?")) veprim(() => api(`/produktet/${b.dataset.fshij}`, {metoda: "DELETE"}), "Produkti u fshi");
  }));
}

function formaProduktit(kategorite, p, pasRuajtjes) {
  const vendi = document.getElementById("forma");
  vendi.innerHTML = `
    <form class="karta rresht">
      <label>SKU <input name="sku" value="${esc(p?.sku)}" placeholder="USH-010" required></label>
      <label>Emri <input name="emri" value="${esc(p?.emri)}" required></label>
      <label>Kategoria <select name="kategoria_id">
        ${kategorite.map((k) => `<option value="${k.id}" ${k.id === p?.kategoria_id ? "selected" : ""}>${esc(k.emri)}</option>`).join("")}
      </select></label>
      <label>Çmimi (€) <input name="cmimi" value="${esc(p?.cmimi)}" required></label>
      <label>Pragu minimal <input name="pragu_min" type="number" value="${p?.pragu_min ?? 10}"></label>
      <button>${p ? "Ruaj ndryshimet" : "Shto"}</button>
      <button type="button" class="dyte" id="anulo">Anulo</button>
    </form>`;
  document.getElementById("anulo").onclick = () => (vendi.innerHTML = "");
  vendi.querySelector("form").onsubmit = async (e) => {
    e.preventDefault();
    const trupi = Object.fromEntries(new FormData(e.target));
    try {
      await api(p ? `/produktet/${p.id}` : "/produktet", {metoda: p ? "PUT" : "POST", trupi});
      njofto("Produkti u ruajt");
      pasRuajtjes();
    } catch (err) {
      njofto(err.message, true);    // p.sh. "Të dhëna të pavlefshme: cmimi – ..."
    }
  };
}

// ---------- Historiku i furnizimeve ----------

async function faqjaFurnizimet(el) {
  const [produktet, furnitoret] = await Promise.all([api("/produktet"), api("/furnitoret")]);
  el.innerHTML = `
    <div class="kreu">
      <h2>Furnizimet</h2>
      <div class="butonat">
        <button class="dyte" id="csv">Eksporto CSV</button>
        <button id="furnizo">+ Furnizim i ri</button>
      </div>
    </div>
    ${mundMenaxhoje() ? "" : '<p class="zbehur">Këtu shfaqen vetëm furnizimet e tua.</p>'}
    <form class="rresht" id="filtrat-furnizime">
      <label>Produkti <select name="produkt_id"><option value="">Të gjitha produktet</option>
        ${opsionetProdukteve(produktet)}
      </select></label>
      <label>Furnitori <select name="furnitor_id"><option value="">Të gjithë furnitorët</option>
        ${furnitoret.map((f) => `<option value="${f.id}">${esc(f.emri)}</option>`).join("")}
      </select></label>
      <label>Nga <input type="date" name="nga"></label>
      <label>Deri <input type="date" name="deri"></label>
      <button>Filtro</button>
      <button type="reset" class="dyte">Pastro filtrat</button>
    </form>
    <div class="karta historiku" id="hyrjet" aria-live="polite"></div>`;
  const forma = el.querySelector("#filtrat-furnizime");
  const hyrjet = el.querySelector("#hyrjet");
  let filtrat = {};
  el.querySelector("#furnizo").onclick = () => formaFurnizimit(() => ngarko(1), filtrat.produkt_id);
  el.querySelector("#csv").onclick = (e) => shkarkoCsv(e.currentTarget, "furnizimet", filtrat);

  async function ngarko(faqja) {
    hyrjet.textContent = "Duke u ngarkuar…";
    try {
      const r = await api("/furnizimet?" + new URLSearchParams({...filtrat, faqja}));
      const faqet = Math.ceil(r.totali.numri / r.per_faqe);
      if (!r.furnizimet.length) {
        hyrjet.textContent = "Nuk u gjet asnjë furnizim.";
        return;
      }
      hyrjet.innerHTML = `
        <h3>${numer(r.totali.numri)} ${r.totali.numri === 1 ? "furnizim" : "furnizime"} · ${numer(r.totali.njesite)} njësi</h3>
        <table>
          <thead><tr><th>Data dhe ora</th><th>SKU</th><th>Produkti</th><th>Furnitori</th><th class="num">Sasia</th><th>Regjistruar nga</th></tr></thead>
          <tbody>${r.furnizimet.map((f) => `<tr>
            <td data-etiketa="Data dhe ora">${data(f.data)}</td>
            <td data-etiketa="SKU">${esc(f.sku)}</td>
            <td data-etiketa="Produkti">${esc(f.produkti)}</td>
            <td data-etiketa="Furnitori">${esc(f.furnitori || "—")}</td>
            <td data-etiketa="Sasia" class="num">${numer(f.sasia)}</td>
            <td data-etiketa="Regjistruar nga">${esc(f.perdoruesi)}</td></tr>`).join("")}</tbody>
        </table>`;
      if (faqet > 1) {
        hyrjet.insertAdjacentHTML("beforeend", `
          <div class="faqet">
            <button class="dyte" id="para" ${faqja === 1 ? "disabled" : ""}>Më parë</button>
            Faqja ${faqja} nga ${faqet}
            <button class="dyte" id="pas" ${faqja === faqet ? "disabled" : ""}>Më tej</button>
          </div>`);
        hyrjet.querySelector("#para").onclick = () => ngarko(faqja - 1);
        hyrjet.querySelector("#pas").onclick = () => ngarko(faqja + 1);
      }
    } catch (err) {
      hyrjet.textContent = err.message;
    }
  }

  forma.onsubmit = (e) => {
    e.preventDefault();
    filtrat = Object.fromEntries([...new FormData(forma)].filter(([, v]) => v));
    ngarko(1);
  };
  forma.onreset = () => { filtrat = {}; ngarko(1); };
  await ngarko(1);
}

// ---------- Shitjet dhe alarmet ----------

async function faqjaShitjet(el) {
  const shitjet = await api("/shitjet");
  const faturat = new Map();
  for (const s of shitjet) {
    if (!faturat.has(s.fatura)) faturat.set(s.fatura, {...s, artikujt: [], totali: 0});
    const f = faturat.get(s.fatura);
    f.artikujt.push(s);
    f.totali += Math.round(s.vlera * 100);
  }
  el.innerHTML = `
    <div class="kreu">
      <h2>Shitjet</h2>
      <div class="butonat">
        <button class="dyte" id="csv">Eksporto CSV</button>
        <button id="fatura">+ Shitje e re</button>
      </div>
    </div>
    <p class="zbehur">${mundMenaxhoje() ? "50 faturat e fundit." : "50 faturat e tua të fundit."} CSV përfshin të gjithë historikun e lejuar.</p>
    <div class="karta historiku"><table>
      <thead><tr><th>Data dhe ora</th><th>Fatura</th><th>Artikujt</th><th class="num">Totali</th><th>Burimi</th><th>Shitësi</th></tr></thead>
      <tbody>${[...faturat.values()].map((f) => `<tr>
        <td data-etiketa="Data dhe ora">${data(f.data)}</td><td data-etiketa="Fatura">${esc(f.fatura)}</td>
        <td data-etiketa="Artikujt"><div>${f.artikujt.map((s) => `<div>${s.sasia} × ${esc(s.produkti)} · ${euro(s.vlera)}</div>`).join("")}</div></td>
        <td data-etiketa="Totali" class="num"><b>${euro(f.totali / 100)}</b></td>
        <td data-etiketa="Burimi">${esc(f.burimi)}</td><td data-etiketa="Shitësi">${esc(f.shitesi || "—")}</td></tr>`).join("")}</tbody>
    </table>${faturat.size ? "" : "<p class='zbehur'>Nuk ka shitje të regjistruara.</p>"}</div>`;
  el.querySelector("#fatura").onclick = () => formaShitjes(() => faqjaShitjet(el));
  el.querySelector("#csv").onclick = (e) => shkarkoCsv(e.currentTarget, "shitjet");
}

async function faqjaAlarmet(el) {
  const alarmet = await api("/alarmet");
  el.innerHTML = `
    <h2>Alarmet e stokut</h2>
    <p class="zbehur">Krijohen automatikisht nga konsumatori i Kafka-s kur stoku bie në pragun minimal ose më poshtë.</p>
    <div class="karta"><table>
      <tr><th>Statusi</th><th>Produkti</th><th class="num">Stoku kur u hap</th><th class="num">Stoku tani</th><th class="num">Pragu</th><th>Hapur</th><th>Mbyllur</th></tr>
      ${alarmet.map((a) => `<tr>
        <td>${a.mbyllur ? `<span class="etiketa gjelber">mbyllur</span>` : `<span class="etiketa kuq">hapur</span>`}</td>
        <td>${esc(a.sku)} ${esc(a.emri)}</td><td class="num">${a.stoku}</td><td class="num">${a.stoku_tani}</td>
        <td class="num">${a.pragu_min}</td><td>${data(a.hapur)}</td><td>${data(a.mbyllur)}</td></tr>`).join("")}
    </table></div>`;
}

// ---------- Rezultatet e Spark-ut dhe ML-së ----------

async function faqjaParashikimi(el) {
  const r = await api("/parashikimet");
  if (!r.modeli) {
    el.innerHTML = "<h2>Parashikimi</h2><p>Ende nuk ka rezultate. Ekzekuto: <code>docker compose run --rm spark</code></p>";
    return;
  }
  const m = r.modeli.rezultati;
  el.innerHTML = `
    <h2>Parashikimi i kërkesës (28 ditë)</h2>
    <div class="tregues">
      <div class="karta">Modeli<b>${esc(m.modeli)}</b></div>
      <div class="karta">Gabimi mesatar i modelit<b>${m.mae_modeli} copë</b></div>
      <div class="karta">Gabimi i metodës bazë<b>${m.mae_baza_mesatarja_28} copë</b></div>
      <div class="karta">Trajnuar më<b style="font-size:16px">${data(r.modeli.koha)}</b></div>
    </div>
    <div class="dy">
      <div class="karta"><h3>Sa duhet porositur</h3><table>
        <tr><th>Produkti</th><th>ABC</th><th class="num">Stoku</th><th class="num">Pragu</th><th class="num">Parashikimi 28 ditë</th><th class="num">Porosit</th></tr>
        ${r.produktet.map((p) => `<tr><td>${esc(p.emri)}</td><td><span class="etiketa">${p.klasa_abc}</span></td>
          <td class="num">${p.stoku}</td><td class="num">${p.pragu_min}</td><td class="num">${p.sasia_28}</td>
          <td class="num"><b>${p.rekomandimi}</b></td></tr>`).join("")}
      </table></div>
      <div class="karta"><h3>Blihen bashkë (FP-Growth)</h3><table>
        <tr><th>Kush blen</th><th>blen edhe</th><th class="num">Gjasa</th></tr>
        ${r.bashke_blihen.map((b) => `<tr><td>${esc(b.produkti_a)}</td><td>${esc(b.produkti_b)}</td>
          <td class="num">${Math.round(b.besueshmeria * 100)}%</td></tr>`).join("")}
      </table>
      <p class="zbehur">A = produktet që sjellin 80% të të ardhurave, B = 15% e radhës, C = pjesa tjetër.</p></div>
    </div>`;
}

async function faqjaImportet(el) {
  const r = await api("/importet");
  el.innerHTML = `
    <h2>Importet e CSV-ve (Spark ETL)</h2>
    <p class="zbehur">Vendos një CSV në dosjen <code>data/</code> dhe ekzekuto <code>docker compose run --rm spark</code>.</p>
    <div class="karta"><table>
      <tr><th>Koha</th><th>Skedari</th><th class="num">Lexuar</th><th class="num">Pranuar</th><th class="num">Të reja</th><th>Refuzuar</th><th class="num">Sekonda</th></tr>
      ${r.ekzekutimet.map((e) => { const x = e.rezultati; return `<tr><td>${data(e.koha)}</td><td>${esc(x.skedari)}</td>
        <td class="num">${numer(x.lexuar)}</td><td class="num">${numer(x.pranuar)}</td><td class="num">${numer(x.shtuar_te_reja)}</td>
        <td>${Object.entries(x.refuzuar).map(([k, v]) => `${esc(k)}: ${v}`).join("<br>")}</td><td class="num">${x.sekonda}</td></tr>`; }).join("")}
    </table></div>
    <div class="karta"><h3>Rreshtat e refuzuar (30 të fundit)</h3><table>
      <tr><th>Skedari</th><th>Arsyeja</th><th>Rreshti origjinal</th></tr>
      ${r.refuzimet.map((x) => `<tr><td>${esc(x.skedari)}</td><td>${esc(x.arsyeja)}</td><td><code>${esc(x.rreshti)}</code></td></tr>`).join("")}
    </table></div>`;
}

// ---------- Përdoruesit (vetëm admini) ----------

async function faqjaPerdoruesit(el) {
  const perdoruesit = await api("/perdoruesit");
  el.innerHTML = `
    <h2>Përdoruesit</h2>
    <form class="karta rresht" id="perdorues-i-ri">
      <label>Përdoruesi <input name="username" placeholder="p.sh. arta.k" required></label>
      <label>Fjalëkalimi <input name="password" type="password" minlength="8" placeholder="së paku 8 karaktere" required></label>
      <label>Roli <select name="roli">
        <option value="punonjes">punonjes</option><option value="depoist">depoist</option>
        <option value="menaxher">menaxher</option><option value="admin">admin</option>
      </select></label>
      <button>Shto përdorues</button>
    </form>
    <div class="karta"><table>
      <tr><th>Përdoruesi</th><th>Roli</th><th></th></tr>
      ${perdoruesit.map((u) => `<tr><td>${esc(u.username)}</td><td><span class="etiketa">${esc(u.roli)}</span></td>
        <td class="num">${u.username === perdoruesi.username ? "<span class='zbehur'>ti</span>"
          : `<button class="vogel rrezik" data-fshij="${u.id}">Fshij</button>`}</td></tr>`).join("")}
    </table></div>`;
  document.getElementById("perdorues-i-ri").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/perdoruesit", {metoda: "POST", trupi: Object.fromEntries(new FormData(e.target))});
      njofto("Përdoruesi u shtua");
      faqjaPerdoruesit(el);
    } catch (err) { njofto(err.message, true); }
  };
  el.querySelectorAll("[data-fshij]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Ta fshij përdoruesin?")) return;
    try {
      await api(`/perdoruesit/${b.dataset.fshij}`, {metoda: "DELETE"});
      njofto("Përdoruesi u fshi");
      faqjaPerdoruesit(el);
    } catch (err) { njofto(err.message, true); }
  }));
}

nis();
