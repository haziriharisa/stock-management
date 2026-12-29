// Formularët përdorin të njëjtën dritare HTML për ruajtjen, anulimin dhe gabimet.
function hapFormen(titulli, permbajtja, ruaj, rifresko) {
  const dritarja = document.getElementById("dritarja");
  dritarja.innerHTML = `
    <form>
      <h2 id="titulli-formes">${titulli}</h2>
      ${permbajtja}
      <div class="gabim" role="alert" hidden></div>
      <div class="veprimet">
        <button type="button" class="dyte" id="anulo-formen">Anulo</button>
        <button type="submit">Ruaj</button>
      </div>
    </form>`;
  const forma = dritarja.querySelector("form");
  const gabimi = forma.querySelector(".gabim");
  const butoni = forma.querySelector("[type=submit]");
  forma.querySelector("#anulo-formen").onclick = () => dritarja.close();
  forma.onsubmit = async (e) => {
    e.preventDefault();
    if (butoni.disabled) return;
    butoni.disabled = true;
    gabimi.hidden = true;
    try {
      const mesazhi = await ruaj(forma);
      dritarja.close();
      njofto(mesazhi);
    } catch (err) {
      gabimi.textContent = err.message;
      gabimi.hidden = false;
      butoni.disabled = false;
      return;
    }
    try { await rifresko(); } catch (err) { njofto(err.message, true); }
  };
  dritarja.showModal();
  return forma;
}

function opsionetProdukteve(produktet, id) {
  return produktet.map((p) => `<option value="${p.id}" ${p.id == id ? "selected" : ""}>
    ${esc(p.sku)} · ${esc(p.emri)}</option>`).join("");
}

async function formaFurnizimit(rifresko, id = "") {
  try {
    const [produktet, furnitoret] = await Promise.all([api("/produktet"), api("/furnitoret")]);
    const forma = hapFormen("Regjistro furnizim", `
      <label>Produkti
        <select name="produkt_id" required><option value="">Zgjidh produktin</option>
          ${opsionetProdukteve(produktet, id)}</select>
      </label>
      <label>Furnitori
        <select name="furnitor_id"><option value="">Pa furnitor</option>
          ${furnitoret.map((f) => `<option value="${f.id}">${esc(f.emri)}</option>`).join("")}</select>
      </label>
      <label>Sasia<input type="number" name="sasia" min="1" max="100000" step="1" required></label>
      <div class="zbehur" id="stoku-hyrje" aria-live="polite"></div>`,
      async (f) => {
        const hyrja = Object.fromEntries(new FormData(f));
        await api(`/produktet/${hyrja.produkt_id}/furnizim`, {metoda: "POST", trupi: {
          sasia: Number(hyrja.sasia), furnitor_id: Number(hyrja.furnitor_id) || null,
        }});
        return "Furnizimi u regjistrua";
      }, rifresko);
    forma.oninput = () => {
      const p = produktet.find((p) => p.id == forma.elements.produkt_id.value);
      const sasia = Number(forma.elements.sasia.value);
      forma.querySelector("#stoku-hyrje").textContent = p
        ? `Në stok: ${p.stoku}` + (forma.elements.sasia.validity.valid ? ` · Pas furnizimit: ${p.stoku + sasia}` : "")
        : "";
    };
    forma.oninput();
    if (id) forma.elements.sasia.focus();
  } catch (err) { njofto(err.message, true); }
}

async function formaShitjes(rifresko, id = "") {
  let produktet;
  try {
    produktet = (await api("/produktet")).filter((p) => p.stoku > 0);
  } catch (err) { njofto(err.message, true); return; }
  if (!produktet.length) { njofto("Nuk ka produkte në stok.", true); return; }

  const forma = hapFormen("Regjistro shitje", `
    <div id="artikujt"></div>
    <button class="dyte" type="button" id="shto-artikull">+ Shto produkt</button>
    <div class="totali">Totali i faturës <strong id="shuma" aria-live="polite"></strong></div>`,
    async (f) => {
      const artikujt = Array.from(f.querySelectorAll(".artikull"), (r) => ({
        produkt_id: Number(r.querySelector("select").value),
        sasia: Number(r.querySelector("input").value),
      }));
      const fatura = await api("/shitjet", {metoda: "POST", trupi: {artikujt}});
      return `Fatura u regjistrua · ${euro(fatura.totali)}`;
    }, rifresko);

  const lista = forma.querySelector("#artikujt");
  const shto = forma.querySelector("#shto-artikull");
  function llogarit() {
    let totali = 0;
    const zgjedhur = Array.from(lista.querySelectorAll("select"), (s) => s.value);
    for (const r of lista.children) {
      const zgjedhja = r.querySelector("select");
      const sasia = r.querySelector("input");
      const produkti = produktet.find((p) => p.id == zgjedhja.value);
      // Një rresht për produkt. Sasia ndryshohet në atë rresht.
      for (const opsioni of zgjedhja.options) {
        opsioni.disabled = opsioni.value !== zgjedhja.value && zgjedhur.includes(opsioni.value);
      }
      r.querySelector("button").hidden = lista.children.length === 1;
      sasia.max = produkti ? Math.min(produkti.stoku, 1000) : 1000;
      const vlera = produkti && sasia.validity.valid ? Math.round(produkti.cmimi * 100) * sasia.valueAsNumber : 0;
      totali += vlera;
      r.querySelector("small").textContent = produkti ? `${produkti.stoku} në stok · ${euro(produkti.cmimi)} për njësi` : "";
      r.querySelector("strong").textContent = euro(vlera / 100);
    }
    shto.disabled = lista.children.length >= produktet.length || zgjedhur.includes("");
    forma.querySelector("#shuma").textContent = euro(totali / 100);
  }

  function shtoArtikull(produktId = "") {
    const r = document.createElement("div");
    r.className = "artikull";
    r.innerHTML = `
      <label>Produkti<select required><option value="">Zgjidh produktin</option>${opsionetProdukteve(produktet, produktId)}</select></label>
      <label>Sasia<input type="number" value="1" min="1" step="1" required></label>
      <button type="button" class="dyte vogel">Hiq</button>
      <small class="zbehur"></small><strong></strong>`;
    r.querySelector("button").onclick = () => { r.remove(); llogarit(); };
    lista.append(r);
    llogarit();
    r.querySelector(produktId ? "input" : "select").focus();
  }

  lista.oninput = llogarit;
  shto.onclick = () => shtoArtikull();
  shtoArtikull(id);
}
