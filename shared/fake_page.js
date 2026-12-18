// A just-big-enough stand-in for a browser page, so a portal script can run
// in Node (`node --test`). Elements remember text, children, classes and
// listeners; changing location.hash fires "hashchange" later, as a browser
// does. Not a test file itself: the portal tests require it.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.join(__dirname, "..");

function element(tag = "div") {
    const classes = new Set();
    const byName = new Map();
    const bySelector = new Map();
    const el = {
        tagName: tag.toUpperCase(),
        children: [],
        listeners: {},
        hidden: false,
        dataset: {},
        value: "",
        disabled: false,
        open: false,
        checked: false,
        style: {},
        attributes: {},
        setAttribute(name, value) { el.attributes[name] = String(value); },
        getAttribute: (name) => (name in el.attributes ? el.attributes[name] : null),
        removeAttribute(name) { delete el.attributes[name]; },
        get className() { return [...classes].join(" "); },
        set className(value) { classes.clear(); String(value).split(/\s+/).filter(Boolean).forEach((name) => classes.add(name)); },
        classList: {
            add: (...names) => names.forEach((name) => classes.add(name)),
            remove: (...names) => names.forEach((name) => classes.delete(name)),
            toggle: (name, force) => { const on = force === undefined ? !classes.has(name) : force; if (on) classes.add(name); else classes.delete(name); return on; },
            contains: (name) => classes.has(name),
        },
        get textContent() { return el._text !== undefined ? el._text : el.children.map(text).join(""); },
        set textContent(value) { el.children = []; el._text = String(value); },
        attributes: {},
        setAttribute(name, value) { el.attributes[name] = String(value); },
        getAttribute(name) { return name in el.attributes ? el.attributes[name] : null; },
        removeAttribute(name) { delete el.attributes[name]; },
        focus() {},
        contains(other) { return descendants(el).includes(other); },
        addEventListener(type, listener) { (el.listeners[type] ||= []).push(listener); },
        append(...nodes) { delete el._text; el.children.push(...nodes); },
        replaceChildren(...nodes) { delete el._text; el.children = [...nodes]; },
        querySelector(selector) { if (!bySelector.has(selector)) bySelector.set(selector, element()); return bySelector.get(selector); },
        querySelectorAll: () => [],
        closest: () => element(),
        showModal() { el.open = true; },
        close() { el.open = false; },
        reset() {},
        reportValidity: () => true,
        cloneNode: () => element(tag),
        click() { (el.listeners.click || []).forEach((listener) => listener({currentTarget: el, preventDefault() {}})); },
        elements: new Proxy({}, {get: (_, name) => { if (!byName.has(name)) byName.set(name, element("input")); return byName.get(name); }}),
    };
    return el;
}

// All the text inside an element (or a text node, or a plain string).
function text(node) {
    if (typeof node === "string") return node;
    return node.textContent;
}

// Every element under `root` (itself included), depth first.
function descendants(root) {
    if (typeof root !== "object" || !root.children) return [];
    return [root, ...root.children.flatMap(descendants)];
}

// Load the given static scripts (paths from the repo root) into one page.
// `api(url, options)` answers the portal's requests with {status, data}.
// `look` replaces parts of the shared look (window.fthLook), e.g. a confirm
// that records what it asked and answers false. `elements` gives the elements
// a script finds with document.querySelector their starting properties, e.g.
// {"[data-messages-root]": {dataset: {api: "/api/farmers"}}}.
function loadPage({scripts, api, hash = "", body = {}, look = {}, elements = {}, now}) {
    const ids = new Map();
    const selected = new Map(Object.entries(elements).map(([selector, props]) => [selector, Object.assign(element(), props)]));
    const windowListeners = {};
    const requests = [];
    const storage = new Map();
    let currentHash = hash;
    const location = {
        search: "",
        pathname: "/portal/",
        href: "/portal/",
        get hash() { return currentHash ? `#${currentHash}` : ""; },
        set hash(value) {
            const next = String(value).replace(/^#/, "");
            if (next === currentHash) return;
            currentHash = next;
            setTimeout(() => (windowListeners.hashchange || []).forEach((listener) => listener({})), 0);
        },
    };
    const document = {
        body: Object.assign(element("body"), {dataset: body}),
        getElementById(id) { if (!ids.has(id)) ids.set(id, element()); return ids.get(id); },
        querySelector(selector) { if (!selected.has(selector)) selected.set(selector, element()); return selected.get(selector); },
        querySelectorAll: () => [],
        addEventListener() {},
        hidden: false,
        createElement: (tag) => element(tag),
        createTextNode: (value) => String(value),
    };
    const window = {
        messaging: {refresh() {}, start() {}},
        addEventListener(type, listener) { (windowListeners[type] ||= []).push(listener); },
        open() {},
    };
    window.fthLook = {select() {}, icon: () => element("svg"), confirm: async () => true, ...look};
    window.portal = {
        API: body.api || "/api/businesses",
        hasSession: () => true,
        flatten: (data) => (data && data.detail) || "",
        logout: async () => {},
        async api(url, options = {}) {
            requests.push({url, method: options.method || "GET", body: options.body});
            const {status = 200, data} = await api(url, options);
            return {ok: status < 400, status, data};
        },
    };
    const context = {
        window, document, location,
        portal: window.portal,
        sessionStorage: {getItem: (key) => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, String(value)), removeItem: (key) => storage.delete(key)},
        history: {replaceState() {}},
        confirm: () => true,
        setTimeout, clearTimeout, URLSearchParams, console, crypto: globalThis.crypto,
        // Polling never runs in a test, so it can't keep Node alive.
        setInterval: () => 0, clearInterval() {},
        CustomEvent: class CustomEvent { constructor(type, init = {}) { this.type = type; this.detail = init.detail; } },
    };
    vm.createContext(context);
    // Pin the page's clock (ms since 1970) when a test needs a set moment.
    if (now !== undefined) vm.runInContext(`Date.now = () => ${Number(now)};`, context);
    scripts.forEach((script) => vm.runInContext(fs.readFileSync(path.join(ROOT, script), "utf8"), context));
    return {
        window,
        // The page's <body>: its dataset holds what scripts set on it.
        body: document.body,
        // The page's current location.hash, e.g. "#orders/12".
        hash: () => location.hash,
        byId: (id) => document.getElementById(id),
        // The element a script found with document.querySelector(selector).
        query: (selector) => document.querySelector(selector),
        requests,
        storage,
        // Let pending requests, timers and hashchange events run.
        settle: async () => { for (let round = 0; round < 5; round += 1) await new Promise((resolve) => setTimeout(resolve, 5)); },
        // Elements under the element with this id whose text matches.
        find: (id, pattern) => descendants(document.getElementById(id)).filter((node) => typeof node === "object" && pattern.test(node.textContent)),
        // Elements under `root` (an element) whose text matches.
        within: (root, pattern) => descendants(root).filter((node) => typeof node === "object" && pattern.test(node.textContent)),
        text,
    };
}

module.exports = {loadPage};
