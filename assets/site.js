function safeStorageGet(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function safeStorageSet(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Ignore storage errors in restricted browsing contexts.
  }
}

function safeStorageRemove(key) {
  try {
    localStorage.removeItem(key);
  } catch {
    // Ignore storage errors in restricted browsing contexts.
  }
}

const langButtons = document.querySelectorAll("[data-lang-button]");
const usesLanguageUrls = document.documentElement.dataset.languageRouting === "true";
const mobileMenuButton = document.querySelector("[data-mobile-menu-button]");
const mobileMenu = document.querySelector("[data-mobile-menu]");
const cookieBanner = document.querySelector("[data-cookie-banner]");
const cookieAccept = document.querySelector("[data-cookie-accept]");
const cookieDecline = document.querySelector("[data-cookie-decline]");
const accordionButtons = document.querySelectorAll("[data-accordion-button]");
const insightSearch = document.querySelector("[data-insight-search]");
const insightFilterButtons = document.querySelectorAll("[data-insight-filter]");
const insightGrid = document.querySelector("[data-insights-grid]");
const insightResults = document.querySelector("[data-insight-results]");
const insightSectionKicker = document.querySelector('section[aria-labelledby="article-list"] .section-kicker');

const articleCategories = {
  "digital-transformation-automation-readiness": ["digital-excellence"],
  "cybersecurity-asset-inventory-ownership": ["cybersecurity"],
  "ai-human-oversight-design": ["data-ai", "governance"],
  "business-glossary-metric-definitions": ["data-ai", "governance"],
  "strategic-pmo-project-dependencies": ["management-pmo"],
  "shared-services-operating-model": ["management-pmo"],
  "digital-transformation-service-handover": ["digital-excellence"],
  "cybersecurity-exception-management": ["cybersecurity"],
  "ai-pilot-scale-decision": ["data-ai", "governance"],
  "data-quality-issue-management": ["data-ai", "governance"],
  "strategic-pmo-portfolio-capacity": ["management-pmo"],
  "digital-transformation-adoption-measurement": ["digital-excellence"],
  "cyber-recovery-business-acceptance": ["cybersecurity"],
  "ai-transformation-use-case": ["data-ai"],
  "data-governance-ai": ["data-ai", "governance"],
  "generative-ai-enterprise-safety-checklist": ["data-ai", "governance"],
  "pdpa-generative-ai-enterprise": ["data-ai", "governance"],
  "ai-risk-assessment-use-case": ["data-ai", "governance"],
  "ai-governance-thailand-getting-started": ["data-ai", "governance"],
  "ai-model-governance-monitoring": ["data-ai", "governance"],
  "ai-governance-assurance-metrics": ["data-ai", "governance"],
  "iso-iec-42001-ai-management-system": ["data-ai", "governance"],
  "third-party-cyber-risk-90-day-plan": ["cybersecurity"],
  "iso-27001-gap-assessment": ["cybersecurity", "governance"],
  "cyber-resilience-executive-metrics": ["cybersecurity"],
  "digital-trust-enterprise-services": ["cybersecurity", "digital-excellence"],
  "digital-strategy-to-portfolio": ["digital-excellence", "management-pmo"],
  "operating-model-strategy-execution": ["management-pmo"],
  "strategic-pmo-vs-traditional-pmo": ["management-pmo"],
  "ai-operating-model-thailand": ["data-ai", "governance"],
  "cybersecurity-tabletop-exercise": ["cybersecurity"],
  "data-quality-ai-readiness-90-day-plan": ["data-ai", "governance"],
  "digital-transformation-consultant": ["digital-excellence", "management-pmo"],
  "ai-consultant-business-outcomes": ["data-ai", "governance"],
  "cybersecurity-consulting-executive-priorities": ["cybersecurity", "governance"],
  "benefits-realization-pmo": ["management-pmo"],
  "digital-service-reliability": ["digital-excellence"],
  "customer-journey-operating-model": ["digital-excellence"],
  "data-stewardship-operating-model": ["data-ai", "governance"],
  "ai-vendor-due-diligence-thailand": ["data-ai", "governance"],
  "data-contracts-thailand": ["data-ai", "governance"],
  "legacy-modernization-priorities-thailand": ["digital-excellence"],
  "identity-access-management-enterprise": ["cybersecurity", "governance"],
  "stage-gate-governance-strategic-pmo": ["management-pmo"],
  "data-governance-decision-rights": ["data-ai", "governance"],
  "cybersecurity-incident-retainer-executive-readiness": ["cybersecurity"],
  "strategy-execution-decision-cadence": ["management-pmo"],
  "digital-product-operating-model": ["digital-excellence"]
};

