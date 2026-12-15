const STAGE_TIPS = {
  ingest: ["Extracting textbook text and scanned equations locally...", "Grounding formulas strictly in your input..."],
  plan: ["Local Qwen2.5-Coder-3B is structuring scenes + Pip dialogue...", "Running GPU JSON schema decoding on your RTX 3050 A..."],
  verify: ["Running Manim dry-run & translating selected languages concurrently...", "Checking LaTeX balance, AST safety, and subtitle safe zone..."],
  repair: ["Verification caught an edge case — self-repairing scene JSON..."],
  audio: ["Synthesizing neural narration & mastering to -14 LUFS...", "Extracting Mutagen millisecond timings..."],
  render: ["Rendering parallel Manim scenes and muxing clean MP4 per language..."],
};

let activeLessonId = null;
const fmtClock = (s) => {
  const n = Math.max(0, Math.round(s));
  return `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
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
    add(ol.reachable && ol.model_ready, ol.reachable ? (ol.model_ready ? `Ollama: ${ol.configured_model}` : `Pull ${ol.configured_model}`) : "Ollama offline");
    add(!!settings.gemini_configured, settings.gemini_configured ? `Gemini TTS (${settings.gemini_count || 1})` : "Edge-TTS (Free)");
    add(hf.token_configured, hf.token_configured ? `HF Tokens (${hf.token_count || 1})` : "No HF_TOKEN");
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

  const tel = lesson.telemetry ? ` · Avg CPU ${lesson.telemetry.avg_cpu_pct}% (Peak ${lesson.telemetry.peak_cpu_pct}%)` : "";
  const scenesHtml = (lesson.plan?.scenes || []).map((sc, i) => `<div><strong>${i + 1}. ${sc.title}</strong> (${sc.template})</div>`).join("");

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
    <div class="lesson-meta">
      ${lesson.depth || "deep"} · ${lesson.ai_provider} (${lesson.ai_model}) · ${lesson.tts_engine} · ${lesson.duration_sec}s · ${lf.size_mb ?? files.size_mb ?? "?"} MB${tel}<br/>
      <a href="${videoSrc}" download>Clean MP4</a> · <a href="${vttSrc}" download>VTT</a> · <a href="${srtSrc}" download>SRT</a>
    </div>
    <details class="script-drawer"><summary>Scenes &amp; Breakdown (${(lesson.plan?.scenes || []).length})</summary>${scenesHtml}</details>
  `;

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
}

async function loadLessons(autoSelect = false) {
  const list = document.getElementById("lesson-list");
  const countBadge = document.getElementById("library-count");
  try {
    const { lessons = [] } = await (await fetch("/api/lessons")).json();
    countBadge.textContent = `${lessons.length} lesson${lessons.length === 1 ? "" : "s"}`;
    list.innerHTML = lessons.length ? "" : '<p class="subtitle">No generated lessons yet.</p>';
    lessons.forEach((lesson, idx) => {
      const card = document.createElement("div");
      card.className = `lesson-card ${lesson.id === activeLessonId ? "selected" : ""}`;
      const langsTxt = (lesson.languages || ["en"]).map((x) => x.toUpperCase()).join("/");
      card.innerHTML = `
        <div class="lesson-info">
          <strong>${lesson.topic_title}</strong>
          <small>${lesson.depth || "std"} · ${langsTxt} · ${lesson.duration_sec}s · ${lesson.files?.size_mb ?? "?"} MB</small>
        </div>
        <div class="lesson-actions">
          <button type="button" class="secondary sm play-btn">Play</button>
          <button type="button" class="danger del-btn" title="Delete lesson">Delete</button>
        </div>
      `;
      card.querySelector(".lesson-info").onclick = () => { playLesson(lesson); loadLessons(false); };
      card.querySelector(".play-btn").onclick = () => { playLesson(lesson); loadLessons(false); };
      card.querySelector(".del-btn").onclick = () => deleteLesson(lesson.id);
      list.appendChild(card);
      if (autoSelect && idx === 0) playLesson(lesson);
    });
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

document.getElementById("sample-btn").onclick = () => {
  document.getElementById("topic-prompt").value =
    "Pythagorean Theorem: Show visually on a right triangle with sides a, b, and hypotenuse c why a^2 + b^2 = c^2, then solve an example where a = 3 and b = 4 to find c = 5.";
};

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
    if (clientEta > 2) clientEta -= 1;
    elapsedEl.textContent = `Elapsed ${fmtClock(clientElapsed)}`;
    etaEl.textContent = `ETA ~${fmtClock(clientEta)}`;
    if (clientElapsed % 4 === 0) {
      const tips = STAGE_TIPS[curStage] || STAGE_TIPS.render;
      tipEl.textContent = tips[tipIdx++ % tips.length];
    }
  }, 1000);

  try {
    const res = await fetch("/api/generate", { method: "POST", body: new FormData(e.target) });
    const job = await res.json();
    if (!res.ok) throw new Error(job.detail || "Request failed");
    if (typeof job.initial_eta_sec === "number") { clientEta = job.initial_eta_sec; etaEl.textContent = `ETA ~${fmtClock(clientEta)}`; }

    poll = setInterval(async () => {
      try {
        const st = await (await fetch(`/api/jobs/${job.job_id}`)).json();
        curStage = st.stage || "ingest";
        stageEl.textContent = curStage.toUpperCase();
        detailEl.textContent = st.detail || "";
        if (typeof st.elapsed_sec === "number") clientElapsed = st.elapsed_sec;
        if (typeof st.eta_sec === "number") clientEta = st.eta_sec;
        if (typeof st.cpu_pct === "number" && typeof st.ram_gb === "number") {
          sysEl.textContent = `CPU ${st.cpu_pct.toFixed(0)}% · RAM ${st.ram_gb.toFixed(1)} GB`;
        }
        const pct = typeof st.progress_pct === "number" ? st.progress_pct : 15;
        fillEl.style.width = `${pct}%`;
        pctEl.textContent = `${pct}%`;
        elapsedEl.textContent = `Elapsed ${fmtClock(clientElapsed)}`;
        etaEl.textContent = st.status === "done" ? "Complete" : `ETA ~${fmtClock(clientEta)}`;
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
  loadHealth();
  loadLessons(false);

  document.getElementById("settings-btn").onclick = openSettingsModal;
  document.getElementById("settings-close").onclick = closeSettingsModal;
  document.getElementById("settings-modal").onclick = (e) => { if (e.target.id === "settings-modal") closeSettingsModal(); };
  window.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSettingsModal(); });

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
      const payload = {
        ollama_model: document.getElementById("cfg-ollama-model").value.trim(),
        ollama_base_url: document.getElementById("cfg-ollama-url").value.trim(),
        hf_model: document.getElementById("cfg-hf-model").value.trim(),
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
