(() => {
  const root = document.documentElement;
  const sidebar = document.getElementById("appSidebar");
  const toggle = document.getElementById("sidebarToggle");
  const mobileToggle = document.getElementById("mobileNavToggle");
  const backdrop = document.getElementById("sidebarBackdrop");

  if (!sidebar) return;

  const storageKey = "taskpilot.sidebar.collapsed";
  const desktopQuery = window.matchMedia("(min-width: 901px)");

  function setCollapsed(collapsed, persist = true) {
    root.classList.toggle("sidebar-collapsed", collapsed);
    if (toggle) {
      toggle.setAttribute("aria-label", collapsed ? "Extinde meniul" : "Pliază meniul");
      toggle.setAttribute("title", collapsed ? "Extinde meniul" : "Pliază meniul");
    }
    if (persist) {
      try {
        localStorage.setItem(storageKey, collapsed ? "1" : "0");
      } catch (_) {}
    }
  }

  function closeMobileNav() {
    root.classList.remove("mobile-nav-open");
  }

  function loadDesktopPreference() {
    if (!desktopQuery.matches) {
      root.classList.remove("sidebar-collapsed");
      return;
    }

    let collapsed = false;
    try {
      collapsed = localStorage.getItem(storageKey) === "1";
    } catch (_) {}

    setCollapsed(collapsed, false);
  }

  toggle?.addEventListener("click", () => {
    if (!desktopQuery.matches) {
      closeMobileNav();
      return;
    }
    setCollapsed(!root.classList.contains("sidebar-collapsed"));
  });

  mobileToggle?.addEventListener("click", () => {
    root.classList.toggle("mobile-nav-open");
  });

  backdrop?.addEventListener("click", closeMobileNav);

  sidebar.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      if (!desktopQuery.matches) closeMobileNav();
    });
  });

  desktopQuery.addEventListener?.("change", () => {
    closeMobileNav();
    loadDesktopPreference();
  });

  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeMobileNav();
  });

  function initScrollMirrors() {
    let autoId = 0;

    document.querySelectorAll(".table-scroll").forEach((target) => {
      let mirror = target.previousElementSibling;
      const hasMirror =
        mirror &&
        mirror.classList &&
        mirror.classList.contains("table-scroll-mirror");

      if (!target.id) {
        autoId += 1;
        target.id = "tableScrollAuto" + autoId;
      }

      if (!hasMirror) {
        mirror = document.createElement("div");
        mirror.className = "table-scroll-mirror auto-scroll-mirror";
        mirror.setAttribute("data-scroll-mirror-for", target.id);

        const inner = document.createElement("div");
        inner.className = "table-scroll-mirror-inner";
        mirror.appendChild(inner);

        target.parentNode.insertBefore(mirror, target);
      } else if (!mirror.getAttribute("data-scroll-mirror-for")) {
        mirror.setAttribute("data-scroll-mirror-for", target.id);
      }
    });

    document.querySelectorAll("[data-scroll-mirror-for]").forEach((mirror) => {
      const targetId = mirror.getAttribute("data-scroll-mirror-for");
      const target = document.getElementById(targetId);
      const inner = mirror.querySelector(".table-scroll-mirror-inner");
      if (!target || !inner || mirror.dataset.bound === "1") return;

      mirror.dataset.bound = "1";

      // Lățimea tabelului se măsoară doar la redimensionare (nu la fiecare
      // derulare): pe tabelele mari, măsurarea forța recalcularea paginii la
      // fiecare cadru și derularea rămânea în urmă.
      let hasOverflow = false;
      let floating = false;
      let lastLeft = "";
      let lastWidth = "";
      let frame = 0;

      const updateFloatingState = () => {
        frame = 0;
        const rect = target.getBoundingClientRect();

        /*
         * Când bara normală de sus nu mai este vizibilă, iar capătul
         * tabelului este încă sub viewport, păstrăm o bară orizontală
         * fixă jos. Astfel poți naviga stânga-dreapta din orice zonă
         * a unui tabel lung.
         */
        // Tabelele cu antet lipit (zonă proprie de derulare) au bara lor jos,
        // mereu la vedere: bara de sus rămâne sus, nu mai plutește.
        const shouldFloat =
          hasOverflow &&
          !target.classList.contains("table-scroll-sticky") &&
          rect.top < 90 &&
          rect.bottom > window.innerHeight;

        if (shouldFloat !== floating) {
          floating = shouldFloat;
          mirror.classList.toggle("table-scroll-mirror-floating", shouldFloat);
        }

        // Scriem stilurile doar când s-a schimbat ceva.
        const left = shouldFloat ? rect.left + "px" : "";
        const width = shouldFloat ? rect.width + "px" : "";
        if (left !== lastLeft || width !== lastWidth) {
          lastLeft = left;
          lastWidth = width;
          if (shouldFloat) {
            mirror.style.setProperty("--scroll-mirror-left", left);
            mirror.style.setProperty("--scroll-mirror-width", width);
          } else {
            mirror.style.removeProperty("--scroll-mirror-left");
            mirror.style.removeProperty("--scroll-mirror-width");
          }
        }
      };

      // Cel mult o actualizare pe cadru, oricâte evenimente de derulare apar.
      const scheduleFloatingState = () => {
        if (!frame) frame = requestAnimationFrame(updateFloatingState);
      };

      const updateWidth = () => {
        const table = target.querySelector("table");
        const width = Math.max(
          target.scrollWidth,
          table ? table.scrollWidth : 0
        );
        hasOverflow = width > target.clientWidth + 2;
        inner.style.width = width + "px";
        mirror.style.display = hasOverflow ? "block" : "none";
        scheduleFloatingState();
      };

      // Sincronizare bară <-> tabel. Evenimentele de derulare sosesc un cadru
      // mai târziu: fără „conducător”, ecoul tabelului (poziția veche) trăgea
      // bara înapoi la fiecare cadru în timpul tragerii. Elementul pe care îl
      // mișcă utilizatorul conduce; ecoul celuilalt e ignorat până la oprire.
      let conducator = null;
      let eliberare = 0;
      const urmeaza = (sursa, destinatie) => () => {
        if (conducator && conducator !== sursa) return;   // ecou
        conducator = sursa;
        if (destinatie.scrollLeft !== sursa.scrollLeft) destinatie.scrollLeft = sursa.scrollLeft;
        clearTimeout(eliberare);
        eliberare = setTimeout(() => { conducator = null; }, 150);
      };
      mirror.addEventListener("scroll", urmeaza(mirror, target), { passive: true });
      target.addEventListener("scroll", urmeaza(target, mirror), { passive: true });

      updateWidth();
      window.addEventListener("resize", updateWidth, { passive: true });
      window.addEventListener("scroll", scheduleFloatingState, { passive: true });

      if ("ResizeObserver" in window) {
        const observer = new ResizeObserver(updateWidth);
        observer.observe(target);
        const table = target.querySelector("table");
        if (table) observer.observe(table);
      }
    });
  }

  function initCustomPersonFields() {
    const form = document.getElementById("personForm");
    const list = document.getElementById("customFieldsList");
    const addButton = document.getElementById("addCustomField");
    const hidden = document.getElementById("id_date_suplimentare_json");

    if (!form || !list || !hidden) return;

    const makeRow = () => {
      const row = document.createElement("div");
      row.className = "custom-field-row";
      row.innerHTML =
        '<input class="custom-field-key" type="text" placeholder="Nume câmp">' +
        '<input class="custom-field-value" type="text" placeholder="Valoare">' +
        '<button class="custom-field-remove" type="button" aria-label="Șterge câmpul">×</button>';
      list.appendChild(row);
      row.querySelector(".custom-field-key")?.focus();
    };

    addButton?.addEventListener("click", makeRow);

    list.addEventListener("click", (event) => {
      const button = event.target.closest(".custom-field-remove");
      if (!button) return;
      button.closest(".custom-field-row")?.remove();
    });

    form.addEventListener("submit", () => {
      const data = {};
      list.querySelectorAll(".custom-field-row").forEach((row) => {
        const key = row.querySelector(".custom-field-key")?.value.trim() || "";
        const value = row.querySelector(".custom-field-value")?.value.trim() || "";
        if (key) data[key] = value;
      });
      hidden.value = JSON.stringify(data);
    });
  }

  function initTemplateTokens() {
    const subject = document.getElementById("id_email_subject_template_ui");
    const body = document.getElementById("id_email_body_template_ui");
    if (!subject && !body) return;

    let activeField = body || subject;

    [subject, body].filter(Boolean).forEach((field) => {
      field.addEventListener("focus", () => {
        activeField = field;
      });
    });

    document.querySelectorAll(".template-token").forEach((button) => {
      button.addEventListener("click", () => {
        if (!activeField) return;
        const token = button.dataset.token || "";
        const start = activeField.selectionStart ?? activeField.value.length;
        const end = activeField.selectionEnd ?? activeField.value.length;
        activeField.setRangeText(token, start, end, "end");
        activeField.focus();
        activeField.dispatchEvent(new Event("input", { bubbles: true }));
      });
    });
  }

  // Rânduri clicabile (tr[data-href]), ex. tabelul de evidență -> detaliile persoanei.
  // Nu interceptăm linkurile/butoanele din rând și nici selectarea de text (copiere).
  // Ctrl/⌘ + click sau click cu rotița deschid într-un tab nou.
  function initRowLinks() {
    const deschide = (event) => {
      const row = event.target.closest?.("tr[data-href]");
      if (!row) return;
      if (event.target.closest("a, button, input, select, textarea, label, summary")) return;
      if (String(window.getSelection?.() || "").trim()) return;
      const href = row.dataset.href;
      if (event.ctrlKey || event.metaKey || event.button === 1) {
        window.open(href, "_blank", "noopener");
      } else if (event.button === 0) {
        window.location.href = href;
      }
    };
    document.addEventListener("click", deschide);
    document.addEventListener("auxclick", (event) => {
      if (event.button === 1) deschide(event);
    });
  }

  // Câmpuri „listă + Altă opțiune…” (AlegereCuText în forms.py): câmpul de text
  // apare doar când e aleasă „Altă opțiune…”. Fără JavaScript rămâne mereu vizibil.
  function initAlegereCuText() {
    document.querySelectorAll("select[data-alegere]").forEach((select) => {
      const text = select.nextElementSibling;
      if (!text || !text.matches("[data-alegere-text]")) return;
      const actualizeaza = (focus) => {
        const alta = select.value === "__alta__";
        text.hidden = !alta;
        text.required = alta;
        if (alta && focus) text.focus();
      };
      select.addEventListener("change", () => actualizeaza(true));
      actualizeaza(false);
    });
  }

  // Liste derulante în stilul interfeței. Selectul nativ rămâne în pagină
  // (trimiterea formularului, validarea, evenimentul „change”), doar invizibil;
  // deasupra lui: un buton + panoul cu opțiuni. Tastatura: săgeți, Enter,
  // Escape, Home/End și tastarea primelor litere.
  const SAGEATA =
    '<svg class="lista-sageata" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';
  let listaDeschisa = null;
  // opțiunea goală a Django („---------”) apare ca „-”, la fel ca în tabel
  const textOptiune = (o) => (o.value === "" && /^-+$/.test(o.textContent.trim()) ? "-" : o.textContent.trim());

  function initListe(radacina) {
    (radacina || document).querySelectorAll("select:not([multiple]):not([size]):not([data-nativ])").forEach((select) => {
      if (select.closest(".lista")) return;

      const cutie = document.createElement("div");
      cutie.className = "lista";
      select.parentNode.insertBefore(cutie, select);
      cutie.appendChild(select);
      select.tabIndex = -1;
      select.setAttribute("aria-hidden", "true");

      const buton = document.createElement("button");
      buton.type = "button";
      buton.className = "lista-buton";
      buton.setAttribute("aria-haspopup", "listbox");
      buton.setAttribute("aria-expanded", "false");
      if (select.id) {
        const eticheta = document.querySelector("label[for=\"" + CSS.escape(select.id) + "\"]");
        if (eticheta) {
          eticheta.htmlFor = "";
          eticheta.addEventListener("click", () => buton.focus());
          if (!eticheta.id) eticheta.id = select.id + "_eticheta";
          buton.setAttribute("aria-labelledby", eticheta.id);
        }
      }
      buton.innerHTML = '<span class="lista-text"></span>' + SAGEATA;
      const text = buton.firstChild;
      cutie.appendChild(buton);

      const panou = document.createElement("div");
      panou.className = "lista-panou";
      panou.setAttribute("role", "listbox");
      cutie.appendChild(panou);

      let elemente = []; // [{optiune, el}]
      let activ = -1;

      const construieste = () => {
        panou.textContent = "";
        elemente = [];
        Array.from(select.children).forEach((copil) => {
          const grup = copil.tagName === "OPTGROUP";
          if (grup) {
            const g = document.createElement("div");
            g.className = "lista-grup";
            g.textContent = copil.label;
            panou.appendChild(g);
          }
          (grup ? Array.from(copil.children) : [copil]).forEach((optiune) => {
            const el = document.createElement("div");
            el.className = "lista-optiune";
            el.setAttribute("role", "option");
            el.textContent = textOptiune(optiune) || " ";
            if (optiune.disabled) el.setAttribute("aria-disabled", "true");
            const index = elemente.length;
            el.addEventListener("mousedown", (e) => e.preventDefault());
            el.addEventListener("click", () => {
              if (optiune.disabled) return;
              alege(index);
              inchide(true);
            });
            el.addEventListener("mousemove", () => marcheaza(index, false));
            panou.appendChild(el);
            elemente.push({ optiune, el });
          });
        });
      };

      const afiseaza = () => {
        const optiune = select.options[select.selectedIndex];
        const valoare = optiune ? textOptiune(optiune) : "";
        text.textContent = valoare || "-";
        text.classList.toggle("gol", !optiune || optiune.value === "");
        elemente.forEach(({ optiune: o, el }) => el.setAttribute("aria-selected", o.selected ? "true" : "false"));
      };

      const marcheaza = (index, deruleaza) => {
        if (activ >= 0 && elemente[activ]) elemente[activ].el.classList.remove("activa");
        activ = index;
        const curent = elemente[activ];
        if (!curent) return;
        curent.el.classList.add("activa");
        if (deruleaza) curent.el.scrollIntoView({ block: "nearest" });
      };

      const alege = (index) => {
        const curent = elemente[index];
        if (!curent || curent.optiune.disabled) return;
        if (!curent.optiune.selected) {
          curent.optiune.selected = true;
          select.dispatchEvent(new Event("input", { bubbles: true }));
          select.dispatchEvent(new Event("change", { bubbles: true }));
        }
        afiseaza();
      };

      function inchide(focus) {
        cutie.classList.remove("deschisa");
        buton.setAttribute("aria-expanded", "false");
        if (listaDeschisa === inchide) listaDeschisa = null;
        if (focus) buton.focus();
      }

      const deschide = () => {
        if (listaDeschisa && listaDeschisa !== inchide) listaDeschisa(false);
        construieste();
        afiseaza();
        const r = buton.getBoundingClientRect();
        const jos = window.innerHeight - r.bottom;
        cutie.classList.toggle("sus", jos < 300 && r.top > jos);
        cutie.classList.add("deschisa");
        buton.setAttribute("aria-expanded", "true");
        marcheaza(Math.max(0, select.selectedIndex), true);
        listaDeschisa = inchide;
      };

      const urmatoarea = (deLa, pas) => {
        for (let i = deLa + pas; i >= 0 && i < elemente.length; i += pas) {
          if (!elemente[i].optiune.disabled) return i;
        }
        return deLa;
      };

      let cautare = "";
      let cautareTimer = 0;
      buton.addEventListener("click", () => (cutie.classList.contains("deschisa") ? inchide(false) : deschide()));
      buton.addEventListener("keydown", (e) => {
        const deschisa = cutie.classList.contains("deschisa");
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          if (!deschisa) return deschide();
          marcheaza(urmatoarea(activ, e.key === "ArrowDown" ? 1 : -1), true);
        } else if (e.key === "Home" || e.key === "End") {
          if (!deschisa) return;
          e.preventDefault();
          marcheaza(e.key === "Home" ? urmatoarea(-1, 1) : urmatoarea(elemente.length, -1), true);
        } else if (e.key === "Enter" || (e.key === " " && !cautare)) {
          e.preventDefault();
          if (!deschisa) return deschide();
          alege(activ);
          inchide(true);
        } else if (e.key === "Escape" && deschisa) {
          e.preventDefault();
          e.stopPropagation();
          inchide(true);
        } else if (e.key === "Tab" && deschisa) {
          inchide(false);
        } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
          // tastarea primelor litere: sare la opțiunea potrivită
          cautare += e.key.toLowerCase();
          clearTimeout(cautareTimer);
          cautareTimer = setTimeout(() => { cautare = ""; }, 700);
          const gasit = elemente.findIndex(
            ({ optiune }) => !optiune.disabled && optiune.textContent.trim().toLowerCase().startsWith(cautare)
          );
          if (gasit >= 0) {
            if (deschisa) marcheaza(gasit, true);
            else alege(gasit);
          }
        }
      });

      // valoarea schimbată din cod (ex. resetarea formularului)
      select.addEventListener("change", afiseaza);
      if (select.form) select.form.addEventListener("reset", () => setTimeout(afiseaza));
      // validarea nativă: mesajul apare la selectul invizibil, iar focusul trece la buton
      select.addEventListener("invalid", () => buton.focus());

      construieste();
      afiseaza();
    });
  }

  document.addEventListener("mousedown", (e) => {
    if (listaDeschisa && !e.target.closest(".lista.deschisa")) listaDeschisa(false);
  });
  // doar la schimbarea lățimii (pe telefon, bara de adrese schimbă înălțimea la derulare)
  let latimeFereastra = window.innerWidth;
  window.addEventListener("resize", () => {
    if (window.innerWidth === latimeFereastra) return;
    latimeFereastra = window.innerWidth;
    if (listaDeschisa) listaDeschisa(false);
  });

  loadDesktopPreference();
  initScrollMirrors();
  initCustomPersonFields();
  initTemplateTokens();
  initRowLinks();
  // listele care aplică filtrul imediat (ex. intervalul „Expiră în N zile”)
  document.querySelectorAll("select[data-trimite-la-schimbare]").forEach((select) => {
    select.addEventListener("change", () => select.form && select.form.requestSubmit());
  });

  initAlegereCuText();
  initListe();
})();