function initializeArticleCardActions() {
  document.querySelectorAll(".article-card").forEach((card) => {
    if (card.querySelector(".article-card-actions")) return;
    const cardBody = card.querySelector(".article-title-link")?.closest("h3")?.parentElement;
    const readLink = cardBody?.querySelector(":scope > a.inline-flex");
    const shareLinks = readLink?.nextElementSibling;
    if (!readLink || !shareLinks?.querySelector(".share-button")) return;
    const actions = document.createElement("div");
    actions.className = "article-card-actions";
    readLink.before(actions);
    actions.append(readLink, shareLinks);
    readLink.textContent = document.documentElement.lang === "en" ? "Read article" : "อ่านบทความ";
  });
}

function initializeInsights() {
  if (!insightGrid || !insightSearch || !insightResults) return;
  const cards = [...insightGrid.querySelectorAll(".article-card")].reverse();
  const articles = cards.map((card) => {
    const title = card.querySelector(".article-title-link");
    const slug = title.getAttribute("href").split("/").pop().replace(/\.html$/, "");
    const summary = card.querySelector("h3 + p")?.textContent || "";
    const text = [title.textContent, summary, card.querySelector(".article-meta")?.textContent]
      .join(" ").toLocaleLowerCase();
    return { card, text, categories: articleCategories[slug] || [] };
  });
  insightGrid.append(...cards);
  const latestLimit = 15;
  let showAllLatest = false;
  let showAllButton = document.querySelector("[data-insights-show-all]");
  if (!showAllButton) {
    showAllButton = document.createElement("button");
    showAllButton.type = "button";
    showAllButton.className = "mt-10 inline-flex rounded bg-teal-700 px-5 py-3 font-bold text-white hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-200";
    showAllButton.hidden = true;
    insightGrid.insertAdjacentElement("afterend", showAllButton);
  }
  const categoryPages = {
    "data-ai": "data-ai-insights.html",
    governance: "governance-insights.html",
    cybersecurity: "cybersecurity-insights.html",
    "digital-excellence": "digital-excellence-insights.html",
    "management-pmo": "management-pmo-insights.html"
  };
  const overviewLink = document.createElement("a");
  overviewLink.className = "mt-4 inline-flex font-bold text-teal-700 hover:text-teal-900";
  overviewLink.hidden = true;
  insightResults.insertAdjacentElement("afterend", overviewLink);
  let selectedCategory = new URLSearchParams(window.location.search).get("category") || "all";
  if (selectedCategory !== "all" && !Object.prototype.hasOwnProperty.call(categoryPages, selectedCategory)) {
    selectedCategory = "all";
  }
  const language = document.documentElement.lang === "en" ? "en" : "th";
  const update = () => {
    const term = insightSearch.value.trim().toLocaleLowerCase();
    const isLatestView = selectedCategory === "all" && !term;
    let count = 0;
    articles.forEach(({ card, categories, text }, index) => {
      const matchesCategory = selectedCategory === "all" || categories.includes(selectedCategory);
      const matchesSearch = !term || text.includes(term);
      const visible = matchesCategory && matchesSearch && (!isLatestView || showAllLatest || index < latestLimit);
      if (card.hidden === visible) card.hidden = !visible;
      if (visible) count += 1;
    });
    if (insightSectionKicker) {
      insightSectionKicker.textContent = isLatestView && !showAllLatest
        ? (language === "en" ? "Latest 15 Articles" : "บทความล่าสุด 15 เรื่อง")
        : (language === "en" ? "All Articles" : "บทความทั้งหมด");
    }
    insightResults.textContent = language === "en" ? `${count} article${count === 1 ? "" : "s"} found` : `พบบทความ ${count} รายการ`;
    showAllButton.hidden = !isLatestView || showAllLatest || cards.length <= latestLimit;
    showAllButton.textContent = language === "en" ? "View all articles" : "ดูบทความทั้งหมด";
    insightFilterButtons.forEach((button) => {
      const active = button.dataset.insightFilter === selectedCategory;
      button.setAttribute("aria-pressed", String(active));
      button.classList.toggle("bg-teal-700", active);
      button.classList.toggle("text-white", active);
      for (const name of ["border", "border-slate-300", "bg-white", "text-slate-700"]) {
        button.classList.toggle(name, !active);
      }
    });
    const categoryPage = categoryPages[selectedCategory];
    overviewLink.hidden = !categoryPage;
    if (categoryPage) {
      overviewLink.href = categoryPage;
      overviewLink.textContent = language === "en" ? "View category overview →" : "ดูภาพรวมหมวด →";
    }
  };
  insightSearch.addEventListener("input", update);
  showAllButton.addEventListener("click", () => {
    showAllLatest = true;
    update();
    const navHeight = document.querySelector(".ek-nav")?.getBoundingClientRect().height || 0;
    window.scrollTo({ top: insightGrid.getBoundingClientRect().top + window.scrollY - navHeight - 16, behavior: "instant" });
  });
  insightFilterButtons.forEach((button) => {
    button.addEventListener("click", () => {
      selectedCategory = button.dataset.insightFilter;
      showAllLatest = false;
      const url = new URL(window.location);
      if (selectedCategory === "all") url.searchParams.delete("category");
      else url.searchParams.set("category", selectedCategory);
      window.history.replaceState({}, "", url);
      update();
    });
  });
  update();
}

