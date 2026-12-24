// Ndërfaqja: JavaScript i thjeshtë që thërret API-në me fetch(). Pa framework, pa build.

let perdoruesi = JSON.parse(sessionStorage.getItem("perdoruesi") || "null");
let grafiket = [];

// ---------- Ndihmëse ----------

// Çdo tekst nga serveri kalon nga esc() para se të futet në HTML (mbrojtje nga XSS).
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const euro = (v) => Number(v).toLocaleString("sq-AL", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " €";
const numer = (v) => Number(v).toLocaleString("sq-AL");
const data = (v) => v ? new Date(v).toLocaleString("sq-AL", {dateStyle: "short", timeStyle: "short"}) : "";
// Të drejtat sipas rolit (të njëjtat si në server, main.py). Këtu vetëm fshehin butonat; kontrolli i vërtetë bëhet në server.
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
  const json = await r.json().catch(() => ({gabim: `Serveri ktheu një përgjigje të papritur (${r.status})`}));
  if (!r.ok) {
    const fushat = json.fushat ? ": " + Object.entries(json.fushat).map(([k, v]) => `${k} – ${v}`).join("; ") : "";
    throw new Error(json.gabim + fushat);
  }
  return json;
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
  let id = location.hash.slice(1);
  if (!lejohet(id)) id = mundMenaxhoje() ? "paneli" : "produktet";
  document.querySelectorAll("#menyja a").forEach((a) => a.classList.toggle("aktiv", a.dataset.id === id));
  grafiket.forEach((g) => g.destroy());
  grafiket = [];
  const faqja = document.getElementById("faqja");
  faqja.innerHTML = "<p class='zbehur'>Duke u ngarkuar…</p>";
  try {
    await FAQET[id].shfaq(faqja);
  } catch (err) {
    faqja.innerHTML = `<p class="gabim">${esc(err.message)}</p>`;
  }
}
window.onhashchange = shfaqFaqen;

// ---------- Paneli ----------

async function faqjaPaneli(el, filtrat = {}) {
  const kategorite = await api("/kategorite");
  const p = await api("/paneli?" + new URLSearchParams(Object.entries(filtrat).filter(([, v]) => v)));
  el.innerHTML = `
    <h2>Paneli</h2>
    <form class="rresht" id="filtrat">
      <label>Nga <input type="date" name="nga" value="${esc(filtrat.nga)}"></label>
      <label>Deri <input type="date" name="deri" value="${esc(filtrat.deri)}"></label>
      <label>Kategoria <select name="kategoria_id"><option value="">Të gjitha</option>
        ${kategorite.map((k) => `<option value="${k.id}" ${k.id == filtrat.kategoria_id ? "selected" : ""}>${esc(k.emri)}</option>`).join("")}
      </select></label>
      <button>Filtro</button>
      <span class="zbehur">Pyetja: ${p.nga_cache ? "nga cache" : p.ms + " ms"} · pa filtër: 30 ditët e fundit</span>
    </form>
    <div class="tregues">
      <div class="karta">Të ardhurat<b>${euro(p.totali.te_ardhurat)}</b></div>
      <div class="karta">Njësi të shitura<b>${numer(p.totali.njesite)}</b></div>
      <div class="karta">Fatura<b>${numer(p.totali.faturat)}</b></div>
      <div class="karta">Alarme të hapura<b>${p.alarme_te_hapura}</b></div>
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
  const [produktet, kategorite] = await Promise.all([api("/produktet?kerko=" + encodeURIComponent(kerko)), api("/kategorite")]);
  el.innerHTML = `
    <h2>Produktet</h2>
    <div class="rresht">
      <label>Kërko <input id="kerko" value="${esc(kerko)}" placeholder="emri ose SKU"></label>
      ${mundMenaxhoje() ? `<button id="shto">+ Produkt i ri</button>` : ""}
    </div>
    <div id="forma"></div>
    <div class="karta"><table>
      <tr><th>SKU</th><th>Emri</th><th>Kategoria</th><th class="num">Çmimi</th><th class="num">Stoku</th><th class="num">Pragu</th><th></th></tr>
      ${produktet.map((p) => `<tr>
        <td>${esc(p.sku)}</td><td>${esc(p.emri)}</td><td>${esc(p.kategoria)}</td>
        <td class="num">${euro(p.cmimi)}</td>
        <td class="num">${p.ka_alarm ? `<span class="etiketa kuq">${p.stoku}</span>` : p.stoku}</td>
        <td class="num">${p.pragu_min}</td>
        <td class="num">
          ${mundShese() ? `<button class="vogel" data-shit="${p.id}">Shit</button>` : ""}
          ${mundFurnizoje() ? `<button class="vogel dyte" data-furnizo="${p.id}">Furnizo</button>` : ""}
          ${mundMenaxhoje() ? `<button class="vogel dyte" data-ndrysho="${p.id}">Ndrysho</button>
             <button class="vogel rrezik" data-fshij="${p.id}">Fshij</button>` : ""}
        </td></tr>`).join("")}
    </table></div>`;

  const rifresko = () => faqjaProduktet(el, document.getElementById("kerko").value);
  const veprim = async (fn, mesazhi) => {
    try { await fn(); njofto(mesazhi); rifresko(); } catch (err) { njofto(err.message, true); }
  };
  document.getElementById("kerko").onchange = rifresko;
  if (mundMenaxhoje()) document.getElementById("shto").onclick = () => formaProduktit(kategorite, null, rifresko);

  el.querySelectorAll("[data-shit]").forEach((b) => (b.onclick = () => {
    const sasia = Number(prompt("Sa copë?", "1"));
    if (sasia) veprim(() => api("/shitjet", {metoda: "POST", trupi: {produkt_id: Number(b.dataset.shit), sasia}}), "Shitja u regjistrua");
  }));
  el.querySelectorAll("[data-furnizo]").forEach((b) => (b.onclick = () => {
    const sasia = Number(prompt("Sa copë hynë në depo?", "10"));
    if (sasia) veprim(() => api(`/produktet/${b.dataset.furnizo}/furnizim`, {metoda: "POST", trupi: {sasia}}), "Stoku u shtua");
  }));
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

// ---------- Shitjet dhe alarmet ----------

async function faqjaShitjet(el) {
  const shitjet = await api("/shitjet");
  el.innerHTML = `
    <h2>Shitjet e fundit</h2>
    <p class="zbehur">${mundMenaxhoje() ? "Të gjitha shitjet." : "Vetëm shitjet e tua."} Shitje e re: faqja Produktet → Shit.</p>
    <div class="karta"><table>
      <tr><th>Data</th><th>Fatura</th><th>Produkti</th><th class="num">Sasia</th><th class="num">Vlera</th><th>Burimi</th><th>Shitësi</th></tr>
      ${shitjet.map((s) => `<tr><td>${data(s.data)}</td><td>${esc(s.fatura)}</td><td>${esc(s.produkti)}</td>
        <td class="num">${s.sasia}</td><td class="num">${euro(s.vlera)}</td><td>${esc(s.burimi)}</td><td>${esc(s.shitesi)}</td></tr>`).join("")}
    </table></div>`;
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
        <tr><th>Produkti</th><th>ABC</th><th class="num">Stoku</th><th class="num">Parashikimi 28 ditë</th><th class="num">Porosit</th></tr>
        ${r.produktet.map((p) => `<tr><td>${esc(p.emri)}</td><td><span class="etiketa">${p.klasa_abc}</span></td>
          <td class="num">${p.stoku}</td><td class="num">${p.sasia_28}</td>
          <td class="num"><b>${p.rekomandimi || "–"}</b></td></tr>`).join("")}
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
