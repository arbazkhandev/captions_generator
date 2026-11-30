const state = {
  jobId: null,
  meta: null,
  words: [],
  config: null,
  style: {
    preset: "tiktok_highlight",
    display_mode: "phrase_highlight",
    words_per_line: 4,
    font_name: "Arial",
    font_size: 52,
    text_color: "#FFFFFF",
    highlight_color: "#FFE600",
    outline_color: "#000000",
    outline_width: 4,
    bg_enabled: false,
    bg_color: "#000000",
    bg_opacity: 0.65,
    position: "bottom",
    margin_v: 140,
    uppercase: false,
    bold: true,
  },
  pollTimer: null,
  exportPollTimer: null,
  lastActiveWordIdx: -1,
  lastExportPath: null,
};

const PRESETS = {
  tiktok_highlight: {
    display_mode: "phrase_highlight",
    words_per_line: 4,
    font_name: "Arial",
    font_size: 54,
    text_color: "#FFFFFF",
    highlight_color: "#FFE600",
    outline_color: "#000000",
    outline_width: 5,
    bg_enabled: false,
    position: "bottom",
    margin_v: 150,
    bold: true,
    uppercase: false,
  },
  hormozi_rapid: {
    display_mode: "word_by_word",
    words_per_line: 1,
    font_name: "Impact",
    font_size: 68,
    text_color: "#FFFFFF",
    highlight_color: "#00FF88",
    outline_color: "#000000",
    outline_width: 6,
    bg_enabled: false,
    position: "center",
    margin_v: 120,
    bold: true,
    uppercase: true,
  },
  clean_box: {
    display_mode: "phrase_highlight",
    words_per_line: 5,
    font_name: "Segoe UI",
    font_size: 46,
    text_color: "#FFFFFF",
    highlight_color: "#38BDF8",
    outline_color: "#000000",
    outline_width: 0,
    bg_enabled: true,
    bg_color: "#0B0E14",
    bg_opacity: 0.78,
    position: "bottom",
    margin_v: 120,
    bold: true,
    uppercase: false,
  },
  neon_mint: {
    display_mode: "phrase_highlight",
    words_per_line: 3,
    font_name: "Arial",
    font_size: 56,
    text_color: "#F8FAFC",
    highlight_color: "#22FF88",
    outline_color: "#052E16",
    outline_width: 5,
    bg_enabled: false,
    position: "bottom",
    margin_v: 160,
    bold: true,
    uppercase: false,
  },
  classic: {
    display_mode: "classic_phrase",
    words_per_line: 6,
    font_name: "Segoe UI",
    font_size: 42,
    text_color: "#FFFFFF",
    highlight_color: "#FFFFFF",
    outline_color: "#000000",
    outline_width: 3,
    bg_enabled: true,
    bg_color: "#000000",
    bg_opacity: 0.55,
    position: "bottom",
    margin_v: 80,
    bold: false,
    uppercase: false,
  },
};

const $ = (id) => document.getElementById(id);

function fmtClock(sec) {
  sec = Math.max(0, Number(sec) || 0);
  const m = Math.floor(sec / 60);
  const s = (sec % 60).toFixed(2).padStart(5, "0");
  return `${String(m).padStart(2, "0")}:${s}`;
}

function hexToRgba(hex, alpha) {
  let c = (hex || "#000000").replace("#", "");
  if (c.length === 3) c = c.split("").map((x) => x + x).join("");
  const r = parseInt(c.slice(0, 2), 16) || 0;
  const g = parseInt(c.slice(2, 4), 16) || 0;
  const b = parseInt(c.slice(4, 6), 16) || 0;
  return `rgba(${r},${g},${b},${alpha})`;
}

async function init() {
  bindEvents();
  await loadConfig();
  syncStyleControlsFromState();
  requestAnimationFrame(renderCaptionLoop);
}

async function loadConfig() {
  try {
    const res = await fetch("/api/config");
    const cfg = await res.json();
    state.config = cfg;
    if (cfg.default_style) {
      state.style = { ...state.style, ...cfg.default_style };
    }
  } catch (e) {
    console.error("Config load failed", e);
  }
}

