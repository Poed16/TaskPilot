/*
 * TaskPilot — fereastra de confirmare (în locul lui confirm() din browser).
 *
 * Pe butonul de trimitere sau pe formular:
 *   data-confirma="Textul întrebării"            (obligatoriu)
 *   data-confirma-titlu="Titlul ferestrei"
 *   data-confirma-buton="Textul butonului de confirmare"
 *   data-confirma-tip="pericol"                  (buton roșu, pentru ștergeri)
 *   data-confirma-sablon="id"                    (un <template> cu detalii afișate în fereastră;
 *                                                 dacă el conține [data-blocheaza], confirmarea nu
 *                                                 e posibilă — se afișează doar motivul)
 * Fără JavaScript formularul se trimite direct; serverul verifică oricum totul.
 */
(() => {
  let dialog = null;

  const construieste = () => {
    dialog = document.createElement("dialog");
    dialog.className = "confirmare";
    dialog.setAttribute("aria-labelledby", "confirmare-titlu");
    dialog.innerHTML = `
      <form method="dialog" class="confirmare-corp">
        <div class="confirmare-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path class="confirmare-icon-ok" d="M12 3.5 4.5 6.5v5c0 4.4 3.1 7.9 7.5 9 4.4-1.1 7.5-4.6 7.5-9v-5L12 3.5Z"/>
            <path class="confirmare-icon-ok" d="m9 12 2.2 2.2L15.5 10"/>
            <path class="confirmare-icon-pericol" d="M12 4 2.8 19.5h18.4L12 4Z"/>
            <path class="confirmare-icon-pericol" d="M12 10v4.2M12 17.2v.1"/>
          </svg>
        </div>
        <div class="confirmare-text">
          <h2 id="confirmare-titlu"></h2>
          <p class="confirmare-mesaj"></p>
          <div class="confirmare-detalii"></div>
        </div>
        <div class="confirmare-butoane">
          <button class="btn ghost" value="nu" type="submit" data-actiune="">Renunță</button>
          <button class="btn confirmare-da" value="da" type="submit" data-actiune=""></button>
        </div>
      </form>`;
    document.body.appendChild(dialog);
    // click pe fundalul întunecat = renunță
    dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close("nu"); });
  };

  const intreaba = (sursa) => new Promise((raspunde) => {
    if (!dialog) construieste();
    const d = sursa.dataset;
    const pericol = d.confirmaTip === "pericol";
    dialog.classList.toggle("pericol", pericol);
    dialog.querySelector("#confirmare-titlu").textContent = d.confirmaTitlu || "Confirmi?";
    dialog.querySelector(".confirmare-mesaj").textContent = d.confirma;

    const detalii = dialog.querySelector(".confirmare-detalii");
    detalii.replaceChildren();
    const sablon = d.confirmaSablon && document.getElementById(d.confirmaSablon);
    if (sablon) detalii.appendChild(sablon.content.cloneNode(true));
    const blocat = !!detalii.querySelector("[data-blocheaza]");

    const da = dialog.querySelector(".confirmare-da");
    da.textContent = d.confirmaButon || "Confirmă";
    da.classList.toggle("danger", pericol);
    da.hidden = blocat;
    dialog.querySelector('[value="nu"]').textContent = blocat ? "Închide" : "Renunță";

    dialog.returnValue = "";
    dialog.addEventListener("close", () => raspunde(dialog.returnValue === "da"), { once: true });
    dialog.showModal();
    // la ștergeri, focusul pornește pe „Renunță”: Enter din greșeală nu șterge nimic
    (pericol || blocat ? dialog.querySelector('[value="nu"]') : da).focus();
  });

  document.addEventListener("submit", async (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement) || form.method === "dialog") return;
    const sursa = [e.submitter, form].find((el) => el && el.dataset && "confirma" in el.dataset);
    if (!sursa || form.dataset.confirmat === "1") return;
    if (typeof HTMLDialogElement !== "function") return;  // browser foarte vechi: trimite direct
    e.preventDefault();
    if (!(await intreaba(sursa))) return;
    form.dataset.confirmat = "1";
    form.requestSubmit(e.submitter && form.contains(e.submitter) ? e.submitter : undefined);
    delete form.dataset.confirmat;
  }, true);
})();
