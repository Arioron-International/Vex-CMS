/* The list of fields on a content type's screen. */
(function () {
  "use strict";
  var form = document.querySelector("[data-kind-form]"), rows = form.querySelector("[data-kind-rows]");
  var boot = JSON.parse(document.getElementById("kind-data").textContent), count = 0;

  function make(tag, props, children) {
    var node = Object.assign(document.createElement(tag), props || {});
    (children || []).forEach(function (c) { if (c) node.append(c); });
    return node;
  }
  function labelled(text, input, help) {
    input.id = "kf-" + (++count);
    return make("div", { className: "field" }, [make("label", { htmlFor: input.id, textContent: text }), input, help ? make("div", { className: "help", textContent: help }) : null]);
  }
  function choose(options, value) {
    var select = make("select", {}, options.map(function (o) { return make("option", { value: o[0], textContent: o[1] }); }));
    select.value = value;
    if (select.selectedIndex < 0) select.selectedIndex = 0;
    return select;
  }
  function tool(icon, name, act) {
    var button = make("button", { type: "button", className: "btn btn-quiet btn-sm", title: name, onclick: act }, [make("i", { className: "fa-solid " + icon })]);
    button.setAttribute("aria-label", name);
    return button;
  }

  function add(field, focus) {
    var stored = boot.used && field.key, words = boot.words;
    // What a field already holds decides what it can be turned into.
    var allowed = boot.kinds.filter(function (k) { return !stored || k[0] === field.kind || (words.indexOf(k[0]) > -1 && words.indexOf(field.kind) > -1); });
    var name = make("input", { type: "text", value: field.label || "", maxLength: 80, required: true }), kind = choose(allowed, field.kind || "text");
    var help = make("input", { type: "text", value: field.help || "", maxLength: 300 }), required = make("input", { type: "checkbox", checked: !!field.required });
    var options = make("textarea", { value: Array.isArray(field.options) ? field.options.join("\n") : field.options || "" });
    options.style.minHeight = "84px";
    var target = choose(boot.targets, field.target || ""), before = make("input", { type: "text", value: field.before || "", maxLength: 20, placeholder: "€" });
    var after = make("input", { type: "text", value: field.after || "", maxLength: 20, placeholder: " km" });
    var only = { select: [labelled("Choices, one per line", options)], relation: [labelled("Links to", target)], number: [labelled("Shown before it", before), labelled("Shown after it", after)] };
    var extra = make("div", { className: "grid-2" }), tick = make("label", { className: "check" }, [required, make("span", { textContent: "Has to be filled in" })]);
    var row = make("div", { className: "kind-row" }, [
      make("div", { className: "kind-main" }, [labelled("Name", name), labelled("Kind", kind), make("div", { className: "kind-tools" }, [
        tool("fa-arrow-up", "Move up", function () { if (row.previousElementSibling) row.previousElementSibling.before(row); this.focus(); }),
        tool("fa-arrow-down", "Move down", function () { if (row.nextElementSibling) row.nextElementSibling.after(row); this.focus(); }),
        tool("fa-trash", "Remove", function () {
          if (stored && !confirm("Remove “" + name.value + "”? It disappears from every entry and from the site.")) return;
          row.remove();
        })])]),
      extra, make("div", { className: "kind-more" }, [labelled("Hint for whoever fills it in", help), tick])]);
    function show() { extra.replaceChildren.apply(extra, only[kind.value] || []); tick.hidden = kind.value === "checkbox"; }
    kind.onchange = show;
    show();
    row.read = function () {
      return { key: field.key || "", label: name.value.trim(), kind: kind.value, help: help.value, required: required.checked && kind.value !== "checkbox",
        options: options.value.split("\n"), target: target.value, before: before.value, after: after.value };
    };
    rows.append(row);
    if (focus) name.focus();
  }

  boot.fields.forEach(function (f) { add(f); });
  form.querySelector("[data-kind-add]").onclick = function () { add({}, true); };
  form.addEventListener("submit", function () {
    form.querySelector("[data-kind-fields]").value = JSON.stringify(Array.prototype.map.call(rows.children, function (r) { return r.read(); }));
  });
})();