function bindEvents() {
  $("btnOpenVideo").addEventListener("click", handlePickVideo);
  $("btnStagePick").addEventListener("click", handlePickVideo);
  $("fileInputFallback").addEventListener("change", (e) => {
    if (e.target.files?.[0]) uploadVideoFile(e.target.files[0]);
  });

  // Drag & Drop support
  const dz = $("dropZone");
  dz.addEventListener("dragover", (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    const f = e.dataTransfer?.files?.[0];
    if (f) uploadVideoFile(f);
  });

  $("btnGenerate").addEventListener("click", startGeneration);
  $("btnExport").addEventListener("click", startExport);
  $("btnReconvert").addEventListener("click", retransliterateWords);
  $("btnShiftBack").addEventListener("click", () => shiftAllTimings(-0.05));
  $("btnShiftFwd").addEventListener("click", () => shiftAllTimings(0.05));
  $("btnShowInFolder").addEventListener("click", () => {
    if (state.lastExportPath) {
      fetch("/api/open-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: state.lastExportPath }),
      });
    }
  });

  // Video Transport
  const vid = $("videoPlayer");
  $("btnPlayPause").addEventListener("click", togglePlay);
  vid.addEventListener("click", togglePlay);
  vid.addEventListener("play", () => ($("btnPlayPause").textContent = "❚❚"));
  vid.addEventListener("pause", () => ($("btnPlayPause").textContent = "▶"));
  vid.addEventListener("loadedmetadata", () => {
    $("seekBar").max = vid.duration || 100;
    updateTimeUI();
  });
  vid.addEventListener("timeupdate", () => {
    $("seekBar").value = vid.currentTime;
    updateTimeUI();
  });
  $("seekBar").addEventListener("input", (e) => {
    vid.currentTime = Number(e.target.value);
    updateTimeUI();
  });
  $("playbackSpeed").addEventListener("change", (e) => {
    vid.playbackRate = Number(e.target.value);
  });

  window.addEventListener("keydown", (e) => {
    if (e.code === "Space" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      togglePlay();
    }
  });

  // Style Controls
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const key = btn.dataset.preset;
      state.style = { ...state.style, ...PRESETS[key], preset: key };
      syncStyleControlsFromState();
      renderWordsList();
    });
  });

  const bindStyleInput = (id, key, parseFn = (v) => v, rerenderList = false) => {
    $(id).addEventListener("input", (e) => {
      const val = e.target.type === "checkbox" ? e.target.checked : parseFn(e.target.value);
      state.style[key] = val;
      updateStyleLabels();
      if (rerenderList) renderWordsList();
    });
  };

  bindStyleInput("optDisplayMode", "display_mode", String, true);
  bindStyleInput("optWordsPerLine", "words_per_line", Number, true);
  bindStyleInput("optPosition", "position", String);
  bindStyleInput("optMarginV", "margin_v", Number);
  bindStyleInput("optFontName", "font_name", String);
  bindStyleInput("optFontSize", "font_size", Number);
  bindStyleInput("optBold", "bold", Boolean);
  bindStyleInput("optUppercase", "uppercase", Boolean);
  bindStyleInput("optTextColor", "text_color", String);
  bindStyleInput("optHighlightColor", "highlight_color", String);
  bindStyleInput("optOutlineColor", "outline_color", String);
  bindStyleInput("optOutlineW", "outline_width", Number);
  bindStyleInput("optBgEnabled", "bg_enabled", Boolean);
  bindStyleInput("optBgColor", "bg_color", String);
  bindStyleInput("optBgOpacity", "bg_opacity", Number);

  // Settings Modal
  $("btnSettings").addEventListener("click", openSettings);
  $("btnCloseSettings").addEventListener("click", () => $("settingsModal").classList.add("hidden"));
  $("btnTestApi").addEventListener("click", testApiConnection);
  $("btnSaveSettings").addEventListener("click", saveSettings);
}

function togglePlay() {
  const vid = $("videoPlayer");
  if (!vid.src) return;
  if (vid.paused) vid.play();
  else vid.pause();
}

function updateTimeUI() {
  const vid = $("videoPlayer");
  $("timeDisplay").textContent = `${fmtClock(vid.currentTime)} / ${fmtClock(vid.duration)}`;
}