function applyLanguage(lang) {
  const selected = lang === "en" ? "en" : "th";
  document.documentElement.lang = selected;
  // Localized pages already contain their language in HTML, including local links.
  // Keep the in-place switch only for the standalone design preview.
  if (!usesLanguageUrls) {
    const translations = document.querySelectorAll("[data-th][data-en]");
    const ariaTranslations = document.querySelectorAll("[data-aria-th][data-aria-en]");
    const titleTranslations = document.querySelectorAll("[data-title-th][data-title-en]");
    const placeholderTranslations = document.querySelectorAll("[data-placeholder-th][data-placeholder-en]");
    const altTranslations = document.querySelectorAll("[data-alt-th][data-alt-en]");
    translations.forEach((node) => {
      const value = node.dataset[selected] || "";
      if (/<[a-z]/i.test(value)) node.innerHTML = value;
      else node.textContent = value;
    });
    ariaTranslations.forEach((node) => {
      node.setAttribute("aria-label", node.dataset[`aria${selected === "th" ? "Th" : "En"}`]);
    });
    titleTranslations.forEach((node) => {
      node.setAttribute("title", node.dataset[`title${selected === "th" ? "Th" : "En"}`]);
    });
    altTranslations.forEach((node) => {
      node.setAttribute("alt", node.dataset[`alt${selected === "en" ? "En" : "Th"}`]);
    });
    placeholderTranslations.forEach((node) => {
      node.setAttribute("placeholder", node.dataset[`placeholder${selected === "th" ? "Th" : "En"}`]);
    });
  }
  langButtons.forEach((button) => {
    const isActive = button.dataset.langButton === selected;
    button.classList.toggle("lang-active", isActive);
    button.classList.toggle("lang-inactive", !isActive);
    if (button.tagName === "A") {
      if (isActive) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    } else {
      button.setAttribute("aria-pressed", String(isActive));
    }
  });
  safeStorageSet("ekLanguage", selected);
}

langButtons.forEach((button) => {
  if (!usesLanguageUrls) {
    button.addEventListener("click", () => applyLanguage(button.dataset.langButton));
  }
});

if (mobileMenuButton && mobileMenu) {
  mobileMenuButton.addEventListener("click", () => {
    const isOpen = mobileMenu.classList.toggle("hidden") === false;
    mobileMenuButton.setAttribute("aria-expanded", String(isOpen));
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !mobileMenu.classList.contains("hidden")) {
      event.preventDefault();
      mobileMenu.classList.add("hidden");
      mobileMenuButton.setAttribute("aria-expanded", "false");
      mobileMenuButton.focus();
    }
  });
}

const serviceIcons = {
  "service-panel-1": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M4 7c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Z"/><path d="M4 7v10c0 1.7 3.6 3 8 3s8-1.3 8-3V7"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>',
  "service-panel-2": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M12 3 5 6v5.5c0 4 3 7.7 7 9.5 4-1.8 7-5.5 7-9.5V6l-7-3Z"/><path d="m9.2 11.8 2 2 3.6-3.6"/></svg>',
  "service-panel-3": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M3 17.5 9 11l4 4 8-8.5"/><path d="M15 6.5h6v6"/><path d="M3 21h18"/></svg>',
  "service-panel-4": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><circle cx="9" cy="7.5" r="3"/><path d="M3 20v-1.5C3 16 5.7 14 9 14s6 2 6 4.5V20"/><path d="M16.5 10.5a2.5 2.5 0 1 0 0-5"/><path d="M17.5 14c2.1.5 3.5 2.1 3.5 4v2"/></svg>',
  "service-panel-5": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/></svg>'
};

