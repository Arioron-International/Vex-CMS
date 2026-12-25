/* The visual editor: what is open, what is selected, undo, saving, publishing.
   Every change goes through commit(), so everything can be undone. */
(function () {
  "use strict";
  var B = window.B, h = B.h, boot = B.boot, schema = boot.schema;
  var $ = function (id) { return document.getElementById(id); };
  var frame = $("frame"), win = null, page = {}, docs = {}, dirty = {}, sel = {}, panel = "sections", insertAfter = null, insertInto = false, kept = null, dragged = null, unfolded = {};
  var past = [], future = [], timer = null, saving = null, stuck = false, warned = false, pendingList = [], when = "", tab = "content", folds = {};
  var CONTEXT = { brand_detail: ["brand", "record"], product_detail: ["product", "record"], research_detail: ["paper"], news_article: ["article"], job_detail: ["job"] };

  /* --- Documents ---------------------------------------------------------- */

  function data(key) { return (docs[key] || {}).data || {}; }
  function blocksNow() { return data(page.key).blocks || []; }
  function isGlobal(id) { return String(id).slice(0, 2) === "g-"; }
  function spec(id) {
    if (isGlobal(id)) return schema.globals[id.slice(2)];
    var b = find(id);
    return b && schema.blocks[b.type];
  }
  function find(id, from) {
    if (isGlobal(id)) return (from || data("globals"))[id.slice(2)] || { props: {}, styles: {} };
    return (locate(id, from) || {}).block;
  }
  /* The blocks from the section down to this one. Free layouts nest. */
  function trail(id, from) {
    var out = [];
    (function look(list) {
      return (list || []).some(function (b) { out.push(b); if (b.id === id || look(b.blocks)) return true; out.pop(); return false; });
    })(id ? (from || data(page.key)).blocks : []);
    return out;
  }
  function locate(id, from) {
    var path = trail(id, from), block = path[path.length - 1], parent = path[path.length - 2] || null;
    if (!block) return null;
    var list = parent ? parent.blocks : (from || data(page.key)).blocks;
    return { block: block, parent: parent, list: list, index: list.indexOf(block) };
  }
  function docOf(id) { return isGlobal(id) ? "globals" : page.key; }
  /* The block inside `from`, created when it is a header or footer nobody has touched. */
  function own(id, from) {
    if (!isGlobal(id)) return find(id, from);
    var g = from[id.slice(2)] = from[id.slice(2)] || {};
    g.props = g.props || {}; g.styles = g.styles || {};
    return g;
  }

  /* tag: changes sharing one, made in quick succession, are one undo step. */
  function commit(key, change, tag, quiet) {
    if (stuck) { reloadNotice(); return; }
    if (!docs[key]) return;
    var before = JSON.stringify(docs[key].data), next = JSON.parse(before), last = past[past.length - 1], now = Date.now();
    var result = change(next);
    if (result) next = result;
    if (JSON.stringify(next) === before) return;
    if (!(tag && last && last.tag === tag && last.key === key && now - last.at < 2500)) past.push({ key: key, page: page.key, before: before, tag: tag, at: now });
    else last.at = now;
    if (past.length > 200) past.shift();
    future = [];
    docs[key].data = next;
    touched(key);
    if (!quiet) { drawLeftIf(key); }
  }
  function touched(key) {
    dirty[key] = true;
    docs[key].draft = true;
    state("Saving…");
    buttons();
    clearTimeout(timer);
    timer = setTimeout(save, 550);
  }
  function step(from, to) {
    var entry = from.pop();
    if (win && win.Frame) win.Frame.finish();
    if (!entry || !docs[entry.key]) return;
    to.push({ key: entry.key, page: entry.page, before: JSON.stringify(docs[entry.key].data), at: 0 });
    docs[entry.key].data = JSON.parse(entry.before);
    touched(entry.key);
    if (entry.key === "theme") liveTheme();
    if (sel.block && !spec(sel.block)) sel = {};
    drawLeft(); drawRight();
  }
  function buttons() { $("undo").disabled = !past.length; $("redo").disabled = !future.length; }
  function state(text, bad) { $("save-state").textContent = text; $("save-state").classList.toggle("is-bad", !!bad); }

  function save() {
    clearTimeout(timer);
    if (saving) return saving.then(function () { return Object.keys(dirty).length ? save() : null; });
    var keys = Object.keys(dirty);
    if (!keys.length || stuck) return Promise.resolve();
    var body = {};
    keys.forEach(function (k) { body[k] = { data: docs[k].data, version: docs[k].version }; });
    dirty = {};
    saving = B.api("/builder/save", { docs: body }).then(function (r) {
      Object.keys(r.versions).forEach(function (k) { docs[k].version = r.versions[k]; });
      setPending(r.pending);
      saving = null; warned = false;
      state(Object.keys(dirty).length ? "Saving…" : "Draft saved");
      refresh();
    }, function (e) {
      saving = null;
      keys.forEach(function (k) { dirty[k] = true; });
      if (e.status === 409) { stuck = true; state("Not saved", true); reloadNotice(e.message); }
      else if (e.refused) {
        // Nothing to gain from retrying: go back to what the server has.
        state("Not saved", true); B.toast(e.message, true); dirty = {}; past = []; future = [];
        load(keys).then(function () { buttons(); drawLeft(); drawRight(); refresh(); });
      } else { state(e.signedOut ? "Signed out. Not saved yet" : "Not saved. Trying again…", true); timer = setTimeout(save, 4000); if (e.signedOut && !warned) { warned = true; B.toast(e.message, true); } }
    });
    return saving;
  }
  function flush() { return save().then(function () { return Object.keys(dirty).length && !stuck ? save() : null; }); }
  function reloadNotice(message) {
    if (document.querySelector(".veil")) return;
    B.modal("This was changed somewhere else", h("p", { style: "margin:0;color:var(--t2)" }, (message || "Someone else has edited this since you opened it.") + " Your last change here was not saved."), { stay: true,
      foot: [h("button.btn.solid", { onclick: function () { dirty = {}; location.reload(); } }, "Reload the editor")] });
  }
  function load(keys) {
    return B.api("/builder/load?keys=" + encodeURIComponent(keys.join(","))).then(function (r) {
      Object.keys(r.docs).forEach(function (k) { docs[k] = r.docs[k]; });
      setPending(r.pending);
    });
  }

  /* --- The page in the frame -------------------------------------------------- */

  function address(url, mode) { var u = new URL(url, location.origin); u.searchParams.set("cms", mode); return u.pathname + u.search; }
  function open(url) {
    if (!url) { B.toast("There is nothing published to show with this yet. Add an entry first.", true); return; }
    flush().then(function () { document.querySelector(".stage-in").classList.add("is-busy"); sel = {}; insertAfter = null; win = null; frame.src = address(url, "edit"); });
  }
  var asked = 0;
  function refresh() {
    if (!win) return;
    var mine = ++asked, target = win;
    document.querySelector(".stage-in").classList.add("is-busy");
    fetch(target.location.href, { credentials: "same-origin", cache: "no-store" }).then(function (r) { return r.text(); }).then(function (html) {
      if (mine !== asked || target !== win) return;
      // Newer edits are on their way; wait for the render that includes them.
      if (Object.keys(dirty).length) return;
      win.Frame.update(html);
      document.querySelector(".stage-in").classList.remove("is-busy");
    }).catch(function () { document.querySelector(".stage-in").classList.remove("is-busy"); });
  }
  function reload() { if (win) { win.location.reload(); win = null; } }

  function template() { return (page.template || "").slice(5); }
  function pageInfo() { return boot.pages.filter(function (p) { return p.key === template(); })[0] || { name: "Page", group: "" }; }

  window.Builder = {
    ready: function (w) {
      page = JSON.parse(w.document.getElementById("cms-page").textContent);
      load([page.key, "theme", "globals", "strings", "binds"]).then(function () {
        win = w;
        document.querySelector(".stage-in").classList.remove("is-busy");
        var info = pageInfo(), record = (info.records || []).filter(function (r) { return r.url === w.location.pathname; })[0];
        $("page-name").textContent = info.name + (record ? " · " + record.name : "");
        $("preview").href = address(w.location.pathname + w.location.search, "preview");
        try { sessionStorage.setItem("builder-page", w.location.pathname); } catch (e) {}
        if (!Object.keys(dirty).length) state(docs[page.key].draft ? "Draft saved" : "");
        if (sel.block) w.Frame.focus(sel.block);
        drawLeft(); drawRight();
      }, function (e) { B.toast(e.message, true); });
    },
    selected: function (info) {
      sel = info || {};
      if (sel.block && !isGlobal(sel.block)) { insertAfter = sel.block; insertInto = false; }
      tab = "content";
      if (panel === "sections" || panel === "add") drawLeft();
      drawRight();
    },
    typed: function (ref, value, block, done) {
      setRef(ref, block, value, true);
      // The box in the panel follows what is typed on the page.
      var box = $("right").querySelector("[data-main] textarea, [data-main] input[type=text]");
      if (box && sel.ref === ref && sel.block === block && document.activeElement !== box) box.value = value;
    },
    act: act,
    addAfter: function (id) { insertAfter = id; insertInto = trail(id).length > 1 || !(find(id).blocks || [1]).length; show("add"); },
    /* Dragging, from the panels or on the page. */
    drag: function (what) { dragged = what; }, dragging: function () { return !!dragged; }, allows: fits,
    dropped: function (parent, index) { var what = dragged; dragged = null; if (what) drop(what, parent, index); },
    askLink: B.askLink, say: B.toast, flush: flush, refresh: refresh,
    key: shortcuts
  };

  /* --- Reading and writing values ------------------------------------------------ */

  function siteValue(ref) { var b = data("binds"); return ref in b ? b[ref] : boot.site[ref]; }
  function bindOf(block, field) {
    var v = block && block.props ? block.props[field.key] : undefined;
    if (v && typeof v === "object" && v.$bind) return v.$bind;
    return v === undefined || v === null ? field.bind || "" : "";
  }
  function getProp(id, field) {
    var block = find(id), bind = bindOf(block, field);
    if (bind) return siteValue(bind);
    var v = block && block.props ? block.props[field.key] : undefined;
    return v === undefined || v === null ? B.copy(field.default) : B.copy(v);
  }
  /* A question that another one waits for keeps its place when it is renamed. */
  var emptied = {};  // the name a question had before it was cleared for retyping
  function follow(id, value) {
    var old = getProp(id, fieldFor(id, "questions")) || [], names = value.map(function (q) { return B.plain(q.label || ""); });
    if (old.length === value.length) value.forEach(function (q, i) {
      var at = id + "." + i, was = B.plain(old[i].label || "") || emptied[at], now = names[i];
      if (!now) { emptied[at] = was; return; }
      delete emptied[at];
      // Still there under its old name: it was moved or copied, not renamed.
      if (was && names.indexOf(was) < 0) value.forEach(function (other) { if (other.if_question === was) other.if_question = now; });
    });
  }
  function setProp(id, field, value, more) {
    if (field.key === "questions" && Array.isArray(value)) follow(id, value);
    var bind = bindOf(find(id), field), tag = id + field.key;
    if (bind && boot.can_settings) commit("binds", function (d) { d[bind] = value; }, tag);
    else commit(docOf(id), function (d) { own(id, d).props[field.key] = value; }, tag);
  }
  function fieldFor(id, path) {
    var s = spec(id), fields = s ? s.fields : [], field = null;
    path.split(".").forEach(function (part) {
      if (/^\d+$/.test(part)) return;
      field = fields.filter(function (f) { return f.key === part; })[0];
      fields = (field && field.fields) || [];
    });
    return field;
  }
  function getPath(id, path) {
    var parts = path.split("."), value = getProp(id, fieldFor(id, parts[0]) || { key: parts[0] });
    parts.slice(1).forEach(function (p) { value = value === null || value === undefined ? undefined : value[p]; });
    if (value === undefined && parts.length > 1) { var f = fieldFor(id, path); value = f && f.default; }
    return value;
  }
  function setPath(id, path, value) {
    var parts = path.split("."), top = fieldFor(id, parts[0]);
    if (parts.length === 1) { setProp(id, top, value); return; }
    var whole = getProp(id, top) || [], at = whole;
    parts.slice(1, -1).forEach(function (p, i) { if (at[p] === undefined || at[p] === null) at[p] = /^\d+$/.test(parts[i + 2]) ? [] : {}; at = at[p]; });
    at[parts[parts.length - 1]] = value;
    if (top.key === "questions") follow(id, whole);
    commit(docOf(id), function (d) { own(id, d).props[top.key] = whole; }, id + path);
  }
  function getRef(ref, id) {
    var kind = ref.slice(0, 1), name = ref.slice(2);
    if (kind === "p") return getPath(id, name);
    if (kind === "s") { var s = data("strings"); if (name in s) return s[name]; var d = schema.strings.filter(function (x) { return x.key === name; })[0]; return d ? d.default : ""; }
    var binds = data("binds");
    if (name in binds) return binds[name];
    if (name in boot.site) return boot.site[name];
    return ((win && win.Frame.registry()[ref]) || {}).value;
  }
  function setRef(ref, id, value) {
    var kind = ref.slice(0, 1), name = ref.slice(2);
    if (kind === "p") setPath(id, name, value);
    else if (kind === "s") {
      if (!boot.can_settings) { B.toast("Your role cannot change the shared wording.", true); return; }
      commit("strings", function (d) { d[name] = value; }, ref);
    } else {
      if (name.slice(0, 5) === "site." && !boot.can_settings) { B.toast("Your role cannot change site settings.", true); return; }
      commit("binds", function (d) { d[name] = value === null ? "" : value; }, ref);
    }
  }

  /* --- Sections ------------------------------------------------------------------------ */

  function newId(type) { return type.replace(/_/g, "-") + "-" + Math.random().toString(36).slice(2, 10); }
  /* A new block from its definition, or from {type, props, blocks}. */
  function build(from) {
    var s = schema.blocks[from.type], out = { id: newId(from.type), type: from.type, props: B.copy(from.props || {}), styles: {} };
    if (!s.inner) out.section = {};
    if (s.kids) out.blocks = (from.blocks || s.start || []).map(build);
    return out;
  }
  /* A copy in which every id is new, so nothing on the page is there twice. */
  function fresh(block) {
    var out = B.copy(block);
    (function rename(b) { b.id = newId(b.type); (b.blocks || []).forEach(rename); })(out);
    return out;
  }
  function some(block, test) { return test(block) || (block.blocks || []).some(function (b) { return some(b, test); }); }
  function mayAdd(block) {
    if (some(block, function (b) { return !schema.blocks[b.type]; })) { B.toast("That uses a kind of section this site does not have.", true); return false; }
    if (!boot.can_settings && some(block, function (b) { return schema.blocks[b.type].admin; })) { B.toast("Your role cannot add custom HTML.", true); return false; }
    return true;
  }
  /* The same rule as accepts() in app/cms/blocks.py. */
  function accepts(parent, type) {
    var s = schema.blocks[type];
    if (!s) return false;
    if (!parent) return !s.inner;
    if (!schema.blocks[parent].kids) return false;
    if (parent === "row" || type === "column") return parent === "row" && type === "column";
    return !!(s.inner || s.nest);
  }
  /* Where something new goes: inside what is selected when it fits there,
     otherwise after it, or after whatever it is in. */
  function spotFor(type) {
    var at = trail(insertAfter), last = at[at.length - 1];
    if (last && schema.blocks[last.type].kids && accepts(last.type, type) && (at.length > 1 || insertInto || schema.blocks[type].inner)) return { parent: last.id, index: last.blocks.length };
    for (var i = at.length - 1; i >= 0; i--) {
      var up = at[i - 1];
      if (accepts(up && up.type, type)) return { parent: up ? up.id : null, index: (up ? up.blocks : blocksNow()).indexOf(at[i]) + 1, after: at[i] };
    }
    return accepts(null, type) ? { parent: null, index: blocksNow().length } : null;
  }
  function insert(block, where) {
    if (!mayAdd(block)) return;
    where = where || spotFor(block.type);
    if (!where) {
      // An item on its own gets an open section around it.
      var wrap = build({ type: "free", blocks: [] });
      wrap.blocks = [block]; where = spotFor("free");
      if (block.type === "column") { var row = build({ type: "row", blocks: [] }); row.blocks = [block]; wrap.blocks = [row]; }
      insertAt(wrap, where);
    } else insertAt(block, where);
    insertAfter = block.id; insertInto = false; sel = { block: block.id }; tab = "content";
    show("sections"); drawRight();
    save().then(function () { waitFor(block.id); });
  }
  function insertAt(block, where) {
    commit(page.key, function (d) { (where.parent ? find(where.parent, d).blocks : d.blocks).splice(where.index, 0, block); });
  }
  function canMove(id, parent) {
    var block = find(id), into = parent ? find(parent) : null;
    return !!block && (!parent || !!into) && accepts(into && into.type, block.type) && !trail(parent).some(function (b) { return b.id === id; });
  }
  function move(id, parent, index) {
    if (!canMove(id, parent)) return;
    commit(page.key, function (d) {
      var from = locate(id, d), to = parent ? find(parent, d).blocks : d.blocks;
      from.list.splice(from.index, 1);
      if (from.list === to && from.index < index) index--;
      if (!parent) from.block.section = from.block.section || {};
      to.splice(index, 0, from.block);
    });
    pick(id);
    save().then(function () { setTimeout(function () { waitFor(id); }, 400); });
  }
  function waitFor(id, tries) {
    tries = tries || 0;
    if (!win || tries > 40) return;
    if (win.document.querySelector('[data-b="' + id + '"]')) {
      if (sel.block === id && trail(id).length > 1 && !$("right").contains(document.activeElement)) pick(id); else win.Frame.focus(id);
    } else setTimeout(function () { waitFor(id, tries + 1); }, 120);
  }
  function act(what, id) {
    if (isGlobal(id)) return;
    var at = locate(id);
    if (!at) return;
    var block = at.block, up = at.parent;
    if (what === "parent") { if (up) pick(up.id); return; }
    if (what === "copy") { insert(fresh(block), { parent: up && up.id, index: at.index + 1 }); return; }
    if (what === "clip") { try { localStorage.setItem("builder-section", JSON.stringify(block)); B.toast("Copied. Open any page and choose Add, then Paste."); } catch (e) { B.toast("Your browser did not allow copying.", true); } return; }
    if (what === "save") {
      B.ask("Save for reuse", [{ key: "name", label: "Name", kind: "text", value: snippet(block) || schema.blocks[block.type].label, help: "Find it under Add on any page. Each time you use it you get a copy of its own." }], "Save", function (v) {
        return B.api("/builder/saved", { name: v.name, block: block }).then(function (r) { kept = r.saved; B.toast("Saved. It is under Add, on every page."); if (panel === "add") drawLeft(); }); });
      return;
    }
    commit(page.key, function (d) {
      var own = locate(id, d), list = own.list, i = own.index, b = own.block;
      if (what === "hide") { if (b.hidden) delete b.hidden; else b.hidden = true; }
      if (what === "remove") list.splice(i, 1);
      if (what === "up" && i > 0) list.splice(i - 1, 0, list.splice(i, 1)[0]);
      if (what === "down" && i < list.length - 1) list.splice(i + 1, 0, list.splice(i, 1)[0]);
    });
    if (what === "remove") {
      sel = {}; insertAfter = null; if (win) win.Frame.focus("");
      B.toast((up ? "Deleted." : "Section deleted.") + " Undo brings it back.");
      if (up) pick(up.id);
    }
    drawLeft(); drawRight();
    if (what !== "hide") save().then(function () { if (what !== "remove") setTimeout(function () { waitFor(id); }, 400); });
  }
  function pick(id) {
    var s = spec(id), info = win ? win.Frame.focus(id, s && s.main ? "p:" + s.main : null) : null;
    sel = info && info.block ? info : { block: id }; tab = "content"; insertInto = false;
    if (!isGlobal(id)) insertAfter = id;
    drawLeft(); drawRight();
  }

  function fits(parent) {
    if (!dragged) return false;
    if (dragged.id) return canMove(dragged.id, parent);
    var into = parent ? find(parent) : null;
    return (!parent || !!into) && (accepts(into && into.type, dragged.type) || (!parent && dragged.type !== "column"));
  }
  function drop(what, parent, index) {
    if (what.id) { move(what.id, parent, index); return; }
    var block = what.make();
    if (!parent && schema.blocks[block.type].inner) { var wrap = build({ type: "free", blocks: [] }); wrap.blocks = [block]; block = wrap; }
    insert(block, { parent: parent, index: index });
  }

  /* --- Left panels ------------------------------------------------------------------------ */

  function head(title) { return h.apply(null, ["div.side-head", null, h("h2", null, title)].concat([].slice.call(arguments, 1))); }
  function show(name) {
    panel = name;
    document.querySelectorAll(".rail button").forEach(function (b) { b.classList.toggle("is-on", b.dataset.panel === name); });
    $("left").scrollTop = 0;
    drawLeft();
  }
  function drawLeftIf(key) { if (panel === "sections" && key === page.key) drawLeft(); }
  function drawLeft() {
    if (!docs[page.key]) return;
    var keep = $("left").scrollTop;
    $("left").replaceChildren.apply($("left"), PANELS[panel]().flat(3).filter(Boolean));
    $("left").scrollTop = keep;
  }

  function snippet(b) {
    var s = schema.blocks[b.type], text = "";
    if (b.type === "el_field") {
      var shown = getProp(b.id, fieldFor(b.id, "field"));
      return recordFields(b.id).filter(function (f) { return f.key === shown; }).map(function (f) { return f.label; })[0] || "";
    }
    if (b.type === "form") return B.plain(getProp(b.id, fieldFor(b.id, "name")) || "");
    ["heading", "text", "title", "content", "eyebrow"].some(function (k) {
      var f = s.fields.filter(function (x) { return x.key === k; })[0];
      if (f) text = B.plain(getProp(b.id, f)).slice(0, 60);
      return text;
    });
    return text;
  }

  var PANELS = {
    sections: function () {
      function fixed(id, icon, label) { return h("button.row", { class: sel.block === id ? "is-on" : "", onclick: function () { pick(id); } }, B.icon(icon), h("span.row-text", null, label), h("span.badge", null, "Every page")); }
      var chosen = trail(sel.block).map(function (b) { return b.id; });
      var rows = tree(blocksNow(), null, 0);
      function tree(list, parent, depth) { return list.map(function (b, i) { return line(b, i, parent, depth); }).flat(); }
      function line(b, i, parent, depth) {
        var s = schema.blocks[b.type];
        if (!s) return [];
        var open = !!s.kids && (unfolded[b.id] === undefined ? chosen.indexOf(b.id) > -1 : unfolded[b.id]);
        var row = h("div.row", { draggable: "true", class: (sel.block === b.id ? "is-on " : "") + (b.hidden ? "is-hidden" : ""), tabindex: "0", role: "button", style: depth ? "padding-left:" + (8 + depth * 14) + "px" : null,
          onclick: function () { pick(b.id); }, onkeydown: function (e) { if (e.key === "Enter" && e.target === row) pick(b.id); },
          ondragstart: function (e) { dragged = { id: b.id }; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", b.id); }, ondragend: function () { dragged = null; clear(); },
          ondragover: function (e) { if (!dragged) return; clear(); if (mark(e)) e.preventDefault(); }, ondragleave: clear,
          ondrop: function (e) { e.preventDefault(); var to = dragged && mark(e), what = dragged; clear(); dragged = null; if (to) drop(what, to.parent, to.index); } },
          s.kids ? B.tool(open ? "fa-angle-down" : "fa-angle-right", open ? "Close" : "Show what is inside", function () { unfolded[b.id] = !open; drawLeft(); }, { class: "fold-btn" }) : null,
          B.icon(s.icon), h("span.row-text", null, s.label, h("small", null, s.kids ? "" : snippet(b))),
          h("span.row-tools", null, B.tool(b.hidden ? "fa-eye-slash" : "fa-eye", b.hidden ? "Show" : "Hide", function () { act("hide", b.id); }), B.tool("fa-clone", "Duplicate", function () { act("copy", b.id); }), B.tool("fa-trash", "Delete", function () { act("remove", b.id); })));
        /* Shows where a drop would go, and returns it: into the middle of
           something that holds others, or before or after. */
        function mark(e) {
          var r = row.getBoundingClientRect(), y = (e.clientY - r.top) / r.height, into = s.kids && fits(b.id), beside = fits(parent);
          if (into && (!beside || (y > 0.3 && y < 0.7))) { row.classList.add("drop-into"); return { parent: b.id, index: b.blocks.length }; }
          if (!beside) return null;
          row.classList.add(y > 0.5 ? "drop-after" : "drop-before");
          return { parent: parent, index: i + (y > 0.5 ? 1 : 0) };
        }
        function clear() { row.classList.remove("drop-after", "drop-before", "drop-into"); }
        return [row].concat(open ? tree(b.blocks || [], b.id, depth + 1) : []);
      }
      var shared = page.variant && page.key === page.template;
      return [head(pageInfo().name, h("button.btn.quiet.small", { onclick: function () { insertAfter = null; show("add"); } }, B.icon("fa-plus"), "Add")), h("div.pad", null,
        shared ? h("p.note", null, "This layout is shared by every page of this kind. To change only this one, open ", h("button", { onclick: function () { show("page"); } }, "Page"), ".") : null,
        h("div.rows", null, fixed("g-header", "fa-bars", "Header and menu"), rows, fixed("g-footer", "fa-shoe-prints", "Footer")))];
    },

    add: function () {
      var context = CONTEXT[template()] || [], groups = {}, clip = null, wrap = h("div");
      try { clip = JSON.parse(localStorage.getItem("builder-section")); } catch (e) {}
      if (!kept) B.api("/builder/saved").then(function (r) { kept = r.saved; draw(); }, function () {});
      var at = trail(insertAfter), after = at[at.length - 1], open = at.length > 1 || insertInto;
      Object.keys(schema.blocks).forEach(function (k) {
        var s = schema.blocks[k];
        if (s.off || (k === "column" && !spotFor(k))) return;
        if ((s.needs && context.indexOf(s.needs) < 0) || (s.admin && !boot.can_settings)) return;
        // Inside a free layout, what fits there comes first.
        (groups[s.group] = groups[s.group] || []).push(s);
      });
      var search = h("input", { type: "search", placeholder: "Find something to add", oninput: draw });
      function card(s, make, label) {
        var c = h("button.card", { title: (s.help || label) + " (click, or drag onto the page)", draggable: "true", onclick: function () { insert(make()); },
          ondragstart: function (e) { dragged = { make: make, type: s.key }; e.dataTransfer.effectAllowed = "copyMove"; e.dataTransfer.setData("text/plain", s.key); }, ondragend: function () { dragged = null; } }, B.icon(s.icon), h("span", null, label));
        return c;
      }
      function draw() {
        var q = search.value.toLowerCase(), mine = (kept || []).filter(function (x) { return schema.blocks[x.block.type] && x.name.toLowerCase().indexOf(q) > -1; });
        wrap.replaceChildren();
        if (mine.length) wrap.append(h("div.group-name", null, "Saved by you"), h("div.rows", null, mine.map(function (x) {
          var s = schema.blocks[x.block.type], make = function () { return fresh(x.block); };
          return h("div.row", { tabindex: "0", role: "button", draggable: "true", onclick: function () { insert(make()); }, onkeydown: function (e) { if (e.key === "Enter" && e.target === this) insert(make()); },
            ondragstart: function (e) { dragged = { make: make, type: s.key }; e.dataTransfer.effectAllowed = "copyMove"; e.dataTransfer.setData("text/plain", s.key); }, ondragend: function () { dragged = null; } }, B.icon(s.icon), h("span.row-text", null, x.name),
            h("span.row-tools", null, B.tool("fa-trash", "Remove from this list", function () { B.confirm("Remove “" + x.name + "”?", "Pages that already use it keep their copy.", "Remove", function () { B.api("/builder/saved/" + x.id + "/delete", {}).then(function (r) { kept = r.saved; draw(); }, function (e) { B.toast(e.message, true); }); }); })));
        })));
        var names = Object.keys(groups), first = ["Items", "Build your own"];
        names = first.concat(names.filter(function (n) { return first.indexOf(n) < 0; }));
        names.forEach(function (g) {
          var list = (groups[g] || []).filter(function (s) { return (s.label + " " + s.help + " " + g).toLowerCase().indexOf(q) > -1; });
          if (first.indexOf(g) > -1) list.sort(function (a, b) { return schema.order.indexOf(a.key) - schema.order.indexOf(b.key); });
          if (list.length) wrap.append(h("div.group-name", null, g), h("div.cards", null, list.map(function (s) { return card(s, function () { return build({ type: s.key }); }, s.label); })));
        });
      }
      draw();
      var name = after && "“" + schema.blocks[after.type].label + "”";
      return [head(open ? "Add something" : "Add a section"), h("div.pad", null, h("p.note", null, !after ? "Goes at the end of the page." : open && schema.blocks[after.type].kids ? "Goes inside " + name + " when it fits there, otherwise below it." : "Goes below " + name + "."), search,
        clip && schema.blocks[clip.type] ? h("button.btn.quiet.wide", { style: "margin-top:12px", onclick: function () { insert(fresh(clip)); } }, B.icon("fa-paste"), "Paste “" + schema.blocks[clip.type].label + "”") : null, h("div", { style: "height:16px" }), wrap)];
    },

    pages: function () {
      return [head("Pages", h("button.btn.solid.small", { onclick: newPage }, B.icon("fa-plus"), "New page")), h("div.pad", null, pageRows(function () {}))];
    },

    design: function () {
      if (!boot.can_settings) return [head("Design"), h("div.pad", null, h("p.note", null, "Your role cannot change the site's design. An administrator can."))];
      var theme = data("theme"), all = {};
      boot.theme.forEach(function (g) { g.controls.forEach(function (c) { all[c.key] = c; }); });
      var read = function (k) { return theme[k] === undefined || theme[k] === null ? B.copy(all[k].default) : theme[k]; };
      return [head("Design", B.tool("fa-rotate-left", "Back to the original design", function () {
        B.confirm("Back to the original design?", "Every font, colour and size returns to how it started. You can undo this.", "Reset the design", function () { commit("theme", function () { return {}; }); liveTheme(); drawLeft(); });
      })), h("div.pad", { style: "padding-bottom:12px" }, h("p.note", null, "Applies to the whole site."), h("div.group-name", null, "Colour sets"), h("div.presets", null, boot.presets.map(function (p) {
        var v = Object.assign({}, p.base, p.values), strip = h("div");
        ["light_bg", "light_sunken", "light_accent", "light_inverse", "dark_bg", "dark_accent"].forEach(function (k) { var i = h("i"); i.style.background = v[k]; strip.append(i); });
        return h("button.preset", { onclick: function () { commit("theme", function (d) { Object.keys(p.base).forEach(function (k) { delete d[k]; }); Object.assign(d, p.values); }); liveTheme(); drawLeft(); } }, strip, p.name);
      }))), boot.theme.map(function (g) {
        var name = "design-" + g.group;
        var fold = h("details.fold", { open: !!folds[name], ontoggle: function () { folds[name] = fold.open; } }, h("summary", null, B.icon(g.icon), g.group), h("div.pad", null, g.controls.map(function (c) {
          return B.control(c, function () { return read(c.key); }, function (v, more) { commit("theme", function (d) { if (v === null || v === undefined || B.same(v, c.default)) delete d[c.key]; else d[c.key] = v; }, "theme" + c.key, true); liveTheme(); },
            { palette: false, refresh: function () { if (/font/.test(c.kind)) drawLeft(); }, reset: function () { return data("theme")[c.key] !== undefined && !/fontfiles/.test(c.kind); }, clear: function () { commit("theme", function (d) { delete d[c.key]; }); liveTheme(); drawLeft(); } });
        })));
        return fold;
      })];
    },

    menus: function () {
      function row(id, icon, label, text) { return h("button.row", { class: sel.block === id ? "is-on" : "", onclick: function () { pick(id); } }, B.icon(icon), h("span.row-text", null, label, h("small", null, text))); }
      return [head("Menus and footer"), h("div.pad", null, h("p.note", null, "These appear on every page. Choose one, then edit it on the right."), h("div.rows", null, row("g-header", "fa-bars", "Header and menu", "Logo, menu, button, announcement"), row("g-footer", "fa-shoe-prints", "Footer", "Columns, links, statement"), row("g-cookies", "fa-cookie-bite", "Cookie notice", "Text and buttons")))];
    },

    wording: function () {
      if (!boot.can_settings) return [head("Wording"), h("div.pad", null, h("p.note", null, "Your role cannot change the shared wording."))];
      var wrap = h("div"), search = h("input", { type: "search", placeholder: "Find a phrase", oninput: draw });
      function draw() {
        var q = search.value.toLowerCase();
        wrap.replaceChildren.apply(wrap, schema.strings.filter(function (s) { return (s.label + s.default + (data("strings")[s.key] || "")).toLowerCase().indexOf(q) > -1; }).map(function (s) {
          return B.control({ key: s.key, label: s.label, kind: s.default.length > 40 ? "textarea" : "text" }, function () { return getRef("s:" + s.key); }, function (v) { commit("strings", function (d) { if (v === s.default) delete d[s.key]; else d[s.key] = v; }, "s:" + s.key); },
            { reset: function () { return s.key in data("strings"); }, clear: function () { commit("strings", function (d) { delete d[s.key]; }); draw(); } });
        }));
      }
      draw();
      return [head("Wording"), h("div.pad", null, h("p.note", null, "Small phrases the site uses in many places: badges, dates, form messages. Words in {braces} are filled in for you."), h("div", { style: "margin-bottom:16px" }, search), wrap)];
    },

    page: function () {
      var info = pageInfo(), meta = data(page.key).meta || {}, custom = info.id;
      function field(f) { return B.control(f, function () { return meta[f.key]; }, function (v) { commit(page.key, function (d) { d.meta = d.meta || {}; if (v === "" || v === false || v === null) delete d.meta[f.key]; else d.meta[f.key] = v; }, "meta" + f.key); }, {}); }
      var out = [head("This page")], body = h("div.pad");
      out.push(body);
      if (custom) {
        var update = function (change) { return B.api("/builder/page/" + info.id, change).then(function (r) { boot.pages = r.pages; B.addresses(); return r; }); };
        body.append(h("div.f-inline", { style: "margin-bottom:16px" }, h("span.badge", null, info.live ? "Live" : "Not published yet"), h("span", { style: "color:var(--t2)" }, "/" + info.slug)),
          h("div.dg-tools", { style: "margin-bottom:22px" }, h("button.btn.quiet.small", { onclick: function () {
            B.ask("Title and address", [{ key: "title", label: "Title", kind: "text", value: info.name }, { key: "slug", label: "Address", kind: "text", value: info.slug, help: "The old address will send visitors to the new one." }], "Save", function (v) {
              return update(v).then(function () { open("/" + boot.pages.filter(function (p) { return p.id === info.id; })[0].slug); }); });
          } }, "Rename"), h("button.btn.quiet.small", { onclick: function () { newPage(null, page.key); } }, "Duplicate"),
          info.live ? h("button.btn.quiet.small", { onclick: function () { update({ live: false }).then(function () { B.toast("Taken offline. Visitors no longer see it."); drawLeft(); }, function (e) { B.toast(e.message, true); }); } }, "Take offline") : docs[page.key].published ? h("button.btn.quiet.small", { onclick: function () { update({ live: true }).then(function () { B.toast("The page is live."); drawLeft(); }, function (e) { B.toast(e.message, true); }); } }, "Put live") : null,
          h("button.btn.quiet.small.bad", { onclick: function () { B.confirm("Delete “" + info.name + "”?", "The page and its history are removed. This cannot be undone.", "Delete the page", function () { update({ delete: true }).then(function () { past = []; future = []; dirty = {}; delete docs[page.key]; load([]); open("/"); }, function (e) { B.toast(e.message, true); }); }); } }, "Delete")));
      }
      if (page.variant) {
        var own = page.key === page.variant, name = win ? win.document.title.split(" — ")[0] : "this page";
        body.append(h("div.group-name", null, "Layout"), h("p.note", null, own ? "“" + name + "” has a layout of its own. Changes to the shared layout do not reach it." : "This layout is shared by every page of this kind."),
          own ? h("button.btn.quiet.wide", { style: "margin-bottom:20px", onclick: function () { B.confirm("Go back to the shared layout?", "The separate layout for “" + name + "” is removed.", "Use the shared layout", function () { flush().then(function () { return B.api("/builder/reset", { key: page.key }); }).then(function () { past = []; future = []; buttons(); reload(); }, function (e) { B.toast(e.message, true); }); }); } }, "Follow the shared layout again")
            : h("button.btn.quiet.wide", { style: "margin-bottom:20px", onclick: function () {
              flush().then(function () { return load([page.variant]); }).then(function () { return B.api("/builder/save", { docs: Object.fromEntries([[page.variant, { data: B.copy(data(page.key)), version: docs[page.variant].version }]]) }); })
                .then(function () { B.toast("“" + name + "” now has its own layout."); reload(); }, function (e) { B.toast(e.message, true); }); } }, "Give “" + name + "” its own layout"));
      }
      body.append(h("div.group-name", null, "Search engines and link previews"),
        field({ key: "title", label: "Title", kind: "text", placeholder: page.variant ? "Uses the entry's title" : win ? win.document.title : "", help: page.variant ? "Leave blank to use each entry's own title." : null }),
        field({ key: "description", label: "Description", kind: "textarea", help: page.variant || meta.description || !win ? null : "Now: " + (win.document.querySelector("meta[name=description]") || {}).content }), field({ key: "og_image", label: "Share image", kind: "image" }), field({ key: "noindex", label: "Hide from search engines", kind: "bool" }));
      if (!custom) body.append(h("div.group-name", null, "Start over"), h("button.btn.quiet.wide", { onclick: function () {
        B.confirm("Put this page back to how it came?", "All sections return to the original layout, as a draft. You can undo this until you publish, and History keeps earlier versions.", "Reset the page", function () {
          B.api("/builder/history/default?key=" + encodeURIComponent(page.key)).then(function (r) { commit(page.key, function () { return r.data; }); sel = {}; drawLeft(); drawRight(); }, function (e) { B.toast(e.message, true); }); }); } }, "Reset this page"));
      return out;
    },

    history: function () {
      var list = h("div.rows", null, h("p.note", null, "Loading…")), choice = PANELS.history.key || page.key;
      if (choice.slice(0, 5) === "page:") choice = page.key;
      var menu = h("select", { onchange: function () { PANELS.history.key = menu.value; drawLeft(); } }, [[page.key, "This page"]].concat(boot.can_settings ? [["theme", "Design"], ["globals", "Header and footer"], ["strings", "Wording"]] : []).map(function (o) { return h("option", { value: o[0] }, o[1]); }));
      menu.value = choice;
      B.api("/builder/history?key=" + encodeURIComponent(choice)).then(function (rows) {
        list.replaceChildren.apply(list, rows.map(function (r) {
          return h("div.row", null, B.icon("fa-clock"), h("span.row-text", null, new Date(r.when).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }), h("small", null, r.label + (r.by ? " by " + r.by : ""))),
            h("button.btn.quiet.small", { onclick: function () { B.api("/builder/history/" + r.id).then(function (v) { if (B.same(v.data, data(choice))) { B.toast("That is how it is now."); return; } commit(choice, function () { return v.data; }); if (choice === "theme") liveTheme(); sel = {}; drawRight(); B.toast("Brought back as a draft. Publish to make it live."); }, function (e) { B.toast(e.message, true); }); } }, "Restore"));
        }));
        if (!rows.length) list.append(h("p.note", null, "A version is kept each time you publish. There are none yet."));
      }, function (e) { B.toast(e.message, true); });
      return [head("History"), h("div.pad", null, h("div", { style: "margin-bottom:14px" }, menu), list, h("p.f-help", { style: "margin-top:16px" }, "News, companies and other entries keep their own history on their edit screens."))];
    },

    help: function () {
      return [head("How it works"), h("div.pad", null, h("div.help-list", null, [
        ["Change any text", "Click it on the page and type. Select a few words for bold, italic or a link."], ["Change how it looks", "With something selected, open Style on the right: font, size, colour, spacing. Phone has its own values."],
        ["Images, icons and drawings", "Click one to swap it for an upload, a file you have, or a line drawing."], ["Diagrams", "Click the diagram, then Edit the diagram. Drag boxes, pull lines between them."],
        ["Sections", "Drag them in the Sections list. The blue + on the page adds one below."], ["Free layouts", "Add a Free layout, then put anything in it. Drag from Add onto the page, or move things by the dots on their bar."], ["Use something again", "Press the bookmark on the right to save it. It is then under Add on every page."], ["Companies, news, roles", "Text typed over an entry changes the entry itself, everywhere it appears. To add or remove entries, use the Manage button on the right."],
        ["Nothing is live until you publish", "Changes save as a draft only editors can see."]].map(function (r) { return h("div", null, h("b", null, r[0]), h("span", null, r[1])); })),
        h("div.group-name", null, "Keyboard"), h("div.help-list", null, [["Ctrl Z", "Undo"], ["Ctrl Shift Z", "Redo"], ["Ctrl S", "Save the draft now"], ["Esc", "Finish typing, then deselect"]].map(function (r) { return h("div", null, h("kbd", null, r[0]), " ", h("span", null, r[1])); })))];
    }
  };

  function pageRows(after) {
    var groups = ["Pages", "Your pages", "Templates", "Messages"], names = { Templates: "Entry pages", Messages: "Error pages" };
    return h("div", null, groups.map(function (g) {
      var list = boot.pages.filter(function (p) { return p.group === g; });
      if (!list.length) return null;
      return [h("div.group-name", null, names[g] || g), h("div.rows", null, list.map(function (p) {
        var on = p.key === template(), waiting = pendingList.some(function (x) { return x.key === "page:" + p.key; });
        var row = h("button.row", { class: on ? "is-on" : "", onclick: function () { after(); open(p.url); } }, B.icon(g === "Templates" ? "fa-table-list" : "fa-file"), h("span.row-text", null, p.name, h("small", null, g === "Templates" ? (p.records.length + " using it") : p.group === "Messages" ? "" : p.url)),
          waiting || p.live === false ? h("span.badge", null, p.live === false ? "Draft" : "Edited") : null);
        if (g !== "Templates" || !on || !p.records.length) return row;
        var menu = h("select", { style: "margin:4px 0 8px", "aria-label": "Entry to show", onchange: function () { after(); open(menu.value); } }, p.records.map(function (r) { return h("option", { value: r.url }, r.name); }));
        menu.value = win ? win.location.pathname : "";
        return [row, menu];
      }).flat())];
    }).flat());
  }

  function newPage(e, source) {
    var linked = false;
    B.ask(source ? "Duplicate this page" : "New page", [{ key: "title", label: "Title", kind: "text" }, { key: "slug", label: "Address", kind: "text", placeholder: "Made from the title" }].concat(source ? [] : [
      { key: "starter", label: "Start from", kind: "select", value: "standard", options: boot.starters.map(function (s) { return [s.key, s.name]; }) }]).concat(boot.can_settings ? [{ key: "menu", label: "Add it to the menu", kind: "bool" }] : []), "Create page", function (v) {
      return flush().then(function () { return B.api("/builder/page", { title: v.title, slug: v.slug, starter: v.starter, copy: source }); }).then(function (r) {
        boot.pages = r.pages; B.addresses();
        if (v.menu && !linked) {
          linked = true;
          var f = schema.globals.header.fields.filter(function (x) { return x.key === "menu"; })[0], menu = getProp("g-header", f);
          menu.push({ link: { label: v.title, url: r.url, new: false }, panel: "", links: [] });
          setProp("g-header", f, menu);
        }
        open(r.url);
      });
    });
  }

  /* --- Right panel ---------------------------------------------------------------------- */

  function drawRight() {
    if (!docs[page.key]) return;
    var box = $("right"), keep = box.scrollTop, s = sel.block && spec(sel.block);
    box.replaceChildren.apply(box, (!s ? [head("Nothing selected"), h("div.pad", null, h("p.note", null, "Click anything on the page to change it. Text can be typed over directly."))]
      : trail(sel.block).length > 1 ? item(s) : sel.ref ? element(s) : section(s)).filter(Boolean));
    box.scrollTop = keep;
  }

  function manageBox() {
    if (!sel.manage) return null;
    var parts = sel.manage.split("."), t = boot.types[parts[0]];
    if (!t) return null;
    return h("div.pad", { style: "display:grid;gap:7px" }, parts[1] ? h("a.btn.quiet.wide", { target: "_blank", href: boot.admin + "/content/" + parts[0] + "/" + parts[1] }, B.icon("fa-arrow-up-right-from-square"), "Edit all of this " + t.label.toLowerCase()) : null,
      h("a.btn.quiet.wide", { target: "_blank", href: boot.admin + "/content/" + parts[0] }, B.icon("fa-list"), "Manage " + t.plural.toLowerCase()));
  }

  /* The fields of the content this part of the page is about: the nearest
     list around it, or else the entry the whole page shows. */
  function recordFields(id, whose) {
    var source = whose === "own" ? getProp(id, fieldFor(id, "source")) : pageInfo().type;
    if (whose !== "own") trail(id).slice(0, -1).forEach(function (b) { if (b.type === "repeat") source = getProp(b.id, fieldFor(b.id, "source")); });
    return (boot.types[source] || {}).fields || [];
  }
  /* A setting that chooses a field, turned into a list of those there are. */
  function settle(id, f) {
    if (f.fields) return Object.assign({}, f, { fields: f.fields.map(function (x) { return settle(id, x); }) });
    if (f.kind !== "field") return f;
    if (f.pick === "questions") {
      // Read afresh each time: questions are added while this is open.
      return Object.defineProperty(Object.assign({}, f, { kind: "select" }), "options", { enumerable: true, get: function () {
        var seen = {};
        return [["", f.none]].concat((getProp(id, fieldFor(id, "questions")) || []).map(function (q) { return B.plain(q.label || ""); })
          .filter(function (l) { var fresh = l && !seen[l]; seen[l] = true; return fresh; }).map(function (l) { return [l, l]; }));
      } });
    }
    var list = recordFields(id, f.pick), out = list.map(function (x) { return [x.key, x.label]; });
    if (list.length && f.default === "title" && !list.some(function (x) { return x.key === "title"; })) out.unshift(["title", "Title"]);
    if (f.none || !out.length) out.unshift(["", out.length ? f.none : "Nothing to choose from here"]);
    else if (f.default === "") out.unshift(["", "Choose…"]);
    return Object.assign({}, f, { kind: "select", options: out, help: f.help || (list.length || f.none ? null : "Put this in a “List of content”, or on the page of an entry.") });
  }

  function propControl(id, f, more) {
    f = settle(id, f);
    if (f.when_kind && fieldFor(id, "field")) {
      var chosen = getProp(id, fieldFor(id, "field")), of = recordFields(id).filter(function (x) { return x.key === chosen; })[0];
      if (f.when_kind.indexOf(of ? of.kind : "text") < 0) return null;
    }
    var bind = bindOf(find(id), f), block = find(id), ctx = Object.assign({
      refresh: drawRight,
      reset: function () { var p = (find(id) || {}).props || {}; return !bind && p[f.key] !== undefined && !B.same(p[f.key], f.default); },
      clear: function () { commit(docOf(id), function (d) { delete own(id, d).props[f.key]; }); },
      diagram: function () { return getProp(id, f) || ((win && win.Frame.registry()["d:" + id + "." + f.key]) || {}).value; }
    }, more);
    if (bind) ctx.after = h("div.f-shared", null, boot.can_settings ? "Shared: changes everywhere this text appears. " : "Shared text. Your change will apply here only. ",
      boot.can_settings ? h("button", { type: "button", onclick: function () { var v = siteValue(bind); commit(docOf(id), function (d) { own(id, d).props[f.key] = v || ""; }); drawRight(); } }, "Use different text here") : null);
    if (f.when && !B.shown(f.when, function (k) { var x = fieldFor(id, k); return x ? getProp(id, x) : undefined; })) return null;
    return B.control(f, function () { return getProp(id, f); }, function (v, going) { setProp(id, f, v, going); if (win && typeof v === "string") win.Frame.text((bind ? "r:" + bind : "p:" + f.key), v, id); }, ctx);
  }

  function section(s) {
    var id = sel.block, g = isGlobal(id), block = find(id), type = block.type, out = [];
    out.push(g ? head(s.label) : head(s.label, B.tool("fa-bookmark", "Save for reuse", function () { act("save", id); }), B.tool("fa-copy", "Copy to another page", function () { act("clip", id); }), B.tool("fa-clone", "Duplicate", function () { act("copy", id); }),
      B.tool(block.hidden ? "fa-eye-slash" : "fa-eye", block.hidden ? "Show" : "Hide", function () { act("hide", id); }), B.tool("fa-trash", "Delete", function () { act("remove", id); })));
    if (g && !boot.can_settings) { out.push(h("div.pad", null, h("p.note", null, "Your role cannot change this. An administrator can."))); return out; }
    if (!g) out.push(h("div.tabs", null, [["content", "Content"], ["design", "Design"]].map(function (t) { return h("button", { class: tab === t[0] ? "is-on" : "", onclick: function () { tab = t[0]; drawRight(); } }, t[1]); })));
    if (g || tab === "content") {
      if (s.help) out.push(h("div.pad", { style: "padding-bottom:4px" }, h("p.note", { style: "margin:0 0 8px" }, s.help)));
      out.push(h("div.pad", null, s.fields.map(function (f) { return propControl(id, f); })));
      if (s.manage) { sel.manage = sel.manage || s.manage; }
      if (s.kids) out.push(h("div.pad", null, h("button.btn.quiet.wide", { onclick: function () { insertAfter = id; insertInto = true; show("add"); } }, B.icon("fa-plus"), "Add something inside")));
      out.push(manageBox());
    } else {
      var groups = {}, values = function (k) { var f = schema.section.filter(function (x) { return x.key === k; })[0], v = (find(id).section || {})[k]; return v !== undefined && v !== null ? v : (s.section || {})[k] !== undefined ? s.section[k] : f.default; };
      schema.section.forEach(function (f) { (groups[f.group] = groups[f.group] || []).push(f); });
      Object.keys(groups).forEach(function (name) {
        var fold = h("details.fold", { open: folds["s-" + name] !== false, ontoggle: function () { folds["s-" + name] = fold.open; } }, h("summary", null, name), h("div.pad", null, groups[name].filter(function (f) { return B.shown(f.when, values); }).map(function (f) {
          return B.control(f, function () { return values(f.key); }, function (v) { commit(page.key, function (d) { var b = own(id, d); b.section = b.section || {}; b.section[f.key] = v; }, id + "s" + f.key); }, { refresh: f.kind === "range" ? null : drawRight,
            reset: function () { return ((find(id) || {}).section || {})[f.key] !== undefined; }, clear: function () { commit(page.key, function (d) { delete own(id, d).section[f.key]; }); } });
        })));
        out.push(fold);
      });
    }
    return out;
  }

  /* Something inside a free layout: all its settings, then its looks. */
  function item(s) {
    var id = sel.block, at = trail(id), block = at[at.length - 1], path = sel.ref && sel.ref[0] === "p" ? sel.ref.slice(2).split(".") : [], out = [];
    var crumbs = h("div.crumb", { style: "flex-wrap:wrap" });
    at.slice(0, -1).forEach(function (b) { crumbs.append(h("button", { onclick: function () { pick(b.id); } }, schema.blocks[b.type].label), B.icon("fa-angle-right")); });
    crumbs.append(h("span", null, s.label));
    out.push(crumbs, head(s.label, B.tool("fa-bookmark", "Save for reuse", function () { act("save", id); }), B.tool("fa-copy", "Copy to another page", function () { act("clip", id); }), B.tool("fa-clone", "Duplicate", function () { act("copy", id); }),
      B.tool(block.hidden ? "fa-eye-slash" : "fa-eye", block.hidden ? "Show" : "Hide", function () { act("hide", id); }), B.tool("fa-trash", "Delete", function () { act("remove", id); })));
    if (s.help) out.push(h("div.pad", { style: "padding-bottom:4px" }, h("p.note", { style: "margin:0 0 8px" }, s.help)));
    out.push(h("div.pad", null, s.fields.map(function (f) {
      var mine = path[0] === f.key, more = f.key === "button" ? { button: true } : {};
      if (mine && /^\d+$/.test(path[1])) { more.open = {}; more.open[path[1]] = true; }
      var control = propControl(id, f, more);
      if (control && mine && path.length === 1) control.setAttribute("data-main", "");
      return control;
    })));
    if (s.kids) out.push(h("div.pad", null, h("button.btn.quiet.wide", { onclick: function () { if (block.type === "row") insert(build({ type: "column" }), { parent: id, index: block.blocks.length }); else window.Builder.addAfter(id); } }, B.icon("fa-plus"), block.type === "row" ? "Add a column" : "Add something inside")));
    if (s.manage) sel.manage = sel.manage || s.manage;
    out.push(manageBox());
    if (sel.key && sel.ref[0] !== "s") out.push(styles(id, sel.key));
    out.push(styles(id, "box"));
    return out;
  }

  var RECORD = { text: "textarea", paras: "textarea", markdown: "markdown", image: "image", lines: "lines", gallery: "gallery" };
  function element(s) {
    var id = sel.block, ref = sel.ref, path = ref.slice(2), field, control, out = [], name = sel.name || "Selected";
    if (isGlobal(id) && !boot.can_settings) return section(s);
    if (ref[0] === "p") {
      field = fieldFor(id, path);
      var row = path.match(/^(\w+)\.(\d+)$/), top = fieldFor(id, path.split(".")[0]);
      if (row) { var open = {}; open[row[2]] = true; field = top; control = propControl(id, top, { open: open }); }
      else if (field && path.indexOf(".") < 0) control = propControl(id, field);
      else if (field) control = B.control(field, function () { return getPath(id, path); }, function (v) { setPath(id, path, v); if (win && typeof v === "string") win.Frame.text(ref, v, id); }, { refresh: drawRight, button: top.item === "Button" });
      if (field) name = field.label;
    } else {
      var info = (win && win.Frame.registry()[ref]) || {}, kind = ref[0] === "s" ? "textarea" : RECORD[info.kind] || info.kind || "textarea";
      if (kind === "text") kind = "textarea";
      var str = ref[0] === "s" && schema.strings.filter(function (x) { return x.key === path; })[0];
      name = str ? str.label : info.label || name;
      field = { key: path, label: name, kind: kind, help: ref[0] === "s" ? "Used wherever this phrase appears." : /^r:site\./.test(ref) ? "Shared: changes everywhere this text appears." : kind === "lines" ? "One per line. Use | to separate the parts, as shown." : "Changes the entry itself, everywhere it appears." };
      control = B.control(field, function () { return getRef(ref, id); }, function (v) { setRef(ref, id, v); if (win && typeof v === "string") win.Frame.text(ref, v); }, { refresh: drawRight });
    }
    out.push(h("div.crumb", null, h("button", { onclick: function () { pick(id); } }, s.label), B.icon("fa-angle-right"), h("span", null, name)), head(name));
    if (control) { control.setAttribute("data-main", ""); out.push(h("div.pad", { style: "padding-bottom:4px" }, control)); }
    if (sel.kind === "link") {
      var target = (getPath(id, path) || {}).url, known = boot.pages.some(function (p) { return p.url === target || (p.records || []).some(function (r) { return r.url === target; }); });
      if (known) out.push(h("div.pad", null, h("button.btn.quiet.wide", { onclick: function () { open(target); } }, B.icon("fa-arrow-right"), "Edit the page it goes to")));
    }
    out.push(manageBox());
    if (sel.key && ref[0] !== "s") out.push(styles(id, sel.key));
    return out;
  }

  function styles(id, key) {
    var pre = when, whole = key === "box", c = whole ? {} : sel.computed || {}, image = !whole && /image/.test(sel.kind), current = ((find(id) || {}).styles || {})[key] || {};
    function set(k, v) {
      commit(docOf(id), function (d) {
        var b = own(id, d); b.styles = b.styles || {}; var st = b.styles[key] = b.styles[key] || {};
        if (v === null || v === undefined || v === "" || v === false) delete st[pre + k]; else st[pre + k] = v;
        if (!Object.keys(st).length) delete b.styles[key];
      }, id + key + pre + k, true);
      current = ((find(id) || {}).styles || {})[key] || {};
      liveStyle(id);
    }
    function f(k, label, kind, more) { return B.control(Object.assign({ key: k, label: label, kind: kind }, more), function () { return current[pre + k]; }, function (v) { set(k, v); }, { reset: function () { return current[pre + k] !== undefined; }, clear: function () { set(k, null); drawRight(); } }); }
    function range(k, label, min, max, step, unit, auto) { return f(k, label, "range", { min: min, max: max, step: step, unit: unit, auto: auto }); }
    function toggles(items) { return h("div.f", null, h("div.btns", null, items.map(function (i) {
      var on = i[1] === "italic" || i[1] === "underline" ? !!current[pre + i[1]] : current[pre + i[1]] === i[2];
      return h("button", { type: "button", title: i[3], "aria-label": i[3], class: on ? "is-on" : "", onclick: function () { set(i[1], on ? null : i[2]); drawRight(); } }, B.icon(i[0])); }))); }
    var body = h("div.pad", null, h("div.seg", { style: "margin-bottom:15px;width:max-content" }, [["", "All", "desktop"], ["t_", "Tablet", "tablet"], ["m_", "Phone", "mobile"], ["h_", "Hover", "desktop"]].map(function (x) {
      return h("button", { type: "button", class: when === x[0] ? "is-on" : "", "aria-pressed": String(when === x[0]), onclick: function () { when = x[0]; device(x[2]); drawRight(); } }, x[1]);
    })));
    if (when) body.append(h("p.f-help", { style: "margin:-4px 0 15px" }, { t_: "Only what differs on tablets. Phones follow it, unless you change them too.", m_: "Only what differs on phones.", h_: "How it looks while the pointer is on it." }[when]));
    if (!image) {
      var font = h("div.f", null, h("div.f-head", null, h("span.f-label", null, "Font")), B.fontMenu(current[pre + "font"], function (v) { set("font", v); }, true));
      body.append(font, range("size", "Size", 8, 220, 1, "px", Math.round(c.size) || 16), range("weight", "Weight", 300, 900, 10, "", c.weight),
        toggles([["fa-align-left", "align", "left", "Left"], ["fa-align-center", "align", "center", "Centre"], ["fa-align-right", "align", "right", "Right"], ["fa-italic", "italic", true, "Italic"], ["fa-underline", "underline", true, "Underline"]]),
        f("color", "Colour", "color"), f("bg", whole ? "Background" : "Behind the text", "color"), range("ls", "Letter spacing", -0.1, 0.5, 0.005, "em", c.ls), range("lh", "Line height", 0.7, 2.6, 0.01, "", c.lh),
        f("case", "Capitals", "select", { options: [["", "As designed"], ["none", "As typed"], ["uppercase", "UPPERCASE"], ["lowercase", "lowercase"], ["capitalize", "Each Word"]] }));
    } else body.append(f("ratio", "Shape", "select", { options: [["", "As designed"], ["auto", "Original"], ["21/9", "Panorama"], ["16/9", "Wide"], ["3/2", "Photo"], ["4/3", "Standard"], ["1/1", "Square"], ["3/4", "Portrait"], ["9/16", "Tall"]] }), f("fit", "Fitting", "select", { options: [["", "As designed"], ["cover", "Fill and crop"], ["contain", "Show all of it"]] }), range("w", "Width", 5, 100, 1, "%", 100));
    body.append(range("mw", "Maximum width", 40, 1600, 10, "px", 1600), f("place", "Placed", "select", { options: [["", "As designed"], ["left", "Left"], ["center", "In the middle"], ["right", "Right"]] }), range("mt", "Space above", -120, 240, 2, "px", 0), range("mb", "Space below", -120, 240, 2, "px", 0), range("pad", "Inner space", 0, 120, 1, "px", 0), range("radius", "Rounded corners", 0, 120, 1, "px", c.radius), range("opacity", "Opacity", 0, 1, 0.05, "", 1));
    if (when !== "h_") body.append(B.control({ key: "hide", label: { t_: "Hide on tablets", m_: "Hide on phones" }[when] || "Hide", kind: "bool" }, function () { return current[pre + "hide"]; }, function (v) { set("hide", v); }, {}));
    /* The rest is folded away: most items never need it. */
    function more(name, keys, controls) {
      var used = keys.some(function (k) { return current[pre + k] !== undefined; }), id = "style-" + name;
      var fold = h("details.fold.inner", { open: folds[id] === undefined ? used : folds[id], ontoggle: function () { folds[id] = fold.open; } }, h("summary", null, name), h("div.fold-in", null, controls));
      body.append(fold);
    }
    function any(k) { return current[pre + k] !== undefined ? current[pre + k] : current[k]; }
    function pickOne(k, label, options) { return B.control({ key: k, label: label, kind: "select", options: options }, function () { return current[pre + k]; }, function (v) { set(k, v); drawRight(); }, {}); }
    more("Border", ["bw", "bs", "bc", "bside"], [range("bw", "Thickness", 0, 24, 1, "px", 0), f("bc", "Colour", "color"),
      f("bs", "Line", "select", { options: [["", "Solid"], ["dashed", "Dashed"], ["dotted", "Dotted"], ["double", "Double"]] }),
      f("bside", "Where", "select", { options: [["", "All around"], ["top", "Above"], ["bottom", "Below"], ["left", "Left"], ["right", "Right"]] })]);
    more("Shadow", ["sh", "shx", "shy", "shb", "shs", "shc"], [pickOne("sh", "Shadow", [["", "As designed"], ["none", "None"], ["small", "Small"], ["medium", "Medium"], ["large", "Large"], ["own", "Your own"]])]
      .concat(any("sh") === "own" ? [range("shx", "Sideways", -80, 80, 1, "px", 0), range("shy", "Down", -80, 80, 1, "px", 8), range("shb", "Softness", 0, 120, 1, "px", 24), range("shs", "Spread", -40, 60, 1, "px", 0)] : [],
        any("sh") && any("sh") !== "none" ? [f("shc", "Colour", "color")] : []));
    more("Second background colour", ["bg2", "bga"], [f("bg2", "Fades into", "color"), range("bga", "Direction", 0, 360, 5, "°", 180)]);
    more("Space inside, each side", ["pt", "pr", "pb", "pl"], [range("pt", "Top", 0, 240, 1, "px", 0), range("pr", "Right", 0, 240, 1, "px", 0), range("pb", "Bottom", 0, 240, 1, "px", 0), range("pl", "Left", 0, 240, 1, "px", 0)]);
    more("Size and position", ["mh", "lift", "rot", "sc", "z"].concat(image ? [] : ["w"]), (image ? [] : [range("w", "Width", 5, 100, 1, "%", 100)]).concat([range("mh", "Minimum height", 0, 900, 10, "px", 0), range("lift", "Move down", -200, 200, 1, "px", 0),
      range("rot", "Turn", -180, 180, 1, "°", 0), range("sc", "Scale", 50, 150, 1, "%", 100), range("z", "In front of others", 0, 20, 1, "", 0)]));
    if (Object.keys(current).length) body.append(h("button.btn.quiet.wide", { onclick: function () { commit(docOf(id), function (d) { delete own(id, d).styles[key]; }); liveStyle(id); drawRight(); } }, "Clear all styling"));
    var fold = h("details.fold", { open: whole && sel.key ? !!folds.box : folds.style !== false, ontoggle: function () { if (whole && sel.key) folds.box = fold.open; else folds.style = fold.open; } }, h("summary", null, whole && sel.key ? "Box around it" : "Style"), body);
    return fold;
  }

  /* --- Instant preview of design changes ------------------------------------------------- */

  var styleTimer, styleAsk = 0;
  function liveStyle(id) {
    clearTimeout(styleTimer);
    styleTimer = setTimeout(function () {
      var mine = ++styleAsk, b = find(id);
      B.api("/builder/css", { theme: data("theme"), block: { id: id, type: b ? b.type : "", styles: b ? b.styles : {} } }).then(function (r) {
        if (mine !== styleAsk || !win) return;
        r.block_fonts.forEach(win.Frame.font); win.Frame.css("live-css", r.block);
      }, function () {});
    }, 40);
  }
  var themeTimer, themeAsk = 0;
  function liveTheme() {
    clearTimeout(themeTimer);
    themeTimer = setTimeout(function () {
      var mine = ++themeAsk;
      B.api("/builder/css", { theme: data("theme") }).then(function (r) {
        if (mine !== themeAsk || !win) return;
        r.fonts.forEach(win.Frame.font); win.Frame.css("theme-css", r.css); win.Frame.css("custom-css", r.custom); win.Frame.redraw();
      }, function () {});
    }, 40);
  }
  B.themeValue = function (k) { return data("theme")[k]; };
  B.cssColor = function (v) {
    var m = String(v || "").match(/^var\((--[\w-]+)\)$/);
    return m && win ? win.getComputedStyle(win.document.documentElement).getPropertyValue(m[1]).trim() : v || "transparent";
  };

  /* --- Publishing ---------------------------------------------------------------------------- */

  function setPending(list) {
    pendingList = list || [];
    $("pending-count").hidden = !pendingList.length;
    $("pending-count").textContent = pendingList.length;
  }
  function publish() {
    if (win) win.Frame.finish();
    flush().then(function () {
      if (stuck) return;
      if (!pendingList.length) { B.toast("Everything is already live."); return; }
      var chosen = {}, list = h("div.rows", null, pendingList.map(function (p) {
        chosen[p.key] = true;
        var box = h("input", { type: "checkbox", checked: true, onchange: function () { chosen[p.key] = box.checked; } });
        var row = h("label.row", null, box, h("span.row-text", null, p.name, h("small", null, p.by ? "Changed by " + p.by : "")), h("button.btn.quiet.small", { type: "button", onclick: function (e) {
          e.preventDefault();
          B.confirm("Discard changes to “" + p.name + "”?", "It goes back to what visitors see now. This cannot be undone.", "Discard", function () {
            B.api("/builder/discard", { keys: [p.key] }).then(function (r) { setPending(r.pending); row.remove(); delete chosen[p.key]; past = []; future = []; buttons(); sel = {}; reload(); }, function (x) { B.toast(x.message, true); }); });
        } }, "Discard"));
        return row;
      }));
      var go = h("button.btn.solid", { onclick: function () {
        var keys = Object.keys(chosen).filter(function (k) { return chosen[k]; });
        if (!keys.length) return;
        go.disabled = true;
        var mine = B.copy(data("binds"));
        B.api("/builder/publish", { keys: keys }).then(function (r) {
          if (keys.indexOf("binds") > -1) Object.keys(mine).forEach(function (k) { if (k in boot.site) boot.site[k] = mine[k]; });
          close(); setPending(r.pending); past = []; future = []; buttons(); state("Published"); B.toast("Published. Your changes are live.");
          B.api("/builder/pages").then(function (p) { boot.pages = p; B.addresses(); reload(); });
        }, function (e) { go.disabled = false; B.toast(e.message, true); });
      } }, "Publish");
      var close = B.modal("Publish changes", h("div", null, h("p.note", null, "Visitors will see these as soon as you publish."), list), { foot: [h("button.btn.quiet", { onclick: function () { close(); } }, "Not yet"), go] });
    });
  }

  /* --- The bar and the keyboard -------------------------------------------------------------------- */

  /* "Computer" and "Tablet" always lay out at their real width, scaled down to fit. */
  function fit() {
    var stage = $("stage"), tablet = stage.dataset.device === "tablet", edge = tablet ? 32 : 0, wide = tablet ? 820 : 1280;
    var scale = stage.dataset.device === "mobile" ? 1 : Math.min(1, (stage.clientWidth - edge) / wide);
    frame.style.width = scale < 1 ? wide + "px" : ""; frame.style.height = scale < 1 ? (stage.clientHeight - edge) / scale + "px" : "";
    frame.style.transform = scale < 1 ? "scale(" + scale + ")" : "";
  }
  window.addEventListener("resize", fit);
  function device(name) {
    $("stage").dataset.device = name;
    fit();
    document.querySelectorAll("[data-device]").forEach(function (b) { if (b.tagName === "BUTTON") b.classList.toggle("is-on", b.dataset.device === name); });
  }
  function shortcuts(e) {
    var mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
    if (mod && k === "s") { e.preventDefault(); flush(); return; }
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || document.querySelector(".veil")) return;
    if (mod && k === "z") { e.preventDefault(); if (e.shiftKey) step(future, past); else step(past, future); buttons(); }
    if (mod && k === "y") { e.preventDefault(); step(future, past); buttons(); }
  }
  document.addEventListener("keydown", shortcuts);
  document.querySelectorAll(".rail button").forEach(function (b) { b.onclick = function () { show(b.dataset.panel); if (b.dataset.panel === "menus" && !isGlobal(sel.block)) pick("g-header"); }; });
  document.querySelectorAll(".bar [data-device]").forEach(function (b) { b.onclick = function () { if ({ t_: "tablet", m_: "mobile" }[when] !== b.dataset.device && when !== "h_") { when = ""; drawRight(); } device(b.dataset.device); }; });
  $("undo").onclick = function () { step(past, future); buttons(); };
  $("redo").onclick = function () { step(future, past); buttons(); };
  $("publish").onclick = publish;
  $("scheme").onclick = function () {
    if (!win) return;
    var root = win.document.documentElement, dark = root.getAttribute("data-theme") || (win.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    root.setAttribute("data-theme", dark === "dark" ? "light" : "dark");
    win.Frame.redraw();
  };
  $("page-pick").onclick = function (e) {
    e.stopPropagation();
    var r = $("page-pick").getBoundingClientRect();
    function close() { pop.remove(); document.removeEventListener("click", close); }
    var pop = h("div.pop", { style: "left:" + r.left + "px;top:" + (r.bottom + 6) + "px", onclick: function (x) { x.stopPropagation(); } }, pageRows(function () { close(); }), h("button.btn.quiet.wide", { style: "margin-top:10px", onclick: function () { close(); newPage(); } }, B.icon("fa-plus"), "New page"));
    $("layer").append(pop);
    document.addEventListener("click", close);
    $("frame").contentWindow.addEventListener("click", close, { once: true });
  };
  window.addEventListener("beforeunload", function (e) { if (Object.keys(dirty).length || saving) { e.preventDefault(); e.returnValue = ""; } });
  device("desktop");

  var start = new URLSearchParams(location.search).get("url"), saved = null;
  try { saved = sessionStorage.getItem("builder-page"); } catch (e) {}
  frame.src = address(start && start[0] === "/" && start[1] !== "/" ? start : saved || "/", "edit");
  var first = new URLSearchParams(location.search).get("panel");
  if (first && PANELS[first]) show(first);
})();
