// Exercise the actual page scripts without a network, browser or installed packages.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const read = (file) => readFileSync(join(__dirname, "..", file), "utf8");
const script = read("assets/site.js");
const consentKey = "ekCookieConsent";

function element() {
  const classes = new Set();
  return Object.assign(new EventTarget(), {
    hidden: false,
    value: "",
    dataset: {},
    classList: {
      add: (name) => classes.add(name),
      contains: (name) => classes.has(name),
      toggle(name, force = !classes.has(name)) {
        if (force) classes.add(name);
        else classes.delete(name);
        return force;
      }
    },
    setAttribute(name, value) { this[name] = value; },
    insertAdjacentElement(where, node) { this[where] = node; },
    click() { this.dispatchEvent(new Event("click")); },
    focus() { this.focused = true; },
    getBoundingClientRect: () => ({ top: 0 })
  });
}

function openPage({ lang = "th", nodes = {}, choice, readyState = "complete" } = {}) {
  const storage = new Map([[consentKey, choice]]);
  const requests = [];
  const window = new EventTarget();
  const document = new EventTarget();
  const controls = {};
  for (const name of ["mobile-menu", "mobile-menu-button", "cookie-banner", "cookie-accept", "cookie-decline", "cookie-reset"]) {
    controls[name] = nodes["[data-" + name + "]"] = element();
  }
  controls["mobile-menu"].classList.add("hidden");
  nodes[".ek-call-fab"] = element();
  Object.assign(document, {
    readyState,
    body: element(),
    documentElement: { lang, dataset: { languageRouting: "true" } },
    head: { appendChild: (node) => requests.push(node) },
    querySelector: (key) => nodes[key] || null,
    querySelectorAll: (key) => nodes[key] ? [].concat(nodes[key]) : [],
    createElement: element
  });
  Object.assign(window, {
    window, document, URLSearchParams, URL,
    location: new URL("https://www.ek.co.th/"),
    history: { replaceState: (_, title, url) => { window.location = url; } },
    scrollTo() {},
    localStorage: {
      getItem: (key) => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
      removeItem: (key) => storage.delete(key)
    }
  });
  const context = vm.createContext(window);
  const loader = read(lang === "th" ? "index.html" : "en/index.html").match(/<script>([\s\S]*?)<\/script>/)[1];
  vm.runInContext(loader, context);
  vm.runInContext(script, context);
  const escape = () => document.dispatchEvent(Object.assign(new Event("keydown", { cancelable: true }), { key: "Escape" }));
  return { window, document, storage, requests, controls, escape };
}

test("Escape closes the menu before dismissing consent", () => {
  const { controls, escape, storage, requests } = openPage();
  const button = controls["mobile-menu-button"];
  button.click();
  assert.equal(button["aria-expanded"], "true");
  escape();
  assert.equal(button["aria-expanded"], "false");
  assert.ok(button.focused);
  assert.equal(controls["cookie-banner"].hidden, false);
  assert.equal(storage.get(consentKey), undefined);
  escape();
  assert.equal(storage.get(consentKey), "declined");
  assert.equal(requests.length, 0);
});

test("consent gates initial load, tracking, reset and cross-tab changes", () => {
  const { controls, requests, storage, window } = openPage({ lang: "en" });
  assert.equal(requests.length, 0);
  controls["cookie-accept"].click();
  window.dispatchEvent(new Event("load"));
  assert.equal(requests.length, 1);
  requests[0].dispatchEvent(new Event("load"));
  window.ekTrack("first");
  assert.deepEqual(Array.from(window.dataLayer, args => args[0]), ["js", "config", "event"]);
  controls["cookie-reset"].click();
  window.ekTrack("revoked");
  assert.equal(window.dataLayer.length, 3);
  assert.ok(controls["cookie-accept"].focused);
  controls["cookie-decline"].click();
  assert.ok(controls["cookie-reset"].focused);
  storage.set(consentKey, "accepted");
  window.dispatchEvent(Object.assign(new Event("storage"), { key: consentKey }));
  window.ekTrack("accepted");
  assert.equal(window.dataLayer.length, 4);
  assert.equal(requests.length, 1);
  storage.clear();
  window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
  window.ekTrack("restored");
  assert.equal(window.dataLayer.length, 4);
  assert.equal(controls["cookie-banner"].hidden, false);
});

