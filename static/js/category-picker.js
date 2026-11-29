/*
 * Category picker on the listing form (templates/products/product_form.html).
 *
 * - Replaces the category <select> with two steps: the top-level category,
 *   then its categories, grouped by the middle level (Kuća → Rasveta).
 * - Suggests categories from the title's words and the seller's recent
 *   listings, one tap each. The words come from products/categories.py.
 * - The select stays the field: every pick writes into it and fires input
 *   and change, so autosave and the live preview work unchanged, and a
 *   restored draft (which writes the select) shows up here.
 */
(function () {
    "use strict";

    var form = document.getElementById("product-form");
    var root = document.getElementById("category-picker");
    var dataEl = document.getElementById("category-picker-data");
    var select = form && form.elements.category;
    if (!form || !root || !dataEl || !select) return;

    var data = JSON.parse(dataEl.textContent);
    var categories = data.categories;  // id → {path, stems}
    var MAX_SUGGESTIONS = 3;

    var CHIP = "scroll-mt-56 min-h-11 px-3 py-2 border text-sm text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-stone-400 ";
    var CHIP_OFF = "border-neutral-200 text-stone-700 hover:border-stone-400";
    var CHIP_ON = "border-stone-900 bg-neutral-50 text-stone-900";
    var LINK = "text-xs uppercase tracking-widest text-stone-500 hover:text-stone-900 transition-colors underline-offset-2";

    // What is on screen: the chosen category, or browsing (group null = top level)
    var browsing = !select.value;
    var openGroup = null;
    var suggestions = [];
    var focusAfter = null;
    var missing = false;  // submitted without a category

    // --- Helpers ----------------------------------------------------------

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    }
    function button(text, className, onClick) {
        var node = el("button", className, text);
        node.type = "button";
        node.addEventListener("click", onClick);
        return node;
    }
    function chip(text, selected, onClick) {
        var node = button(text, CHIP + (selected ? CHIP_ON : CHIP_OFF), onClick);
        node.setAttribute("aria-pressed", selected ? "true" : "false");
        return node;
    }
    function pathText(id) {
        return categories[id] ? categories[id].path.join(" › ") : "";
    }

    // Same as products.categories.normalize: lowercase, no diacritics, đ → dj
    function normalize(text) {
        return String(text || "").replace(/đ/gi, "dj").toLowerCase()
            .normalize("NFD").replace(/[̀-ͯ]/g, "");
    }

    // --- Choosing ---------------------------------------------------------

    function pick(id) {
        missing = false;
        select.value = String(id);
        browsing = false;
        openGroup = null;
        focusAfter = "change";
        select.dispatchEvent(new Event("input", { bubbles: true }));
        select.dispatchEvent(new Event("change", { bubbles: true }));
        render();
    }

    // --- Suggestions ------------------------------------------------------

    function suggest() {
        var title = form.elements.title ? form.elements.title.value : "";
        var words = normalize(title).match(/[a-z]+/g) || [];
        var label = "Predlog:";
        var scored = [];
        if (words.length) {
            Object.keys(categories).forEach(function (id, index) {
                var stems = categories[id].stems;
                var score = 0;
                words.forEach(function (word) {
                    var best = 0;
                    stems.forEach(function (stem) {
                        // "sat$" matches only the whole word, "lamp" any word starting so
                        var whole = stem.charAt(stem.length - 1) === "$";
                        var bare = whole ? stem.slice(0, -1) : stem;
                        var hit = whole ? word === bare : word.indexOf(bare) === 0;
                        if (hit && bare.length > best) best = bare.length;
                    });
                    score += best;
                });
                if (score) {
                    if (data.recent.indexOf(Number(id)) !== -1) score += 2;
                    scored.push({ id: id, score: score, index: index });
                }
            });
            scored.sort(function (a, b) { return b.score - a.score || a.index - b.index; });
        }
        var ids = scored.map(function (item) { return item.id; });
        if (!ids.length) {
            label = "Nedavno:";
            ids = data.recent.map(String);
        }
        ids = ids.filter(function (id) { return id !== select.value && categories[id]; });
        return { label: label, ids: ids.slice(0, MAX_SUGGESTIONS) };
    }

    function renderSuggestions() {
        var found = suggest();
        suggestions = found.ids;
        if (!found.ids.length) return null;
        var row = el("div", "flex flex-wrap items-center gap-2 mb-3");
        row.setAttribute("aria-live", "polite");
        row.appendChild(el("span", "text-xs uppercase tracking-widest text-stone-400", found.label));
        found.ids.forEach(function (id) {
            var path = categories[id].path;
            var node = chip("", false, function () { pick(id); });
            node.appendChild(el("span", "", path[path.length - 1]));
            if (path.length > 1) {
                node.appendChild(el("span", "text-xs text-stone-400 ml-1", path.slice(0, -1).join(" › ")));
            }
            row.appendChild(node);
        });
        return row;
    }

    // --- Drawing ----------------------------------------------------------

    function renderChosen() {
        var box = el("div", "flex items-center justify-between gap-3 border border-stone-900 bg-neutral-50 px-4 py-3");
        box.appendChild(el("span", "text-sm text-stone-900", pathText(select.value)));
        var change = button("Promeni", LINK, function () {
            browsing = true;
            openGroup = groupOf(select.value);
            focusAfter = "first";
            render();
        });
        change.dataset.role = "change";
        box.appendChild(change);
        return box;
    }

    function groupOf(id) {
        var top = categories[id] && categories[id].path[0];
        for (var i = 0; i < data.groups.length; i++) {
            var group = data.groups[i];
            if (group.name === top && group.sections.length) return i;
        }
        return null;
    }

    function renderTop() {
        var list = el("div", "flex flex-wrap gap-2");
        data.groups.forEach(function (group, index) {
            var selected = group.id !== null && String(group.id) === select.value ||
                (select.value && categories[select.value] && categories[select.value].path[0] === group.name);
            list.appendChild(chip(group.name, !!selected, function () {
                if (!group.sections.length) return pick(group.id);
                openGroup = index;
                focusAfter = "first";
                render();
            }));
        });
        return list;
    }

    function renderGroup(group) {
        var box = el("div", "space-y-4");
        var head = el("div", "flex items-baseline justify-between gap-3");
        head.appendChild(el("p", "text-sm text-stone-900", group.name));
        head.appendChild(button("← Sve kategorije", LINK, function () {
            openGroup = null;
            focusAfter = "first";
            render();
        }));
        box.appendChild(head);
        if (group.id !== null) {
            box.appendChild(chip(group.name, String(group.id) === select.value, function () { pick(group.id); }));
        }
        group.sections.forEach(function (section) {
            var wrap = el("div");
            if (section.name) wrap.appendChild(el("p", "text-xs uppercase tracking-widest text-stone-400 mb-2", section.name));
            var list = el("div", "flex flex-wrap gap-2");
            section.items.forEach(function (item) {
                list.appendChild(chip(item.name, String(item.id) === select.value, function () { pick(item.id); }));
            });
            wrap.appendChild(list);
            box.appendChild(wrap);
        });
        return box;
    }

    function render() {
        root.textContent = "";
        if (missing && !select.value) {
            root.appendChild(el("p", "text-xs text-red-600 mb-2", "Izaberite kategoriju."))
                .setAttribute("role", "alert");
        }
        var row = renderSuggestions();
        if (row) root.appendChild(row);
        if (!browsing && categories[select.value]) {
            root.appendChild(renderChosen());
        } else {
            var group = openGroup !== null ? data.groups[openGroup] : null;
            var browse = group ? renderGroup(group) : renderTop();
            browse.dataset.role = "browse";
            root.appendChild(browse);
            if (select.value && categories[select.value]) {
                root.appendChild(button("Zadrži: " + pathText(select.value), LINK + " mt-3 block text-left", function () {
                    browsing = false;
                    focusAfter = "change";
                    render();
                }));
            }
        }
        if (focusAfter === "change") {
            var change = root.querySelector('[data-role="change"]');
            if (change) change.focus();
        } else if (focusAfter === "first") {
            // The list being browsed, not the suggestions above it
            var first = root.querySelector('[data-role="browse"] [aria-pressed]');
            if (first) first.focus();
        }
        focusAfter = null;
    }

    // --- Wiring -----------------------------------------------------------

    var shown = select.value;
    var pending;
    form.addEventListener("input", function (event) {
        if (event.target === select) return;  // our own pick, already drawn
        if (select.value !== shown) {
            // Written from outside: the autosave restore
            shown = select.value;
            browsing = !select.value;
            openGroup = null;
            return render();
        }
        if (event.target === form.elements.title || event.target === form) {
            clearTimeout(pending);
            pending = setTimeout(function () {
                var before = suggestions.join();
                if (suggest().ids.join() !== before) render();
            }, 300);
        }
    });
    select.addEventListener("change", function () { shown = select.value; });

    // The select stays required, but hidden the browser can't point at it:
    // say it here and open the list instead
    select.addEventListener("invalid", function (event) {
        event.preventDefault();
        missing = true;
        browsing = true;
        openGroup = null;
        focusAfter = "first";
        render();
    });

    // The label names the picker group (aria-labelledby), not the hidden select
    var label = document.getElementById("category-label");
    if (label) label.removeAttribute("for");

    select.classList.add("hidden");
    root.classList.remove("hidden");
    render();
})();
