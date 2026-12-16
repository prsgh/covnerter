(function () {
  "use strict";

  const tokenMeta = document.querySelector('meta[name="md2farsi-token"]');
  const token = (tokenMeta && tokenMeta.content) || "";
  const $ = (id) => document.getElementById(id);

  const markdown = $("markdown");
  const preview = $("preview");
  const status = $("status");
  const report = $("report");
  const charCount = $("charCount");
  const convertBtn = $("convertBtn");
  const sampleBtn = $("sampleBtn");
  const profileSelect = $("profile");
  const refInput = $("refInput");
  const refControl = $("refControl");
  const refName = $("refName");
  const saveGroup = $("saveGroup");
  const privacyNote = $("privacyNote");
  const progress = $("progress");
  const followup = $("followup");
  const feedbackBox = $("feedbackBox");
  const feedbackQuestion = $("feedbackQuestion");
  const feedbackOptions = $("feedbackOptions");
  const feedbackThanks = $("feedbackThanks");
  const pdfBox = $("pdfBox");
  const pdfBtn = $("pdfBtn");
  const pdfThanks = $("pdfThanks");

  const drawer = $("settingsDrawer");
  const scrim = $("drawerScrim");
  const settingsBtn = $("settingsBtn");

  const EMPTY_PREVIEW = '<p class="empty">پیش‌نمایش اینجا نمایش داده می‌شود.</p>';
  const DEFAULT_FEATURES = {
    web: false,
    save_profile: true,
    reference_docx: true,
    events: false,
    feedback: false,
  };

  const SAMPLE = [
    "---",
    "title: نمونه گزارش",
    "author: تیم md2farsi",
    "---",
    "",
    "# نمونهٔ تبدیل مارک‌داون فارسی",
    "",
    "این یک **نمونهٔ آماده** برای دیدن خروجی Word است. متن‌های فارسی راست‌به‌چپ می‌شوند و فونت وزیرمتن در فایل جاسازی می‌شود.",
    "",
    "## فهرست کارها",
    "",
    "- تبدیل خودکار ارقام 1402 به ۱۴۰۲",
    "- پشتیبانی از نیم‌فاصله و گیومهٔ فارسی",
    "- جدول راست‌به‌چپ",
    "",
    "## جدول نمونه",
    "",
    "| بخش | وضعیت |",
    "| --- | :---: |",
    "| تیترها | آماده |",
    "| جدول | آماده |",
    "| فونت | جاسازی‌شده |",
    "",
    "> این یک نقل‌قول کوتاه برای آزمایش است.",
    "",
    "```python",
    'print("سلام دنیا")',
    "```",
    "",
    "برای شروع، متن خودتان را جای این نمونه بچسبانید.",
  ].join("\n");

  let features = { ...DEFAULT_FEATURES };
  let refBase64 = null;
  let previewTimer = null;
  let previewSeq = 0;
  let previewController = null;
  let lastFocused = null;
  let labels = {};
  let resolved = {};
  let currentName = "";
  let started = false;
  let previewOkSent = false;
  let visitSent = false;
  let feedbackSent = false;
  let pdfSent = false;

  const STYLE_GROUPS = [
    { title: "عنوان سند", roles: ["title", "subtitle"] },
    { title: "تیترها", roles: ["heading", "h1", "h2", "h3", "h4", "h5", "h6"] },
    { title: "جدول، کد و توضیح", roles: ["table", "code", "caption"] },
    { title: "نقل‌قول و فهرست", roles: ["quote", "list"] },
    { title: "سرصفحه و پاصفحه", roles: ["header", "footer"] },
  ];

  const FALLBACK_LABELS = {
    body: "متن اصلی",
    title: "عنوان سند",
    subtitle: "زیرعنوان",
    heading: "همهٔ تیترها (پایه)",
    h1: "تیتر ۱",
    h2: "تیتر ۲",
    h3: "تیتر ۳",
    h4: "تیتر ۴",
    h5: "تیتر ۵",
    h6: "تیتر ۶",
    quote: "نقل‌قول",
    code: "کد",
    caption: "زیرنویس جدول و تصویر",
    table: "متن جدول",
    list: "فهرست",
    header: "سرصفحه",
    footer: "پاصفحه",
  };

  const toPersian = (value) =>
    String(value).replace(/[0-9]/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)]);

  // ------------------------------------------------------------ analytics
  function track(name, detail) {
    if (!features.events) return;
    const body = { event: name };
    if (detail) body.detail = detail;
    try {
      fetch("/api/events", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": token,
        },
        body: JSON.stringify(body),
        keepalive: true,
      }).catch(() => {});
    } catch (error) {
      /* رویداد نباید مسیر اصلی را متوقف کند */
    }
  }

  function markStart() {
    if (started || !markdown.value.trim()) return;
    started = true;
    track("start");
  }

  function applyFeatures() {
    saveGroup.hidden = !features.save_profile;
    refControl.hidden = !features.reference_docx;
    privacyNote.hidden = !features.web;
    if (!features.reference_docx) {
      refBase64 = null;
      refInput.value = "";
      refName.textContent = "";
    }
    if (!features.feedback) {
      followup.hidden = true;
    }
  }

  // ------------------------------------------------------------ payload
  function payload() {
    return {
      markdown: markdown.value,
      profile: profileSelect.value || "default",
      digits: $("digits").value,
      zwnj: $("zwnj").value,
      cover: $("cover").checked,
      toc: $("toc").checked,
      embed_fonts: $("embedFonts").checked,
      settings: settingsPayload(),
    };
  }

  // ------------------------------------------------------------ settings
  function buildStyleGroups() {
    const host = $("styleGroups");
    host.replaceChildren();
    STYLE_GROUPS.forEach((group) => {
      const box = document.createElement("div");
      box.className = "settings-group";
      const title = document.createElement("h3");
      title.textContent = group.title;
      box.appendChild(title);
      group.roles.forEach((role) => {
        box.appendChild(styleRow(role));
      });
      host.appendChild(box);
    });
  }

  function styleRow(role) {
    const row = document.createElement("div");
    row.className = "settings-row";

    const label = document.createElement("label");
    label.textContent = labels[role] || FALLBACK_LABELS[role] || role;
    label.htmlFor = "style-" + role;

    const input = document.createElement("input");
    input.id = "style-" + role;
    input.dataset.role = role;
    input.setAttribute("list", "fontList");
    input.spellcheck = false;
    input.placeholder = resolved[role] || "";
    input.addEventListener("input", schedulePreview);

    const clear = document.createElement("button");
    clear.type = "button";
    clear.className = "icon-btn";
    clear.textContent = "↺";
    clear.title = "ارث‌بری از استایل بالاتر";
    clear.setAttribute("aria-label", "پاک‌کردن فونت " + label.textContent);
    clear.addEventListener("click", () => {
      input.value = "";
      input.focus();
      schedulePreview();
    });

    row.appendChild(label);
    row.appendChild(input);
    row.appendChild(clear);
    return row;
  }

  function fillFontList(fonts) {
    const list = $("fontList");
    list.replaceChildren();
    (fonts || []).forEach((font) => {
      const option = document.createElement("option");
      option.value = font;
      list.appendChild(option);
    });
  }

  function applySettings(settings) {
    settings = settings || {};
    labels = settings.labels || {};
    resolved = settings.resolved || {};
    $("setPersian").value = settings.persian || "";
    $("setPersian").placeholder = settings.persian || "Vazirmatn";
    $("setSize").value = settings.size || "";
    $("setLine").value = settings.line || "";
    const styles = settings.styles || {};
    const rows = document.querySelectorAll("[data-role]");
    if (!rows.length) {
      buildStyleGroups();
    }
    document.querySelectorAll("[data-role]").forEach((input) => {
      const role = input.dataset.role;
      input.value = styles[role] || "";
      input.placeholder = resolved[role] || "";
      const label = input.previousElementSibling;
      if (label) label.textContent = labels[role] || FALLBACK_LABELS[role] || role;
    });
  }

  function settingsPayload() {
    const styles = {};
    document.querySelectorAll("[data-role]").forEach((input) => {
      const value = input.value.trim();
      if (value) styles[input.dataset.role] = value;
    });
    const out = { styles: styles };
    const persian = $("setPersian").value.trim();
    if (persian) out.persian = persian;
    const size = Number($("setSize").value);
    if (size >= 6 && size <= 30) out.size = size;
    const line = Number($("setLine").value);
    if (line >= 1 && line <= 3) out.line = line;
    return out;
  }

  async function loadState(profileName) {
    const query = profileName ? "?profile=" + encodeURIComponent(profileName) : "";
    const response = await fetch("/api/state" + query);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || "خواندن تنظیمات ناموفق بود");
    }
    features = { ...DEFAULT_FEATURES, ...(data.features || {}) };
    applyFeatures();
    const names = data.profiles && data.profiles.length ? data.profiles : ["default"];
    profileSelect.replaceChildren();
    names.forEach((name) => {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      profileSelect.appendChild(option);
    });
    profileSelect.value =
      profileName && names.includes(profileName)
        ? profileName
        : names.includes("default")
          ? "default"
          : names[0];
    fillFontList(data.fonts);
    applySettings(data.settings);
    if (!visitSent) {
      visitSent = true;
      track("visit");
    }
  }

  // ------------------------------------------------------------ preview
  function updateCount() {
    charCount.textContent = toPersian(markdown.value.length) + " نویسه";
  }

  async function refreshPreview() {
    updateCount();
    if (!markdown.value.trim()) {
      if (previewController) {
        previewController.abort();
        previewController = null;
      }
      preview.innerHTML = EMPTY_PREVIEW;
      status.textContent = "آماده";
      return;
    }
    const seq = ++previewSeq;
    if (previewController) previewController.abort();
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    previewController = controller;
    status.textContent = "در حال به‌روزرسانی پیش‌نمایش…";
    try {
      const response = await fetch("/api/preview", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": token,
        },
        body: JSON.stringify(payload()),
        signal: controller ? controller.signal : undefined,
      });
      const data = await response.json().catch(() => ({}));
      if (seq !== previewSeq) return;
      if (!response.ok) {
        status.textContent = data.error || "خطا در پیش‌نمایش";
        track("preview_error", "http_" + response.status);
        return;
      }
      preview.innerHTML = data.html;
      status.textContent = "پیش‌نمایش به‌روز است";
      if (!previewOkSent) {
        previewOkSent = true;
        track("preview_ok");
      }
    } catch (error) {
      if (error && error.name === "AbortError") return;
      if (seq !== previewSeq) return;
      status.textContent = "ارتباط با سرور قطع شد";
      track("preview_error", "network");
    }
  }

  function schedulePreview() {
    markStart();
    clearTimeout(previewTimer);
    previewTimer = setTimeout(refreshPreview, 450);
  }

  // ------------------------------------------------------------ report
  function addReportLine(text, className) {
    const line = document.createElement("div");
    if (className) line.className = className;
    line.textContent = text;
    report.appendChild(line);
  }

  function showError(message) {
    report.replaceChildren();
    addReportLine(message || "تبدیل ناموفق بود", "err");
    report.classList.remove("hidden");
  }

  function showReport(info) {
    info = info || {};
    report.replaceChildren();
    const blocks = info.report || {};
    const names = {
      heading: "تیتر",
      paragraph: "پاراگراف",
      list: "لیست",
      quote: "نقل‌قول",
      table: "جدول",
      code: "بلوک کد",
      image: "تصویر",
      rule: "خط",
      footnotes: "پی‌نوشت",
    };
    const summary = Object.keys(blocks)
      .map((key) => (names[key] || key) + ": " + toPersian(blocks[key]))
      .join("، ");
    if (summary) addReportLine("ساخته شد: " + summary, "ok");
    if (typeof info.embedded_fonts === "boolean") {
      addReportLine(
        info.embedded_fonts ? "فونت وزیرمتن در فایل جاسازی شد." : "فونت جاسازی نشد.",
        info.embedded_fonts ? "ok" : "warn"
      );
    }
    const normalize = info.normalize || {};
    const normKeys = Object.keys(normalize);
    if (normKeys.length) {
      addReportLine(
        "پاک‌سازی متن: " +
          normKeys.map((key) => key + ": " + toPersian(normalize[key])).join("، ")
      );
    }
    (info.warnings || []).forEach((warning) => {
      addReportLine("هشدار: " + String(warning), "warn");
    });
    if (!report.childElementCount) addReportLine("تبدیل انجام شد.", "ok");
    report.classList.remove("hidden");
  }

  function showFollowup() {
    if (!features.feedback) {
      followup.hidden = true;
      return;
    }
    followup.hidden = false;
    feedbackBox.hidden = false;
    pdfBox.hidden = false;
    if (feedbackSent) {
      feedbackQuestion.hidden = true;
      feedbackOptions.hidden = true;
      feedbackThanks.hidden = false;
    } else {
      feedbackQuestion.hidden = false;
      feedbackOptions.hidden = false;
      feedbackThanks.hidden = true;
    }
    if (pdfSent) {
      pdfBtn.hidden = true;
      pdfThanks.hidden = false;
    } else {
      pdfBtn.hidden = false;
      pdfThanks.hidden = true;
    }
  }

  // ------------------------------------------------------------ convert
  async function convertNow() {
    if (!markdown.value.trim()) {
      status.textContent = "متنی برای تبدیل نیست";
      return;
    }
    markStart();
    convertBtn.disabled = true;
    const originalLabel = convertBtn.textContent;
    convertBtn.textContent = "در حال تبدیل…";
    progress.hidden = false;
    followup.hidden = true;
    status.textContent = "در حال تبدیل…";
    track("convert_started");
    try {
      const body = payload();
      body.filename = currentName || "document.md";
      if (features.reference_docx && refBase64) body.reference = refBase64;
      const response = await fetch("/api/convert", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": token,
        },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        const message = data.error || "تبدیل ناموفق بود";
        status.textContent = message;
        showError(message);
        track("convert_failed", "http_" + response.status);
        return;
      }
      const info = {};
      const header = response.headers.get("X-Report");
      if (header) {
        try {
          Object.assign(info, JSON.parse(header));
        } catch (error) {
          /* بی‌اهمیت */
        }
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = (currentName || "document").replace(/\.(md|markdown|txt)$/i, "") + ".docx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);

      showReport(info);
      showFollowup();
      status.textContent = "فایل docx آماده شد و دانلود آغاز شد.";
      track("convert_ok", "profile_" + (profileSelect.value || "default"));
      track("download_clicked");
    } catch (error) {
      const message = "خطا در ارتباط با سرور";
      status.textContent = message;
      showError(message);
      track("convert_failed", "network");
    } finally {
      progress.hidden = true;
      convertBtn.textContent = originalLabel;
      convertBtn.disabled = false;
    }
  }

  function loadSample() {
    markdown.value = SAMPLE;
    currentName = "sample.md";
    updateCount();
    track("sample_used");
    markStart();
    refreshPreview();
    markdown.focus();
  }

  // ------------------------------------------------------------ files
  function readFile(file) {
    if (!file) return;
    if (!/\.(md|markdown|txt)$/i.test(file.name)) {
      status.textContent = "فقط فایل .md پذیرفته می‌شود";
      return;
    }
    currentName = file.name;
    file
      .text()
      .then((text) => {
        markdown.value = text;
        markStart();
        schedulePreview();
      })
      .catch(() => {
        status.textContent = "خواندن فایل ناموفق بود";
      });
  }

  // ------------------------------------------------------------ drawer
  function focusableInDrawer() {
    return Array.from(
      drawer.querySelectorAll(
        'button, input, select, textarea, a[href], [tabindex]:not([tabindex="-1"])'
      )
    ).filter((element) => !element.disabled && !element.hidden && element.offsetParent !== null);
  }

  function openDrawer() {
    lastFocused = document.activeElement;
    drawer.classList.remove("hidden");
    scrim.classList.remove("hidden");
    settingsBtn.setAttribute("aria-expanded", "true");
    const target = $("closeSettings") || focusableInDrawer()[0];
    if (target) target.focus();
  }

  function closeDrawer() {
    if (drawer.classList.contains("hidden")) return;
    drawer.classList.add("hidden");
    scrim.classList.add("hidden");
    settingsBtn.setAttribute("aria-expanded", "false");
    if (lastFocused && typeof lastFocused.focus === "function") lastFocused.focus();
    else settingsBtn.focus();
  }

  async function saveProfile() {
    if (!features.save_profile) return;
    const name = $("saveName").value.trim();
    const settingsStatus = $("settingsStatus");
    if (!name) {
      settingsStatus.textContent = "یک نام برای پروفایل بدهید.";
      return;
    }
    settingsStatus.textContent = "در حال ذخیره…";
    try {
      const response = await fetch("/api/settings/save", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": token,
        },
        body: JSON.stringify({
          profile: profileSelect.value || "default",
          name: name,
          settings: settingsPayload(),
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        settingsStatus.textContent = data.error || "ذخیره نشد";
        return;
      }
      await loadState(data.saved);
      settingsStatus.textContent = "پروفایل «" + data.saved + "» ذخیره شد.";
      $("saveName").value = "";
      schedulePreview();
    } catch (error) {
      settingsStatus.textContent = "خطا در ارتباط با سرور";
    }
  }

  async function resetSettings() {
    try {
      await loadState(profileSelect.value || "default");
      $("settingsStatus").textContent = "به مقادیر پروفایل برگشت.";
      schedulePreview();
    } catch (error) {
      $("settingsStatus").textContent = "خواندن پروفایل ناموفق بود.";
    }
  }

  // ------------------------------------------------------------ binding
  markdown.addEventListener("input", () => {
    updateCount();
    markStart();
    schedulePreview();
  });
  convertBtn.addEventListener("click", convertNow);
  sampleBtn.addEventListener("click", loadSample);
  ["digits", "zwnj", "cover", "toc", "embedFonts"].forEach((id) => {
    $(id).addEventListener("change", schedulePreview);
  });
  ["setPersian", "setSize", "setLine"].forEach((id) => {
    $(id).addEventListener("input", schedulePreview);
  });
  profileSelect.addEventListener("change", () => {
    loadState(profileSelect.value)
      .then(schedulePreview)
      .catch((error) => {
        status.textContent = error.message;
      });
  });

  settingsBtn.addEventListener("click", () => {
    if (drawer.classList.contains("hidden")) openDrawer();
    else closeDrawer();
  });
  $("closeSettings").addEventListener("click", closeDrawer);
  scrim.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (event) => {
    if (drawer.classList.contains("hidden")) return;
    if (event.key === "Escape") {
      closeDrawer();
      return;
    }
    if (event.key === "Tab") {
      const items = focusableInDrawer();
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  });
  $("saveProfileBtn").addEventListener("click", saveProfile);
  $("resetSettingsBtn").addEventListener("click", resetSettings);

  $("fileInput").addEventListener("change", (event) => {
    readFile(event.target.files[0]);
    event.target.value = "";
  });

  refInput.addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (!file || !features.reference_docx) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result);
      refBase64 = result.split(",")[1] || null;
      refName.textContent = file.name;
    };
    reader.readAsDataURL(file);
  });

  document.querySelectorAll("[data-feedback]").forEach((button) => {
    button.addEventListener("click", () => {
      if (feedbackSent) return;
      feedbackSent = true;
      track("feedback_submitted", button.dataset.feedback || "great");
      feedbackQuestion.hidden = true;
      feedbackOptions.hidden = true;
      feedbackThanks.hidden = false;
    });
  });

  pdfBtn.addEventListener("click", () => {
    if (pdfSent) return;
    pdfSent = true;
    track("pdf_interest", "button");
    pdfBtn.hidden = true;
    pdfThanks.hidden = false;
  });

  const dropzone = $("dropzone");
  ["dragenter", "dragover"].forEach((name) => {
    dropzone.addEventListener(name, (event) => {
      event.preventDefault();
      dropzone.classList.add("active");
    });
  });
  ["dragleave", "drop"].forEach((name) => {
    dropzone.addEventListener(name, (event) => {
      event.preventDefault();
      dropzone.classList.remove("active");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    const file = event.dataTransfer && event.dataTransfer.files[0];
    readFile(file);
  });

  buildStyleGroups();
  applyFeatures();
  loadState(null)
    .then(() => {
      updateCount();
      schedulePreview();
    })
    .catch((error) => {
      status.textContent = error.message || "بارگذاری تنظیمات ناموفق بود";
      applyFeatures();
    });
})();