accordionButtons.forEach((button) => {
  const icon = serviceIcons[button.getAttribute("aria-controls")];
  if (icon) {
    const iconMarkup = `<span class="ek-service-icon" aria-hidden="true">${icon}</span>`;
    const existingIcon = button.querySelector("svg");
    if (existingIcon) {
      existingIcon.closest("span")?.replaceWith(document.createRange().createContextualFragment(iconMarkup));
    } else {
      button.insertAdjacentHTML("afterbegin", iconMarkup);
    }
  }
  const panel = document.getElementById(button.getAttribute("aria-controls"));
  if (!panel) return;
  button.addEventListener("click", () => {
    const expanded = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!expanded));
    panel.hidden = expanded;
  });
});

// Consent is checked again at load time and before each event, including after a tab restore.
const consentKey = "ekCookieConsent";
const analyticsId = "G-N7QHVHER9F";
const disableKey = "ga-disable-" + analyticsId;

function startAnalytics() {
  if (typeof loadAnalytics === "function" && hasAnalyticsConsent()) loadAnalytics(analyticsId);
}

function hasAnalyticsConsent() {
  return !window[disableKey] && safeStorageGet(consentKey) === "accepted";
}

if (cookieBanner && cookieAccept && cookieDecline) {
  let returnFocus = null;
  const syncConsent = (choice) => {
    window[disableKey] = choice !== "accepted";
    cookieBanner.hidden = choice === "accepted" || choice === "declined";
    if (choice === "accepted" && document.readyState === "complete") startAnalytics();
  };
  const restoreConsent = () => syncConsent(safeStorageGet(consentKey));
  const choose = (choice) => {
    safeStorageSet(consentKey, choice);
    syncConsent(choice);
    if (returnFocus) returnFocus.focus();
    returnFocus = null;
  };

  restoreConsent();
  window.addEventListener("load", startAnalytics, { once: true });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) restoreConsent();
  });
  window.addEventListener("storage", (event) => {
    if (event.key === consentKey || event.key === null) restoreConsent();
  });
  cookieAccept.addEventListener("click", () => choose("accepted"));
  cookieDecline.addEventListener("click", () => choose("declined"));
  document.querySelectorAll("[data-cookie-reset]").forEach((button) => {
    button.addEventListener("click", () => {
      returnFocus = button;
      safeStorageRemove(consentKey);
      syncConsent(null);
      cookieAccept.focus();
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !event.defaultPrevented && !cookieBanner.hidden) {
      choose("declined");
    }
  });
}

applyLanguage(usesLanguageUrls ? document.documentElement.lang : safeStorageGet("ekLanguage") || "th");
initializeArticleCardActions();
initializeInsights();

/* Conversion tracking. A loaded tag may outlive the visitor’s consent. */
function ekTrack(name, params) {
  if (!hasAnalyticsConsent() || typeof window.gtag !== "function") return;
  window.gtag("event", name, params || {});
}

document.addEventListener("click", (event) => {
  const link = event.target.closest && event.target.closest("a[href]");
  if (!link) return;
  const href = link.getAttribute("href") || "";
  if (href.startsWith("mailto:")) {
    ekTrack("contact_email_click", { link_url: href, page_path: location.pathname });
  } else if (href.startsWith("tel:")) {
    ekTrack("contact_phone_click", { link_url: href, page_path: location.pathname });
  } else if (link.classList.contains("share-button")) {
    ekTrack("article_share", { method: link.dataset.shareNetwork || link.hostname, page_path: location.pathname });
  }
});

if (document.body.classList.contains("ek-article")) {
  const marks = [25, 50, 75, 100];
  const fired = new Set();
  const onScroll = () => {
    const doc = document.documentElement;
    const max = doc.scrollHeight - window.innerHeight;
    if (max <= 0) return;
    const pct = Math.min(100, Math.round((window.scrollY / max) * 100));
    marks.forEach((mark) => {
      if (pct >= mark && !fired.has(mark)) {
        fired.add(mark);
        ekTrack("article_scroll", { percent_scrolled: mark, page_path: location.pathname });
      }
    });
    if (fired.size === marks.length) window.removeEventListener("scroll", onScroll);
  };
  window.addEventListener("scroll", onScroll, { passive: true });
}

