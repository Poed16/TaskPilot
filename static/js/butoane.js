/*
 * TaskPilot — butoane „vii”: pictogramă potrivită acțiunii + micro-animație.
 *
 * Butoanele și linkurile de acțiune (.btn, .link) sunt recunoscute după text
 * (Șterge, Editează, Salvează, Export ...). Li se adaugă o pictogramă SVG
 * inline, ale cărei părți sunt animate din CSS la hover (theme.css, secțiunea
 * „Butoane dinamice”). La click, butoanele primesc un efect scurt de apăsare.
 *
 * Șabloanele nu trebuie modificate: o acțiune nouă cu un verb cunoscut
 * primește automat pictograma. Pentru o excepție: data-actiune="nume" pe element
 * (sau data-actiune="" ca să nu primească nimic).
 */
(() => {
  const SVG = (corp) =>
    `<svg class="act-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${corp}</svg>`;

  // Părțile cu clasă (i-*) sunt cele animate.
  const ICONITE = {
    sterge: SVG('<g class="i-lid"><path d="M4 7h16"/><path d="M9.5 7V4.8h5V7"/></g>' +
      '<path d="M6.5 7.5 7.5 20h9l1-12.5"/><path d="M10.2 11v5.5M13.8 11v5.5"/>'),
    editeaza: SVG('<g class="i-pencil"><path d="M4 20h4L19.2 8.8a2.3 2.3 0 0 0-3.2-3.2L4.8 16.8 4 20Z"/>' +
      '<path d="m14.5 7 3 3"/></g>'),
    adauga: SVG('<g class="i-plus"><path d="M12 5v14M5 12h14"/></g>'),
    salveaza: SVG('<path class="i-check" d="m5 12.5 4.5 4.5L19 7"/>'),
    export: SVG('<g class="i-arrow"><path d="M12 4v11"/><path d="m7.5 10.5 4.5 4.5 4.5-4.5"/></g><path d="M5 20h14"/>'),
    import: SVG('<g class="i-arrow"><path d="M12 16V5"/><path d="m7.5 9.5 4.5-4.5 4.5 4.5"/></g><path d="M5 20h14"/>'),
    partajeaza: SVG('<path d="M18 14v5H5V6h5"/><g class="i-arrow"><path d="M14 4h6v6"/><path d="m20 4-8.5 8.5"/></g>'),
    deschide: SVG('<g class="i-arrow"><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></g>'),
    inapoi: SVG('<g class="i-arrow"><path d="M19 12H5"/><path d="m11 6-6 6 6 6"/></g>'),
    renunta: SVG('<g class="i-x"><path d="M6 6l12 12M18 6 6 18"/></g>'),
    cauta: SVG('<g class="i-search"><circle cx="11" cy="11" r="6"/><path d="m20 20-4.2-4.2"/></g>'),
    reseteaza: SVG('<g class="i-spin"><path d="M20 11.5A8 8 0 1 1 17.7 6"/><path d="M20 4v5h-5"/></g>'),
    trimite: SVG('<g class="i-arrow"><path d="M21 3 3 10.5l7.2 2.8L13 21l8-18Z"/><path d="m10.2 13.3 4.4-4.4"/></g>'),
    intra: SVG('<path d="M14 4h3.5A2.5 2.5 0 0 1 20 6.5v11a2.5 2.5 0 0 1-2.5 2.5H14"/>' +
      '<g class="i-arrow"><path d="M4 12h10"/><path d="m10 8 4 4-4 4"/></g>'),
  };

  // Ordinea contează: prima regulă potrivită câștigă. Sfârșitul cuvântului se
  // verifică cu (?!\p{L}) și flag-ul u, nu cu \b: \b din JavaScript nu
  // recunoaște literele românești (ă, ș, ț...) și „Editează” nu s-ar potrivi.
  const cuvant = (radacini) => new RegExp(String.raw`^(${radacini})(?!\p{L})`, "iu");
  const REGULI = [
    [cuvant("șterge|sterge|elimină|elimina"), "sterge"],
    [cuvant("editează|editeaza|administrează|administreaza"), "editeaza"],
    [/^(\+|adaugă|adauga|creează|creeaza)/iu, "adauga"],
    [cuvant("salvează|salveaza"), "salveaza"],
    [/^(export|descarcă|descarca)/iu, "export"],
    [/^(import)/iu, "import"],
    [cuvant("partajare|partajează|partajeaza"), "partajeaza"],
    [cuvant("deschide|vezi"), "deschide"],
    [/^(înapoi|inapoi|←|‹)/iu, "inapoi"],
    [/(→|›)$/u, "deschide"],
    [cuvant("renunță|renunta|anulează|anuleaza"), "renunta"],
    [cuvant("filtrează|filtreaza|caută|cauta"), "cauta"],
    [cuvant("resetează|reseteaza|cere din nou"), "reseteaza"],
    [cuvant("trimite"), "trimite"],
    [cuvant("intră|intra|autentificare"), "intra"],
  ];

  const potriveste = (text) => {
    for (const [regula, actiune] of REGULI) if (regula.test(text)) return actiune;
    return null;
  };

  const imbunatateste = (el) => {
    if (el.dataset.actiuneGata) return;
    el.dataset.actiuneGata = "1";
    if (el.querySelector("svg, img")) return;               // are deja pictogramă
    if (el.children.length) return;                         // conținut complex: nu atingem
    const text = el.textContent.trim();
    if (!text) return;
    const actiune = "actiune" in el.dataset ? el.dataset.actiune : potriveste(text);
    if (!actiune || !ICONITE[actiune]) return;

    // „+ Adaugă” -> pictograma + înlocuiește semnul scris
    const eticheta = actiune === "adauga" ? text.replace(/^\+\s*/, "") : text;
    // săgețile scrise (‹ ›) devin pictograme
    const doarSageata = /^[‹›←→]$/.test(text);
    el.classList.add("act", `act-${actiune}`);
    el.innerHTML = ICONITE[actiune] + (doarSageata ? "" : `<span class="act-text"></span>`);
    const span = el.querySelector(".act-text");
    if (span) span.textContent = eticheta.replace(/^[←‹]\s*/, "").replace(/\s*[→›]$/, "");
    else el.setAttribute("aria-label", actiune === "inapoi" ? "Înapoi" : "Înainte");
  };

  // Butoanele „›” (înainte) din calendar: aceeași săgeată, spre dreapta.
  const sageataInainte = (el) => {
    if (el.dataset.actiuneGata || !/^[›→]$/.test(el.textContent.trim()) || el.children.length) return;
    el.dataset.actiuneGata = "1";
    el.classList.add("act", "act-deschide");
    el.innerHTML = ICONITE.deschide;
    el.setAttribute("aria-label", "Înainte");
  };

  const selector = "a.btn, button.btn, a.link, button.link, input[type=submit].btn";
  const aplica = (radacina = document) => {
    radacina.querySelectorAll(selector).forEach((el) => {
      if (el.tagName === "INPUT") return;
      sageataInainte(el);
      imbunatateste(el);
    });
  };
  aplica();

  /* ---------- Apăsare: efect scurt la click, pe toate butoanele ---------- */
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduceMotion) return;

  document.addEventListener("pointerdown", (e) => {
    const btn = e.target.closest?.(".btn, .act, .theme-toggle, .account-toggle, button.nav-item");
    if (!btn || e.button !== 0) return;

    // undă care pornește din punctul apăsat (doar pe .btn)
    if (btn.classList.contains("btn")) {
      const r = btn.getBoundingClientRect();
      const unda = document.createElement("span");
      unda.className = "btn-unda";
      const d = Math.max(r.width, r.height) * 2;
      unda.style.width = unda.style.height = d + "px";
      unda.style.left = e.clientX - r.left - d / 2 + "px";
      unda.style.top = e.clientY - r.top - d / 2 + "px";
      btn.appendChild(unda);
      unda.addEventListener("animationend", () => unda.remove());
    }

    // ștergere / eliminare: un mic „tremur” al pictogramei, ca avertisment
    if (btn.classList.contains("act-sterge") && window.gsap) {
      window.gsap.fromTo(btn.querySelector(".act-ico"), { rotate: -14 }, {
        rotate: 0, duration: 0.5, ease: "elastic.out(1.2, 0.3)", clearProps: "transform",
      });
    }
  }, { passive: true });
})();
