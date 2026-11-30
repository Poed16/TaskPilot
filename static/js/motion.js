/*
 * TaskPilot — mișcare și micro-interacțiuni.
 * Folosește bibliotecile locale din static/vendor (GSAP, Lenis); nu încarcă nimic din internet.
 * Efectele „SpotlightCard”, „CountUp” și „BlurText” sunt portări vanilla JS
 * ale ideilor din React Bits (aplicația nu folosește React).
 * Totul este opțional: dacă o bibliotecă lipsește sau utilizatorul preferă
 * mișcare redusă, pagina funcționează normal, fără animații.
 */
(() => {
  const root = document.documentElement;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = window.matchMedia("(pointer: fine)").matches;
  const gsap = window.gsap;
  const animate = !!gsap && !reduceMotion;

  /* ---------- Temă luminoasă / întunecată ---------- */
  const THEME_KEY = "taskpilot.theme";
  document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
    const sync = () => button.setAttribute("aria-pressed", root.dataset.theme === "light" ? "true" : "false");
    sync();
    button.addEventListener("click", () => {
      const next = root.dataset.theme === "light" ? "dark" : "light";
      root.classList.add("theme-switching");
      if (next === "light") root.setAttribute("data-theme", "light");
      else root.removeAttribute("data-theme");
      try { localStorage.setItem(THEME_KEY, next); } catch (_) {}
      sync();
      window.setTimeout(() => root.classList.remove("theme-switching"), 400);
      if (gsap && !reduceMotion) {
        gsap.fromTo(button, { rotate: -30, scale: 0.85 }, { rotate: 0, scale: 1, duration: 0.5, ease: "back.out(2)", clearProps: "transform" });
      }
    });
  });

  /* ---------- Lenis: derulare fină ---------- */
  // Paginile cu tabele late (evidență, contabilitate, permisiuni...) rămân pe
  // derularea nativă a browserului: e instantanee, rulează pe GPU și nu intră în
  // conflict cu barele de derulare ale tabelelor. Lenis rămâne pe paginile ușoare.
  const ZONE_NATIVE = ".sidebar, .table-scroll, .table-scroll-mirror, .evidence-tree-list, textarea, select, [data-lenis-prevent]";
  const paginaDeDate = document.querySelector(".table-scroll, [data-derulare-nativa]");
  let lenis = null;
  if (window.Lenis && !reduceMotion && !paginaDeDate) {
    lenis = new window.Lenis({
      autoRaf: !gsap,
      lerp: 0.12,
      wheelMultiplier: 1,
      allowNestedScroll: true,
      // Zonele cu derulare proprie rămân native.
      prevent: (node) => !!(node && node.closest && node.closest(ZONE_NATIVE)),
    });
    if (gsap) {
      gsap.ticker.add((time) => lenis.raf(time * 1000));
      gsap.ticker.lagSmoothing(0);
    }

    // Lenis ignoră derularea nativă cât timp își animă propria derulare și
    // ar trage pagina înapoi spre ținta veche (bara „rămâne în urmă, apoi
    // sare”). Orice derulare nativă oprește deci animația pe loc.
    const opresteAnimatia = () => {
      if (lenis.isScrolling === "smooth") lenis.scrollTo(window.scrollY, { immediate: true, force: true });
    };
    // apucarea barei de derulare a paginii (evenimentul are ca țintă <html>)
    document.addEventListener("pointerdown", (e) => {
      if (e.target === document.documentElement) opresteAnimatia();
    }, { passive: true });
    // rotița deasupra unei zone native (ex. bara laterală, un câmp text)
    window.addEventListener("wheel", (e) => {
      if (e.target.closest?.(ZONE_NATIVE)) opresteAnimatia();
    }, { passive: true, capture: true });
    // tastatura (săgeți, PageDown, Space) derulează nativ
    window.addEventListener("keydown", (e) => {
      if (["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "].includes(e.key)) opresteAnimatia();
    }, { passive: true });
  }

  /* ---------- Bara de sus devine „sticlă” la derulare ---------- */
  const topbar = document.querySelector(".app-topbar");
  if (topbar) {
    const onScroll = () => topbar.classList.toggle("is-scrolled", window.scrollY > 12);
    onScroll();
    if (lenis) lenis.on("scroll", onScroll);
    else window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* ---------- Spotlight pe carduri ---------- */
  if (finePointer) {
    document.addEventListener("pointermove", (event) => {
      const card = event.target.closest?.(".module-card, .quick-card, .stat-card, .accounting-type-card");
      if (!card) return;
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", event.clientX - rect.left + "px");
      card.style.setProperty("--my", event.clientY - rect.top + "px");
    }, { passive: true });
  }

  /* ---------- Etichete pentru rail-ul pliat ---------- */
  const sidebar = document.getElementById("appSidebar");
  if (sidebar && finePointer) {
    const tip = document.createElement("div");
    tip.className = "rail-tip";
    tip.setAttribute("aria-hidden", "true");
    document.body.appendChild(tip);

    const show = (item) => {
      if (!root.classList.contains("sidebar-collapsed")) return;
      const label = item.dataset.label || item.getAttribute("title");
      if (!label) return;
      const icon = item.querySelector(".nav-icon, .avatar, svg") || item;
      const rect = icon.getBoundingClientRect();
      tip.textContent = label;
      tip.style.left = rect.right + 16 + "px";
      tip.style.top = rect.top + rect.height / 2 - tip.offsetHeight / 2 + "px";
      if (animate) {
        gsap.killTweensOf(tip);
        gsap.fromTo(tip, { autoAlpha: 0, x: -8 }, { autoAlpha: 1, x: 0, duration: 0.25, ease: "power3.out" });
      } else {
        tip.style.opacity = "1";
      }
    };
    const hide = () => {
      if (animate) gsap.to(tip, { autoAlpha: 0, duration: 0.15 });
      else tip.style.opacity = "0";
    };

    sidebar.querySelectorAll(".nav-item, .account-toggle").forEach((item) => {
      item.addEventListener("pointerenter", () => show(item));
      item.addEventListener("pointerleave", hide);
      item.addEventListener("focus", () => show(item));
      item.addEventListener("blur", hide);
    });
    sidebar.addEventListener("scroll", hide, { passive: true });
  }

  /* ---------- Meniul contului: Profil / Setări / Delogare ---------- */
  const account = document.getElementById("accountMenu");
  if (account) {
    account.addEventListener("toggle", () => {
      if (!account.open) return;
      // meniul se deschide în jos: aducem în vedere conținutul barei laterale
      sidebar?.scrollTo({ top: sidebar.scrollHeight, behavior: reduceMotion ? "auto" : "smooth" });
      if (animate) {
        gsap.from(account.querySelectorAll(".account-menu > *"), {
          autoAlpha: 0, y: -6, duration: 0.3, ease: "power2.out", stagger: 0.04, clearProps: "all",
        });
      }
    });
    // Escape sau click în afara meniului îl închide (doar dacă nu suntem pe Profil/Setări)
    const inchide = () => {
      if (account.open && !account.querySelector(".account-toggle.active")) account.open = false;
    };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") inchide(); });
    document.addEventListener("click", (e) => { if (!account.contains(e.target)) inchide(); });
  }

  /* Rotirea săgeții la plierea meniului */
  const toggleIcon = document.querySelector(".sidebar-toggle-icon");
  const syncToggle = () => {
    if (!toggleIcon) return;
    const collapsed = root.classList.contains("sidebar-collapsed");
    if (animate) gsap.to(toggleIcon, { rotate: collapsed ? 180 : 0, duration: 0.4, ease: "power3.out" });
    else toggleIcon.style.transform = collapsed ? "rotate(180deg)" : "";
  };
  if (toggleIcon) {
    if (gsap) gsap.set(toggleIcon, { rotate: root.classList.contains("sidebar-collapsed") ? 180 : 0 });
    new MutationObserver(syncToggle).observe(root, { attributes: true, attributeFilter: ["class"] });
  }

  if (!animate) return;

  /* ---------- BlurText: titlul paginii apare cuvânt cu cuvânt ---------- */
  const title = document.querySelector(".topbar-title");
  if (title && title.children.length === 0) {
    const text = title.textContent.trim();
    if (text) {
      title.setAttribute("aria-label", text);
      title.textContent = "";
      const words = text.split(/\s+/).map((word, i, all) => {
        const span = document.createElement("span");
        span.setAttribute("aria-hidden", "true");
        span.style.display = "inline-block";
        span.textContent = word;
        title.appendChild(span);
        if (i < all.length - 1) title.appendChild(document.createTextNode(" "));
        return span;
      });
      gsap.from(words, {
        autoAlpha: 0,
        y: 14,
        filter: "blur(10px)",
        duration: 0.7,
        ease: "power3.out",
        stagger: 0.07,
        clearProps: "filter,transform",
      });
    }
  }

  /* ---------- Intrarea conținutului ---------- */
  const content = document.querySelector(".content-area, .auth-content");
  if (content) {
    const blocks = [];
    Array.from(content.children).forEach((child) => {
      if (child.matches(".app-footer, script, br")) return;
      if (child.matches(".module-grid, .quick-grid, .stats-grid")) blocks.push(...child.children);
      else blocks.push(child);
    });
    gsap.from(blocks.slice(0, 16), {
      autoAlpha: 0,
      y: 26,
      duration: 0.75,
      ease: "power3.out",
      stagger: 0.06,
      delay: 0.05,
      clearProps: "transform,opacity,visibility",
    });

    // Primele rânduri din tabele intră în cascadă (restul apar direct).
    content.querySelectorAll(".table tbody").forEach((tbody) => {
      const rows = Array.from(tbody.rows).slice(0, 18);
      if (!rows.length) return;
      gsap.from(rows, {
        autoAlpha: 0,
        x: -10,
        duration: 0.5,
        ease: "power2.out",
        stagger: 0.025,
        delay: 0.25,
        clearProps: "transform,opacity,visibility",
      });
    });
  }

  /* ---------- Rail: apare o singură dată pe sesiune ---------- */
  if (sidebar) {
    let firstVisit = true;
    try {
      firstVisit = sessionStorage.getItem("taskpilot.rail.seen") !== "1";
      sessionStorage.setItem("taskpilot.rail.seen", "1");
    } catch (_) {}
    if (firstVisit) {
      gsap.from(sidebar.querySelectorAll(".brand-orb, .nav-icon"), {
        scale: 0.4,
        autoAlpha: 0,
        duration: 0.6,
        ease: "back.out(1.8)",
        stagger: 0.035,
        clearProps: "transform,opacity,visibility",
      });
    }
  }

  /* ---------- CountUp pentru cifrele din carduri ---------- */
  document.querySelectorAll(".module-stats span, .stat-value").forEach((el) => {
    const raw = el.textContent.trim();
    if (!/^\d{1,6}$/.test(raw)) return;
    const target = parseInt(raw, 10);
    if (target === 0) return;
    const counter = { value: 0 };
    gsap.to(counter, {
      value: target,
      duration: Math.min(1.6, 0.6 + target / 200),
      ease: "power2.out",
      delay: 0.25,
      onUpdate: () => { el.textContent = Math.round(counter.value); },
      onComplete: () => { el.textContent = raw; },
    });
  });

  /* ---------- Insignele „pulsează” ușor la apariție ---------- */
  gsap.from(".badge", {
    scale: 0,
    duration: 0.5,
    ease: "back.out(2.2)",
    stagger: 0.02,
    delay: 0.35,
    clearProps: "transform",
  });
})();