/* Contact form.
   With data-endpoint="<url>" on the <form> the fields are POSTed to that form
   provider (add data-access-key="<key>" if the provider needs one, e.g. Web3Forms).
   Without an endpoint the form still delivers: it opens the visitor's email app
   with the validated answers addressed to info@ek.co.th, and says so up front. */
const contactForm = document.querySelector("[data-contact-form]");

if (contactForm) {
  const status = contactForm.querySelector("[data-form-status]");
  const isEnglish = document.documentElement.lang === "en";
  const say = (th, en) => (isEnglish ? en : th);

  const messages = {
    required: say("กรุณากรอกข้อมูลในช่องนี้", "This field is required."),
    email: say("กรุณากรอกอีเมลให้ถูกต้อง เช่น name@company.com", "Enter a valid email address, for example name@company.com."),
    topic: say("กรุณาเลือกหัวข้อที่สนใจ", "Please choose a topic."),
    consent: say("กรุณายืนยันความยินยอมก่อนส่งข้อมูล", "Please confirm your consent before sending."),
    short: say("กรุณาอธิบายเพิ่มอีกเล็กน้อย (อย่างน้อย 10 ตัวอักษร)", "Please add a little more detail (at least 10 characters)."),
    summary: say("ยังกรอกข้อมูลไม่ครบ กรุณาตรวจสอบช่องที่แจ้งไว้ด้านบน", "Some details are missing. Please check the fields flagged above."),
    mailNote: say(
      "เมื่อกดส่ง ระบบจะเปิดโปรแกรมอีเมลของคุณพร้อมข้อความที่กรอกไว้ กรุณากดส่งอีเมลนั้นเพื่อให้ข้อความถึงทีมงาน",
      "Sending opens your email app with this message filled in. Send that email to reach our team."
    ),
    mailOpened: say(
      "เปิดโปรแกรมอีเมลพร้อมข้อความของคุณแล้ว กรุณากดส่งอีเมลเพื่อให้ข้อความถึงเรา หากโปรแกรมอีเมลไม่เปิด กรุณาส่งถึง info@ek.co.th หรือโทร 063-664-1555 ข้อมูลที่กรอกไว้ยังอยู่ในหน้านี้",
      "Your email app should now be open with your message. Send that email to reach us. If nothing opened, write to info@ek.co.th or call 063-664-1555. Your answers are still on this page."
    )
  };

  const errorNodeFor = (field) => contactForm.querySelector(`[data-error-for="${field.id}"]`);

  const setError = (field, message) => {
    const node = errorNodeFor(field);
    const errorId = node ? (node.id || `${field.id}-error`) : "";
    if (node) {
      if (!node.id) node.id = errorId;
      node.textContent = message || "";
    }
    const described = (field.getAttribute("aria-describedby") || "")
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (message) {
      field.setAttribute("aria-invalid", "true");
      if (errorId) described.push(errorId);
    } else {
      field.removeAttribute("aria-invalid");
    }
    if (described.length) field.setAttribute("aria-describedby", described.join(" "));
    else field.removeAttribute("aria-describedby");
  };

  const validate = (field) => {
    const value = field.type === "checkbox" ? field.checked : field.value.trim();
    if (field.type === "checkbox") return value ? "" : messages.consent;
    if (!value) return field.tagName === "SELECT" ? messages.topic : messages.required;
    if (field.type === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value)) return messages.email;
    if (field.tagName === "TEXTAREA" && value.length < 10) return messages.short;
    return "";
  };

  const fields = [...contactForm.querySelectorAll("input[required], select[required], textarea[required]")];

  fields.forEach((field) => {
    field.addEventListener("blur", () => setError(field, validate(field)));
    field.addEventListener("input", () => {
      if (field.getAttribute("aria-invalid") === "true") setError(field, validate(field));
    });
  });

  const fieldValue = (name) => {
    const field = contactForm.elements[name];
    if (!field) return "";
    if (field.tagName === "SELECT") return field.value ? field.options[field.selectedIndex].textContent.trim() : "";
    return String(field.value || "").trim();
  };

  const formPayload = () => {
    const data = new FormData(contactForm);
    if (contactForm.dataset.accessKey) data.append("access_key", contactForm.dataset.accessKey);
    data.set("topic", fieldValue("topic"));
    return data;
  };

  /* mailto: links are percent-encoded (a Thai character takes nine characters), and
     some mail apps cut very long links, so the body uses short labels and a very
     long message is shortened and flagged instead of being lost silently. */
  const buildMailto = () => {
    const subject = say("[เว็บไซต์] ", "[Website] ") + fieldValue("topic") + " - " + (fieldValue("company") || fieldValue("name"));
    const lines = (message) => [
      "Name: " + fieldValue("name"),
      "Email: " + fieldValue("email"),
      "Phone: " + (fieldValue("phone") || "-"),
      "Organization: " + (fieldValue("company") || "-"),
      "Topic: " + fieldValue("topic"),
      "Consent to be contacted: yes",
      "",
      message,
      "",
      "-- www.ek.co.th contact form"
    ].join("\r\n");
    const link = (message) => "mailto:info@ek.co.th?subject=" + encodeURIComponent(subject) + "&body=" + encodeURIComponent(lines(message));
    const full = fieldValue("message");
    let message = full;
    const cutNote = say(" ... (ข้อความยาวเกิน กรุณาวางฉบับเต็มต่อท้าย)", " ... (shortened; please paste the full text)");
    while (link(message + cutNote).length > 6000 && message.length > 40) message = message.slice(0, Math.floor(message.length * 0.9));
    if (message !== full) message += cutNote;
    return link(message);
  };

  if (!contactForm.dataset.endpoint) {
    const note = document.createElement("p");
    note.className = "ek-hint";
    note.textContent = messages.mailNote;
    const submit = contactForm.querySelector('button[type="submit"]');
    if (submit) submit.insertAdjacentElement("beforebegin", note);
  }

  contactForm.addEventListener("submit", (event) => {
    event.preventDefault();
    let firstInvalid = null;
    fields.forEach((field) => {
      const message = validate(field);
      setError(field, message);
      if (message && !firstInvalid) firstInvalid = field;
    });

    if (firstInvalid) {
      status.dataset.state = "error";
      status.textContent = messages.summary;
      firstInvalid.focus();
      return;
    }

    const endpoint = contactForm.dataset.endpoint;
    if (!endpoint) {
      window.location.href = buildMailto();
      status.dataset.state = "pending";
      status.textContent = messages.mailOpened;
      ekTrack("contact_form_email_opened", { page_path: location.pathname });
      return;
    }

    status.dataset.state = "pending";
    status.textContent = say("กำลังส่งข้อมูล...", "Sending...");
    fetch(endpoint, {
      method: "POST",
      headers: { Accept: "application/json" },
      body: formPayload()
    })
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        contactForm.reset();
        status.dataset.state = "success";
        status.textContent = say(
          "ขอบคุณครับ เราได้รับข้อความของคุณแล้ว ทีมงานจะติดต่อกลับภายในวันทำการถัดไป",
          "Thank you. We have your message and will reply within the next business day."
        );
        ekTrack("contact_form_submit", { page_path: location.pathname });
      })
      .catch(() => {
        status.dataset.state = "error";
        status.textContent = say(
          "ส่งข้อมูลไม่สำเร็จ กรุณาลองใหม่อีกครั้ง หรือติดต่อเราที่ 063-664-1555",
          "We could not send that. Please try again or call us on 063-664-1555."
        );
      });
  });
}

