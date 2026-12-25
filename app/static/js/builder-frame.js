/* Runs inside the page while it is open in the editor: works out what was
   clicked, handles typing on the page, and swaps in re-rendered sections.
   The editor itself (builder.js) is in the parent window. */
(function () {
  "use strict";
  var host = window.parent && window.parent.Builder;
  if (!host || window.parent === window) return;
  var selected = null, editing = null, section = null, typing, skipped = false, linking = false;

  function el(tag, cls, html) { var e = document.createElement(tag); e.className = cls; e.innerHTML = html || ""; return e; }
  var bar = el("div", "cms-bar"), text = el("div", "cms-bar"), add = el("button", "cms-add", "+");
  add.title = "Add a section here"; bar.hidden = text.hidden = add.hidden = true;
  bar.style.display = text.style.display = "none"; add.style.display = "none";
  bar.innerHTML = '<span class="cms-grip" draggable="true" title="Drag to move">⠿</span><b></b><button data-do="parent" title="Select what this is in">↰</button><button data-do="up" title="Move up">↑</button><button data-do="down" title="Move down">↓</button>' +
    '<button data-do="copy" title="Duplicate">⧉</button><button data-do="hide" title="Hide or show">◐</button><button data-do="remove" title="Delete">✕</button>';
  text.innerHTML = '<button data-cmd="bold" title="Bold"><strong>B</strong></button><button data-cmd="italic" title="Italic"><em>I</em></button>' +
    '<button data-cmd="link" title="Link">Link</button><button data-cmd="removeFormat" title="Remove formatting">Clear</button>';
  var line = el("div", "cms-drop"); line.style.display = "none";
  [bar, text, add, line].forEach(function (e) { document.body.appendChild(e); });

  /* The section, or the item of a free layout, that something belongs to. */
  function blockOf(node) { return node.closest("[data-b]") || node.closest("[data-g]"); }
  function sectionOf(node) { return node.closest("#main > [data-b]") || node.closest("[data-g]"); }
  function byId(id) { return id ? document.querySelector(id.slice(0, 2) === "g-" ? '[data-g="' + id.slice(2) + '"]' : '[data-b="' + id + '"]') : null; }
  function inner(block) { return block.classList.contains("fl-item"); }
  function part(block, ref) {
    return Array.prototype.filter.call(block.querySelectorAll("[data-cms]"), function (e) { return e.getAttribute("data-cms") === ref && blockOf(e) === block; })[0] || null;
  }
  function idOf(block) { return block.getAttribute("data-b") || "g-" + block.getAttribute("data-g"); }
  function show(e, x, y) { e.style.display = "flex"; e.hidden = false; e.style.left = x + "px"; e.style.top = y + "px"; }
  function hide(e) { e.style.display = "none"; }

  function placeBar() {
    document.querySelectorAll(".cms-sel").forEach(function (e) { e.classList.remove("cms-sel"); });
    hide(bar); hide(add);
    if (!section || !section.isConnected || !section.hasAttribute("data-b")) return;
    section.classList.add("cms-sel");
    var box = section.getBoundingClientRect(), top = box.top + scrollY;
    bar.querySelector("b").textContent = section.getAttribute("data-label") || "Section";
    // Keep clear of the header at the top of the page, so the logo stays clickable.
    var item = inner(section);
    bar.querySelector('[data-do="parent"]').style.display = item ? "" : "none";
    if (item) {
      show(bar, Math.max(8, Math.min(box.left, innerWidth - bar.offsetWidth - 8)), Math.max(8, top - 42));
      bar.style.left = Math.max(8, Math.min(box.left, innerWidth - bar.offsetWidth - 8)) + "px";
      show(add, box.left + box.width / 2, box.bottom + scrollY + 2); add.style.display = "block";
      add.title = section.hasAttribute("data-kids") ? "Add something inside" : "Add something below";
      return;
    }
    add.title = "Add a section here";
    var head = document.querySelector(".nav-shell .nav"), under = head && !section.contains(head) ? head.getBoundingClientRect().height : 0;
    show(bar, 12, Math.max(top + 10, under + 10));
    show(add, innerWidth / 2, box.bottom + scrollY); add.style.display = "block";
  }

  /* Only a real change is reported: opening a text and leaving it is not one. */
  function send(node, done) {
    var value = read(node), block = blockOf(node);
    if (value === node.cmsWas && !node.cmsSent) return;
    node.cmsSent = true;
    host.typed(node.getAttribute("data-cms"), value, block ? idOf(block) : "", done);
  }

  function finish() {
    if (!editing) return;
    var was = editing;
    editing = null;
    was.removeAttribute("contenteditable");
    hide(text);
    clearTimeout(typing);
    send(was, true);
    // Its section was left alone while it was being typed in.
    if (skipped) { skipped = false; host.refresh(); }
  }

  /* The page's markup turned back into the text it came from. */
  function read(node) {
    var ref = node.getAttribute("data-cms"), paras = node.getAttribute("data-kind") === "paras";
    var rich = ref.slice(0, 2) !== "r:" || ref.indexOf("r:site.") === 0;
    function walk(n) {
      var out = "";
      n.childNodes.forEach(function (c) {
        if (c.nodeType === 3) { out += c.nodeValue.replace(/\s*\n\s*/g, " "); return; }
        if (c.nodeType !== 1) return;
        var tag = c.tagName.toLowerCase();
        if (tag === "br") { out += "\n"; return; }
        var inner = walk(c);
        if (tag === "p" || tag === "div") { out += (out && !/\n$/.test(out) ? (paras ? "\n\n" : "\n") : "") + inner; return; }
        if (rich && /^(b|strong|i|em|u|s|sub|sup|code|mark)$/.test(tag)) out += "<" + tag + ">" + inner + "</" + tag + ">";
        else if (rich && tag === "a" && c.getAttribute("href")) out += '<a href="' + c.getAttribute("href").replace(/"/g, "%22") + '">' + inner + "</a>";
        else out += inner;
      });
      return out;
    }
    return walk(node).replace(/\u00a0/g, " ").replace(/\n{3,}/g, "\n\n").trim();
  }

  function begin(node) {
    linking = false;
    if (editing === node) return;
    finish();
    editing = node;
    node.cmsWas = read(node); node.cmsSent = false;
    node.setAttribute("contenteditable", "true");
    try { document.execCommand("defaultParagraphSeparator", false, "p"); } catch (e) {}
    node.focus({ preventScroll: true });
    var ref = node.getAttribute("data-cms");
    if (ref.slice(0, 2) !== "r:" || ref.indexOf("r:site.") === 0) {
      var box = node.getBoundingClientRect();
      show(text, Math.max(8, box.left + scrollX), Math.max(8, box.top + scrollY - 46));
      if (section && inner(section) && bar.style.display !== "none") {
        // An item has its own bar in that place: go beside it, or above it when there is no room.
        var right = bar.offsetLeft + bar.offsetWidth + 6, fits = right + text.offsetWidth < innerWidth - 8;
        text.style.left = (fits ? right : bar.offsetLeft) + "px"; text.style.top = (fits ? bar.offsetTop : Math.max(8, bar.offsetTop - 38)) + "px";
      }
    }
  }

  function choose(node, silent) {
    if (selected) selected.classList.remove("cms-on");
    selected = node;
    if (node) node.classList.add("cms-on");
    section = node ? blockOf(node) : section;
    placeBar();
    if (!silent) report();
  }

  function report() { host.selected(info()); }
  function info() {
    var block = section, info = { block: block ? idOf(block) : "", manage: "" };
    if (selected && selected.hasAttribute("data-cms")) {
      info.ref = selected.getAttribute("data-cms"); info.key = selected.getAttribute("data-key") || "";
      info.kind = selected.getAttribute("data-kind"); info.name = selected.getAttribute("data-ph") || "";
      var c = getComputedStyle(selected);
      info.computed = { size: parseFloat(c.fontSize), weight: c.fontWeight, color: c.color, font: c.fontFamily,
        ls: parseFloat(c.letterSpacing) / parseFloat(c.fontSize) || 0, lh: parseFloat(c.lineHeight) / parseFloat(c.fontSize) || 1.2,
        align: c.textAlign, italic: c.fontStyle === "italic", radius: parseFloat(c.borderTopLeftRadius) || 0 };
    }
    var manage = selected && selected.closest("[data-manage]");
    if (manage) info.manage = manage.getAttribute("data-manage");
    return info;
  }

  document.addEventListener("click", function (e) {
    if (e.target.closest(".cms-bar, .cms-add")) return;
    if (editing && editing.contains(e.target)) { e.preventDefault(); return; }
    // The menu's own buttons still open and close while editing.
    if (!e.target.closest("[data-nav-burger], [data-accordion-trigger], summary")) e.preventDefault();
    finish();
    var into = e.target.closest("[data-into]");
    if (into) { host.addAfter(into.getAttribute("data-into")); return; }
    var node = e.target.closest("[data-cms]"), block = blockOf(e.target);
    if (node && block && blockOf(node) !== block) node = null;
    if (!node && !block) { selected = null; return; }
    if (node) {
      choose(node);
      if (node.getAttribute("data-inline") === "1") begin(node);
    } else {
      if (selected) selected.classList.remove("cms-on");
      selected = e.target.closest("[data-manage]");
      section = block;
      placeBar();
      report();
    }
  }, true);
  document.addEventListener("submit", function (e) { e.preventDefault(); }, true);

  document.addEventListener("input", function (e) {
    if (!editing || !editing.contains(e.target)) return;
    if (!editing.textContent && !editing.querySelector("img")) editing.innerHTML = "";
    clearTimeout(typing);
    typing = setTimeout(function () {
      if (editing) send(editing, false);
    }, 350);
  });
  document.addEventListener("paste", function (e) {
    if (!editing) return;
    e.preventDefault();
    document.execCommand("insertText", false, (e.clipboardData || window.clipboardData).getData("text/plain"));
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { if (editing) finish(); else { choose(null, true); section = null; placeBar(); host.selected({}); } return; }
    if (editing) {
      if (e.key === "Enter" && editing.getAttribute("data-kind") !== "paras") { e.preventDefault(); document.execCommand("insertLineBreak"); }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); finish(); host.flush(); }
      return;
    }
    host.key(e);
  });
  /* execCommand("bold") would switch bold off inside a heading, which is
     already heavy, so the tag is added or removed directly. */
  function wrap(tag) {
    var picked = getSelection();
    if (!picked.rangeCount) return;
    if (picked.isCollapsed) { host.say("Select some words first."); return; }
    var range = picked.getRangeAt(0), start = range.startContainer, inside = (start.nodeType === 1 ? start : start.parentNode).closest(tag === "b" ? "b, strong" : "i, em");
    var node;
    if (inside && editing.contains(inside) && inside !== editing) {
      node = document.createDocumentFragment();
      var first = inside.firstChild, last = inside.lastChild;
      while (inside.firstChild) node.appendChild(inside.firstChild);
      inside.replaceWith(node);
      if (first) { range.setStartBefore(first); range.setEndAfter(last); }
    } else {
      node = document.createElement(tag);
      node.appendChild(range.extractContents());
      range.insertNode(node);
      range.selectNodeContents(node);
    }
    picked.removeAllRanges();
    picked.addRange(range);
  }
  text.addEventListener("mousedown", function (e) {
    e.preventDefault();
    var button = e.target.closest("[data-cmd]");
    if (!button || !editing) return;
    var cmd = button.getAttribute("data-cmd");
    if (cmd === "link") {
      var picked = getSelection();
      if (!picked.rangeCount || picked.isCollapsed) { host.say("Select some words first, then press Link."); return; }
      var range = picked.getRangeAt(0).cloneRange(), node = editing;
      linking = true;
      host.askLink(function (href) {
        linking = false;
        node.focus(); picked.removeAllRanges(); picked.addRange(range);
        document.execCommand(href ? "createLink" : "unlink", false, href);
        node.dispatchEvent(new Event("input", { bubbles: true }));
      });
    } else if (cmd === "removeFormat") {
      document.execCommand("removeFormat");
      document.execCommand("unlink");
    } else wrap(cmd === "bold" ? "b" : "i");
    editing.dispatchEvent(new Event("input", { bubbles: true }));
  });
  bar.addEventListener("click", function (e) {
    var button = e.target.closest("[data-do]");
    if (button && section) host.act(button.getAttribute("data-do"), idOf(section));
  });
  add.addEventListener("click", function () { if (section) host.addAfter(idOf(section)); });

  /* --- Dragging ------------------------------------------------------------
     The parent window knows what is being dragged and where it may go; this
     works out the place under the pointer. */
  function spot(e) {
    var at = e.target.closest ? e.target.closest("[data-b]") : null;
    for (; at; at = at.parentElement.closest("[data-b]")) {
      if (!at.hasAttribute("data-kids") || !host.allows(idOf(at))) continue;
      var box = at.getBoundingClientRect(), up = at.parentElement.closest("[data-b]");
      // Close to the edge of a box means beside it, when that is possible.
      if (up && host.allows(idOf(up)) && (e.clientY < box.top + 7 || e.clientY > box.bottom - 7)) continue;
      return place(e, at, Array.prototype.filter.call(at.querySelectorAll("[data-b]"), function (k) { return k.parentElement.closest("[data-b]") === at; }), at.getAttribute("data-kids") === "across");
    }
    return host.allows("") ? place(e, null, Array.prototype.slice.call(document.querySelectorAll("#main > [data-b]")), false) : null;
  }
  function place(e, parent, kids, across) {
    var rects = kids.map(function (k) { return k.getBoundingClientRect(); }), index = 0;
    rects.forEach(function (r, i) {
      if (across ? e.clientY > r.bottom || (e.clientY > r.top && e.clientX > r.left + r.width / 2) : e.clientY > r.top + r.height / 2) index = i + 1;
    });
    var out = { parent: parent ? idOf(parent) : null, index: index, across: across }, near = rects[index] || rects[index - 1], after = !rects[index];
    if (!near) { out.box = parent ? parent.getBoundingClientRect() : document.getElementById("main").getBoundingClientRect(); return out; }
    out.line = across ? { left: (after ? near.right + 3 : near.left - 5), top: near.top, width: 3, height: near.height } : { left: near.left, top: (after ? near.bottom + 1 : near.top - 4), width: near.width, height: 3 };
    return out;
  }
  function mark(where) {
    var r = where && (where.line || where.box);
    if (!r) { line.style.display = "none"; return; }
    line.className = "cms-drop" + (where.line ? "" : " is-inside"); line.style.display = "block";
    line.style.left = r.left + scrollX + "px"; line.style.top = r.top + scrollY + "px"; line.style.width = r.width + "px"; line.style.height = r.height + "px";
  }
  document.addEventListener("dragover", function (e) {
    if (!host.dragging()) return;
    var where = spot(e);
    mark(where);
    if (where) e.preventDefault();
  });
  document.addEventListener("drop", function (e) {
    if (!host.dragging()) return;
    e.preventDefault();
    var where = spot(e);
    mark(null);
    if (where) host.dropped(where.parent, where.index);
  });
  document.addEventListener("dragleave", function (e) { if (!e.relatedTarget) mark(null); });
  document.addEventListener("dragend", function () { mark(null); host.drag(null); });
  document.addEventListener("dragstart", function (e) {
    // Pictures and links would otherwise be dragged by the browser itself.
    if (!e.target.closest || !e.target.closest(".cms-grip")) { if (!editing) e.preventDefault(); return; }
    e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", idOf(section));
    host.drag({ id: idOf(section) });
  });

  window.addEventListener("blur", function () { if (!linking) finish(); });
  window.addEventListener("resize", placeBar);
  window.addEventListener("load", placeBar);

  /* --- Called by the editor ---------------------------------------------- */

  var server = {};   // each part as the server last sent it, before scripts touched it
  function parts(doc) {
    var out = {};
    doc.querySelectorAll("#main > [data-b], [data-g]").forEach(function (e) { out[idOf(e)] = e; });
    return out;
  }

  window.Frame = {
    remember: function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html"), found = parts(doc);
      server = {};
      Object.keys(found).forEach(function (id) { server[id] = found[id].outerHTML; });
    },
    /* Swap in only what changed, so nothing jumps and typing isn't lost. */
    update: function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html"), fresh = parts(doc), now = parts(document);
      var main = document.getElementById("main"), busy = editing && sectionOf(editing), changed = [], open = section && idOf(section);
      var ref = selected && selected.getAttribute("data-cms"), sent = {};
      Object.keys(now).forEach(function (id) { if (!fresh[id]) now[id].remove(); });
      var previous = null;
      Object.keys(fresh).forEach(function (id) {
        var next = fresh[id], html = next.outerHTML, current = now[id];
        sent[id] = html;
        if (current && (current === busy || html === server[id])) {
          if (current === busy && html !== server[id]) { sent[id] = ""; skipped = true; }
        } else {
          var node = document.importNode(next, true);
          if (current) current.replaceWith(node);
          else main.appendChild(node);
          current = node;
          changed.push(node);
        }
        if (id.slice(0, 2) !== "g-") {
          var spot = previous ? previous.nextElementSibling : main.firstElementChild;
          if (spot !== current) main.insertBefore(current, spot);
          previous = current;
        }
      });
      server = sent;
      ["#theme-css", "#cms-registry", "#cms-page"].forEach(function (s) {
        var a = document.querySelector(s), b = doc.querySelector(s);
        if (a && b && a.textContent !== b.textContent) a.textContent = b.textContent;
      });
      document.querySelectorAll("style[data-gs]").forEach(function (e) { e.remove(); });
      doc.querySelectorAll("style[data-gs]").forEach(function (e) { document.body.appendChild(document.importNode(e, true)); });
      doc.querySelectorAll('link[href*="fonts.googleapis"]').forEach(function (l) { Frame.font(l.href); });
      var mobile = document.querySelector(".mobile-nav"), nextMobile = doc.querySelector(".mobile-nav");
      if (mobile && nextMobile) mobile.innerHTML = nextMobile.innerHTML;
      changed.forEach(function (node) {
        var wrap = { querySelectorAll: function (q) {
          var list = Array.prototype.slice.call(node.querySelectorAll(q));
          if (node.matches(q)) list.unshift(node);
          return list;
        } };
        if (window.Vex) window.Vex.init(wrap);
      });
      var live = document.getElementById("live-css");
      if (live && !skipped) live.textContent = "";
      if (open) {
        section = byId(open);
        if (!editing) {
          selected = ref && section ? part(section, ref) : null;
          if (selected) selected.classList.add("cms-on");
        }
        placeBar();
      }
      return changed.length;
    },
    focus: function (id, ref, scroll) {
      finish();
      section = byId(id);
      if (selected) selected.classList.remove("cms-on");
      selected = null;
      if (section && ref) selected = part(section, ref);
      if (selected) selected.classList.add("cms-on");
      document.body.classList.toggle("cms-cookies", id === "g-cookies");
      if (section && scroll !== false && id !== "g-header" && id !== "g-cookies") {
        var box = section.getBoundingClientRect();
        if (inner(section)) { if (box.top > innerHeight - 80 || box.bottom < 140) scrollTo({ top: box.top + scrollY - innerHeight * 0.35, behavior: "smooth" }); }
        else if (box.top > innerHeight * 0.6 || box.bottom < 120) scrollTo({ top: box.top + scrollY - 90, behavior: "smooth" });
      }
      placeBar();
      return section ? info() : {};
    },
    css: function (id, css) {
      var style = document.getElementById(id);
      if (!style) { style = document.createElement("style"); style.id = id; document.body.appendChild(style); }
      if (style.textContent !== css) style.textContent = css;
    },
    font: function (href) {
      if (Array.prototype.some.call(document.querySelectorAll('link[rel="stylesheet"]'), function (l) { return l.href === new URL(href, location).href; })) return;
      var link = document.createElement("link");
      link.rel = "stylesheet"; link.href = href;
      document.head.appendChild(link);
    },
    /* A "p:" value belongs to one block; the others are shared. */
    text: function (ref, value, id) {
      if (editing && editing.getAttribute("data-cms") === ref) return;
      document.querySelectorAll("[data-cms]").forEach(function (e) {
        var block = ref.slice(0, 2) === "p:" && blockOf(e);
        if (block && idOf(block) !== id) return;
        if (e.getAttribute("data-cms") !== ref || e.getAttribute("data-inline") !== "1" || /[<{]/.test(value)) return;
        if (e.getAttribute("data-kind") === "paras") {
          e.innerHTML = "";
          value.split("\n").filter(Boolean).forEach(function (line) { var p = document.createElement("p"); p.textContent = line; e.appendChild(p); });
        } else { e.textContent = value; e.style.whiteSpace = value.indexOf("\n") > -1 ? "pre-line" : ""; }
      });
    },
    registry: function () { return JSON.parse(document.getElementById("cms-registry").textContent || "{}"); },
    redraw: function () { window.dispatchEvent(new CustomEvent("vex:themechange", { detail: {} })); window.dispatchEvent(new Event("resize")); },
    finish: finish
  };
  fetch(location.href, { credentials: "same-origin" }).then(function (r) { return r.text(); }).then(Frame.remember);
  host.ready(window);
})();
