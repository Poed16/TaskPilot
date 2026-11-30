/*
 * TaskPilot — câmpuri speciale, fără biblioteci externe (rețea offline):
 *  1. Calendarul pentru câmpurile de dată și dată + oră (în locul celui al browserului).
 *  2. Câmpurile de persoane din Contabilitate: listă + text liber, cu un nume
 *     sau cu mai multe (membrii comisiei).
 *  3. Alegerea fișierului la import: numele fișierului ales și tragerea lui peste zonă.
 *  4. Valabilitatea probelor licenței: data susținerii + 4 / + 2 ani, completată singură.
 *
 * Câmpul original rămâne în formular cu aceeași valoare (AAAA-LL-ZZ sau
 * AAAA-LL-ZZTHH:MM), deci serverul primește exact ce primea și înainte.
 * Fără JavaScript, câmpurile rămân cele native ale browserului.
 */
(function () {
  "use strict";

  const LUNI = [
    "Ianuarie", "Februarie", "Martie", "Aprilie", "Mai", "Iunie",
    "Iulie", "August", "Septembrie", "Octombrie", "Noiembrie", "Decembrie",
  ];
  const LUNI_SCURT = ["ian.", "feb.", "mar.", "apr.", "mai", "iun.", "iul.", "aug.", "sept.", "oct.", "nov.", "dec."];
  const ZILE = ["L", "Ma", "Mi", "J", "V", "S", "D"];
  const ICON_CALENDAR =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>';
  const SAGEATA_ST =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 6-6 6 6 6"/></svg>';
  const SAGEATA_DR =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>';

  const doi = (n) => String(n).padStart(2, "0");
  const azi = () => {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), d.getDate());
  };
  const aceeasiZi = (a, b) =>
    a && b && a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

  // ---------- valori: format ISO (în câmpul original) <-> format românesc (afișat) ----------
  function dinIso(valoare, cuOra) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/.exec(valoare || "");
    if (!m) return null;
    const d = new Date(+m[1], +m[2] - 1, +m[3], cuOra && m[4] ? +m[4] : 0, cuOra && m[5] ? +m[5] : 0);
    return isNaN(d) ? null : d;
  }
  function inIso(d, cuOra) {
    if (!d) return "";
    const zi = `${d.getFullYear()}-${doi(d.getMonth() + 1)}-${doi(d.getDate())}`;
    return cuOra ? `${zi}T${doi(d.getHours())}:${doi(d.getMinutes())}` : zi;
  }
  function deAfisat(d, cuOra) {
    if (!d) return "";
    const zi = `${doi(d.getDate())}.${doi(d.getMonth() + 1)}.${d.getFullYear()}`;
    return cuOra ? `${zi}, ${doi(d.getHours())}:${doi(d.getMinutes())}` : zi;
  }
  // acceptă „3.12.2026”, „03/12/2026 14:30”, „03-12-2026, 9:05”, „3.12.26”
  function dinText(text, cuOra, oraImplicita) {
    const t = text.trim();
    if (!t) return null;
    const m = /^(\d{1,2})[./-](\d{1,2})[./-](\d{2}|\d{4})(?:[,\s]+(\d{1,2})(?:[:.](\d{2}))?)?$/.exec(t);
    if (!m) return undefined;
    let an = +m[3];
    if (an < 100) an += 2000;
    const ora = cuOra ? (m[4] !== undefined ? +m[4] : oraImplicita[0]) : 0;
    const minut = cuOra ? (m[5] !== undefined ? +m[5] : m[4] !== undefined ? 0 : oraImplicita[1]) : 0;
    if (ora > 23 || minut > 59) return undefined;
    const d = new Date(an, +m[2] - 1, +m[1], ora, minut);
    // 31.02 ar deveni 3 martie: o respingem
    if (d.getDate() !== +m[1] || d.getMonth() !== +m[2] - 1) return undefined;
    return d;
  }

  // ---------- 1. Calendarul ----------
  let calendarDeschis = null;

  function initCalendare(radacina) {
    (radacina || document)
      .querySelectorAll('input[type="date"]:not([data-nativ]), input[type="datetime-local"]:not([data-nativ])')
      .forEach(creeazaCalendar);
  }

  function creeazaCalendar(original) {
    if (original.closest(".data-camp")) return;
    const cuOra = original.type === "datetime-local";
    const oraImplicita = cuOra ? [9, 0] : [0, 0];

    const cutie = document.createElement("div");
    cutie.className = "data-camp" + (cuOra ? " cu-ora" : "");
    original.parentNode.insertBefore(cutie, original);

    // câmpul original devine ascuns; valoarea lui e cea trimisă la server
    const obligatoriu = original.required;
    original.type = "hidden";
    original.required = false;
    cutie.appendChild(original);

    const camp = document.createElement("div");
    camp.className = "data-intrare";
    const text = document.createElement("input");
    text.type = "text";
    text.autocomplete = "off";
    text.inputMode = "numeric";
    text.placeholder = cuOra ? "zz.ll.aaaa, hh:mm" : "zz.ll.aaaa";
    text.required = obligatoriu;
    if (original.id) {
      // eticheta <label for> trece la câmpul vizibil
      text.id = original.id;
      original.removeAttribute("id");
      original.dataset.id = text.id;
    }
    if (original.disabled) text.disabled = true;
    const buton = document.createElement("button");
    buton.type = "button";
    buton.className = "data-buton";
    buton.setAttribute("aria-label", "Deschide calendarul");
    buton.setAttribute("aria-haspopup", "dialog");
    buton.innerHTML = ICON_CALENDAR;
    camp.append(text, buton);
    cutie.appendChild(camp);

    const panou = document.createElement("div");
    panou.className = "data-panou";
    panou.setAttribute("role", "dialog");
    panou.setAttribute("aria-label", cuOra ? "Alege data și ora" : "Alege data");
    cutie.appendChild(panou);

    let ales = dinIso(original.value, cuOra);
    let vedere = "zile"; // zile | luni | ani
    let luna = ales ? new Date(ales.getFullYear(), ales.getMonth(), 1) : new Date(azi().getFullYear(), azi().getMonth(), 1);

    const scrie = (d, anunta = true) => {
      ales = d;
      const nou = inIso(d, cuOra);
      text.value = deAfisat(d, cuOra);
      text.classList.remove("invalid");
      text.setCustomValidity("");
      if (original.value !== nou) {
        original.value = nou;
        if (anunta) {
          original.dispatchEvent(new Event("input", { bubbles: true }));
          original.dispatchEvent(new Event("change", { bubbles: true }));
        }
      }
    };
    text.value = deAfisat(ales, cuOra);
    // valoare pusă din alt script (ex. valabilitatea calculată din data susținerii)
    original.addEventListener("tp:valoare", (e) => {
      const d = dinIso(e.detail, cuOra);
      if (!d) return;
      scrie(d, false);
      luna = new Date(d.getFullYear(), d.getMonth(), 1);
    });

    const alegeZi = (zi) => {
      const d = new Date(zi);
      if (cuOra) {
        const [h, m] = ales ? [ales.getHours(), ales.getMinutes()] : oraImplicita;
        d.setHours(h, m, 0, 0);
      }
      scrie(d);
      if (cuOra) randeaza();
      else inchide(true);
    };

    function randeaza() {
      panou.textContent = "";
      const cap = document.createElement("div");
      cap.className = "data-cap";
      const inapoi = document.createElement("button");
      inapoi.type = "button";
      inapoi.className = "data-nav";
      inapoi.innerHTML = SAGEATA_ST;
      const inainte = document.createElement("button");
      inainte.type = "button";
      inainte.className = "data-nav";
      inainte.innerHTML = SAGEATA_DR;
      const titlu = document.createElement("button");
      titlu.type = "button";
      titlu.className = "data-titlu";
      cap.append(inapoi, titlu, inainte);
      panou.appendChild(cap);

      const grila = document.createElement("div");
      panou.appendChild(grila);

      if (vedere === "zile") {
        titlu.textContent = `${LUNI[luna.getMonth()]} ${luna.getFullYear()}`;
        titlu.setAttribute("aria-label", "Alege luna și anul");
        inapoi.setAttribute("aria-label", "Luna anterioară");
        inainte.setAttribute("aria-label", "Luna următoare");
        inapoi.onclick = () => { luna = new Date(luna.getFullYear(), luna.getMonth() - 1, 1); randeaza(); };
        inainte.onclick = () => { luna = new Date(luna.getFullYear(), luna.getMonth() + 1, 1); randeaza(); };
        titlu.onclick = () => { vedere = "luni"; randeaza(); };

        grila.className = "data-grila zile";
        ZILE.forEach((z) => {
          const el = document.createElement("span");
          el.className = "data-zi-sapt";
          el.textContent = z;
          grila.appendChild(el);
        });
        // săptămâna începe luni
        const start = new Date(luna);
        start.setDate(1 - ((luna.getDay() + 6) % 7));
        const astazi = azi();
        for (let i = 0; i < 42; i++) {
          const zi = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
          const el = document.createElement("button");
          el.type = "button";
          el.className = "data-zi";
          el.textContent = zi.getDate();
          el.dataset.zi = inIso(zi, false);
          if (zi.getMonth() !== luna.getMonth()) el.classList.add("alta-luna");
          if (aceeasiZi(zi, astazi)) el.classList.add("azi");
          if (aceeasiZi(zi, ales)) { el.classList.add("aleasa"); el.setAttribute("aria-pressed", "true"); }
          if (((zi.getDay() + 6) % 7) >= 5) el.classList.add("weekend");
          el.setAttribute("aria-label", `${zi.getDate()} ${LUNI[zi.getMonth()]} ${zi.getFullYear()}`);
          el.onclick = () => alegeZi(zi);
          grila.appendChild(el);
        }
      } else if (vedere === "luni") {
        titlu.textContent = String(luna.getFullYear());
        titlu.setAttribute("aria-label", "Alege anul");
        inapoi.setAttribute("aria-label", "Anul anterior");
        inainte.setAttribute("aria-label", "Anul următor");
        inapoi.onclick = () => { luna = new Date(luna.getFullYear() - 1, luna.getMonth(), 1); randeaza(); };
        inainte.onclick = () => { luna = new Date(luna.getFullYear() + 1, luna.getMonth(), 1); randeaza(); };
        titlu.onclick = () => { vedere = "ani"; randeaza(); };
        grila.className = "data-grila luni";
        LUNI_SCURT.forEach((nume, index) => {
          const el = document.createElement("button");
          el.type = "button";
          el.className = "data-luna";
          el.textContent = nume;
          if (ales && ales.getFullYear() === luna.getFullYear() && ales.getMonth() === index) el.classList.add("aleasa");
          if (azi().getFullYear() === luna.getFullYear() && azi().getMonth() === index) el.classList.add("azi");
          el.onclick = () => { luna = new Date(luna.getFullYear(), index, 1); vedere = "zile"; randeaza(); };
          grila.appendChild(el);
        });
      } else {
        const primul = Math.floor(luna.getFullYear() / 12) * 12;
        titlu.textContent = `${primul} – ${primul + 11}`;
        titlu.disabled = true;
        inapoi.setAttribute("aria-label", "Anii anteriori");
        inainte.setAttribute("aria-label", "Anii următori");
        inapoi.onclick = () => { luna = new Date(luna.getFullYear() - 12, luna.getMonth(), 1); randeaza(); };
        inainte.onclick = () => { luna = new Date(luna.getFullYear() + 12, luna.getMonth(), 1); randeaza(); };
        grila.className = "data-grila luni";
        for (let an = primul; an < primul + 12; an++) {
          const el = document.createElement("button");
          el.type = "button";
          el.className = "data-luna";
          el.textContent = an;
          if (ales && ales.getFullYear() === an) el.classList.add("aleasa");
          if (azi().getFullYear() === an) el.classList.add("azi");
          el.onclick = () => { luna = new Date(an, luna.getMonth(), 1); vedere = "luni"; randeaza(); };
          grila.appendChild(el);
        }
      }

      if (cuOra) panou.appendChild(randOra());

      const subsol = document.createElement("div");
      subsol.className = "data-subsol";
      const scurtaturi = cuOra
        ? [["Azi", 0], ["Mâine", 1], ["+7 zile", 7]]
        : [["Azi", 0]];
      const stanga = document.createElement("div");
      stanga.className = "data-scurtaturi";
      scurtaturi.forEach(([eticheta, zile]) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "data-chip";
        b.textContent = eticheta;
        b.onclick = () => {
          const d = azi();
          d.setDate(d.getDate() + zile);
          luna = new Date(d.getFullYear(), d.getMonth(), 1);
          vedere = "zile";
          alegeZi(d);
        };
        stanga.appendChild(b);
      });
      const dreapta = document.createElement("div");
      dreapta.className = "data-scurtaturi";
      const sterge = document.createElement("button");
      sterge.type = "button";
      sterge.className = "data-chip data-sterge";
      sterge.textContent = "Șterge";
      sterge.onclick = () => { scrie(null); inchide(true); };
      dreapta.appendChild(sterge);
      if (cuOra) {
        const gata = document.createElement("button");
        gata.type = "button";
        gata.className = "btn btn-sm";
        gata.textContent = "Gata";
        gata.onclick = () => inchide(true);
        dreapta.appendChild(gata);
      }
      subsol.append(stanga, dreapta);
      panou.appendChild(subsol);
    }

    function randOra() {
      const rand = document.createElement("div");
      rand.className = "data-ora";
      const eticheta = document.createElement("span");
      eticheta.className = "data-ora-eticheta";
      eticheta.textContent = "Ora";
      const camp = (valoare, max, nume) => {
        const el = document.createElement("input");
        el.type = "text";
        el.inputMode = "numeric";
        el.maxLength = 2;
        el.className = "data-ora-camp";
        el.value = doi(valoare);
        el.setAttribute("aria-label", nume);
        el.addEventListener("focus", () => el.select());
        el.addEventListener("keydown", (e) => {
          if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
          e.preventDefault();
          const pas = nume === "Minutul" ? 5 : 1;
          const n = (+el.value || 0) + (e.key === "ArrowUp" ? pas : -pas);
          el.value = doi((n + max + 1) % (max + 1));
          aplica();
        });
        el.addEventListener("input", () => {
          el.value = el.value.replace(/\D/g, "");
          if (el.value.length === 2 || +el.value > (max === 23 ? 2 : 5)) aplica();
        });
        el.addEventListener("blur", () => {
          el.value = doi(Math.min(max, +el.value || 0));
          aplica();
        });
        return el;
      };
      const [h0, m0] = ales ? [ales.getHours(), ales.getMinutes()] : oraImplicita;
      const ora = camp(h0, 23, "Ora");
      const minut = camp(m0, 59, "Minutul");
      const sep = document.createElement("span");
      sep.className = "data-ora-sep";
      sep.textContent = ":";
      function aplica() {
        const h = Math.min(23, +ora.value || 0);
        const m = Math.min(59, +minut.value || 0);
        const d = ales ? new Date(ales) : azi();
        d.setHours(h, m, 0, 0);
        scrie(d);
        panou.querySelectorAll(".data-ora-preset").forEach((b) => b.classList.toggle("aleasa", b.dataset.ora === `${doi(h)}:${doi(m)}`));
        if (!panou.querySelector(".data-zi.aleasa")) {
          luna = new Date(d.getFullYear(), d.getMonth(), 1);
          const pastrat = document.activeElement;
          randeaza();
          if (pastrat && pastrat.classList.contains("data-ora-camp")) {
            panou.querySelectorAll(".data-ora-camp")[pastrat.getAttribute("aria-label") === "Ora" ? 0 : 1]?.focus();
          }
        }
      }
      const presetari = document.createElement("div");
      presetari.className = "data-ora-presetari";
      ["08:00", "09:00", "12:00", "14:00", "16:00"].forEach((valoare) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "data-chip data-ora-preset";
        b.textContent = valoare;
        b.dataset.ora = valoare;
        if (ales && valoare === `${doi(ales.getHours())}:${doi(ales.getMinutes())}`) b.classList.add("aleasa");
        b.onclick = () => {
          [ora.value, minut.value] = valoare.split(":");
          aplica();
        };
        presetari.appendChild(b);
      });
      const campuri = document.createElement("div");
      campuri.className = "data-ora-campuri";
      campuri.append(ora, sep, minut);
      rand.append(eticheta, campuri, presetari);
      return rand;
    }

    function deschide() {
      if (text.disabled) return;
      if (calendarDeschis && calendarDeschis !== inchide) calendarDeschis(false);
      vedere = "zile";
      luna = ales ? new Date(ales.getFullYear(), ales.getMonth(), 1) : new Date(azi().getFullYear(), azi().getMonth(), 1);
      randeaza();
      const r = camp.getBoundingClientRect();
      const jos = window.innerHeight - r.bottom;
      cutie.classList.toggle("sus", jos < (cuOra ? 470 : 380) && r.top > jos);
      cutie.classList.toggle("dreapta", r.left + 320 > window.innerWidth);
      cutie.classList.add("deschisa");
      buton.setAttribute("aria-expanded", "true");
      calendarDeschis = inchide;
    }
    function inchide(focus) {
      cutie.classList.remove("deschisa");
      buton.setAttribute("aria-expanded", "false");
      if (calendarDeschis === inchide) calendarDeschis = null;
      if (focus) text.focus();
    }
    cutie._inchideCalendar = inchide;

    buton.addEventListener("click", () => (cutie.classList.contains("deschisa") ? inchide(false) : deschide()));
    text.addEventListener("click", () => { if (!cutie.classList.contains("deschisa")) deschide(); });
    text.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" && !cutie.classList.contains("deschisa")) {
        e.preventDefault();
        deschide();
        panou.querySelector(".data-zi.aleasa, .data-zi.azi")?.focus();
      } else if (e.key === "Escape" && cutie.classList.contains("deschisa")) {
        e.preventDefault();
        e.stopPropagation();
        inchide(true);
      } else if (e.key === "Enter") {
        // Enter confirmă textul scris, fără să trimită formularul
        const d = dinText(text.value, cuOra, oraImplicita);
        if (d !== undefined) {
          e.preventDefault();
          scrie(d);
          inchide(false);
        }
      } else if (e.key === "Tab") {
        inchide(false);
      }
    });
    // textul scris de mână se citește la ieșirea din câmp
    text.addEventListener("change", () => {
      const d = dinText(text.value, cuOra, oraImplicita);
      if (d === undefined) {
        text.classList.add("invalid");
        text.setCustomValidity(cuOra ? "Scrie data ca zz.ll.aaaa, hh:mm" : "Scrie data ca zz.ll.aaaa");
        return;
      }
      scrie(d);
      if (cutie.classList.contains("deschisa")) {
        if (d) luna = new Date(d.getFullYear(), d.getMonth(), 1);
        randeaza();
      }
    });
    // navigarea cu săgețile prin zilele din calendar
    panou.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        inchide(true);
        return;
      }
      const curent = e.target.closest(".data-zi");
      if (!curent) return;
      const pas = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
      if (!pas) return;
      e.preventDefault();
      const d = dinIso(curent.dataset.zi, false);
      d.setDate(d.getDate() + pas);
      if (d.getMonth() !== luna.getMonth()) {
        luna = new Date(d.getFullYear(), d.getMonth(), 1);
        randeaza();
      }
      panou.querySelector(`.data-zi[data-zi="${inIso(d, false)}"]`)?.focus();
    });
    // resetarea formularului readuce valoarea inițială
    if (original.form) {
      original.form.addEventListener("reset", () => setTimeout(() => scrie(dinIso(original.defaultValue, cuOra), false)));
    }
  }

  // ---------- 2. Persoane în documentele contabile ----------
  // sursa numelor: <script id="persoane-unitati"> = {id_unitate: [nume, ...]}
  const fara = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  function initPersoane() {
    const sursa = document.getElementById("persoane-unitati");
    if (!sursa) return;
    let date = {};
    try { date = JSON.parse(sursa.textContent) || {}; } catch (e) { date = {}; }
    const unitate = document.getElementById("id_unitate_ref");
    // null = nu e aleasă încă unitatea
    const nume = () => (unitate && unitate.value ? date[unitate.value] || [] : null);

    document.querySelectorAll("input[data-persoane]").forEach((input) => listaPersoane(input, nume, false));
    document.querySelectorAll("textarea[data-persoane-multiple]").forEach((textarea) => listaPersoane(textarea, nume, true));
  }

  function listaPersoane(original, nume, multiplu) {
    const cutie = document.createElement("div");
    cutie.className = "lista persoane-camp" + (multiplu ? " multiplu" : "");
    original.parentNode.insertBefore(cutie, original);

    let input = original;
    let chips = null;
    let valori = [];
    if (multiplu) {
      // textarea rămâne ascuns în formular; în ea se scriu numele separate prin „; ”
      original.hidden = true;
      cutie.appendChild(original);
      chips = document.createElement("div");
      chips.className = "persoane-chips";
      input = document.createElement("input");
      input.type = "text";
      input.autocomplete = "off";
      input.placeholder = "Alege din listă sau scrie un nume";
      if (original.id) {
        input.id = original.id;
        original.removeAttribute("id");
      }
      chips.appendChild(input);
      cutie.appendChild(chips);
      valori = original.value.split(/[;,\n]+/).map((v) => v.trim()).filter(Boolean);
    } else {
      cutie.appendChild(original);
    }
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");

    const panou = document.createElement("div");
    panou.className = "lista-panou";
    panou.setAttribute("role", "listbox");
    cutie.appendChild(panou);

    let optiuni = [];
    let activ = -1;

    const sincronizeaza = () => {
      if (!multiplu) return;
      original.value = valori.join("; ");
      chips.querySelectorAll(".persoana-chip").forEach((c) => c.remove());
      valori.forEach((v, index) => {
        const chip = document.createElement("span");
        chip.className = "persoana-chip";
        chip.textContent = v;
        const x = document.createElement("button");
        x.type = "button";
        x.setAttribute("aria-label", `Scoate ${v}`);
        x.textContent = "×";
        x.onclick = () => { valori.splice(index, 1); sincronizeaza(); input.focus(); };
        chip.appendChild(x);
        chips.insertBefore(chip, input);
      });
    };

    const adauga = (valoare) => {
      const v = valoare.trim();
      if (!v) return;
      if (multiplu) {
        if (!valori.some((x) => fara(x) === fara(v))) valori.push(v);
        input.value = "";
        sincronizeaza();
      } else {
        input.value = v;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      }
    };

    const construieste = () => {
      const cautat = fara(input.value.trim());
      const toate = nume() || [];
      const faraUnitate = nume() === null;
      optiuni = toate.filter((n) => (!cautat || fara(n).includes(cautat)) && !(multiplu && valori.includes(n)));
      panou.textContent = "";
      activ = -1;
      if (!toate.length) {
        const gol = document.createElement("div");
        gol.className = "lista-grup";
        gol.textContent = faraUnitate ? "Alege mai întâi unitatea — sau scrie numele" : "Lista unității e goală — scrie numele";
        panou.appendChild(gol);
        return;
      }
      if (!optiuni.length) {
        const gol = document.createElement("div");
        gol.className = "lista-grup";
        gol.textContent = multiplu ? "Enter adaugă numele scris" : "Nume nou: rămâne cum l-ai scris";
        panou.appendChild(gol);
        return;
      }
      optiuni.forEach((n, index) => {
        const el = document.createElement("div");
        el.className = "lista-optiune";
        el.setAttribute("role", "option");
        el.textContent = n;
        if (!multiplu && n === input.value) el.setAttribute("aria-selected", "true");
        el.addEventListener("mousedown", (e) => e.preventDefault());
        el.addEventListener("click", () => {
          adauga(n);
          if (multiplu) construieste();
          else inchide();
        });
        el.addEventListener("mousemove", () => marcheaza(index));
        panou.appendChild(el);
      });
    };
    const marcheaza = (index) => {
      const el = panou.querySelectorAll(".lista-optiune");
      el.forEach((o) => o.classList.remove("activa"));
      activ = index;
      if (el[index]) {
        el[index].classList.add("activa");
        el[index].scrollIntoView({ block: "nearest" });
      }
    };
    const deschide = () => {
      construieste();
      const r = cutie.getBoundingClientRect();
      const jos = window.innerHeight - r.bottom;
      cutie.classList.toggle("sus", jos < 300 && r.top > jos);
      cutie.classList.add("deschisa");
      input.setAttribute("aria-expanded", "true");
    };
    function inchide() {
      cutie.classList.remove("deschisa");
      input.setAttribute("aria-expanded", "false");
    }

    input.addEventListener("focus", deschide);
    input.addEventListener("click", deschide);
    input.addEventListener("input", () => { deschide(); });
    input.addEventListener("blur", () => {
      inchide();
      if (multiplu && input.value.trim()) adauga(input.value);
    });
    input.addEventListener("keydown", (e) => {
      const deschisa = cutie.classList.contains("deschisa");
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (!deschisa) return deschide();
        const n = optiuni.length;
        if (!n) return;
        marcheaza(e.key === "ArrowDown" ? (activ + 1) % n : (activ - 1 + n) % n);
      } else if (e.key === "Enter") {
        if (deschisa && activ >= 0 && optiuni[activ]) {
          e.preventDefault();
          adauga(optiuni[activ]);
          if (multiplu) construieste();
          else inchide();
        } else if (multiplu && input.value.trim()) {
          e.preventDefault();
          adauga(input.value);
          construieste();
        }
      } else if (e.key === "Escape" && deschisa) {
        e.preventDefault();
        e.stopPropagation();
        inchide();
      } else if (e.key === "Backspace" && multiplu && !input.value && valori.length) {
        valori.pop();
        sincronizeaza();
        construieste();
      }
    });
    if (multiplu) {
      chips.addEventListener("click", (e) => { if (e.target === chips) input.focus(); });
      original.form?.addEventListener("submit", () => { if (input.value.trim()) adauga(input.value); });
      sincronizeaza();
    }
  }

  // ---------- 3. Gestiunea documentului: lista unității alese ----------
  // sursa: <script id="gestiuni-unitati"> = {id_unitate: [[categorie, [[id, denumire], ...]], ...]}
  function initGestiuni() {
    const sursa = document.getElementById("gestiuni-unitati");
    const unitate = document.getElementById("id_unitate_ref");
    const select = document.getElementById("id_gestiune");
    if (!sursa || !unitate || !select) return;
    let date = {};
    try { date = JSON.parse(sursa.textContent) || {}; } catch (e) { date = {}; }

    const reconstruieste = () => {
      const valoare = select.value;
      select.textContent = "";
      const prima = document.createElement("option");
      prima.value = "";
      prima.textContent = unitate.value ? "Fără gestiune" : "Alege mai întâi unitatea";
      select.appendChild(prima);
      (date[unitate.value] || []).forEach(([categorie, optiuni]) => {
        const grup = document.createElement("optgroup");
        grup.label = categorie;
        optiuni.forEach(([id, denumire]) => {
          const o = document.createElement("option");
          o.value = String(id);
          o.textContent = denumire;
          grup.appendChild(o);
        });
        select.appendChild(grup);
      });
      // gestiunea aleasă rămâne doar dacă e a unității noi
      select.value = select.querySelector(`option[value="${CSS.escape(valoare)}"]`) ? valoare : "";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    };
    unitate.addEventListener("change", reconstruieste);
    reconstruieste();
  }

  document.addEventListener("mousedown", (e) => {
    if (calendarDeschis && !e.target.closest(".data-camp.deschisa")) calendarDeschis(false);
  });
  window.addEventListener("resize", () => { if (calendarDeschis) calendarDeschis(false); });

  initCalendare();
  initPersoane();
  initGestiuni();

  // ---------- alegerea fișierului (import): numele fișierului ales + tragere peste zonă ----------
  function initFisiere() {
    document.querySelectorAll("[data-fisier]").forEach((zona) => {
      const input = zona.querySelector('input[type="file"]');
      const nume = zona.querySelector("[data-fisier-nume]");
      const detalii = zona.querySelector("[data-fisier-detalii]");
      const textInitial = [nume.textContent, detalii.textContent];
      const arata = () => {
        const f = input.files && input.files[0];
        zona.classList.toggle("ales", !!f);
        nume.textContent = f ? f.name : textInitial[0];
        detalii.textContent = f
          ? `${(f.size / 1024).toLocaleString("ro-RO", { maximumFractionDigits: 0 })} KB · clic pentru alt fișier`
          : textInitial[1];
      };
      input.addEventListener("change", arata);
      ["dragenter", "dragover"].forEach((tip) =>
        zona.addEventListener(tip, (e) => { e.preventDefault(); zona.classList.add("peste"); })
      );
      ["dragleave", "dragend"].forEach((tip) => zona.addEventListener(tip, () => zona.classList.remove("peste")));
      zona.addEventListener("drop", (e) => {
        e.preventDefault();
        zona.classList.remove("peste");
        if (e.dataTransfer && e.dataTransfer.files.length) {
          input.files = e.dataTransfer.files;
          arata();
        }
      });
      arata();
    });
  }
  initFisiere();

  // ---------- valabilitatea unei probe = data susținerii + N ani, cât timp nu e modificată de mână ----------
  function plusAni(iso, ani) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || "");
    if (!m) return "";
    let zi = +m[3];
    if (+m[2] === 2 && zi === 29) zi = 28; // 29 februarie -> 28 februarie
    return `${+m[1] + ani}-${m[2]}-${doi(zi)}`;
  }
  function initValabilitati() {
    document.querySelectorAll("[data-valabilitate-din]").forEach((tinta) => {
      const forma = tinta.form || document;
      const sursa = forma.querySelector(`[name="${tinta.dataset.valabilitateDin}"]`);
      const ani = +tinta.dataset.ani;
      if (!sursa || !ani) return;
      let implicita = plusAni(sursa.value, ani);
      sursa.addEventListener("change", () => {
        const noua = plusAni(sursa.value, ani);
        // se completează dacă era goală sau avea valoarea implicită a datei anterioare
        if (noua && (!tinta.value || tinta.value === implicita)) {
          tinta.value = noua;
          tinta.dispatchEvent(new CustomEvent("tp:valoare", { detail: noua }));
        }
        implicita = noua;
      });
    });
  }
  initValabilitati();
  // jurnalele (ex. Administrare > Jurnal > Fișiere) se deschid la rândurile cele mai noi, de la final
  document.querySelectorAll("[data-deruleaza-jos]").forEach((el) => { el.scrollTop = el.scrollHeight; });
  window.TaskPilotCampuri = { initCalendare };
})();