/* Mobile call button. Shown below 768px (CSS) and hidden while the cookie
   banner is open so the two never overlap. Clicks are tracked by the tel: handler above. */
(() => {
  if (document.querySelector(".ek-call-fab")) return;
  const isEnglish = document.documentElement.lang === "en";
  const fab = document.createElement("a");
  fab.className = "ek-call-fab";
  fab.href = "tel:+66636641555";
  fab.setAttribute("aria-label", isEnglish ? "Call Elite Knight on 063-664-1555" : "โทรหา Elite Knight ที่ 063-664-1555");
  fab.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/></svg><span>' + (isEnglish ? "Call us" : "โทรหาเรา") + "</span>";
  document.body.appendChild(fab);
  const sync = () => { fab.hidden = Boolean(cookieBanner && !cookieBanner.hidden); };
  sync();
  if (cookieBanner) new MutationObserver(sync).observe(cookieBanner, { attributes: true, attributeFilter: ["hidden"] });
})();

/* Client logo row: prev/next buttons scroll the track by about one view. */
document.querySelectorAll("[data-clients-track]").forEach((track) => {
  const root = track.closest(".ek-clients");
  const prev = root && root.querySelector("[data-clients-prev]");
  const next = root && root.querySelector("[data-clients-next]");
  if (!prev || !next) return;
  const update = () => {
    prev.disabled = track.scrollLeft <= 2;
    next.disabled = track.scrollLeft + track.clientWidth >= track.scrollWidth - 2;
  };
  const step = () => Math.max(track.clientWidth * 0.8, 160);
  prev.addEventListener("click", () => track.scrollBy({ left: -step() }));
  next.addEventListener("click", () => track.scrollBy({ left: step() }));
  track.addEventListener("scroll", update, { passive: true });
  window.addEventListener("resize", update);
  update();
});

