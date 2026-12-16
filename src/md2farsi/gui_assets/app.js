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
  const profileSelect = $("profile");
  const refInput = $("refInput");
  const refName = $("refName");

  const drawer = $("settingsDrawer");
  const scrim = $("drawerScrim");
  const settingsBtn = $("settingsBtn");

  let refBase64 = null;
  let previewTimer = null;
  let previewSeq = 0;
  let labels = {};
  let resolved = {};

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
    host.innerHTML = "";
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
    clear.addEventListener("click", () => {
      input.value = "";
      schedulePreview();
    });

    row.appendChild(label);
    row.appendChild(input);
    row.appendChild(clear);
    return row;
  }

  function fillFontList(fonts) {
    const list = $("fontList");
    list.innerHTML = "";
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
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "خواندن تنظیمات ناموفق بود");
    }
    const names = data.profiles && data.profiles.length ? data.profiles : ["default"];
    profileSelect.innerHTML = "";
    names.forEach((name) => {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      profileSelect.appendChild(option);
    });
    profileSelect.value = profileName && names.includes(profileName)
      ? profileName
      : names.includes("default")
        ? "default"
        : names[0];
    fillFontList(data.fonts);
    applySettings(data.settings);
  }

  function updateCount() {
    charCount.textContent = toPersian(markdown.value.length) + " نویسه";
  }

  async function refreshPreview() {
    updateCount();
    if (!markdown.value.trim()) {
      preview.innerHTML = '<p class="empty">پیش‌نمایش اینجا نمایش داده می‌شود.</p>';
      return;
    }
    const seq = ++previewSeq;
    status.textContent = "در حال به‌روزرسانی پیش‌نمایش…";
    try {
      const response = await fetch("/api/preview", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": token,
        },
        body: JSON.stringify(payload()),
      });
      const data = await response.json();
      if (seq !== previewSeq) return;
      if (!response.ok) {
        status.textContent = data.error || "خطا در پیش‌نمایش";
        return;
      }
      preview.innerHTML = data.html;
      status.textContent = "پیش‌نمایش به‌روز است";
    } catch (error) {
      if (seq === previewSeq) status.textContent = "ارتباط با سرور قطع شد";
    }
  }

  function schedulePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(refreshPreview, 300);
  }

  function showReport(info) {
    const parts = [];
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
    if (summary) parts.push('<div class="ok">ساخته شد — ' + summary + "</div>");
    parts.push(
      '<div class="' + (info.embedded_fonts ? "ok" : "warn") + '">' +
        (info.embedded_fonts ? "فونت وزیرمتن در فایل جاسازی شد." : "فونت جاسازی نشد.") +
        "</div>"
    );
    const normalize = info.normalize || {};
    const normKeys = Object.keys(normalize);
    if (normKeys.length) {
      parts.push(
        "<div>پاک‌سازی متن: " +
          normKeys.map((key) => key + ": " + toPersian(normalize[key])).join("، ") +
          "</div>"
      );
    }
    (info.warnings || []).forEach((warning) => {
      parts.push('<div class="warn">هشدار: ' + warning + "</div>");
    });
    report.innerHTML = parts.join("");
    report.classList.remove("hidden");
  }

  async function convertNow() {
    if (!markdown.value.trim()) {
      status.textContent = "متنی برای تبدیل نیست";
      return;
    }
    convertBtn.disabled = true;
    status.textContent = "در حال تبدیل…";
    try {
      const body = payload();
      body.filename = currentName || "document.md";
      if (refBase64) body.reference = refBase64;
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
        status.textContent = data.error || "تبدیل ناموفق بود";
        return;
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = (currentName || "document").replace(/\.(md|markdown|txt)$/i, "") + ".docx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);

      const header = response.headers.get("X-Report");
      if (header) {
        try {
          showReport(JSON.parse(header));
        } catch (error) {
          /* بی‌اهمیت */
        }
      }
      status.textContent = "فایل docx دانلود شد";
    } catch (error) {
      status.textContent = "خطا در ارتباط با سرور";
    } finally {
      convertBtn.disabled = false;
    }
  }

  let currentName = "";

  function readFile(file) {
    if (!file) return;
    if (!/\.(md|markdown|txt)$/i.test(file.name)) {
      status.textContent = "فقط فایل .md پذیرفته می‌شود";
      return;
    }
    currentName = file.name;
    file.text().then((text) => {
      markdown.value = text;
      schedulePreview();
    });
  }

  // ------------------------------------------------------------ drawer
  function openDrawer() {
    drawer.classList.remove("hidden");
    scrim.classList.remove("hidden");
    settingsBtn.setAttribute("aria-expanded", "true");
  }

  function closeDrawer() {
    drawer.classList.add("hidden");
    scrim.classList.add("hidden");
    settingsBtn.setAttribute("aria-expanded", "false");
  }

  async function saveProfile() {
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
      const data = await response.json();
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

  markdown.addEventListener("input", schedulePreview);
  convertBtn.addEventListener("click", convertNow);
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
    if (event.key === "Escape") closeDrawer();
  });
  $("saveProfileBtn").addEventListener("click", saveProfile);
  $("resetSettingsBtn").addEventListener("click", resetSettings);

  $("fileInput").addEventListener("change", (event) => readFile(event.target.files[0]));

  refInput.addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result);
      refBase64 = result.split(",")[1] || null;
      refName.textContent = file.name;
    };
    reader.readAsDataURL(file);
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
    const file = event.dataTransfer.files[0];
    readFile(file);
  });

  buildStyleGroups();
  loadState(null)
    .then(() => {
      updateCount();
      schedulePreview();
    })
    .catch((error) => {
      status.textContent = error.message;
    });
})();