function syncStyleControlsFromState() {
  const s = state.style;
  $("optDisplayMode").value = s.display_mode;
  $("optWordsPerLine").value = s.words_per_line;
  $("optPosition").value = s.position;
  $("optMarginV").value = s.margin_v;
  $("optFontName").value = s.font_name;
  $("optFontSize").value = s.font_size;
  $("optBold").checked = !!s.bold;
  $("optUppercase").checked = !!s.uppercase;
  $("optTextColor").value = s.text_color;
  $("optHighlightColor").value = s.highlight_color;
  $("optOutlineColor").value = s.outline_color;
  $("optOutlineW").value = s.outline_width;
  $("optBgEnabled").checked = !!s.bg_enabled;
  $("optBgColor").value = s.bg_color;
  $("optBgOpacity").value = s.bg_opacity;
  updateStyleLabels();
}

function updateStyleLabels() {
  $("lblWordsPerLine").textContent = state.style.words_per_line;
  $("lblMarginV").textContent = state.style.margin_v;
  $("lblFontSize").textContent = state.style.font_size;
  $("lblOutlineW").textContent = state.style.outline_width;
  $("lblBgOpacity").textContent = `${Math.round(state.style.bg_opacity * 100)}%`;
}

async function handlePickVideo() {
  try {
    const res = await fetch("/api/pick-video", { method: "POST" });
    if (res.status === 400) {
      $("fileInputFallback").click();
      return;
    }
    const data = await res.json();
    if (!data.cancelled && data.job) {
      loadJobIntoStudio(data.job);
    }
  } catch (err) {
    $("fileInputFallback").click();
  }
}

async function uploadVideoFile(file) {
  showProgress(15, `Loading ${file.name}...`);
  const form = new FormData();
  form.append("file", file);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: form });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Upload failed");
    hideProgress();
    loadJobIntoStudio(data.job);
  } catch (err) {
    hideProgress();
    alert(err.message);
  }
}

function loadJobIntoStudio(job) {
  state.jobId = job.job_id;
  state.meta = job.meta;
  state.words = job.words || [];
  state.lastExportPath = null;
  $("exportBanner").classList.add("hidden");

  $("emptyState").classList.add("hidden");
  $("playerWrap").classList.remove("hidden");

  const vid = $("videoPlayer");
  vid.src = `/api/video/${job.job_id}?t=${Date.now()}`;
  vid.load();

  $("btnPlayPause").disabled = false;
  $("seekBar").disabled = false;
  $("btnGenerate").disabled = false;
  $("btnExport").disabled = state.words.length === 0;
  $("btnReconvert").disabled = state.words.length === 0;
  $("btnShiftBack").disabled = state.words.length === 0;
  $("btnShiftFwd").disabled = state.words.length === 0;

  const m = job.meta;
  $("videoMetaBadge").textContent = `${m.width}×${m.height} · ${m.duration.toFixed(1)}s`;
  $("videoMetaBadge").classList.remove("muted");

  $("methodBadge").classList.add("hidden");
  renderWordsList();
}

async function startGeneration() {
  if (!state.jobId) return;
  $("btnGenerate").disabled = true;
  $("btnExport").disabled = true;
  $("exportBanner").classList.add("hidden");
  showProgress(5, "Starting audio extraction & Whisper alignment...");

  const res = await fetch(`/api/jobs/${state.jobId}/generate`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json();
    hideProgress();
    $("btnGenerate").disabled = false;
    alert(err.detail || "Failed to start generation");
    return;
  }

  clearInterval(state.pollTimer);
  state.pollTimer = setInterval(async () => {
    try {
      const r = await fetch(`/api/jobs/${state.jobId}`);
      const job = await r.json();
      showProgress(job.progress || 0, job.message || "Processing...");

      if (job.status === "done") {
        clearInterval(state.pollTimer);
        state.words = job.words || [];
        hideProgress();
        $("btnGenerate").disabled = false;
        $("btnExport").disabled = state.words.length === 0;
        $("btnReconvert").disabled = state.words.length === 0;
        $("btnShiftBack").disabled = state.words.length === 0;
        $("btnShiftFwd").disabled = state.words.length === 0;

        const badge = $("methodBadge");
        badge.classList.remove("hidden", "success", "warn");
        if (job.transliteration_method === "routeapi") {
          badge.textContent = "AI Hinglish Synced";
          badge.classList.add("success");
        } else {
          badge.textContent = "Offline Roman Urdu";
          badge.classList.add("warn");
          if (job.ai_error) badge.title = `AI fallback reason: ${job.ai_error}`;
        }
        renderWordsList();
      } else if (job.status === "error") {
        clearInterval(state.pollTimer);
        hideProgress();
        $("btnGenerate").disabled = false;
        alert(job.error || "Caption generation failed");
      }
    } catch (e) {
      console.error(e);
    }
  }, 600);
}

