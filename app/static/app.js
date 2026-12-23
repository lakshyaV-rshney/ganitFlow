const STAGE_TIPS = {
  ingest: ["Extracting textbook text and scanned equations locally...", "Grounding formulas strictly in your input..."],
  plan: ["Local Qwen2.5-Coder-3B is structuring scenes + Pip dialogue...", "Running GPU JSON schema decoding on your RTX 3050 A..."],
  verify: ["Running Manim dry-run & translating selected languages concurrently...", "Checking LaTeX balance, AST safety, and subtitle safe zone..."],
  repair: ["Verification caught an edge case — self-repairing scene JSON..."],
  audio: ["Synthesizing neural narration & mastering to -14 LUFS...", "Extracting Mutagen millisecond timings..."],
  render: ["Rendering parallel Manim scenes and muxing clean MP4 per language..."],
};

let activeLessonId = null;
let allLessons = [];

function showToast(msg) {
  const t = document.getElementById("toast");
  if (!t) return;
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), 2600);
}
const fmtClock = (s) => {
  const n = Math.max(0, Math.round(s));
  return `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
};

const fmtEtaHuman = (s, status = "running") => {
  if (status === "done") return "Complete";
  if (status === "error") return "Stopped";
  const n = Math.max(0, Math.round(s));
  if (n <= 5) return "Finalizing...";
  if (n < 60) return `~${n}s left`;
  const m = Math.floor(n / 60), rem = n % 60;
  return rem ? `~${m}m ${rem}s left` : `~${m}m left`;
};

async function loadHealth() {
  const box = document.getElementById("backend-badges");
  try {
    const [healthRes, settingsRes] = await Promise.all([fetch("/api/health"), fetch("/api/settings")]);
    const { backends } = await healthRes.json();
    const settings = settingsRes.ok ? await settingsRes.json() : {};
    const { ollama: ol, huggingface: hf } = backends;
    box.innerHTML = "";
    const add = (ok, txt) => {
      const s = document.createElement("span");
      s.className = `badge ${ok ? "ok" : "warn"}`;
      s.textContent = txt;
      box.appendChild(s);
    };
    add(
      ol.skipped ? true : (ol.reachable && ol.model_ready),
      ol.skipped ? "Cloud-Only (HF)" : (ol.reachable ? (ol.model_ready ? `Ollama: ${ol.configured_model}` : `Pull ${ol.configured_model}`) : "Ollama offline")
    );
    add(!!settings.gemini_configured, settings.gemini_configured ? `Gemini TTS (${settings.gemini_count || 1})` : "Edge-TTS (Free)");
    add(hf.token_configured, hf.token_configured ? `HF Tokens (${hf.token_count || 1})` : "No HF_TOKEN");
    const aiSel = document.getElementById("ai-backend");
    if (aiSel && settings.ai_backend) aiSel.value = settings.ai_backend;
  } catch {
    box.innerHTML = '<span class="badge warn">Offline mode</span>';
  }
}

function playLesson(lesson, langKey = null) {
  activeLessonId = lesson.id;
  const player = document.getElementById("active-player");
  player.className = "active-player";
  const files = lesson.files || {};
  const langsMap = files.languages || { en: { label: "English", clean_mp4: files.clean_mp4 || "lesson_clean.mp4", vtt: files.vtt || "lesson.vtt", srt: files.srt || "lesson.srt", size_mb: files.size_mb } };
  const activeLg = langKey && langsMap[langKey] ? langKey : Object.keys(langsMap)[0];
  const lf = langsMap[activeLg];
  const base = `/lessons/${lesson.id}`;
  const videoSrc = `${base}/${lf.clean_mp4}`;
  const vttSrc = `${base}/${lf.vtt}`;
  const srtSrc = `${base}/${lf.srt}`;

  const langTabsHtml = Object.keys(langsMap).length > 1
    ? `<div class="lang-tabs">${Object.entries(langsMap).map(([k, v]) => `<button type="button" class="lang-tab ${k === activeLg ? "active" : ""}" data-lang="${k}">${v.label || k.toUpperCase()}</button>`).join("")}</div>`
    : "";

  const durText = fmtClock(lesson.duration_sec || 0);
  const sizeText = lf.size_mb ?? files.size_mb ?? "?";

  player.innerHTML = `
    <video id="lesson-video" controls preload="metadata">
      <source src="${videoSrc}" type="video/mp4" />
      <track id="lesson-track" kind="subtitles" src="${vttSrc}" srclang="${activeLg}" label="${lf.label || activeLg}" default />
    </video>
    <div class="player-bar">
      <strong>${lesson.topic_title}</strong>
      ${langTabsHtml}
    </div>
    <p class="subtitle">${lesson.summary}</p>
    <div class="lesson-meta">${durText} · ${sizeText} MB</div>
    <div class="download-row">
      <a class="dl-btn primary-dl" href="${videoSrc}" download="${lesson.id}_${activeLg}.mp4">Download MP4</a>
      <a class="dl-btn" href="${vttSrc}" download="${lesson.id}_${activeLg}.vtt">Subtitles (.vtt)</a>
      <a class="dl-btn" href="${srtSrc}" download="${lesson.id}_${activeLg}.srt">Subtitles (.srt)</a>
      <button id="theater-toggle" type="button" class="dl-btn" title="Expand or compact video player">Theater Mode</button>
    </div>
  `;

  document.getElementById("theater-toggle")?.addEventListener("click", (e) => {
    const layout = document.querySelector(".layout");
    const expanded = layout?.classList.toggle("theater");
    e.currentTarget.textContent = expanded ? "Compact View" : "Theater Mode";
  });

  player.querySelectorAll(".lang-tab").forEach((btn) => {
    btn.onclick = () => playLesson(lesson, btn.dataset.lang);
  });

  const vid = document.getElementById("lesson-video");
  if (vid) {
    const show = () => { for (const tr of vid.textTracks || []) tr.mode = "showing"; };
    vid.addEventListener("loadedmetadata", show, { once: true });
    vid.addEventListener("play", show, { once: true });
    show();
  }
}

function attachHoldToDelete(btn, onConfirm, holdMs = 3500) {
  let timer = null, fired = false;
  const clear = (full = false) => {
    if (timer) { clearTimeout(timer); timer = null; }
    btn.classList.remove("holding");
    if (full) { fired = false; btn.disabled = false; btn.textContent = "Hold to Delete"; }
  };
  const start = () => {
    if (timer || btn.disabled) return;
    fired = false;
    btn.classList.add("holding");
    timer = setTimeout(async () => {
      fired = true; timer = null;
      btn.classList.remove("holding");
      btn.disabled = true;
      await onConfirm();
      clear(true);
    }, holdMs);
  };
  btn._resetHold = () => clear(true);
  btn.addEventListener("pointerdown", (e) => { if (e.button === 0 || e.pointerType !== "mouse") start(); });
  ["pointerup", "pointerleave", "pointercancel", "blur"].forEach((ev) => btn.addEventListener(ev, () => { if (!fired) clear(); }));
  btn.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && !e.repeat) { e.preventDefault(); start(); } });
  btn.addEventListener("keyup", (e) => { if ((e.key === "Enter" || e.key === " ") && !fired) clear(); });
}

let pendingDeleteLesson = null;

function openDeleteModal(lesson) {
  pendingDeleteLesson = lesson;
  const modal = document.getElementById("delete-modal");
  const desc = document.getElementById("delete-desc");
  const holdBtn = document.getElementById("delete-hold-btn");
  if (desc) desc.textContent = `Permanently delete "${lesson.topic_title}" and all generated video/audio files?`;
  if (holdBtn?._resetHold) holdBtn._resetHold();
  modal?.classList.remove("hidden");
}

function closeDeleteModal() {
  pendingDeleteLesson = null;
  const holdBtn = document.getElementById("delete-hold-btn");
  if (holdBtn?._resetHold) holdBtn._resetHold();
  document.getElementById("delete-modal")?.classList.add("hidden");
}

async function deleteLesson(lessonId) {
  const res = await fetch(`/api/lessons/${encodeURIComponent(lessonId)}`, { method: "DELETE" });
  if (!res.ok) return;
  if (activeLessonId === lessonId) {
    activeLessonId = null;
    const p = document.getElementById("active-player");
    p.className = "active-player empty";
    p.innerHTML = "<p>Lesson deleted. Select another lesson or generate a new one.</p>";
  }
  await loadLessons(false);
  showToast("Lesson deleted.");
}

function renderLessonList(query = "") {
  const list = document.getElementById("lesson-list");
  const countBadge = document.getElementById("library-count");
  const q = query.trim().toLowerCase();
  const filtered = q
    ? allLessons.filter((l) => (l.topic_title || "").toLowerCase().includes(q) || (l.languages || []).join(" ").toLowerCase().includes(q))
    : allLessons;
  countBadge.textContent = `${filtered.length} lesson${filtered.length === 1 ? "" : "s"}`;
  list.innerHTML = filtered.length ? "" : '<p class="subtitle">No matching lessons.</p>';
  filtered.forEach((lesson) => {
    const card = document.createElement("div");
    card.className = `lesson-card ${lesson.id === activeLessonId ? "selected" : ""}`;
    const langsTxt = (lesson.languages || ["en"]).map((x) => x.toUpperCase()).join("/");
    card.innerHTML = `
      <div class="lesson-info">
        <strong>${lesson.topic_title}</strong>
        <small>${langsTxt} · ${fmtClock(lesson.duration_sec || 0)} · ${lesson.files?.size_mb ?? "?"} MB</small>
      </div>
      <div class="lesson-actions">
        <button type="button" class="secondary sm play-btn">Play</button>
        <button type="button" class="danger del-card-btn" title="Delete lesson">Delete</button>
      </div>
    `;
    card.querySelector(".lesson-info").onclick = () => { playLesson(lesson); renderLessonList(document.getElementById("lesson-search")?.value || ""); };
    card.querySelector(".play-btn").onclick = () => { playLesson(lesson); renderLessonList(document.getElementById("lesson-search")?.value || ""); };
    card.querySelector(".del-card-btn").onclick = () => openDeleteModal(lesson);
    list.appendChild(card);
  });
}

async function loadLessons(autoSelect = false) {
  const list = document.getElementById("lesson-list");
  try {
    const { lessons = [] } = await (await fetch("/api/lessons")).json();
    allLessons = lessons;
    renderLessonList(document.getElementById("lesson-search")?.value || "");
    if (autoSelect && allLessons.length) playLesson(allLessons[0]);
  } catch {
    list.innerHTML = '<p class="subtitle">Offline: cached lessons remain playable.</p>';
  }
}

const updateStepper = (idx, done) => {
  document.querySelectorAll("#stepper .step").forEach((el) => {
    const s = Number(el.dataset.step);
    el.classList.toggle("done", done || s < idx);
    el.classList.toggle("active", !done && s === idx);
  });
};

document.querySelectorAll(".sample-chip").forEach((chip) => {
  chip.onclick = () => {
    document.getElementById("topic-prompt").value = chip.dataset.prompt || "";
    showToast(`Loaded: ${chip.textContent}`);
  };
});

document.querySelectorAll(".seg-group").forEach((group) => {
  const target = document.getElementById(group.dataset.target);
  group.querySelectorAll(".seg-btn").forEach((b) => {
    b.onclick = () => {
      group.querySelectorAll(".seg-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      if (target) target.value = b.dataset.val;
    };
  });
});

(() => {
  const dz = document.getElementById("file-dropzone");
  const inp = document.getElementById("attachment");
  const empty = document.getElementById("dropzone-empty");
  const sel = document.getElementById("dropzone-selected");
  const nameEl = document.getElementById("dropzone-name");
  const clr = document.getElementById("file-clear");
  if (!dz || !inp) return;
  const sync = () => {
    const f = inp.files?.[0];
    empty?.classList.toggle("hidden", !!f);
    sel?.classList.toggle("hidden", !f);
    if (nameEl && f) nameEl.textContent = `${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`;
  };
  inp.addEventListener("change", sync);
  clr?.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); inp.value = ""; sync(); });
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault(); dz.classList.remove("dragover");
    if (e.dataTransfer?.files?.length) { inp.files = e.dataTransfer.files; sync(); }
  });
})();

document.getElementById("topic-prompt")?.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.key === "Enter") document.getElementById("generate-form")?.requestSubmit();
});

document.getElementById("lesson-search")?.addEventListener("input", (e) => renderLessonList(e.target.value));

document.getElementById("generate-form").onsubmit = async (e) => {
  e.preventDefault();
  const checkedLangs = Array.from(document.querySelectorAll('#lang-chips input[type="checkbox"]:checked'));
  if (!checkedLangs.length) {
    alert("Select at least one output language.");
    return;
  }

  const btn = document.getElementById("submit-btn");
  const box = document.getElementById("status-box");
  const stageEl = document.getElementById("status-stage");
  const detailEl = document.getElementById("status-detail");
  const etaEl = document.getElementById("eta-pill");
  const elapsedEl = document.getElementById("elapsed-clock");
  const sysEl = document.getElementById("sys-telemetry");
  const pctEl = document.getElementById("pct-label");
  const fillEl = document.getElementById("progress-fill");
  const tipEl = document.getElementById("micro-tip");

  btn.disabled = true;
  box.className = "studio-loader";
  fillEl.style.background = "";
  fillEl.style.width = "3%";
  stageEl.textContent = "STARTING";
  detailEl.textContent = "Submitting request...";
  etaEl.textContent = "ETA ~01:30";
  elapsedEl.textContent = "Elapsed 00:00";
  sysEl.textContent = "CPU --% · RAM -- GB";
  pctEl.textContent = "3%";
  updateStepper(0, false);

  let clientElapsed = 0, clientEta = 90, curStage = "ingest", tipIdx = 0, poll = null;
  const ticker = setInterval(() => {
    clientElapsed += 1;
    if (clientEta > 6) clientEta -= 1;
    elapsedEl.textContent = `Elapsed ${fmtClock(clientElapsed)}`;
    etaEl.textContent = fmtEtaHuman(clientEta);
    if (clientElapsed % 4 === 0) {
      const tips = STAGE_TIPS[curStage] || STAGE_TIPS.render;
      tipEl.textContent = tips[tipIdx++ % tips.length];
    }
  }, 1000);

  try {
    const res = await fetch("/api/generate", { method: "POST", body: new FormData(e.target) });
    const job = await res.json();
    if (!res.ok) throw new Error(job.detail || "Request failed");
    if (typeof job.initial_eta_sec === "number") { clientEta = job.initial_eta_sec; etaEl.textContent = fmtEtaHuman(clientEta); }

    poll = setInterval(async () => {
      try {
        const st = await (await fetch(`/api/jobs/${job.job_id}`)).json();
        curStage = st.stage || "ingest";
        stageEl.textContent = curStage.toUpperCase();
        detailEl.textContent = st.detail || "";
        if (curStage === "repair" && st.detail && st.detail !== box._lastRepairMsg) {
          box._lastRepairMsg = st.detail;
          showToast(st.detail);
        }
        if (typeof st.elapsed_sec === "number") clientElapsed = st.elapsed_sec;
        if (typeof st.eta_sec === "number") clientEta = st.eta_sec;
        const pct = typeof st.progress_pct === "number" ? st.progress_pct : 15;
        fillEl.style.width = `${pct}%`;
        pctEl.textContent = `${pct}%`;
        elapsedEl.textContent = `Elapsed ${fmtClock(clientElapsed)}`;
        etaEl.textContent = fmtEtaHuman(clientEta, st.status);
        if (typeof st.stage_index === "number") updateStepper(st.stage_index, st.status === "done");

        if (st.status === "done") {
          clearInterval(poll); clearInterval(ticker);
          btn.disabled = false; box.classList.add("is-done");
          fillEl.style.width = "100%"; pctEl.textContent = "100%";
          tipEl.textContent = "Saved locally and cached for offline PWA replay.";
          await loadLessons(true);
        } else if (st.status === "error") {
          clearInterval(poll); clearInterval(ticker);
          btn.disabled = false; box.classList.add("is-error");
          stageEl.textContent = "ERROR"; etaEl.textContent = "Stopped";
          fillEl.style.background = "var(--red)";
        }
      } catch {}
    }, 1200);
  } catch (err) {
    clearInterval(ticker); if (poll) clearInterval(poll);
    btn.disabled = false; box.classList.add("is-error");
    stageEl.textContent = "ERROR"; etaEl.textContent = "Stopped";
    detailEl.textContent = err.message; fillEl.style.background = "var(--red)";
  }
};

let clearGeminiRequested = false;
let clearHfRequested = false;

function renderSettingsSnapshot(s) {
  document.getElementById("env-path-label").textContent = s.env_path || ".env";
  document.getElementById("cfg-ollama-model").value = s.ollama_model || "";
  document.getElementById("cfg-ollama-url").value = s.ollama_base_url || "";
  document.getElementById("cfg-hf-model").value = s.hf_model || "";
  document.getElementById("cfg-gemini").value = "";
  document.getElementById("cfg-hf").value = "";
  clearGeminiRequested = false;
  clearHfRequested = false;

  const gBadge = document.getElementById("cfg-gemini-status");
  gBadge.className = `badge ${s.gemini_configured ? "ok" : ""}`;
  gBadge.textContent = s.gemini_configured ? `${s.gemini_count} key(s): ${(s.gemini_masked || [])[0] || "saved"}` : "Edge-TTS fallback";
  document.getElementById("clear-gemini-btn").classList.toggle("hidden", !s.gemini_configured);

  const hBadge = document.getElementById("cfg-hf-status");
  hBadge.className = `badge ${s.hf_configured ? "ok" : ""}`;
  hBadge.textContent = s.hf_configured ? `${s.hf_count} token(s): ${(s.hf_masked || [])[0] || "saved"}` : "Local Ollama";
  document.getElementById("clear-hf-btn").classList.toggle("hidden", !s.hf_configured);
  const skipEl = document.getElementById("cfg-skip-ollama");
  if (skipEl) skipEl.checked = !!s.skip_ollama;
}

function applyTheme(theme) {
  const t = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem("ganitflow_theme", t);
  const btn = document.getElementById("theme-toggle");
  if (btn) btn.textContent = t === "light" ? "Dark Mode" : "Light Mode";
}

let _updateState = { update_available: false };
async function checkDashboardUpdates(manual = false) {
  const btn = document.getElementById("update-btn");
  if (!btn) return;
  if (manual) btn.textContent = "Checking...";
  try {
    const res = await fetch("/api/update/status");
    const data = await res.json();
    _updateState = data;
    if (data.update_available) {
      btn.textContent = `Update (${data.remote_sha})`;
      btn.classList.add("btn-update-ready");
      if (manual) await applyDashboardUpdate();
    } else {
      btn.textContent = `Up to date (${data.local_sha})`;
      btn.classList.remove("btn-update-ready");
      if (manual) showToast(`Already on latest build (${data.local_sha}).`);
    }
  } catch {
    btn.textContent = "Check Updates";
    if (manual) showToast("Could not reach GitHub for update check.");
  }
}

async function applyDashboardUpdate() {
  const btn = document.getElementById("update-btn");
  if (btn) { btn.disabled = true; btn.textContent = "Updating..."; }
  try {
    const res = await fetch("/api/update/apply", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Update failed");
    if (btn) { btn.textContent = `Updated (${data.new_sha})`; btn.classList.remove("btn-update-ready"); }
    showToast(`Updated to ${data.new_sha}! Restart ganitFlow to apply.`);
  } catch (err) {
    if (btn) btn.textContent = "Retry Update";
    showToast(`Update error: ${err.message}`);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function openSettingsModal() {
  const modal = document.getElementById("settings-modal");
  const msg = document.getElementById("settings-msg");
  msg.textContent = "";
  modal.classList.remove("hidden");
  try {
    const res = await fetch("/api/settings");
    if (res.ok) renderSettingsSnapshot(await res.json());
  } catch {
    msg.textContent = "Could not load current settings.";
  }
}

function closeSettingsModal() {
  document.getElementById("settings-modal").classList.add("hidden");
}

window.addEventListener("DOMContentLoaded", () => {
  applyTheme(localStorage.getItem("ganitflow_theme") || "dark");
  loadHealth();
  loadLessons(false);
  checkDashboardUpdates(false);

  document.getElementById("theme-toggle").onclick = () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(cur === "light" ? "dark" : "light");
  };
  document.getElementById("update-btn").onclick = () => {
    if (_updateState.update_available) applyDashboardUpdate();
    else checkDashboardUpdates(true);
  };
  document.getElementById("settings-btn").onclick = openSettingsModal;
  document.getElementById("settings-close").onclick = closeSettingsModal;
  document.getElementById("settings-modal").onclick = (e) => { if (e.target.id === "settings-modal") closeSettingsModal(); };
  document.getElementById("delete-cancel").onclick = closeDeleteModal;
  document.getElementById("delete-modal").onclick = (e) => { if (e.target.id === "delete-modal") closeDeleteModal(); };
  attachHoldToDelete(document.getElementById("delete-hold-btn"), async () => {
    if (pendingDeleteLesson) await deleteLesson(pendingDeleteLesson.id);
    closeDeleteModal();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeSettingsModal(); closeDeleteModal(); }
  });

  document.getElementById("clear-gemini-btn").onclick = () => {
    clearGeminiRequested = true;
    document.getElementById("cfg-gemini").value = "";
    document.getElementById("cfg-gemini-status").className = "badge warn";
    document.getElementById("cfg-gemini-status").textContent = "Will clear on save";
  };
  document.getElementById("clear-hf-btn").onclick = () => {
    clearHfRequested = true;
    document.getElementById("cfg-hf").value = "";
    document.getElementById("cfg-hf-status").className = "badge warn";
    document.getElementById("cfg-hf-status").textContent = "Will clear on save";
  };

  document.getElementById("settings-form").onsubmit = async (e) => {
    e.preventDefault();
    const saveBtn = document.getElementById("settings-save");
    const msg = document.getElementById("settings-msg");
    saveBtn.disabled = true;
    msg.textContent = "Saving to .env...";
    try {
      const gVal = document.getElementById("cfg-gemini").value.trim();
      const hVal = document.getElementById("cfg-hf").value.trim();
      const skipOllama = !!document.getElementById("cfg-skip-ollama")?.checked;
      const payload = {
        ollama_model: document.getElementById("cfg-ollama-model").value.trim(),
        ollama_base_url: document.getElementById("cfg-ollama-url").value.trim(),
        hf_model: document.getElementById("cfg-hf-model").value.trim(),
        skip_ollama: skipOllama,
        ai_backend: skipOllama ? "hf" : "auto",
        gemini_keys: gVal ? gVal : null,
        hf_tokens: hVal ? hVal : null,
        clear_gemini: clearGeminiRequested && !gVal,
        clear_hf: clearHfRequested && !hVal,
      };
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Save failed");
      renderSettingsSnapshot(data.settings);
      await loadHealth();
      msg.textContent = "Saved to .env and applied live.";
      showToast("Settings saved.");
    } catch (err) {
      msg.textContent = `Error: ${err.message}`;
    } finally {
      saveBtn.disabled = false;
    }
  };

  if ("serviceWorker" in navigator) {
    const hadCtrl = !!navigator.serviceWorker.controller;
    navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadCtrl) location.reload(); });
    navigator.serviceWorker.register("/sw.js").then((reg) => reg.update()).catch(() => {});
  }
});