test("revocation before or during analytics loading prevents configuration", () => {
  const early = openPage({ choice: "accepted", readyState: "interactive" });
  early.controls["cookie-reset"].click();
  early.window.dispatchEvent(new Event("load"));
  assert.equal(early.requests.length, 0);
  const pending = openPage({ choice: "accepted" });
  pending.controls["cookie-reset"].click();
  pending.requests[0].dispatchEvent(new Event("load"));
  pending.window.ekTrack("late");
  assert.equal(pending.window.dataLayer.length, 0);
});

test("blocked storage keeps analytics off", () => {
  const { window, controls, requests } = openPage();
  window.localStorage.setItem = () => { throw new Error("storage unavailable"); };
  controls["cookie-accept"].click();
  assert.equal(requests.length, 0);
});

for (const lang of ["th", "en"]) {
  test(lang + " insights order, search, show all and category filters", () => {
    const html = read(lang === "th" ? "insights.html" : "en/insights.html");
    const mapping = JSON.parse(script.match(/const articleCategories = (\{.*?\});/s)[1]);
    const grid = element();
    const search = element();
    const results = element();
    const cards = Array.from(html.split("data-insights-grid")[1].matchAll(/<article class="article-card">(.*?)<\/article>/gs), ([, block]) => {
      const [, slug, title] = block.match(/class="article-title-link" href="articles\/(.*?)\.html"[^>]*>(.*?)<\/a>/s);
      const card = element();
      card.slug = slug;
      card.querySelector = key => key === ".article-title-link"
        ? { textContent: title, getAttribute: () => "articles/" + slug + ".html" }
        : { textContent: block.match(/<\/h3>\s*<p[^>]*>(.*?)<\/p>/s)?.[1] || "" };
      return card;
    });
    grid.querySelectorAll = () => cards;
    grid.append = (...nodes) => { grid.display = nodes; };
    const filters = Array.from(html.matchAll(/data-insight-filter="([^"]+)"/g), ([, category]) => {
      const button = element();
      button.dataset.insightFilter = category;
      return button;
    });
    const { window } = openPage({ lang, nodes: {
      "[data-insights-grid]": grid, "[data-insight-search]": search,
      "[data-insight-results]": results, "[data-insight-filter]": filters
    } });
    const visible = () => grid.display.filter(card => !card.hidden);
    assert.equal(visible().length, 15);
    assert.equal(visible()[0], cards.at(-1));
    grid.afterend.click();
    assert.equal(visible().length, cards.length);
    search.value = cards[0].querySelector(".article-title-link").textContent.toUpperCase();
    search.dispatchEvent(new Event("input"));
    assert.deepEqual(visible(), [cards[0]]);
    search.value = "";
    for (const button of filters) {
      const category = button.dataset.insightFilter;
      if (category === "all") continue;
      button.click();
      assert.equal(window.location.searchParams.get("category"), category);
      assert.equal(button["aria-pressed"], "true");
      assert.deepEqual(visible(), grid.display.filter(card => mapping[card.slug].includes(category)));
    }
  });
}

test("article sidebar waits for desktop and initializes only once", () => {
  const media = Object.assign(new EventTarget(), { matches: false });
  const wrapper = element();
  const sourceLink = { textContent: "1. Topic", getAttribute: () => "#topic" };
  wrapper.querySelector = () => ({ querySelectorAll: () => [sourceLink] });
  let builds = 0;
  wrapper.append = (main, sidebar) => {
    builds++;
    assert.equal(main.className, "ek-article-main");
    assert.equal(sidebar.className, "ek-article-sidebar");
  };
  const created = [];
  const document = {
    body: { classList: { contains: () => true } },
    documentElement: { lang: "en" },
    querySelector: () => wrapper,
    createElement: (tag) => {
      const node = Object.assign(element(), {
        append() {}, appendChild() {},
        getAttribute(key) { return this[key]; },
        querySelector: selector => selector === "#topic" ? { id: "topic" } : null
      });
      if (tag === "a") created.push(node);
      return node;
    }
  };
  const window = { matchMedia: query => {
    assert.equal(query, "(min-width: 1024px)");
    return media;
  } };
  const start = script.indexOf("/* Article Reading UX:");
  assert.ok(start > 0);
  vm.runInNewContext(script.slice(start), { window, document });
  assert.equal(builds, 0);
  for (const matches of [true, false, true]) {
    media.matches = matches;
    media.dispatchEvent(new Event("change"));
  }
  assert.equal(builds, 1);
  assert.equal(created[0].textContent, "1. Topic");
  assert.equal(created[0]["aria-current"], "location");
  assert.equal(created[1].href, "#main-content");
});