/* Article Reading UX: Desktop Sticky TOC with active heading highlight (no progress bar). */
(() => {
  if (!document.body.classList.contains("ek-article")) return;
  if (!window.matchMedia) return;
  const desktop = window.matchMedia("(min-width: 1024px)");
  if (desktop.matches) initializeArticleSidebar();
  else desktop.addEventListener?.("change", initializeArticleSidebar, { once: true });
})();

function initializeArticleSidebar() {
  const wrapper = document.querySelector("article > .max-w-4xl");
  const inlineToc = wrapper && wrapper.querySelector("nav.ek-toc");
  if (!wrapper || !inlineToc || wrapper.classList.contains("ek-article-has-sidebar")) return;

  const isEnglish = document.documentElement.lang === "en";
  const mainCol = document.createElement("div");
  mainCol.className = "ek-article-main";
  while (wrapper.firstChild) mainCol.appendChild(wrapper.firstChild);

  const sidebar = document.createElement("aside");
  sidebar.className = "ek-article-sidebar";
  sidebar.setAttribute("aria-label", isEnglish ? "On this page" : "สารบัญบทความ");

  const card = document.createElement("div");
  card.className = "ek-sticky-toc";

  const title = document.createElement("span");
  title.className = "ek-sticky-toc-title";
  title.textContent = isEnglish ? "On this page" : "สารบัญบทความ";
  card.appendChild(title);

  const list = document.createElement("ol");
  const tocLinks = [];
  const sourceLinks = [...inlineToc.querySelectorAll("a[href^='#']")];
  sourceLinks.forEach((srcLink, idx) => {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.href = srcLink.getAttribute("href");
    const label = srcLink.textContent.trim().replace(/^\d+[\.\)]\s*/, "");
    a.textContent = `${idx + 1}. ${label}`;
    li.appendChild(a);
    list.appendChild(li);
    tocLinks.push(a);
  });

  const faqHeading = mainCol.querySelector("#article-faq-heading");
  if (faqHeading) {
    const li = document.createElement("li");
    const a = document.createElement("a");
    a.href = "#article-faq-heading";
    a.textContent = isEnglish ? "Frequently asked questions" : "คำถามที่พบบ่อย (FAQ)";
    li.appendChild(a);
    list.appendChild(li);
    tocLinks.push(a);
  }
  card.appendChild(list);

  const actions = document.createElement("div");
  actions.className = "ek-sidebar-actions";

  const topLink = document.createElement("a");
  topLink.href = "#main-content";
  topLink.className = "ek-sidebar-btn";
  topLink.textContent = isEnglish ? "Back to top ↑" : "กลับขึ้นด้านบน ↑";

  actions.append(topLink);
  card.appendChild(actions);
  sidebar.appendChild(card);

  wrapper.classList.add("ek-article-has-sidebar");
  wrapper.append(mainCol, sidebar);

  const headings = tocLinks
    .map((a) => mainCol.querySelector(a.getAttribute("href")))
    .filter(Boolean);
  if (!headings.length) return;

  const setActive = (id) => {
    tocLinks.forEach((a) => {
      const isCurrent = a.getAttribute("href") === `#${id}`;
      a.classList.toggle("is-active", isCurrent);
      if (isCurrent) a.setAttribute("aria-current", "location");
      else a.removeAttribute("aria-current");
    });
  };
  setActive(headings[0].id);

  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) setActive(entry.target.id);
        });
      },
      { rootMargin: "-18% 0px -70% 0px" }
    );
    headings.forEach((h) => observer.observe(h));
  }
}
