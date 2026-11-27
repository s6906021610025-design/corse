(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const token = document.querySelector('meta[name=csrf]').content;

  /* CSRF: ใส่ token ให้ทุกฟอร์ม POST */
  $$('form[method=post]').forEach(f => {
    const i = document.createElement('input'); i.type = 'hidden'; i.name = '_t'; i.value = token; f.appendChild(i);
  });

  /* ธีมสว่าง / มืด */
  const root = document.documentElement;
  const sys = matchMedia('(prefers-color-scheme: dark)');
  const eff = () => localStorage.getItem('theme') || (sys.matches ? 'dark' : 'light');
  const apply = () => { root.dataset.theme = eff(); };
  $$('[data-theme-toggle]').forEach(b => b.addEventListener('click', () => {
    try { localStorage.setItem('theme', eff() === 'dark' ? 'light' : 'dark'); } catch (e) {}
    apply();
  }));
  sys.addEventListener?.('change', () => { if (!localStorage.getItem('theme')) apply(); });

  /* นับถอยหลังสอบ */
  const p2 = n => String(n).padStart(2, '0');
  const tick = () => $$('[data-iso]').forEach(el => {
    const d = new Date(el.dataset.iso) - Date.now();
    if (d <= 0) { el.textContent = 'สอบแล้ว'; el.classList.add('done'); return; }
    const dd = Math.floor(d / 864e5), hh = Math.floor(d % 864e5 / 36e5), mm = Math.floor(d % 36e5 / 6e4), ss = Math.floor(d % 6e4 / 1e3);
    el.innerHTML = `<b>${dd}</b> วัน ${p2(hh)}:${p2(mm)}:${p2(ss)}`;
  });
  tick(); setInterval(tick, 1000);

  /* ช่อง "อื่นๆ (พิมพ์เอง)" */
  $$('select[data-other]').forEach(s => {
    const t = s.nextElementSibling;
    const sync = () => { t.hidden = s.value !== '__o'; if (!t.hidden) t.focus(); };
    s.addEventListener('change', sync); t.hidden = s.value !== '__o';
  });

  /* โปรไฟล์: สาขาตามคณะ */
  const M = window.MAJORS;
  $$('[data-slotbox]').forEach(box => {
    const fac = $('select[name=fac]', box), maj = $('select[name=maj]', box), cur = box.dataset.maj;
    const fill = (keep) => {
      const L = M[fac.value] || [];
      maj.innerHTML = '<option value="">เลือกสาขา</option>' + L.map(m => `<option>${m}</option>`).join('') +
        (keep && !L.includes(keep) ? `<option selected>${keep}</option>` : '') + '<option value="__o">อื่นๆ (พิมพ์ชื่อเอง)</option>';
      if (keep) maj.value = keep; maj.nextElementSibling.hidden = true;
    };
    fill(cur); fac.addEventListener('change', () => fill(''));
  });

  /* ฟอร์มรายวิชา: รหัสวิชาที่เคยมีผู้ใช้ในมหาวิทยาลัยเดียวกันเพิ่มไว้ */
  const ct = $('#cat'), dl = $('#codes');
  if (ct && dl && window.CODES) {
    const fill = () => { dl.innerHTML = (window.CODES[ct.value] || []).sort().map(c => `<option value="${c.replace(/"/g, '&quot;')}">`).join(''); };
    ct.addEventListener('change', fill); fill();
  }

  /* จับเวลาอ่านหนังสือ */
  const T = $('#timer');
  if (T) {
    const disp = $('.t-disp', T), lab = $('.t-mode', T), go = $('#t-go', T), stop = $('#t-stop', T);
    const fm = $('#t-focus', T), bm = $('#t-break', T), sub = $('#t-sub', T);
    let mode = 'focus', dur = 0, left = 0, endAt = null, iv = null;
    const len = () => Math.max(1, +(mode === 'focus' ? fm : bm).value || 25) * 60;
    const draw = () => {
      disp.textContent = `${p2(Math.floor(left / 60))}:${p2(left % 60)}`;
      lab.textContent = mode === 'focus' ? 'โฟกัส' : 'พัก';
      T.dataset.mode = mode; T.dataset.run = iv ? '1' : '';
      go.textContent = iv ? 'พัก' : (left < dur ? 'เล่นต่อ' : 'เริ่ม');
      document.title = iv ? `${disp.textContent} - สมุดเรียน` : document.title.replace(/^\d\d:\d\d - /, '');
    };
    const reset = (m) => { clearInterval(iv); iv = null; endAt = null; if (m) mode = m; dur = left = len(); draw(); };
    const log = async (min) => {
      await fetch('/study/log', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF': token },
        body: JSON.stringify({ minutes: min, course: sub.value }) });
      location.reload();
    };
    const beep = () => { try { const a = new AudioContext(), o = a.createOscillator(); o.connect(a.destination); o.frequency.value = 660; o.start(); o.stop(a.currentTime + .4); } catch (e) {} };
    const finish = () => {
      beep(); const was = mode, mins = Math.round(dur / 60);
      reset(mode === 'focus' ? 'break' : 'focus');
      if (was === 'focus') log(mins);
    };
    go.addEventListener('click', () => {
      if (iv) { clearInterval(iv); iv = null; draw(); return; }
      endAt = Date.now() + left * 1000;
      iv = setInterval(() => { left = Math.max(0, Math.round((endAt - Date.now()) / 1000)); draw(); if (!left) finish(); }, 250);
      draw();
    });
    stop.addEventListener('click', () => {
      const m = Math.floor((dur - left) / 60);
      if (mode === 'focus' && m >= 1) log(m); else reset();
    });
    [fm, bm].forEach(i => i.addEventListener('change', () => { if (!iv) reset(); }));
    $$('[data-mode]', T).forEach(b => b.addEventListener('click', () => reset(b.dataset.mode)));
    reset('focus');
  }
})();
document.addEventListener("DOMContentLoaded", () => {
  // กันกดปุ่ม submit ซ้ำตอนกำลังส่งฟอร์ม
  document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = form.querySelector('button[type="submit"]');
      if (btn && !btn.dataset.noLock) {
        btn.disabled = true;
        btn.dataset.origText = btn.innerHTML;
        btn.innerHTML = "กำลังบันทึก...";
        setTimeout(() => {
          btn.disabled = false;
          if (btn.dataset.origText) btn.innerHTML = btn.dataset.origText;
        }, 4000);
      }
    });
  });

  // ปุ่มลัดเลื่อนกลับด้านบนเมื่อเลื่อนหน้าจอลงมา
  const topBtn = document.createElement("button");
  topBtn.type = "button";
  topBtn.title = "กลับไปด้านบน";
  topBtn.setAttribute("aria-label", "กลับไปด้านบน");
  topBtn.innerHTML = "↑";
  topBtn.style.cssText = [
    "position:fixed;right:18px;bottom:18px;z-index:999;",
    "width:42px;height:42px;border-radius:50%;border:none;",
    "background:#8E7AB5;color:#fff;font-size:18px;font-weight:700;",
    "box-shadow:0 6px 16px rgba(108,91,123,0.28);cursor:pointer;",
    "opacity:0;pointer-events:none;transition:opacity 0.2s ease,transform 0.2s ease;"
  ].join("");
  document.body.appendChild(topBtn);

  window.addEventListener("scroll", () => {
    const show = window.scrollY > 260;
    topBtn.style.opacity = show ? "1" : "0";
    topBtn.style.pointerEvents = show ? "auto" : "none";
  });

  topBtn.addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
});

