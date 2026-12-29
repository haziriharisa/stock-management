// Menaxhimi i furnitorëve për administratorin dhe menaxherin.
async function faqjaFurnitoret(el, kerko = "") {
  const furnitoret = await api("/furnitoret");
  el.innerHTML = `
    <div class="kreu">
      <h2>Furnitorët</h2>
      <button id="shto-furnitor">+ Furnitor i ri</button>
    </div>
    <div class="rresht">
      <label>Kërko furnitor
        <input type="search" id="kerkimi" placeholder="Emri, emaili ose telefoni" value="${esc(kerko)}">
      </label>
    </div>
    <div class="karta historiku">
      <table>
        <thead><tr><th>ID</th><th>Furnitori</th><th>Emaili</th><th>Telefoni</th><th>Adresa</th><th class="num">Veprimet</th></tr></thead>
        <tbody></tbody>
      </table>
      <p class="zbehur" hidden>Nuk u gjet asnjë furnitor.</p>
    </div>`;
  const input = el.querySelector("#kerkimi");
  const rifresko = () => faqjaFurnitoret(el, input.value);
  const tabela = el.querySelector("tbody");

  function filtro() {
    const termi = input.value.trim().toLowerCase();
    const lista = furnitoret.filter((f) => [f.emri, f.email, f.telefoni, f.adresa].some((v) => v.toLowerCase().includes(termi)));
    el.querySelector("p").hidden = lista.length > 0;
    tabela.innerHTML = lista.map((f) => `<tr>
      <td data-etiketa="ID">${f.id}</td><td data-etiketa="Furnitori"><b>${esc(f.emri)}</b></td>
      <td data-etiketa="Emaili">${esc(f.email)}</td><td data-etiketa="Telefoni">${esc(f.telefoni)}</td>
      <td data-etiketa="Adresa">${esc(f.adresa)}</td>
      <td class="num" data-etiketa="Veprimet"><div class="butonat">
        <button class="vogel dyte" data-ndrysho="${f.id}">Ndrysho</button>
        <button class="vogel rrezik" data-fshij="${f.id}">Fshij</button>
      </div></td></tr>`).join("");
  }
  input.oninput = filtro;
  el.querySelector("#shto-furnitor").onclick = () => formaFurnitorit(() => faqjaFurnitoret(el));
  tabela.onclick = async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const f = furnitoret.find((f) => f.id == (b.dataset.ndrysho || b.dataset.fshij));
    if (b.dataset.ndrysho) return formaFurnitorit(rifresko, f);
    if (!confirm(`Ta fshini furnitorin “${f.emri}”?`)) return;
    try {
      await api(`/furnitoret/${f.id}`, {metoda: "DELETE"});
      njofto("Furnitori u fshi");
      await rifresko();
    } catch (err) { njofto(err.message, true); }
  };
  filtro();
}

function formaFurnitorit(rifresko, f = null) {
  hapFormen(f ? "Ndrysho furnitorin" : "Furnitor i ri", `
    <label>Emri<input name="emri" minlength="2" maxlength="100" value="${esc(f?.emri)}" required></label>
    <label>Emaili<input type="email" name="email" maxlength="254" value="${esc(f?.email)}" required></label>
    <label>Telefoni<input type="tel" name="telefoni" placeholder="+383 44 000 000" minlength="7" maxlength="30" value="${esc(f?.telefoni)}" required></label>
    <label>Adresa<input name="adresa" minlength="2" maxlength="200" value="${esc(f?.adresa)}" required></label>`,
    async (forma) => {
      await api(f ? `/furnitoret/${f.id}` : "/furnitoret", {
        metoda: f ? "PUT" : "POST", trupi: Object.fromEntries(new FormData(forma)),
      });
      return "Furnitori u ruajt";
    }, rifresko);
}