async function retransliterateWords() {
  if (!state.jobId || !state.words.length) return;
  showProgress(50, "Re-converting words to Roman Urdu / Hinglish...");
  try {
    const res = await fetch(`/api/jobs/${state.jobId}/retransliterate`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");
    state.words = data.words;
    const badge = $("methodBadge");
    badge.classList.remove("hidden", "success", "warn");
    badge.textContent = data.method === "routeapi" ? "AI Hinglish Synced" : "Offline Roman Urdu";
    badge.classList.add(data.method === "routeapi" ? "success" : "warn");
    renderWordsList();
  } catch (e) {
    alert(e.message);
  } finally {
    hideProgress();
  }
}

function shiftAllTimings(deltaSec) {
  if (!state.words.length) return;
  state.words = state.words.map((w) => {
    const start = Math.max(0, Number((w.start + deltaSec).toFixed(3)));
    const end = Math.max(start + 0.06, Number((w.end + deltaSec).toFixed(3)));
    return { ...w, start, end };
  });
  saveWordsToServer();
  renderWordsList();
}

let saveWordsTimer = null;
function saveWordsToServer() {
  if (!state.jobId) return;
  clearTimeout(saveWordsTimer);
  saveWordsTimer = setTimeout(() => {
    fetch(`/api/jobs/${state.jobId}/words`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ words: state.words }),
    });
  }, 250);
}

function groupWordsIntoPhrases(words, wordsPerLine = 4, maxGap = 0.55) {
  const n = Math.max(1, Number(wordsPerLine) || 4);
  const phrases = [];
  let cur = [];
  for (const w of words) {
    const txt = (w.text || "").trim();
    if (!txt) continue;
    if (cur.length > 0) {
      const prev = cur[cur.length - 1];
      const gap = w.start - prev.end;
      const ends = /[.?!]$/.test((prev.text || "").trim());
      if (cur.length >= n || gap > maxGap || ends) {
        phrases.push(cur);
        cur = [];
      }
    }
    cur.push(w);
  }
  if (cur.length) phrases.push(cur);
  return phrases;
}

function renderWordsList() {
  const container = $("wordsContainer");
  if (!state.words.length) {
    container.innerHTML = `<div class="words-empty">Upload a video and click <strong>Generate Captions</strong>.<br />Every spoken Urdu word will be synced to the exact millisecond in Roman Urdu (Hinglish).</div>`;
    return;
  }

  const perLine = state.style.display_mode === "word_by_word" ? 1 : state.style.words_per_line;
  const phrases = groupWordsIntoPhrases(state.words, perLine);
  container.innerHTML = "";

  phrases.forEach((phrase, pIdx) => {
    const card = document.createElement("div");
    card.className = "phrase-card";

    const meta = document.createElement("div");
    meta.className = "phrase-meta";

    const timeBtn = document.createElement("button");
    timeBtn.className = "phrase-time-btn";
    timeBtn.textContent = `${fmtClock(phrase[0].start)} → ${fmtClock(phrase[phrase.length - 1].end)}`;
    timeBtn.title = "Click to jump video to this phrase";
    timeBtn.onclick = () => {
      $("videoPlayer").currentTime = phrase[0].start;
      $("videoPlayer").play();
    };

    const idxLbl = document.createElement("span");
    idxLbl.textContent = `Line ${pIdx + 1}`;
    meta.appendChild(timeBtn);
    meta.appendChild(idxLbl);
    card.appendChild(meta);

    const chipsWrap = document.createElement("div");
    chipsWrap.className = "word-chips-wrap";

    phrase.forEach((word) => {
      const chip = document.createElement("div");
      chip.className = "word-chip";
      chip.dataset.wordId = word.id;

      const inp = document.createElement("input");
      inp.className = "word-text-input";
      inp.value = word.text;
      inp.addEventListener("input", (e) => {
        word.text = e.target.value;
        saveWordsToServer();
      });

      const sub = document.createElement("div");
      sub.className = "word-subrow";

      const raw = document.createElement("span");
      raw.className = "word-raw";
      raw.textContent = word.raw;
      raw.title = `Detected speech: ${word.raw}`;

      const tm = document.createElement("span");
      tm.className = "word-timing";
      tm.textContent = `${word.start.toFixed(2)}s`;
      tm.title = `${word.start.toFixed(2)}s - ${word.end.toFixed(2)}s (click to seek)`;
      tm.onclick = () => {
        $("videoPlayer").currentTime = word.start;
      };

      sub.appendChild(raw);
      sub.appendChild(tm);
      chip.appendChild(inp);
      chip.appendChild(sub);
      chipsWrap.appendChild(chip);
    });

    card.appendChild(chipsWrap);
    container.appendChild(card);
  });
}

