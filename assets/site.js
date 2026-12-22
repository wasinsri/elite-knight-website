(() => {
  "use strict";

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

  const isEnglish = document.documentElement.lang === "en";
  const say = (th, en) => (isEnglish ? en : th);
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
  const insightHeading = document.querySelector("[data-insight-heading]");
  const insightFeatured = document.querySelector("[data-insight-featured]");

  function initializeInsights() {
    const showAllButton = document.querySelector("[data-insights-show-all]");
    if (!insightGrid || !insightSearch || !insightResults || !showAllButton) return;
    // Cards are written newest first; each carries its categories in data-categories.
    const cards = [...insightGrid.querySelectorAll(".article-card")];
    const articles = cards.map((card) => {
      const title = card.querySelector(".article-title-link");
      const summary = card.querySelector("h3 + p")?.textContent || "";
      const text = [title.textContent, summary, card.querySelector(".article-meta")?.textContent]
        .join(" ").toLocaleLowerCase();
      return { card, text, categories: (card.dataset.categories || "").split(" ").filter(Boolean) };
    });
    // The newest article is shown in the featured block above the grid, so the default
    // view leaves it out of the grid and lists the next twelve.
    const latestLimit = 12;
    let showAllLatest = false;
    const categoryNames = new Map([...insightFilterButtons].map((button) => [button.dataset.insightFilter, (button.textContent || "").trim()]));
    let selectedCategory = new URLSearchParams(window.location.search).get("category") || "all";
    if (selectedCategory !== "all" && !categoryNames.has(selectedCategory)) {
      selectedCategory = "all";
    }
    const update = () => {
      const term = insightSearch.value.trim().toLocaleLowerCase();
      const isLatestView = selectedCategory === "all" && !term;
      let count = 0;
      articles.forEach(({ card, categories, text }, index) => {
        const matchesCategory = selectedCategory === "all" || categories.includes(selectedCategory);
        const matchesSearch = !term || text.includes(term);
        const inLatest = index > 0 && (showAllLatest || index <= latestLimit);
        const visible = matchesCategory && matchesSearch && (!isLatestView || inLatest);
        if (card.hidden === visible) card.hidden = !visible;
        if (visible) count += 1;
      });
      if (insightFeatured) insightFeatured.hidden = !isLatestView;
      if (insightHeading) {
        if (!isLatestView) insightHeading.textContent = term ? say("ผลการค้นหา", "Search results") : categoryNames.get(selectedCategory);
        else insightHeading.textContent = showAllLatest ? say("บทความทั้งหมด", "All articles") : say("บทความล่าสุด", "Latest articles");
      }
      const shown = isLatestView ? count + 1 : count;
      insightResults.textContent = isLatestView
        ? say(`แสดง ${shown} จาก ${cards.length} บทความ`, `Showing ${shown} of ${cards.length} articles`)
        : say(`พบ ${shown} บทความ`, `${shown} article${shown === 1 ? "" : "s"} found`);
      showAllButton.hidden = !isLatestView || showAllLatest || cards.length <= latestLimit + 1;
      insightFilterButtons.forEach((button) => {
        const active = button.dataset.insightFilter === selectedCategory;
        button.setAttribute("aria-pressed", String(active));
      });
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

  /* Category overviews list the nine newest articles first; the button shows the rest. */
  function initializeCategoryList() {
    const button = document.querySelector("[data-category-show-all]");
    const cards = [...document.querySelectorAll("[data-category-articles] .article-card")];
    const firstView = 9;
    if (!button || cards.length <= firstView) return;
    cards.slice(firstView).forEach((card) => { card.hidden = true; });
    button.hidden = false;
    button.addEventListener("click", () => {
      cards.forEach((card) => { card.hidden = false; });
      button.hidden = true;
      cards[firstView].querySelector(".article-title-link")?.focus();
    });
  }

  if (mobileMenuButton && mobileMenu) {
    mobileMenuButton.addEventListener("click", () => {
      mobileMenu.hidden = !mobileMenu.hidden;
      mobileMenuButton.setAttribute("aria-expanded", String(!mobileMenu.hidden));
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !mobileMenu.hidden) {
        event.preventDefault();
        mobileMenu.hidden = true;
        mobileMenuButton.setAttribute("aria-expanded", "false");
        mobileMenuButton.focus();
      }
    });
  }

  accordionButtons.forEach((button) => {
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

  let analyticsLoaded = false;

  function loadAnalytics() {
    if (!hasAnalyticsConsent() || analyticsLoaded) return;
    analyticsLoaded = true;
    window.dataLayer = window.dataLayer || [];
    const analytics = document.createElement("script");
    analytics.async = true;
    analytics.src = "https://www.googletagmanager.com/gtag/js?id=" + analyticsId;
    analytics.addEventListener("load", () => {
      if (!hasAnalyticsConsent()) {
        analyticsLoaded = false;
        return;
      }
      window.gtag = function gtag() { window.dataLayer.push(arguments); };
      window.gtag("js", new Date());
      window.gtag("config", analyticsId);
    });
    analytics.addEventListener("error", () => { analyticsLoaded = false; });
    document.head.appendChild(analytics);
  }

  function hasAnalyticsConsent() {
    return !window[disableKey] && safeStorageGet(consentKey) === "accepted";
  }

  if (cookieBanner && cookieAccept && cookieDecline) {
    let returnFocus = null;
    const syncConsent = (choice) => {
      window[disableKey] = choice !== "accepted";
      cookieBanner.hidden = choice === "accepted" || choice === "declined";
      if (choice === "accepted" && document.readyState === "complete") loadAnalytics();
    };
    const restoreConsent = () => syncConsent(safeStorageGet(consentKey));
    const choose = (choice) => {
      safeStorageSet(consentKey, choice);
      syncConsent(choice);
      if (returnFocus) returnFocus.focus();
      returnFocus = null;
    };

    restoreConsent();
    window.addEventListener("load", loadAnalytics, { once: true });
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

  initializeInsights();
  initializeCategoryList();

  /* Conversion tracking. A loaded tag may outlive the visitor’s consent. */
  function ekTrack(name, params) {
    if (!hasAnalyticsConsent() || typeof window.gtag !== "function") return;
    window.gtag("event", name, params || {});
  }
  // The one deliberate global: lets a page record an event without its own script logic.
  window.ekTrack = ekTrack;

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
    let scrollTicking = false;
    const checkScroll = () => {
      scrollTicking = false;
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
    const onScroll = () => {
      if (scrollTicking) return;
      scrollTicking = true;
      if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(checkScroll);
      else checkScroll();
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
      let chars = Array.from(full);
      let message = full;
      const cutNote = say(" ... (ข้อความยาวเกิน กรุณาวางฉบับเต็มต่อท้าย)", " ... (shortened; please paste the full text)");
      while (link(message + cutNote).length > 6000 && chars.length > 40) {
        chars = chars.slice(0, Math.floor(chars.length * 0.9));
        message = chars.join("");
      }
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
    // The contact page already shows the number, and the button would cover the form.
    if (document.querySelector(".ek-call-fab") || contactForm) return;
    const fab = document.createElement("a");
    fab.className = "ek-call-fab";
    fab.href = "tel:+66636641555";
    fab.setAttribute("aria-label", say("โทรหา Elite Knight ที่ 063-664-1555", "Call Elite Knight on 063-664-1555"));
    fab.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/></svg>';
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
    const scrollBehavior = () => (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
    const step = () => Math.max(track.clientWidth * 0.8, 160);
    prev.addEventListener("click", () => track.scrollBy({ left: -step(), behavior: scrollBehavior() }));
    next.addEventListener("click", () => track.scrollBy({ left: step(), behavior: scrollBehavior() }));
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
    // The column and its empty <aside> are in the page; only the list is built here,
    // from the inline contents list, so each article keeps one source for its headings.
    const sidebar = document.querySelector(".ek-article-sidebar");
    const mainCol = document.querySelector(".ek-article-main");
    const inlineToc = mainCol && mainCol.querySelector("nav.ek-toc");
    if (!sidebar || !inlineToc || sidebar.dataset.ready) return;
    sidebar.dataset.ready = "true";

    const card = document.createElement("div");
    card.className = "ek-sticky-toc";

    const title = document.createElement("span");
    title.className = "ek-sticky-toc-title";
    title.textContent = say("สารบัญบทความ", "On this page");
    card.appendChild(title);

    const list = document.createElement("ol");
    const tocLinks = [];
    const sourceLinks = [...inlineToc.querySelectorAll("a[href^='#']")];
    sourceLinks.forEach((srcLink, idx) => {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = srcLink.getAttribute("href");
      const label = srcLink.textContent.trim().replace(/^\d+[.)]\s*/, "");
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
      a.textContent = say("คำถามที่พบบ่อย (FAQ)", "Frequently asked questions");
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
    topLink.textContent = say("กลับขึ้นด้านบน ↑", "Back to top ↑");

    actions.append(topLink);
    card.appendChild(actions);
    sidebar.appendChild(card);

    const headings = tocLinks
      .map((a) => {
        const href = a.getAttribute("href") || "";
        const id = href.startsWith("#") ? href.slice(1) : "";
        return (id && document.getElementById?.(id)) || mainCol.querySelector(href);
      })
      .filter(Boolean);
    if (!headings.length) return;

    const setActive = (id) => {
      tocLinks.forEach((a) => {
        const isCurrent = a.getAttribute("href") === `#${id}`;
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
})();