/* Course Flow - Client UI & Live Countdown Helpers */
(function () {
  function parseExamIso(isoStr) {
    if (!isoStr) return null;
    const normalized = isoStr.length === 16 ? `${isoStr}:00` : isoStr;
    const dt = new Date(normalized);
    return Number.isNaN(dt.getTime()) ? null : dt;
  }

  function formatCountdownHtml(targetDate, compact) {
    const now = new Date();
    const diffMs = targetDate.getTime() - now.getTime();
    if (diffMs <= 0) {
      return compact ? "เริ่มสอบแล้ว" : "<b>ถึงเวลาสอบแล้ว</b>";
    }
    const totalSec = Math.floor(diffMs / 1000);
    const days = Math.floor(totalSec / 86400);
    const hours = Math.floor((totalSec % 86400) / 3600);
    const mins = Math.floor((totalSec % 3600) / 60);
    const secs = totalSec % 60;

    if (compact) {
      return `เหลืออีก <b>${days}</b> วัน`;
    }
    const pad = (n) => String(n).padStart(2, "0");
    if (days > 0) {
      return `<b>${days}</b> วัน <b>${pad(hours)}</b> ชม. <b>${pad(mins)}</b> นาที <b>${pad(secs)}</b> วิ.`;
    }
    return `<b>${pad(hours)}</b> ชม. <b>${pad(mins)}</b> นาที <b>${pad(secs)}</b> วิ.`;
  }

  function tickCountdowns() {
    document.querySelectorAll(".cd[data-iso]").forEach((el) => {
      const dt = parseExamIso(el.getAttribute("data-iso"));
      if (!dt) return;
      const isCompact = el.dataset.cdCompact === "1";
      const html = formatCountdownHtml(dt, isCompact);
      if (!isCompact) {
        el.dataset.fullText = html;
        el.dataset.origHtml = html;
      }
      el.innerHTML = html;
    });
  }

  function bindDismissibleNotes() {
    document.querySelectorAll(".note.ok, .note.err").forEach((note) => {
      if (note.querySelector(".cf-note-x")) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "cf-note-x";
      btn.setAttribute("aria-label", "ปิดข้อความแจ้งเตือน");
      btn.textContent = "×";
      btn.style.cssText =
        "margin-left:auto;background:none;border:0;color:inherit;font-size:18px;line-height:1;cursor:pointer;padding:0 4px;opacity:.75;";
      btn.addEventListener("click", () => {
        note.style.opacity = "0";
        note.style.transition = "opacity .18s ease";
        setTimeout(() => note.remove(), 180);
      });
      if (!note.style.display) {
        note.style.display = "flex";
        note.style.alignItems = "center";
        note.style.gap = "8px";
      }
      note.appendChild(btn);
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    tickCountdowns();
    bindDismissibleNotes();
    setInterval(tickCountdowns, 1000);
  });
})();