function renderCaptionLoop() {
  const vid = $("videoPlayer");
  const overlay = $("captionOverlay");

  if (state.words.length && vid.readyState >= 1) {
    const t = vid.currentTime;
    const s = state.style;
    const vidW = state.meta?.width || 1080;
    const vidH = state.meta?.height || 1920;
    const previewH = vid.clientHeight || 500;
    const previewW = vid.clientWidth || 300;
    const minDim = Math.min(previewW, previewH);
    const scale = minDim / 1080;

    overlay.style.fontFamily = `${s.font_name}, sans-serif`;
    overlay.style.fontSize = `${Math.max(13, Math.round(s.font_size * scale))}px`;
    overlay.style.fontWeight = s.bold ? "800" : "500";
    overlay.style.textTransform = s.uppercase ? "uppercase" : "none";

    const marginScaled = Math.max(8, Math.round(s.margin_v * (previewH / 1920)));
    if (s.position === "top") {
      overlay.style.top = `${marginScaled}px`;
      overlay.style.bottom = "auto";
      overlay.style.transform = "none";
    } else if (s.position === "center") {
      overlay.style.top = "50%";
      overlay.style.bottom = "auto";
      overlay.style.transform = "translateY(-50%)";
    } else {
      overlay.style.top = "auto";
      overlay.style.bottom = `${marginScaled}px`;
      overlay.style.transform = "none";
    }

    const outPx = Math.max(0, (s.outline_width * scale * 1.1)).toFixed(1);
    const shadowCss =
      s.outline_width > 0
        ? `0 0 ${outPx}px ${s.outline_color}, ${outPx}px ${outPx}px 0 ${s.outline_color}, -${outPx}px -${outPx}px 0 ${s.outline_color}, ${outPx}px -${outPx}px 0 ${s.outline_color}, -${outPx}px ${outPx}px 0 ${s.outline_color}`
        : "0 2px 6px rgba(0,0,0,0.7)";

    let activeWordId = -1;
    let html = "";

    if (s.display_mode === "word_by_word") {
      const active = state.words.find((w) => t >= w.start && t <= w.end);
      if (active) {
        activeWordId = active.id;
        html = `<span class="caption-word active-pop" style="color:${s.highlight_color};text-shadow:${shadowCss}">${escapeHtml(active.text)}</span>`;
      }
    } else {
      const phrases = groupWordsIntoPhrases(state.words, s.words_per_line);
      const activePhrase = phrases.find(
        (ph) => t >= ph[0].start && t <= ph[ph.length - 1].end
      );
      if (activePhrase) {
        const spans = activePhrase.map((w, idx) => {
          let wEnd = w.end;
          if (idx + 1 < activePhrase.length) {
            const gap = activePhrase[idx + 1].start - w.end;
            if (gap >= 0 && gap <= 0.25) wEnd = activePhrase[idx + 1].start;
          }
          const isCurrent = s.display_mode === "phrase_highlight" && t >= w.start && t <= wEnd;
          if (isCurrent) activeWordId = w.id;
          const color = isCurrent ? s.highlight_color : s.text_color;
          const cls = isCurrent ? "caption-word active-pop" : "caption-word";
          return `<span class="${cls}" style="color:${color};text-shadow:${shadowCss}">${escapeHtml(w.text)}</span>`;
        });
        html = spans.join("");
      }
    }

    if (html) {
      if (s.bg_enabled) {
        const bgRgba = hexToRgba(s.bg_color, s.bg_opacity);
        overlay.innerHTML = `<div class="caption-box-inner" style="background:${bgRgba}">${html}</div>`;
      } else {
        overlay.innerHTML = html;
      }
    } else {
      overlay.innerHTML = "";
    }

    // Highlight active chip in editor
    if (activeWordId !== state.lastActiveWordIdx) {
      if (state.lastActiveWordIdx !== -1) {
        const prev = document.querySelector(`.word-chip[data-word-id="${state.lastActiveWordIdx}"]`);
        if (prev) prev.classList.remove("active");
      }
      if (activeWordId !== -1) {
        const curr = document.querySelector(`.word-chip[data-word-id="${activeWordId}"]`);
        if (curr) {
          curr.classList.add("active");
          if (!vid.paused) curr.scrollIntoView({ block: "nearest", behavior: "smooth" });
        }
      }
      state.lastActiveWordIdx = activeWordId;
    }
  } else {
    overlay.innerHTML = "";
  }

  requestAnimationFrame(renderCaptionLoop);
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function startExport() {
  if (!state.jobId || !state.words.length) return;
  $("btnExport").disabled = true;
  $("exportBanner").classList.add("hidden");

  const res = await fetch(`/api/jobs/${state.jobId}/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      style: state.style,
      save_as_dialog: true,
      export_srt: true,
    }),
  });
  const data = await res.json();
  if (data.cancelled) {
    $("btnExport").disabled = false;
    return;
  }

  showProgress(4, "Rendering MP4 with exact-timed Hinglish captions...");
  clearInterval(state.exportPollTimer);
  state.exportPollTimer = setInterval(async () => {
    const r = await fetch(`/api/jobs/${state.jobId}`);
    const job = await r.json();
    showProgress(job.export_progress || 0, job.export_message || "Exporting...");

    if (job.export_status === "done") {
      clearInterval(state.exportPollTimer);
      hideProgress();
      $("btnExport").disabled = false;
      state.lastExportPath = job.export_path;
      $("exportBannerPath").textContent = `${job.export_path}${job.srt_path ? " (+ .srt saved)" : ""}`;
      $("exportBanner").classList.remove("hidden");
    } else if (job.export_status === "error") {
      clearInterval(state.exportPollTimer);
      hideProgress();
      $("btnExport").disabled = false;
      alert(job.export_error || "Export failed");
    }
  }, 500);
}

function showProgress(pct, text) {
  $("progressBanner").classList.remove("hidden");
  $("progressFill").style.width = `${Math.max(0, Math.min(100, pct))}%`;
  $("progressPct").textContent = `${Math.round(pct)}%`;
  $("progressText").textContent = text;
}

function hideProgress() {
  $("progressBanner").classList.add("hidden");
}

function openSettings() {
  const c = state.config || {};
  $("cfgEngineMode").value = c.engine_mode || "cloud_audio";
  $("cfgWhisperModel").value = c.whisper_model || "base";
  $("cfgWhisperLang").value = c.whisper_language || "ur";
  $("cfgUseAi").checked = c.use_ai_transliteration !== false;
  $("cfgApiBase").value = c.api_base_url || "https://api.routeapi.ai/v1";
  $("cfgApiKey").value = c.api_key || "";
  $("cfgApiModel").value = c.api_model || "deepseek-v4.1-flash";
  $("apiTestResult").classList.add("hidden");
  $("settingsModal").classList.remove("hidden");
}

async function testApiConnection() {
  const box = $("apiTestResult");
  box.className = "api-test-result";
  box.textContent = "Testing RouteAPI connection...";
  box.classList.remove("hidden");

  const payload = {
    api_base_url: $("cfgApiBase").value.trim(),
    api_key: $("cfgApiKey").value.trim(),
    api_model: $("cfgApiModel").value.trim(),
  };

  try {
    const res = await fetch("/api/test-api", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (data.ok) {
      box.classList.add("ok");
      box.textContent = `Connected (${data.model})! Sample: "${data.sample}"`;
    } else {
      box.classList.add("err");
      box.textContent = `Failed: ${data.detail}`;
    }
  } catch (e) {
    box.classList.add("err");
    box.textContent = `Error: ${e.message}`;
  }
}

async function saveSettings() {
  const payload = {
    engine_mode: $("cfgEngineMode").value,
    whisper_model: $("cfgWhisperModel").value,
    whisper_language: $("cfgWhisperLang").value,
    use_ai_transliteration: $("cfgUseAi").checked,
    api_base_url: $("cfgApiBase").value.trim(),
    api_key: $("cfgApiKey").value.trim(),
    api_model: $("cfgApiModel").value.trim(),
    default_style: state.style,
  };
  const res = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  state.config = await res.json();
  $("settingsModal").classList.add("hidden");
}

window.addEventListener("DOMContentLoaded", init);
