/* ==========================================================================
   navigation, theme, and reveal behaviour
   ========================================================================== */

(function () {
  "use strict";

  /* --- Theme --------------------------------------------------------------
     The inline boot script in <head> has already applied the stored theme to
     avoid a flash; this only handles switching afterwards. */

  function currentTheme() {
    var explicit = document.documentElement.getAttribute("data-theme");
    if (explicit) return explicit;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("vex-theme", theme); } catch (e) { /* private mode */ }
    document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
      btn.setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
    });
    window.dispatchEvent(new CustomEvent("vex:themechange", { detail: { theme: theme } }));
  }

  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-theme-toggle]")) setTheme(currentTheme() === "dark" ? "light" : "dark");
  });

  /* The visual editor replaces parts of the page, so everything below can be
     run again on just the part that changed: Vex.init(element). */
  var root = document.documentElement;
  var still = root.hasAttribute("data-still") || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var fine = window.matchMedia("(pointer: fine)").matches;

  /* --- Floating navigation compression ------------------------------------ */

  var compact = false;
  function onScroll() {
    var shell = document.querySelector(".nav-shell");
    if (!shell) return;
    compact = window.scrollY > 40;
    if (shell.classList.contains("is-compact") !== compact) {
      shell.classList.toggle("is-compact", compact);
    }
    var bar = document.querySelector("[data-progress]"), text = document.querySelector("[data-reading]");
    if (bar && text) {
      var box = text.getBoundingClientRect(), span = Math.max(box.height - window.innerHeight * 0.7, 1);
      bar.style.transform = "scaleX(" + Math.min(1, Math.max(0, (window.innerHeight * 0.3 - box.top) / span)) + ")";
    }
  }
  window.addEventListener("scroll", onScroll, { passive: true });

  /* --- Mega menu ----------------------------------------------------------- */

  var closeTimer;

  function closeAllMega(except) {
    document.querySelectorAll("[data-mega-trigger]").forEach(function (trigger) {
      var panel = document.getElementById(trigger.getAttribute("data-mega-trigger"));
      if (!panel || panel === except) return;
      panel.classList.remove("is-open");
      trigger.setAttribute("aria-expanded", "false");
    });
  }

  function initHeader(scope) {
  scope.querySelectorAll("[data-mega-trigger]").forEach(function (trigger) {
    var panel = document.getElementById(trigger.getAttribute("data-mega-trigger"));
    if (!panel) return;

    function open() {
      clearTimeout(closeTimer);
      closeAllMega(panel);
      panel.classList.add("is-open");
      trigger.setAttribute("aria-expanded", "true");
    }
    function scheduleClose() {
      clearTimeout(closeTimer);
      closeTimer = setTimeout(function () {
        panel.classList.remove("is-open");
        trigger.setAttribute("aria-expanded", "false");
      }, 180);
    }

    trigger.addEventListener("mouseenter", open);
    trigger.addEventListener("focus", open);
    trigger.addEventListener("click", function (e) {
      e.preventDefault();
      if (panel.classList.contains("is-open")) scheduleClose(); else open();
    });

    trigger.addEventListener("mouseleave", scheduleClose);
    panel.addEventListener("mouseenter", function () { clearTimeout(closeTimer); });
    panel.addEventListener("mouseleave", scheduleClose);
  });

  }

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      closeAllMega();
      closeMobileNav();
    }
  });

  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-nav-burger]")) {
      setMobileNav(!document.querySelector(".mobile-nav").classList.contains("is-open"));
      return;
    }
    if (!e.target.closest(".nav") && !e.target.closest(".mega")) closeAllMega();
  });

  /* --- Mobile navigation ---------------------------------------------------- */

  function setMobileNav(open) {
    var panel = document.querySelector(".mobile-nav"), burger = document.querySelector("[data-nav-burger]");
    if (!panel || !burger || panel.classList.contains("is-open") === open) return;
    panel.classList.toggle("is-open", open);
    burger.setAttribute("aria-expanded", String(open));
    document.body.style.overflow = open ? "hidden" : "";
    burger.querySelector("i").className = open ? "fa-solid fa-xmark" : "fa-solid fa-bars";
  }
  function closeMobileNav() { setMobileNav(false); }

  function initAccordions(scope) {
  /* Accordion groups inside the mobile nav */
  scope.querySelectorAll("[data-accordion-trigger]").forEach(function (trigger) {
    var panel = trigger.nextElementSibling;
    if (!panel) return;
    trigger.addEventListener("click", function () {
      var open = trigger.getAttribute("aria-expanded") === "true";
      trigger.setAttribute("aria-expanded", String(!open));
      panel.style.maxHeight = open ? "0px" : panel.scrollHeight + "px";
    });
  });
  }

  /* --- Company index: the plate beside the list follows the pointer --------- */

  function initIndex(scope) {
    scope.querySelectorAll("[data-index]").forEach(function (index) {
      var rows = index.querySelectorAll(".index-row"), plates = index.querySelectorAll(".index-plate");
      if (!plates.length) return;
      function show(i) {
        plates.forEach(function (plate, n) { plate.classList.toggle("is-on", n === i); });
        rows.forEach(function (row, n) { row.classList.toggle("is-on", n === i); });
      }
      rows.forEach(function (row, i) {
        row.addEventListener("pointerenter", function () { show(i); });
        row.addEventListener("focus", function () { show(i); });
      });
      show(0);
    });
  }

  /* --- Headlines rise line by line ------------------------------------------- */

  function initLines(scope) {
    if (still) return;
    scope.querySelectorAll("[data-lines]").forEach(function (el) {
      // Only plain text can be split without disturbing formatting.
      if (el.querySelector("*") || !el.textContent.trim()) return;
      var text = el.textContent, words = text.trim().split(/\s+/), lines = [], top = null;
      el.textContent = "";
      var spans = words.map(function (word) {
        var span = document.createElement("span");
        span.textContent = word;
        el.appendChild(span);
        el.appendChild(document.createTextNode(" "));
        return span;
      });
      spans.forEach(function (span, i) {
        if (top === null || Math.abs(span.offsetTop - top) > 4) { lines.push([]); top = span.offsetTop; }
        lines[lines.length - 1].push(words[i]);
      });
      el.textContent = "";
      lines.forEach(function (line, i) {
        var outer = document.createElement("span"), inner = document.createElement("span");
        outer.className = "line";
        inner.style.setProperty("--i", i);
        inner.textContent = line.join(" ") + " ";
        outer.appendChild(inner);
        el.appendChild(outer);
      });
      // Back to ordinary text once it has played, so it can rewrap freely.
      setTimeout(function () { el.textContent = text; }, 2600);
    });
  }

  /* --- Figures count up the first time they are seen --------------------------- */

  function countUp(el) {
    var full = el.textContent, match = full.match(/\d[\d,]*(?:\.\d+)?/);
    if (!match) return;
    var value = parseFloat(match[0].replace(/,/g, "")), places = (match[0].split(".")[1] || "").length;
    var commas = match[0].indexOf(",") > -1, begun = null;
    function frame(now) {
      begun = begun || now;
      var t = Math.min(1, (now - begun) / 1300), shown = (value * (1 - Math.pow(1 - t, 4))).toFixed(places);
      if (commas) shown = shown.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
      el.textContent = t < 1 ? full.replace(match[0], shown) : full;
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  /* --- Reveal on scroll ---------------------------------------------------------- */

  var seen = !still && "IntersectionObserver" in window ? new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      seen.unobserve(entry.target);
      if (entry.target.hasAttribute("data-count")) countUp(entry.target);
      if (!entry.target.classList.contains("reveal")) return;
      setTimeout(function () { entry.target.classList.add("is-in"); },
        parseInt(entry.target.getAttribute("data-reveal-delay") || "0", 10));
    });
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 }) : null;

  function initReveal(scope) {
    scope.querySelectorAll(".reveal, [data-count]").forEach(function (el) {
      if (seen) seen.observe(el); else el.classList.add("is-in");
    });
  }

  /* --- The footer name fills the width whatever it says ------------------------------ */

  function fit() {
    document.querySelectorAll("[data-fit]").forEach(function (el) {
      var span = el.firstElementChild;
      if (!span) return;
      el.style.fontSize = "100px";
      var width = span.getBoundingClientRect().width;
      if (width) el.style.fontSize = Math.min(100 * el.clientWidth * 0.97 / width, 420) + "px";
    });
  }
  window.addEventListener("resize", fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);

  /* --- Cookie consent --------------------------------------------------------
     First-party analytics only starts recording once "Accept all" is
     clicked — the backend checks for the vex_consent cookie before it
     sets the visitor/session cookies or writes a pageview. "Necessary only"
     just dismisses the banner without setting anything. */
  var CONSENT_COOKIE = "vex_consent";

  function getCookie(name) {
    var match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[1]) : null;
  }

  function setConsentCookie(value) {
    var maxAge = 60 * 60 * 24 * 365;
    document.cookie = CONSENT_COOKIE + "=" + value + "; path=/; max-age=" + maxAge + "; samesite=Lax";
  }

  var banner = document.querySelector("[data-cookie-banner]");
  if (banner) {
    if (!getCookie(CONSENT_COOKIE)) {
      banner.hidden = false;
    }
    var acceptBtn = banner.querySelector("[data-cookie-accept]");
    var declineBtn = banner.querySelector("[data-cookie-decline]");
    if (acceptBtn) {
      acceptBtn.addEventListener("click", function () {
        setConsentCookie("accepted");
        banner.hidden = true;
      });
    }
    if (declineBtn) {
      declineBtn.addEventListener("click", function () {
        setConsentCookie("declined");
        banner.hidden = true;
      });
    }
  }

  /* --- Forms made in the editor ------------------------------------------------- */

  function initForms(scope) {
    scope.querySelectorAll("[data-form]").forEach(function (form) {
      var questions = Array.prototype.slice.call(form.querySelectorAll("[data-question]")), whole = form.querySelector("[data-form-error]");
      var button = form.querySelector("[type=submit]"), name = button.firstElementChild || button, busy = false;
      function boxes(q) { return Array.prototype.slice.call(q.querySelectorAll("input, select, textarea")); }
      function answers(q) {
        return q.hidden ? [] : boxes(q).filter(function (b) { return b.type === "radio" || b.type === "checkbox" ? b.checked : b.value.trim(); })
          .map(function (b) { return b.value.trim().toLowerCase(); });
      }
      /* Ask only the questions whose turn it is. */
      function ask() {
        questions.forEach(function (q) {
          var after = q.getAttribute("data-after"), wanted = q.getAttribute("data-answer");
          if (after) {
            var given = answers(questions.filter(function (o) { return o.getAttribute("data-question") === after; })[0]);
            q.hidden = !(wanted ? given.indexOf(wanted) > -1 : given.length);
            boxes(q).forEach(function (b) { b.disabled = q.hidden; if (b.hasAttribute("data-required")) b.required = !q.hidden; });
          }
          if (q.hasAttribute("data-one")) { var first = boxes(q)[0]; if (first) first.required = !q.hidden && !answers(q).length; }
        });
      }
      function say(at, text) { at.textContent = text || ""; at.hidden = !text; }
      function mark(q, text) {
        var at = q.querySelector(".field-error");
        if (at) say(at, text);
        boxes(q).forEach(function (b) { if (text) b.setAttribute("aria-invalid", "true"); else b.removeAttribute("aria-invalid"); });
      }
      form.addEventListener("input", function (e) { var q = e.target.closest("[data-question]"); if (q) mark(q, ""); ask(); });
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (busy) return;
        var label = name.textContent;
        busy = true; name.textContent = button.getAttribute("data-wait"); say(whole, "");
        questions.forEach(function (q) { mark(q, ""); });
        fetch(form.action, { method: "POST", body: new FormData(form), headers: { Accept: "application/json" } }).then(function (r) {
          return r.json().then(function (answer) {
            if (r.ok && answer.go) { window.location.href = answer.go; return; }
            if (r.ok) {
              var done = document.createElement("p");
              done.className = "form-done"; done.setAttribute("role", "status"); done.tabIndex = -1; done.innerHTML = answer.html;
              form.replaceWith(done); done.focus();
              return;
            }
            var first = null;
            questions.forEach(function (q) { var text = (answer.fields || {})[q.getAttribute("data-question")]; if (text) { mark(q, text); first = first || boxes(q)[0]; } });
            say(whole, answer.error);
            if (first) first.focus();
          });
        }).catch(function () { say(whole, whole.getAttribute("data-default")); }).then(function () { busy = false; name.textContent = label; });
      });
      ask();
    });
  }

  /* --- Start ------------------------------------------------------------------- */

  /* On a phone a wide diagram scrolls sideways; start in the middle of it. */
  function initDiagrams(scope) {
    scope.querySelectorAll(".diagram-scroll").forEach(function (el) { el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2; });
  }

  function init(scope) {
    initDiagrams(scope);
    initHeader(scope);
    initAccordions(scope);
    initIndex(scope);
    initLines(scope);
    initReveal(scope);
    initForms(scope);
    if (window.VexCanvas) window.VexCanvas(scope);
    fit();
    onScroll();
  }
  window.Vex = { init: init, fit: fit };
  init(document);
})();
