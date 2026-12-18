(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const tokenInput = $("adminToken");
  const statusEl = $("adminStatus");
  const cardsEl = $("cards");
  const filesWrap = $("filesWrap");
  let timer = null;

  try {
    const saved = sessionStorage.getItem("markfa-admin-token");
    if (saved) tokenInput.value = saved;
  } catch (_) { /* sessionStorage ممکن است در دسترس نباشد */ }

  function headers() {
    return { "X-Admin-Token": tokenInput.value.trim() };
  }

  function esc(text) {
    const div = document.createElement("div");
    div.textContent = String(text == null ? "" : text);
    return div.innerHTML;
  }

  function faNum(value) {
    return Number(value || 0).toLocaleString("fa-IR");
  }

  function faSize(bytes) {
    const n = Number(bytes || 0);
    if (n < 1024) return faNum(n) + " بایت";
    if (n < 1024 * 1024) return faNum(Math.round(n / 1024)) + " کیلوبایت";
    return (n / (1024 * 1024)).toFixed(1) + " مگابایت";
  }

  function card(label, value) {
    return '<div class="card"><span class="label">' + esc(label) +
      '</span><span class="value">' + esc(value) + "</span></div>";
  }

  async function load() {
    const token = tokenInput.value.trim();
    if (!token) {
      statusEl.textContent = "توکن مدیریت را وارد کنید.";
      return;
    }
    try { sessionStorage.setItem("markfa-admin-token", token); } catch (_) {}
    statusEl.textContent = "در حال بارگذاری…";
    let statusRes, filesRes;
    try {
      statusRes = await fetch("/api/admin/status", { headers: headers() });
      if (!statusRes.ok) throw new Error("status " + statusRes.status);
      filesRes = await fetch("/api/admin/files", { headers: headers() });
      if (!filesRes.ok) throw new Error("files " + filesRes.status);
    } catch (err) {
      statusEl.textContent = "بارگذاری نشد؛ توکن درست است؟ (" + err.message + ")";
      return;
    }
    const s = await statusRes.json();
    const f = await filesRes.json();
    const totalConv = Number(s.convert_ok || 0) + Number(s.convert_failed || 0);
    cardsEl.innerHTML = [
      card("وضعیت", "سالم"),
      card("نسخه", s.version || "—"),
      card("زمان روشن‌بودن (ثانیه)", faNum(Math.round(Number(s.uptime_seconds || 0)))),
      card("تبدیل موفق", faNum(s.convert_ok)),
      card("تبدیل ناموفق", faNum(s.convert_failed)),
      card("کل تبدیل‌ها", faNum(totalConv)),
      card("ردشده به‌علت شلوغی صف", faNum(s.convert_rejected_busy)),
      card("پیش‌نمایش موفق", faNum(s.preview_ok)),
      card("تبدیل در حال انجام", faNum(s.active_conversions) + " از " + faNum(s.max_concurrency)),
      card("میانگین زمان تبدیل (ثانیه)", Number(s.convert_avg_seconds || 0).toFixed(2)),
      card("فایل نگه‌داشته‌شده", faNum(s.retained_files)),
      card("حجم فایل‌های نگه‌داشته‌شده", faSize(s.retained_bytes)),
      card("رویدادهای قیف", faNum(s.events)),
      card("حجم خروجی تحویل‌شده", faSize(s.bytes_out)),
    ].join("");

    const rows = (f.files || []).map(function (r) {
      return "<tr>" +
        '<td class="ltr">' + esc(r.id) + "</td>" +
        "<td>" + esc(r.filename || "—") + "</td>" +
        "<td>" + esc(String(r.created_at || "").replace("T", " ").slice(0, 19)) + "</td>" +
        "<td>" + esc(String(r.expires_at || "").replace("T", " ").slice(0, 19)) + "</td>" +
        "<td>" + faSize(r.output_bytes) + "</td>" +
        '<td class="ltr">' + esc(r.client_ip || "—") + "</td>" +
        '<td><button type="button" class="ghost small" data-delete="' + esc(r.id) + '">حذف</button></td>' +
        "</tr>";
    }).join("");
    filesWrap.innerHTML = rows
      ? "<table class=\"files\"><thead><tr><th>شناسه</th><th>نام فایل</th><th>زمان تبدیل</th><th>انقضا</th><th>حجم خروجی</th><th>IP</th><th></th></tr></thead><tbody>" + rows + "</tbody></table>"
      : '<p class="empty">فایل نگه‌داشته‌شده‌ای وجود ندارد.</p>';

    filesWrap.querySelectorAll("[data-delete]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const res = await fetch("/api/admin/files/" + encodeURIComponent(btn.getAttribute("data-delete")), {
          method: "DELETE", headers: headers(),
        });
        statusEl.textContent = res.ok ? "فایل حذف شد." : "حذف فایل نشد (" + res.status + ").";
        if (res.ok) load();
      });
    });

    statusEl.textContent = "به‌روزرسانی شد.";
    if (!timer) timer = setInterval(load, 15000);
  }

  $("loadBtn").addEventListener("click", load);
  $("refreshBtn").addEventListener("click", load);
  $("purgeBtn").addEventListener("click", async function () {
    const res = await fetch("/api/admin/purge", { method: "POST", headers: headers() });
    if (res.ok) {
      const data = await res.json();
      statusEl.textContent = faNum(data.removed) + " فایل منقضی حذف شد.";
      load();
    } else {
      statusEl.textContent = "حذف فایل‌های منقضی نشد (" + res.status + ").";
    }
  });
  tokenInput.addEventListener("keydown", function (e) { if (e.key === "Enter") load(); });
  if (tokenInput.value) load();
})();
