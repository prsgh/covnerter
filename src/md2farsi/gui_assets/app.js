(function () {
  "use strict";

  const token = window.MD2FARSI_TOKEN;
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

  let refBase64 = null;
  let previewTimer = null;
  let previewSeq = 0;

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
    };
  }

  async function loadProfiles() {
    try {
      const response = await fetch("/api/profiles");
      const data = await response.json();
      const names = data.profiles && data.profiles.length ? data.profiles : ["default"];
      profileSelect.innerHTML = "";
      names.forEach((name) => {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        profileSelect.appendChild(option);
      });
      profileSelect.value = names.includes("default") ? "default" : names[0];
    } catch (error) {
      status.textContent = "فهرست پروفایل‌ها خوانده نشد";
    }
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
    const labels = {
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
      .map((key) => (labels[key] || key) + ": " + toPersian(blocks[key]))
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

  markdown.addEventListener("input", schedulePreview);
  convertBtn.addEventListener("click", convertNow);
  ["profile", "digits", "zwnj", "cover", "toc", "embedFonts"].forEach((id) => {
    $(id).addEventListener("change", schedulePreview);
  });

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

  loadProfiles().then(() => {
    updateCount();
    schedulePreview();
  });
})();
