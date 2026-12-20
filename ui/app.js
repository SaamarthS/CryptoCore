/* Frontend Controller: Fast Backend (<1s) + Slow Chunk-by-Chunk Simulation + Chunk Inspector + Fitted Green/Blue/Cream/Black Logisim Navigator */

const state = {
  inputMode: "file",
  autoSecret: true,
  simSpeed: "guided", // "guided" (slow one-by-one) | "fast"
  selectedFile: null,
  selectedFilename: null,
  inputPreview: null,
  keyPair: { public_key: "", private_key: "" },
  lastEncryptData: null,
  lastDecryptData: null,
  decryptFile: null,
  decryptB64: null,
  restoredB64: null,
  restoredFilename: null,
  hwTrace: [],
  simCancelToken: 0,
  userPinnedChunk: { enc: false, dec: false },
  netlist: null,
  activeCircuit: "main",
  latestHwSnap: null,
  svgNav: {
    baseBox: { x: 0, y: 0, w: 860, h: 460 },
    viewBox: { x: 0, y: 0, w: 860, h: 460 },
    dragging: false,
    lastX: 0,
    lastY: 0,
  },
};

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function getDelay(guidedMs, fastMs) {
  return state.simSpeed === "guided" ? guidedMs : fastMs;
}

function formatBytes(n) {
  if (n === undefined || n === null) return "--";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function b64ToUint8Array(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}

function uint8ArrayToB64(bytes) {
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(bin);
}

function downloadBase64(b64, filename) {
  const bytes = b64ToUint8Array(b64);
  const blob = new Blob([bytes], { type: "application/octet-stream" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

async function copyText(text, btnEl) {
  try {
    await navigator.clipboard.writeText(text);
    if (btnEl) {
      const orig = btnEl.textContent;
      btnEl.textContent = "Copied!";
      setTimeout(() => { btnEl.textContent = orig; }, 1200);
    }
  } catch {
    alert("Copy failed — please select and copy manually.");
  }
}

function renderPreview(containerEl, preview) {
  containerEl.innerHTML = "";
  if (!preview) {
    containerEl.innerHTML = `<span style="font-size:12px;color:var(--orange-muted);">No preview available</span>`;
    return;
  }
  if (preview.kind === "image") {
    const img = document.createElement("img");
    img.src = preview.data_url;
    img.alt = "Payload preview";
    containerEl.appendChild(img);
  } else if (preview.kind === "text") {
    const pre = document.createElement("pre");
    pre.className = "preview-text mono";
    pre.textContent = preview.text + (preview.truncated ? "\n\n... [truncated]" : "");
    containerEl.appendChild(pre);
  } else {
    const pre = document.createElement("pre");
    pre.className = "preview-text mono";
    pre.textContent = `Binary File (${preview.hex_head})`;
    containerEl.appendChild(pre);
  }
}

/* ---------------- Interactive Chunk Inspector ---------------- */
function hexToBytes(hex) {
  const arr = [];
  for (let i = 0; i < hex.length; i += 2) arr.push(parseInt(hex.slice(i, i + 2), 16) || 0);
  return arr;
}

function spacedHex(hex) {
  return hex.match(/.{1,2}/g)?.join(" ") || hex;
}

function renderChunkInspector(prefix, chunks, selectedIdx, nonceHex) {
  const browser = $(`${prefix}ChunkBrowser`);
  const pillsEl = $(`${prefix}ChunkPills`);
  const boxEl = $(`${prefix}ChunkInspector`);
  if (!chunks || chunks.length === 0) {
    browser.style.display = "none";
    return;
  }
  browser.style.display = "block";
  $(`${prefix}ChunkCountHint`).textContent = `Showing ${chunks.length} inspectable chunks — click any chunk to look inside`;

  pillsEl.innerHTML = "";
  const activeChunk = chunks[Math.min(selectedIdx, chunks.length - 1)];

  chunks.forEach((ch, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `chunk-pill${ch.block_index === activeChunk.block_index ? " active" : ""}`;
    btn.textContent = `#${ch.block_index}${ch.contains_padding ? " (PAD)" : ""}`;
    btn.addEventListener("click", () => {
      state.userPinnedChunk[prefix] = true;
      renderChunkInspector(prefix, chunks, idx, nonceHex);
    });
    pillsEl.appendChild(btn);
  });

  const ptBytes = hexToBytes(activeChunk.plaintext_hex);
  const first4Bin = ptBytes.slice(0, 4).map((b) => b.toString(2).padStart(8, "0")).join(" ");
  const swatches = ptBytes
    .map((b) => `<div style="flex:1;background:rgb(${b}, ${Math.min(255, 90 + (b >> 1))}, ${255 - b});" title="Byte 0x${b.toString(16).padStart(2, "0").toUpperCase()}"></div>`)
    .join("");

  boxEl.innerHTML = `
    <div class="flex-between mb-8">
      <div>
        <strong class="mono">Chunk #${activeChunk.block_index}</strong>
        <span style="color:var(--orange-muted);margin-left:6px;">Bytes ${activeChunk.block_index * 16}..${activeChunk.block_index * 16 + 15} (Counter ${activeChunk.counter})</span>
        ${activeChunk.contains_padding ? `<span class="pill pill-amber" style="margin-left:6px;">PKCS#7 Padded</span>` : ""}
      </div>
      <button type="button" class="btn btn-sm" id="${prefix}SendChunkToLogisimBtn">Inspect Chunk #${activeChunk.block_index} in Logisim &rarr;</button>
    </div>
    <div class="grid-2" style="gap:8px;">
      <div>
        <div class="stat-label">Inside Plaintext (16 Bytes Hex &amp; ASCII)</div>
        <div class="mono" style="margin-top:3px;color:var(--orange-text);word-break:break-all;">${spacedHex(activeChunk.plaintext_hex)}</div>
        <div class="mono" style="margin-top:3px;color:var(--orange-deep);background:var(--cream-soft);padding:3px 6px;border-radius:4px;">Text: "${activeChunk.plaintext_ascii}"</div>
        <div class="mono" style="margin-top:3px;font-size:10.5px;color:var(--orange-muted);">Bits[0..3]: ${first4Bin}</div>
        <div class="byte-swatch-row" title="16-byte visual color signature">${swatches}</div>
      </div>
      <div>
        <div class="stat-label">Logisim Keystream &amp; Encrypted Output</div>
        <div class="mono" style="margin-top:3px;color:var(--blue-main);word-break:break-all;">KS: ${spacedHex(activeChunk.keystream_hex)}</div>
        <div class="mono" style="margin-top:4px;color:var(--orange-main);word-break:break-all;">CT: ${spacedHex(activeChunk.ciphertext_hex)}</div>
      </div>
    </div>
  `;

  const inspectBtn = $(`${prefix}SendChunkToLogisimBtn`);
  if (inspectBtn) {
    inspectBtn.addEventListener("click", async () => {
      if (nonceHex) $("hwNonceHex").value = nonceHex;
      $("hwCounter").value = activeChunk.counter;
      $("hwPayloadHex").value = activeChunk.plaintext_hex;
      switchTab("hardware");
      await loadHwBus();
      const resp = await fetch("/api/hw/step?cycles=8", { method: "POST" });
      const d = await resp.json();
      appendHwTrace(d.steps);
      updateHardwareVisuals(d.latest);
    });
  }
}

/* ---------------- Tab Switching ---------------- */
function switchTab(tabName) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
  if (tabName === "hardware" && state.netlist) {
    requestAnimationFrame(() => fitCircuitToViewport());
  }
}

document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

/* ---------------- Speed & Password Controls ---------------- */
$("speedGuidedBtn").addEventListener("click", () => {
  state.simSpeed = "guided";
  $("speedGuidedBtn").classList.add("active");
  $("speedFastBtn").classList.remove("active");
});
$("speedFastBtn").addEventListener("click", () => {
  state.simSpeed = "fast";
  $("speedFastBtn").classList.add("active");
  $("speedGuidedBtn").classList.remove("active");
});

async function generateKeys() {
  const resp = await fetch("/api/keys/generate");
  if (!resp.ok) return;
  const data = await resp.json();
  state.keyPair.public_key = data.public_key;
  state.keyPair.private_key = data.private_key;
  $("encryptPubKey").value = data.public_key;
  $("generatedPrivKeyDisplay").value = data.private_key;
}

function setPasswordMode(isAuto) {
  state.autoSecret = isAuto;
  $("passAutoBtn").classList.toggle("active", isAuto);
  $("passCustomBtn").classList.toggle("active", !isAuto);
  const input = $("encryptPassword");
  input.readOnly = isAuto;
  if (isAuto) {
    input.value = "";
    input.placeholder = "A unique password will be created when you encrypt...";
  } else {
    input.placeholder = "Enter custom secret password...";
    input.focus();
  }
}

$("passAutoBtn").addEventListener("click", () => setPasswordMode(true));
$("passCustomBtn").addEventListener("click", () => setPasswordMode(false));
$("genKeyPairBtn").addEventListener("click", generateKeys);
$("copyPubKeyBtn").addEventListener("click", () => copyText($("encryptPubKey").value, $("copyPubKeyBtn")));
$("copyPassBtn").addEventListener("click", () => copyText($("encryptPassword").value, $("copyPassBtn")));
$("copyPrivKeyBtn").addEventListener("click", () => copyText($("generatedPrivKeyDisplay").value, $("copyPrivKeyBtn")));

/* ---------------- Input Mode & File Dropzone ---------------- */
function setInputMode(mode) {
  state.inputMode = mode;
  $("modeFileBtn").classList.toggle("active", mode === "file");
  $("modeTextBtn").classList.toggle("active", mode === "text");
  $("fileInputWrap").style.display = mode === "file" ? "block" : "none";
  $("textInputWrap").style.display = mode === "text" ? "block" : "none";
  if (mode === "text") {
    state.inputPreview = { kind: "text", text: $("directText").value, truncated: false };
    renderPreview($("inputPreviewBox"), state.inputPreview);
  }
}

$("modeFileBtn").addEventListener("click", () => setInputMode("file"));
$("modeTextBtn").addEventListener("click", () => setInputMode("text"));
$("directText").addEventListener("input", () => {
  if (state.inputMode === "text") {
    state.inputPreview = { kind: "text", text: $("directText").value, truncated: false };
    renderPreview($("inputPreviewBox"), state.inputPreview);
  }
});

function handleSelectedFile(file) {
  state.selectedFile = file;
  state.selectedFilename = file.name;
  $("dropzoneTitle").textContent = `Selected: ${file.name} (${formatBytes(file.size)})`;
  $("dropzoneSub").textContent = "Ready for fast encryption + slow chunk-by-chunk simulation";

  if (file.type.startsWith("image/") || /\.(png|jpe?g|gif|webp|bmp)$/i.test(file.name)) {
    const reader = new FileReader();
    reader.onload = () => {
      state.inputPreview = { kind: "image", data_url: reader.result };
      renderPreview($("inputPreviewBox"), state.inputPreview);
    };
    reader.readAsDataURL(file);
  } else {
    const reader = new FileReader();
    reader.onload = () => {
      state.inputPreview = {
        kind: "text",
        text: String(reader.result).slice(0, 16384),
        truncated: file.size > 16384,
      };
      renderPreview($("inputPreviewBox"), state.inputPreview);
    };
    reader.readAsText(file);
  }
}

const dropzone = $("dropzone");
dropzone.addEventListener("click", () => $("fileInput").click());
dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  if (e.dataTransfer.files.length > 0) {
    setInputMode("file");
    handleSelectedFile(e.dataTransfer.files[0]);
  }
});
$("fileInput").addEventListener("change", (e) => {
  if (e.target.files.length > 0) handleSelectedFile(e.target.files[0]);
});

async function loadSample(sampleName) {
  const resp = await fetch(`/api/samples/${encodeURIComponent(sampleName)}`);
  if (!resp.ok) return;
  const data = await resp.json();
  const bytes = b64ToUint8Array(data.data_b64);
  const file = new File([bytes], data.filename, { type: data.preview?.mime || "application/octet-stream" });
  setInputMode("file");
  state.selectedFile = file;
  state.selectedFilename = file.name;
  state.inputPreview = data.preview;
  $("dropzoneTitle").textContent = `Sample Ready: ${data.filename} (${formatBytes(data.size)})`;
  $("dropzoneSub").textContent = "Click 'Simulate & Encrypt File' to encrypt fast & watch chunks form slowly";
  renderPreview($("inputPreviewBox"), data.preview);
}

$("loadSampleImgBtn").addEventListener("click", () => loadSample("hardware_chip_diagram.png"));
$("loadSampleTxtBtn").addEventListener("click", () => loadSample("mission_brief.txt"));

/* ---------------- Slow One-by-One Chunk Breakup & Reassembly Simulation ---------------- */
function setStageState(prefix, step, status, subText) {
  const el = $(`${prefix}Stage${step}`);
  el.classList.remove("running", "done", "failed");
  if (status) el.classList.add(status);
  if (subText) $(`${prefix}Stage${step}Sub`).textContent = subText;
}

function drawScrambledTile(ctx, x, y, w, h, seed) {
  const cell = 6;
  for (let py = y; py < y + h; py += cell) {
    for (let px = x; px < x + w; px += cell) {
      const v = (Math.imul(px * 73 + py * 139 + seed * 997, 2654435761) >>> 0) & 0xFF;
      const r = 190 + ((v * 3) & 0x3F);
      const g = 95 + ((v ^ 0x5A) & 0x6F);
      const b = 35 + ((255 - v) & 0x3F);
      ctx.fillStyle = `rgb(${r},${g},${b})`;
      ctx.fillRect(px, py, Math.min(cell, x + w - px), Math.min(cell, y + h - py));
    }
  }
}

async function runImageSimulation(containerEl, dataUrl, mode, chunks, totalBlocks, nonceHex, prefix, token) {
  containerEl.innerHTML = "";
  const wrap = document.createElement("div");
  wrap.className = "breakup-canvas-wrap";

  const statusLine = document.createElement("div");
  statusLine.className = "mono";
  statusLine.style.fontSize = "12px";
  statusLine.style.fontWeight = "700";
  statusLine.style.color = "var(--orange-main)";

  const subDetail = document.createElement("div");
  subDetail.className = "mono";
  subDetail.style.fontSize = "11px";
  subDetail.style.color = "var(--orange-deep)";

  const canvas = document.createElement("canvas");
  canvas.className = "breakup-canvas";
  canvas.width = 440;
  canvas.height = 210;
  canvas.style.cursor = "pointer";
  canvas.title = "Click any tile to inspect its chunk bytes below";
  wrap.appendChild(canvas);
  wrap.appendChild(statusLine);
  wrap.appendChild(subDetail);
  containerEl.appendChild(wrap);

  const img = new Image();
  await new Promise((res) => {
    img.onload = res;
    img.onerror = res;
    img.src = dataUrl;
    if (img.complete) res();
  });

  const ctx = canvas.getContext("2d");
  const cols = 4;
  const rows = 3;
  const tw = canvas.width / cols;
  const th = canvas.height / rows;
  const totalTiles = cols * rows;

  canvas.addEventListener("click", (e) => {
    const rect = canvas.getBoundingClientRect();
    const cx = Math.floor(((e.clientX - rect.left) / rect.width) * cols);
    const cy = Math.floor(((e.clientY - rect.top) / rect.height) * rows);
    const tileIdx = Math.max(0, Math.min(totalTiles - 1, cy * cols + cx));
    if (chunks.length > 0) renderChunkInspector(prefix, chunks, tileIdx % chunks.length, nonceHex);
  });

  const sliceDelay = getDelay(260, 22);
  const scrambleDelay = getDelay(280, 26);

  if (mode === "encrypt") {
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

    // Phase 1: Slowly extract one chunk at a time
    for (let i = 0; i < totalTiles; i++) {
      if (state.simCancelToken !== token) return;
      const c = i % cols;
      const r = Math.floor(i / cols);
      const ch = chunks[i % Math.max(1, chunks.length)];
      statusLine.textContent = `Creating Chunk ${i + 1} of ${totalTiles} (16B Blocks: ${totalBlocks})...`;
      subDetail.textContent = ch ? `Inside Chunk #${ch.block_index}: ${spacedHex(ch.plaintext_hex.slice(0, 16))}...` : "Preparing 16-byte chunk";

      ctx.strokeStyle = "#ea580c";
      ctx.lineWidth = 2.5;
      ctx.strokeRect(c * tw + 2, r * th + 2, tw - 4, th - 4);
      ctx.fillStyle = "rgba(67, 20, 7, 0.82)";
      ctx.fillRect(c * tw + 6, r * th + 6, 48, 18);
      ctx.fillStyle = "#ffedd5";
      ctx.font = "bold 10px Consolas, monospace";
      ctx.fillText(`#${i + 1}`, c * tw + 12, r * th + 19);

      if (ch && !state.userPinnedChunk[prefix]) renderChunkInspector(prefix, chunks, i % chunks.length, nonceHex);
      await sleep(sliceDelay);
    }

    // Phase 2: Slowly scramble each chunk one by one in Logisim hardware
    setStageState(prefix, 1, "done", `${totalBlocks} × 16B chunks created`);
    setStageState(prefix, 2, "running", "Scrambling chunk by chunk...");

    for (let i = 0; i < totalTiles; i++) {
      if (state.simCancelToken !== token) return;
      const c = i % cols;
      const r = Math.floor(i / cols);
      const ch = chunks[i % Math.max(1, chunks.length)];
      statusLine.textContent = `Scrambling Chunk ${i + 1} of ${totalTiles} via Logisim FSM...`;
      subDetail.textContent = ch ? `Block #${ch.block_index} -> Encrypted: ${ch.ciphertext_hex.slice(0, 16)}...` : "Scrambling...";

      drawScrambledTile(ctx, c * tw, r * th, tw, th, i + 17);
      ctx.strokeStyle = "#c2410c";
      ctx.lineWidth = 2;
      ctx.strokeRect(c * tw + 1.5, r * th + 1.5, tw - 3, th - 3);
      await sleep(scrambleDelay);
    }

    statusLine.textContent = `Simulation Complete: ${totalBlocks} chunks scrambled & sealed. Click any tile/pill below to inspect!`;
  } else {
    for (let i = 0; i < totalTiles; i++) {
      drawScrambledTile(ctx, (i % cols) * tw, Math.floor(i / cols) * th, tw, th, i + 17);
    }
    const off = document.createElement("canvas");
    off.width = canvas.width;
    off.height = canvas.height;
    off.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);

    for (let i = 0; i < totalTiles; i++) {
      if (state.simCancelToken !== token) return;
      const c = i % cols;
      const r = Math.floor(i / cols);
      const ch = chunks[i % Math.max(1, chunks.length)];
      statusLine.textContent = `Unlocking & Reassembling Chunk ${i + 1} of ${totalTiles}...`;
      subDetail.textContent = ch ? `Restoring Block #${ch.block_index}: ${spacedHex(ch.plaintext_hex.slice(0, 16))}...` : "Restoring...";

      ctx.drawImage(off, c * tw, r * th, tw, th, c * tw, r * th, tw, th);
      ctx.strokeStyle = "#ea580c";
      ctx.lineWidth = 2;
      ctx.strokeRect(c * tw + 1.5, r * th + 1.5, tw - 3, th - 3);
      if (ch && !state.userPinnedChunk[prefix]) renderChunkInspector(prefix, chunks, i % chunks.length, nonceHex);
      await sleep(scrambleDelay);
    }
    ctx.drawImage(off, 0, 0);
    statusLine.textContent = `Reassembled: All ${totalBlocks} chunks unlocked! Click any chunk below to inspect.`;
  }
}

async function runTextChunkSimulation(containerEl, chunks, mode, totalBlocks, nonceHex, prefix, token) {
  containerEl.innerHTML = "";
  const statusLine = document.createElement("div");
  statusLine.className = "mono mb-8";
  statusLine.style.fontSize = "12px";
  statusLine.style.fontWeight = "700";
  statusLine.style.color = "var(--orange-main)";

  const grid = document.createElement("div");
  grid.className = "chunk-cards-grid";
  containerEl.appendChild(statusLine);
  containerEl.appendChild(grid);

  const stepDelay = getDelay(340, 35);

  for (let i = 0; i < chunks.length; i++) {
    if (state.simCancelToken !== token) return;
    const ch = chunks[i];
    const card = document.createElement("div");
    card.className = "chunk-card scrambling";
    const padTag = ch.contains_padding ? `<span class="pill pill-amber">PAD ${ch.pad_bytes || ""}B</span>` : "";

    statusLine.textContent =
      mode === "encrypt"
        ? `Creating Chunk ${i + 1} of ${chunks.length} (Total ${totalBlocks} × 16B)...`
        : `Unlocking Chunk ${i + 1} of ${chunks.length} (Total ${totalBlocks} × 16B)...`;

    card.innerHTML = `
      <div class="flex-between mb-8">
        <strong class="mono">Chunk #${ch.block_index}</strong>
        ${padTag}
      </div>
      <div class="mono" style="color:var(--orange-deep);word-break:break-all;">${
        mode === "encrypt" ? `IN: "${ch.plaintext_ascii}"` : `ENC: ${ch.ciphertext_hex.slice(0, 14)}...`
      }</div>
      <div class="mono mt-10 chunk-out" style="color:var(--orange-main);">Logisim FSM (8 CLK)...</div>
    `;
    card.addEventListener("click", () => {
      state.userPinnedChunk[prefix] = true;
      grid.querySelectorAll(".chunk-card.selected").forEach((c) => c.classList.remove("selected"));
      card.classList.add("selected");
      renderChunkInspector(prefix, chunks, i, nonceHex);
    });
    grid.appendChild(card);
    grid.scrollTop = grid.scrollHeight;
    if (!state.userPinnedChunk[prefix]) renderChunkInspector(prefix, chunks, i, nonceHex);
    await sleep(stepDelay);
    if (state.simCancelToken !== token) return;

    const outEl = card.querySelector(".chunk-out");
    card.classList.remove("scrambling");
    card.classList.add(mode === "encrypt" ? "sealed" : "unlocked");
    outEl.style.color = mode === "encrypt" ? "var(--orange-main)" : "var(--green-main)";
    outEl.textContent =
      mode === "encrypt" ? `LOCKED: ${ch.ciphertext_hex.slice(0, 14)}...` : `TEXT: "${ch.plaintext_ascii}"`;

    await sleep(Math.round(stepDelay * 0.45));
  }

  statusLine.textContent =
    mode === "encrypt"
      ? `Complete: ${totalBlocks} chunks scrambled & sealed. Click any chunk card or pill to inspect!`
      : `Complete: All ${totalBlocks} chunks unlocked! Click any chunk card or pill to inspect.`;
}

/* ---------------- Fast Encrypt (<1s) + Slow Chunk Simulation ---------------- */
async function playEncryptSimulation(data) {
  const token = ++state.simCancelToken;
  $("encSimPill").className = "pill pill-amber";
  $("encSimPill").textContent = "Simulating Chunks...";

  setStageState("enc", 1, "running", `Splitting into ${data.num_blocks} chunks...`);
  setStageState("enc", 2, "", "Waiting...");
  setStageState("enc", 3, "done", `Sealed in ${data.elapsed_ms} ms`);

  if (data.original_preview?.kind === "image") {
    await runImageSimulation($("encVisualStage"), data.original_preview.data_url, "encrypt", data.chunk_previews, data.num_blocks, data.nonce_hex, "enc", token);
  } else {
    setStageState("enc", 1, "done", `${data.num_blocks} × 16B (+${data.pad_bytes_added}B pad)`);
    setStageState("enc", 2, "running", `${data.total_hw_cycles} clock cycles`);
    await runTextChunkSimulation($("encVisualStage"), data.chunk_previews, "encrypt", data.num_blocks, data.nonce_hex, "enc", token);
  }
  if (state.simCancelToken !== token) return;

  setStageState("enc", 1, "done", `${data.num_blocks} × 16B (+${data.pad_bytes_added}B pad)`);
  setStageState("enc", 2, "done", `${data.total_hw_cycles} CLK complete`);
  setStageState("enc", 3, "done", "X25519 + Tag Sealed");
  $("encSimPill").className = "pill pill-emerald";
  $("encSimPill").textContent = "Locked & Shareable";
}

$("simulateEncryptBtn").addEventListener("click", async () => {
  const pubKey = $("encryptPubKey").value.trim();
  const customPass = $("encryptPassword").value.trim();
  if (!pubKey) { alert("Enter or generate a Recipient Public Key."); return; }
  if (!state.autoSecret && !customPass) { alert("Enter a custom Secret Password."); return; }

  const fd = new FormData();
  fd.append("public_key", pubKey);
  fd.append("auto_generate_secret", state.autoSecret ? "true" : "false");
  if (!state.autoSecret) fd.append("secret", customPass);

  if (state.inputMode === "file") {
    if (!state.selectedFile) { alert("Please browse or drop a file first."); return; }
    fd.append("file", state.selectedFile, state.selectedFilename);
  } else {
    fd.append("raw_text", $("directText").value);
    fd.append("filename", $("directFilename").value.trim() || "warm_note.txt");
  }

  $("simulateEncryptBtn").disabled = true;
  $("simulateEncryptBtn").textContent = "Encrypting...";
  try {
    const t0 = performance.now();
    const resp = await fetch("/api/encrypt", { method: "POST", body: fd });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "Encryption failed");
    const totalMs = Math.round(performance.now() - t0);
    state.lastEncryptData = data;

    // Immediately show fast encryption results, unique password, download, and chunk explorer
    $("statBlocks").textContent = `${data.num_blocks}`;
    $("statPad").textContent = `+${data.pad_bytes_added} B`;
    $("statCycles").textContent = `${data.total_hw_cycles} CLK`;
    $("statTag").textContent = `${data.auth_tag_hex.slice(0, 14)}...`;
    $("encBackendMs").textContent = `${data.elapsed_ms} ms (roundtrip ${totalMs} ms)`;
    $("generatedFileSecretBadge").textContent = data.generated_secret;
    $("encryptPassword").value = data.generated_secret;
    $("replayEncSimBtn").disabled = false;
    $("downloadHcryptBtn").disabled = false;
    $("shareReadyBox").style.display = "flex";
    renderChunkInspector("enc", data.chunk_previews, 0, data.nonce_hex);
    state.userPinnedChunk.enc = false;

    // Run slow chunk-by-chunk visual simulation without blocking access
    playEncryptSimulation(data);
  } catch (err) {
    $("encSimPill").className = "pill pill-rose";
    $("encSimPill").textContent = "Error";
    alert(err.message);
  } finally {
    $("simulateEncryptBtn").disabled = false;
    $("simulateEncryptBtn").textContent = "Simulate & Encrypt File";
  }
});

$("replayEncSimBtn").addEventListener("click", () => {
  if (state.lastEncryptData) playEncryptSimulation(state.lastEncryptData);
});

$("downloadHcryptBtn").addEventListener("click", () => {
  if (state.lastEncryptData) {
    downloadBase64(state.lastEncryptData.container_b64, state.lastEncryptData.encrypted_filename);
  }
});

$("copyShareCredsBtn").addEventListener("click", () => {
  const priv = $("generatedPrivKeyDisplay").value.trim();
  const pass = state.lastEncryptData?.generated_secret || $("encryptPassword").value.trim();
  copyText(`Private Key: ${priv}\nFile Secret Password: ${pass}`, $("copyShareCredsBtn"));
});

/* ---------------- Handoff to Receive & Unlock ---------------- */
function stageIntoDecrypt(b64, label, sub, autofillCreds = false) {
  state.decryptB64 = b64;
  state.decryptFile = null;
  $("decryptFileLabel").textContent = label;
  $("decryptFileSub").textContent = sub;
  $("simulateDecryptBtn").disabled = false;
  if (autofillCreds) {
    $("decryptPrivKey").value = $("generatedPrivKeyDisplay").value.trim();
    $("decryptPassword").value = state.lastEncryptData?.generated_secret || $("encryptPassword").value.trim();
  }
  switchTab("decrypt");
}

$("goToUnlockBtn").addEventListener("click", () => {
  if (!state.lastEncryptData) return;
  stageIntoDecrypt(
    state.lastEncryptData.container_b64,
    `Shared File: ${state.lastEncryptData.encrypted_filename}`,
    "Ready — enter Private Key & this file's Secret Password to unlock",
    true
  );
});

$("testTamperHandoffBtn").addEventListener("click", () => {
  if (!state.lastEncryptData) return;
  const bytes = b64ToUint8Array(state.lastEncryptData.container_b64);
  bytes[Math.max(0, bytes.length - 18)] ^= 0x01;
  stageIntoDecrypt(
    uint8ArrayToB64(bytes),
    `TAMPERED: ${state.lastEncryptData.encrypted_filename}`,
    "1 bit flipped in ciphertext — verification should deny access",
    true
  );
});

/* ---------------- Fast Decrypt (<1s) + Slow Chunk Reassembly Simulation ---------------- */
const decryptDrop = $("decryptDropzone");
decryptDrop.addEventListener("click", () => $("decryptFileInput").click());
decryptDrop.addEventListener("dragover", (e) => { e.preventDefault(); decryptDrop.classList.add("dragover"); });
decryptDrop.addEventListener("dragleave", () => decryptDrop.classList.remove("dragover"));
decryptDrop.addEventListener("drop", (e) => {
  e.preventDefault();
  decryptDrop.classList.remove("dragover");
  if (e.dataTransfer.files.length > 0) {
    const f = e.dataTransfer.files[0];
    state.decryptFile = f;
    state.decryptB64 = null;
    $("decryptFileLabel").textContent = `Loaded: ${f.name} (${formatBytes(f.size)})`;
    $("decryptFileSub").textContent = "Enter Private Key + File Secret Password to unlock";
    $("simulateDecryptBtn").disabled = false;
  }
});
$("decryptFileInput").addEventListener("change", (e) => {
  if (e.target.files.length > 0) {
    const f = e.target.files[0];
    state.decryptFile = f;
    state.decryptB64 = null;
    $("decryptFileLabel").textContent = `Loaded: ${f.name} (${formatBytes(f.size)})`;
    $("decryptFileSub").textContent = "Enter Private Key + File Secret Password to unlock";
    $("simulateDecryptBtn").disabled = false;
  }
});

$("autofillCredsBtn").addEventListener("click", () => {
  $("decryptPrivKey").value = $("generatedPrivKeyDisplay").value.trim();
  $("decryptPassword").value = state.lastEncryptData?.generated_secret || $("encryptPassword").value.trim();
});
$("clearCredsBtn").addEventListener("click", () => {
  $("decryptPrivKey").value = "";
  $("decryptPassword").value = "";
});

async function playDecryptSimulation(data) {
  const token = ++state.simCancelToken;
  setStageState("dec", 1, "done", "Keys & Seal Verified");
  setStageState("dec", 2, "running", `Reversing ${data.num_blocks} chunks...`);
  $("decSimPill").className = "pill pill-amber";
  $("decSimPill").textContent = "Simulating Chunks...";

  if (data.restored_preview?.kind === "image") {
    await runImageSimulation($("decVisualStage"), data.restored_preview.data_url, "decrypt", data.chunk_previews, data.num_blocks, data.nonce_hex, "dec", token);
  } else {
    await runTextChunkSimulation($("decVisualStage"), data.chunk_previews, "decrypt", data.num_blocks, data.nonce_hex, "dec", token);
  }
  if (state.simCancelToken !== token) return;

  setStageState("dec", 2, "done", `${data.total_hw_cycles} CLK reversed`);
  setStageState("dec", 3, "done", `Restored ${formatBytes(data.restored_size)}`);
  $("decSimPill").className = "pill pill-emerald";
  $("decSimPill").textContent = "Verified & Unlocked";
}

$("simulateDecryptBtn").addEventListener("click", async () => {
  const privKey = $("decryptPrivKey").value.trim();
  const password = $("decryptPassword").value.trim();
  if (!password) { alert("Please enter the File Secret Password."); return; }

  const fd = new FormData();
  fd.append("secret", password);
  if (privKey) fd.append("private_key", privKey);
  if (state.decryptFile) fd.append("file", state.decryptFile, state.decryptFile.name);
  else if (state.decryptB64) fd.append("container_b64", state.decryptB64);
  else return;

  $("simulateDecryptBtn").disabled = true;
  $("simulateDecryptBtn").textContent = "Verifying & Unlocking...";
  setStageState("dec", 1, "running", "Checking X25519 + GF(2^128)...");
  setStageState("dec", 2, "", "Waiting...");
  setStageState("dec", 3, "", "Waiting...");
  const banner = $("decryptBanner");
  banner.style.display = "none";

  try {
    const resp = await fetch("/api/decrypt", { method: "POST", body: fd });
    const data = await resp.json();

    if (!resp.ok) {
      setStageState("dec", 1, "failed", "Key / Password / Seal rejected!");
      $("decSimPill").className = "pill pill-rose";
      $("decSimPill").textContent = "Access Denied";
      banner.style.display = "flex";
      banner.className = "banner banner-danger";
      banner.innerHTML = `<div><strong>ACCESS DENIED — FILE REMAINS LOCKED</strong><br/><span class="mono" style="font-size:11.5px;">${data.detail}</span></div>`;
      $("decVisualStage").innerHTML = `<div style="text-align:center;padding:42px 16px;color:var(--crimson);font-weight:600;">Verification failed. Only the matching Private Key, this file's Secret Password, and an untampered file can unlock this payload.</div>`;
      $("restoredPreviewBox").innerHTML = `<span style="color:var(--crimson);font-weight:600;">Locked — access denied.</span>`;
      $("decChunkBrowser").style.display = "none";
      $("downloadRestoredBtn").disabled = true;
      return;
    }

    // Immediately show decrypted file, download button, and chunk inspector (<1s)
    state.lastDecryptData = data;
    state.restoredB64 = data.restored_b64;
    state.restoredFilename = data.filename;
    banner.style.display = "flex";
    banner.className = "banner banner-success";
    banner.innerHTML = `<div><strong>VERIFIED &amp; UNLOCKED (${data.filename}) in ${data.elapsed_ms} ms!</strong><br/>Seal matched, ${data.num_blocks} chunks reversed (${data.total_hw_cycles} HW cycles, ${data.pad_bytes_stripped} pad bytes stripped).</div>`;
    renderPreview($("restoredPreviewBox"), data.restored_preview);
    $("downloadRestoredBtn").disabled = false;
    renderChunkInspector("dec", data.chunk_previews, 0, data.nonce_hex);
    state.userPinnedChunk.dec = false;

    // Run slow chunk-by-chunk reassembly animation
    playDecryptSimulation(data);
  } finally {
    $("simulateDecryptBtn").disabled = false;
    $("simulateDecryptBtn").textContent = "Simulate Verification & Unlock File";
  }
});

$("downloadRestoredBtn").addEventListener("click", () => {
  if (state.restoredB64) downloadBase64(state.restoredB64, state.restoredFilename || "restored.bin");
});

/* ---------------- Exact Logisim Renderer (Green, Blue, Cream, Black Wires) + Fit/Pan/Zoom ---------------- */
const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs = {}, textContent = null) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  if (textContent !== null) el.textContent = textContent;
  return el;
}

function applySvgViewBox() {
  const svg = $("logisimSvg");
  const vb = state.svgNav.viewBox;
  svg.setAttribute("viewBox", `${vb.x.toFixed(1)} ${vb.y.toFixed(1)} ${vb.w.toFixed(1)} ${vb.h.toFixed(1)}`);
  const pct = Math.round((state.svgNav.baseBox.w / vb.w) * 100);
  $("zoomPctLabel").textContent = `${pct}%`;
}

function computeCircuitBoundingBox(circ) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  const expand = (x, y) => {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
  };
  for (const w of circ.wires) {
    expand(w.x1, w.y1);
    expand(w.x2, w.y2);
  }
  for (const c of circ.components) {
    if (c.name === "Text") {
      expand(c.x - 190, c.y - 22);
      expand(c.x + 190, c.y + 12);
    } else if (c.name === "ROM") {
      expand(c.x - 145, c.y - 46);
      expand(c.x + 12, c.y + 46);
    } else if (c.name === "Pin") {
      if (c.attrs.output === "true") {
        expand(c.x, c.y - 14);
        expand(c.x + 135, c.y + 14);
      } else {
        expand(c.x - 125, c.y - 14);
        expand(c.x, c.y + 14);
      }
    } else if (c.name === "Clock") {
      expand(c.x - 95, c.y - 14);
      expand(c.x, c.y + 14);
    } else if (c.name === "LED") {
      expand(c.x, c.y - 14);
      expand(c.x + 105, c.y + 14);
    } else {
      expand(c.x - 65, c.y - 35);
      expand(c.x + 20, c.y + 35);
    }
  }
  if (!Number.isFinite(minX)) return { x: 0, y: 0, w: 860, h: 460 };

  const pad = 28;
  let bx = minX - pad;
  let by = minY - pad;
  let bw = maxX - minX + pad * 2;
  let bh = maxY - minY + pad * 2;

  // Match viewport aspect ratio so Fit Screen centers cleanly and fills available space
  const vp = $("logisimViewport");
  const vw = vp?.clientWidth || 1000;
  const vh = vp?.clientHeight || 500;
  if (vw > 0 && vh > 0) {
    const vpRatio = vw / vh;
    const boxRatio = bw / bh;
    if (boxRatio < vpRatio) {
      const targetW = bh * vpRatio;
      bx -= (targetW - bw) / 2;
      bw = targetW;
    } else {
      const targetH = bw / vpRatio;
      by -= (targetH - bh) / 2;
      bh = targetH;
    }
  }
  return { x: bx, y: by, w: bw, h: bh };
}

function fitCircuitToViewport() {
  if (!state.netlist || !state.netlist[state.activeCircuit]) return;
  const box = computeCircuitBoundingBox(state.netlist[state.activeCircuit]);
  state.svgNav.baseBox = { ...box };
  state.svgNav.viewBox = { ...box };
  applySvgViewBox();
}

function zoomCircuit(factor, anchorRatioX = 0.5, anchorRatioY = 0.5) {
  const vb = state.svgNav.viewBox;
  const base = state.svgNav.baseBox;
  const newW = Math.max(base.w * 0.25, Math.min(base.w * 3.0, vb.w * factor));
  const newH = Math.max(base.h * 0.25, Math.min(base.h * 3.0, vb.h * factor));
  vb.x += (vb.w - newW) * anchorRatioX;
  vb.y += (vb.h - newH) * anchorRatioY;
  vb.w = newW;
  vb.h = newH;
  applySvgViewBox();
}

function panCircuit(dxFrac, dyFrac) {
  const vb = state.svgNav.viewBox;
  vb.x += vb.w * dxFrac;
  vb.y += vb.h * dyFrac;
  applySvgViewBox();
}

function getWireActivity(circuitName, w, snap) {
  const st = snap?.fsm_state || "IDLE";
  if (st === "IDLE" && (!snap || snap.cycle === 0)) return "idle";
  if (circuitName === "main") {
    if (w.x2 >= 700 && w.y2 === 150) return snap?.done ? "high" : "idle";
    if (w.x2 >= 580 && w.y1 <= 130) return "bus";
    if (st === "XOR_PAYLOAD" || snap?.done) return "high";
    if (["LOAD", "SPN_ROUND", "FINAL_MIX"].includes(st)) return "bus";
    return "idle";
  }
  if (circuitName === "FSM_Controller") {
    if (w.y1 === 150 && w.x2 >= 580) return snap?.done ? "high" : "idle";
    return st !== "IDLE" ? "bus" : "idle";
  }
  if (circuitName === "LFSR_Keystream_32") {
    return ["LOAD", "SPN_ROUND", "FINAL_MIX"].includes(st) ? "high" : "bus";
  }
  if (circuitName === "SPN_SBox_Permute") {
    return ["SPN_ROUND", "FINAL_MIX"].includes(st) ? "high" : "bus";
  }
  return "idle";
}

function renderLogisimSchematic(circuitName, snap, resetFit = false) {
  const svg = $("logisimSvg");
  if (!svg || !state.netlist || !state.netlist[circuitName]) return;
  svg.innerHTML = "";

  const circ = state.netlist[circuitName];
  $("circMetaCount").textContent = `${circ.components.length} components, ${circ.wires.length} black wires`;
  $("circBreadcrumb").textContent = circuitName === "main" ? "main" : `main > ${circuitName}`;
  $("circBackBtn").style.display = circuitName === "main" ? "none" : "inline-flex";

  if (resetFit) {
    const box = computeCircuitBoundingBox(circ);
    state.svgNav.baseBox = { ...box };
    state.svgNav.viewBox = { ...box };
  }
  applySvgViewBox();

  const b = state.svgNav.baseBox;
  const defs = svgEl("defs");
  const pattern = svgEl("pattern", { id: "logisimGrid", width: 20, height: 20, patternUnits: "userSpaceOnUse" });
  pattern.appendChild(svgEl("circle", { cx: 10, cy: 10, r: 0.9, fill: "#d8c3a5" }));
  defs.appendChild(pattern);
  svg.appendChild(defs);
  // Cream Logisim grid canvas
  svg.appendChild(svgEl("rect", { x: b.x - 1500, y: b.y - 1500, width: b.w + 3000, height: b.h + 3000, fill: "#faf0de" }));
  svg.appendChild(svgEl("rect", { x: b.x - 1500, y: b.y - 1500, width: b.w + 3000, height: b.h + 3000, fill: "url(#logisimGrid)" }));

  // 1. Draw exact Logisim <wire> connection lines in BLACK (#111111)
  const pointCount = new Map();
  for (const w of circ.wires) {
    const k1 = `${w.x1},${w.y1}`;
    const k2 = `${w.x2},${w.y2}`;
    pointCount.set(k1, (pointCount.get(k1) || 0) + 1);
    pointCount.set(k2, (pointCount.get(k2) || 0) + 1);

    const activity = getWireActivity(circuitName, w, snap);
    // Subtle green/blue active pulse halo behind solid BLACK wire lines
    if (activity !== "idle") {
      svg.appendChild(svgEl("line", {
        x1: w.x1, y1: w.y1, x2: w.x2, y2: w.y2,
        stroke: activity === "high" ? "rgba(22, 163, 74, 0.35)" : "rgba(29, 78, 216, 0.28)",
        "stroke-width": 6, "stroke-linecap": "round",
      }));
    }
    svg.appendChild(svgEl("line", {
      x1: w.x1, y1: w.y1, x2: w.x2, y2: w.y2,
      stroke: "#111111", "stroke-width": 2.2, "stroke-linecap": "round",
    }));
  }

  // Black solder junction dots
  for (const [pt, deg] of pointCount.entries()) {
    if (deg >= 3) {
      const [jx, jy] = pt.split(",").map(Number);
      svg.appendChild(svgEl("circle", { cx: jx, cy: jy, r: 3.6, fill: "#111111" }));
    }
  }

  // 2. Draw exact Logisim <comp> components in Green, Blue, and Cream
  const sboxSample = snap?.sbox_samples?.[0];
  for (const comp of circ.components) {
    const { x, y, name, attrs } = comp;
    const g = svgEl("g");

    if (name === "Text") {
      g.appendChild(svgEl("text", {
        x, y, fill: "#1e3a8a", "font-size": 12.5, "font-weight": 700, "text-anchor": "middle",
      }, attrs.text || ""));
    } else if (name === "Pin") {
      const isOut = attrs.output === "true";
      const wbits = attrs.width || "1";
      const label = attrs.label || "";
      if (!isOut) {
        g.appendChild(svgEl("rect", {
          x: x - 26, y: y - 10, width: 26, height: 20,
          fill: "#dcfce7", stroke: "#15803d", "stroke-width": 1.8,
        }));
        g.appendChild(svgEl("text", {
          x: x - 13, y: y + 4, fill: "#14532d", "font-size": 10, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
        }, `${wbits}b`));
        g.appendChild(svgEl("text", {
          x: x - 32, y: y + 4, fill: "#111111", "font-size": 10.5, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "end",
        }, label));
      } else {
        let valTxt = `${wbits}b`;
        if (label === "DONE" || label === "DONE_LED") valTxt = snap?.done ? "1" : "0";
        else if (label === "FSM_STATE" || label === "STATE_OUT") valTxt = snap ? snap.fsm_state_bin : "000";
        else if (label === "ROUND_OUT") valTxt = snap ? `${snap.round_num}` : "0";
        else if (label === "CT_BYTE_OUT" && snap?.data_out_hex) valTxt = snap.data_out_hex.slice(0, 2);
        else if (label === "KEYSTREAM_32" && snap?.lfsr_lanes_hex?.[0]) valTxt = snap.lfsr_lanes_hex[0].slice(0, 4);

        g.appendChild(svgEl("rect", {
          x, y: y - 10, width: 34, height: 20, rx: 10,
          fill: "#dbeafe", stroke: "#1d4ed8", "stroke-width": 1.8,
        }));
        g.appendChild(svgEl("text", {
          x: x + 17, y: y + 4, fill: "#1e3a8a", "font-size": 10, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
        }, valTxt));
        g.appendChild(svgEl("text", {
          x: x + 40, y: y + 4, fill: "#111111", "font-size": 10.5, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "start",
        }, label));
      }
      g.appendChild(svgEl("circle", { cx: x, cy: y, r: 2.6, fill: "#111111" }));
    } else if (name === "Clock") {
      const clkHigh = snap && snap.cycle % 2 === 1;
      g.appendChild(svgEl("rect", {
        x: x - 22, y: y - 11, width: 22, height: 22,
        fill: clkHigh ? "#bbf7d0" : "#dcfce7", stroke: "#15803d", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("path", {
        d: `M ${x - 18} ${y + 4} L ${x - 13} ${y + 4} L ${x - 13} ${y - 4} L ${x - 7} ${y - 4} L ${x - 7} ${y + 4} L ${x - 4} ${y + 4}`,
        fill: "none", stroke: "#14532d", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("text", {
        x: x - 28, y: y + 4, fill: "#111111", "font-size": 10.5, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "end",
      }, attrs.label || "CLK"));
    } else if (name === "Constant") {
      const val = attrs.value || "0x1";
      const bw = Math.max(26, val.length * 7 + 8);
      g.appendChild(svgEl("rect", {
        x: x - bw, y: y - 9, width: bw, height: 18, rx: 3,
        fill: "#fffdf9", stroke: "#1d4ed8", "stroke-width": 1.4,
      }));
      g.appendChild(svgEl("text", {
        x: x - bw / 2, y: y + 3.5, fill: "#1e3a8a", "font-size": 9.5, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, val));
    } else if (name === "XOR Gate") {
      g.appendChild(svgEl("path", {
        d: `M ${x - 58} ${y - 22} Q ${x - 45} ${y} ${x - 58} ${y + 22}`,
        fill: "none", stroke: "#1d4ed8", "stroke-width": 2.2,
      }));
      g.appendChild(svgEl("path", {
        d: `M ${x - 52} ${y - 22} Q ${x - 39} ${y} ${x - 52} ${y + 22} Q ${x - 20} ${y + 22} ${x} ${y} Q ${x - 20} ${y - 22} ${x - 52} ${y - 22} Z`,
        fill: "#dbeafe", stroke: "#1d4ed8", "stroke-width": 2,
      }));
      g.appendChild(svgEl("text", {
        x: x - 26, y: y + 4, fill: "#1e3a8a", "font-size": 10, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, "=1"));
    } else if (name === "Multiplexer") {
      g.appendChild(svgEl("polygon", {
        points: `${x - 30},${y - 20} ${x},${y - 10} ${x},${y + 10} ${x - 30},${y + 20}`,
        fill: "#dbeafe", stroke: "#1d4ed8", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("text", { x: x - 24, y: y - 7, fill: "#1e3a8a", "font-size": 9, "font-weight": 700 }, "0"));
      g.appendChild(svgEl("text", { x: x - 24, y: y + 12, fill: "#1e3a8a", "font-size": 9, "font-weight": 700 }, "1"));
    } else if (name === "Shifter") {
      g.appendChild(svgEl("rect", {
        x: x - 40, y: y - 20, width: 40, height: 40, rx: 4,
        fill: "#dbeafe", stroke: "#1d4ed8", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("text", {
        x: x - 20, y: y + 4, fill: "#1e3a8a", "font-size": 11, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, attrs.shift === "rl" ? "<<<" : ">>"));
    } else if (name === "Comparator") {
      g.appendChild(svgEl("rect", {
        x: x - 40, y: y - 20, width: 40, height: 40, rx: 4,
        fill: "#dbeafe", stroke: "#1d4ed8", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("text", {
        x: x - 20, y: y + 4, fill: "#1e3a8a", "font-size": 12, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, "==5"));
    } else if (name === "Register" || name === "Counter") {
      let liveVal = "00";
      if (attrs.label === "LFSR_REG" && snap?.lfsr_lanes_hex?.[0]) liveVal = snap.lfsr_lanes_hex[0];
      else if (attrs.label === "STATE_REG" && snap) liveVal = snap.fsm_state_bin;
      else if (attrs.label === "ROUND_CNT" && snap) liveVal = `${snap.round_num}/4`;

      g.appendChild(svgEl("rect", {
        x: x - 34, y: y - 22, width: 34, height: 44,
        fill: "#dcfce7", stroke: "#15803d", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("polygon", {
        points: `${x - 24},${y + 22} ${x - 20},${y + 15} ${x - 16},${y + 22}`,
        fill: "none", stroke: "#111111", "stroke-width": 1.4,
      }));
      g.appendChild(svgEl("text", {
        x: x - 17, y: y - 5, fill: "#14532d", "font-size": 8.5, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, liveVal.slice(0, 6)));
      g.appendChild(svgEl("text", {
        x: x - 17, y: y + 9, fill: "#1e3a8a", "font-size": 8, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, attrs.label || name));
    } else if (name === "ROM") {
      g.appendChild(svgEl("rect", {
        x: x - 140, y: y - 40, width: 140, height: 80, rx: 4,
        fill: "#fffdf9", stroke: "#1d4ed8", "stroke-width": 2,
      }));
      g.appendChild(svgEl("text", {
        x: x - 70, y: y - 16, fill: "#1d4ed8", "font-size": 11, "font-weight": 700, "text-anchor": "middle",
      }, "ROM 256x8"));
      g.appendChild(svgEl("text", {
        x: x - 70, y: y + 2, fill: "#111111", "font-size": 10, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, "AES S-Box"));
      const lookupText = sboxSample ? `${sboxSample.in} -> ${sboxSample.out}` : "addr -> S[addr]";
      g.appendChild(svgEl("text", {
        x: x - 70, y: y + 22, fill: "#15803d", "font-size": 10, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, lookupText));
    } else if (name === "Splitter") {
      g.appendChild(svgEl("line", { x1: x, y1: y, x2: x + 20, y2: y - 10, stroke: "#111111", "stroke-width": 3.2 }));
      g.appendChild(svgEl("text", { x: x + 10, y: y + 14, fill: "#1d4ed8", "font-size": 9, "font-weight": 700, "text-anchor": "middle" }, "32->8b"));
    } else if (name === "LED") {
      const on = Boolean(snap?.done);
      g.appendChild(svgEl("circle", {
        cx: x + 10, cy: y, r: 10,
        fill: on ? "#16a34a" : "#dcfce7", stroke: "#15803d", "stroke-width": 2,
      }));
      g.appendChild(svgEl("text", {
        x: x + 26, y: y + 4, fill: on ? "#15803d" : "#111111", "font-size": 10.5, "font-weight": 700, "font-family": "Consolas, monospace",
      }, attrs.label || "LED"));
    } else if (name === "Hex Digit Display") {
      g.appendChild(svgEl("rect", {
        x: x - 14, y: y - 34, width: 28, height: 34, rx: 3,
        fill: "#fffdf9", stroke: "#1d4ed8", "stroke-width": 1.8,
      }));
      g.appendChild(svgEl("text", {
        x, y: y - 11, fill: "#15803d", "font-size": 19, "font-family": "Consolas, monospace", "font-weight": 700, "text-anchor": "middle",
      }, snap ? `${snap.fsm_state_code}` : "0"));
    } else {
      g.style.cursor = "pointer";
      g.addEventListener("click", (e) => {
        e.stopPropagation();
        selectCircuitTab(name);
      });
      g.appendChild(svgEl("rect", {
        x: x - 30, y: y - 18, width: 30, height: 36, rx: 4,
        fill: "#dcfce7", stroke: "#15803d", "stroke-width": 2,
      }));
      g.appendChild(svgEl("text", {
        x: x - 15, y: y + 4, fill: "#14532d", "font-size": 9, "font-weight": 700, "text-anchor": "middle",
      }, name.slice(0, 4)));
      g.appendChild(svgEl("text", {
        x: x - 15, y: y - 24, fill: "#1d4ed8", "font-size": 9.5, "font-weight": 700, "font-family": "Consolas, monospace", "text-anchor": "middle",
      }, `${name} (click)`));
    }

    svg.appendChild(g);
  }
}

/* Viewport Pan / Zoom / Resize Wire-up */
const vp = $("logisimViewport");
vp.addEventListener("wheel", (e) => {
  e.preventDefault();
  const rect = vp.getBoundingClientRect();
  const rx = (e.clientX - rect.left) / rect.width;
  const ry = (e.clientY - rect.top) / rect.height;
  zoomCircuit(e.deltaY > 0 ? 1.15 : 0.87, rx, ry);
}, { passive: false });

vp.addEventListener("pointerdown", (e) => {
  if (e.target.closest(".logisim-toolbar")) return;
  state.svgNav.dragging = true;
  state.svgNav.lastX = e.clientX;
  state.svgNav.lastY = e.clientY;
});

window.addEventListener("pointermove", (e) => {
  if (!state.svgNav.dragging) return;
  const rect = vp.getBoundingClientRect();
  const dx = e.clientX - state.svgNav.lastX;
  const dy = e.clientY - state.svgNav.lastY;
  state.svgNav.lastX = e.clientX;
  state.svgNav.lastY = e.clientY;
  const vb = state.svgNav.viewBox;
  vb.x -= (dx / Math.max(1, rect.width)) * vb.w;
  vb.y -= (dy / Math.max(1, rect.height)) * vb.h;
  applySvgViewBox();
});

window.addEventListener("pointerup", () => { state.svgNav.dragging = false; });
window.addEventListener("resize", () => {
  if ($("tab-hardware").classList.contains("active")) fitCircuitToViewport();
});

$("panLeftBtn").addEventListener("click", () => panCircuit(-0.15, 0));
$("panRightBtn").addEventListener("click", () => panCircuit(0.15, 0));
$("panUpBtn").addEventListener("click", () => panCircuit(0, -0.15));
$("panDownBtn").addEventListener("click", () => panCircuit(0, 0.15));
$("zoomInBtn").addEventListener("click", () => zoomCircuit(0.8));
$("zoomOutBtn").addEventListener("click", () => zoomCircuit(1.25));
$("fitViewBtn").addEventListener("click", fitCircuitToViewport);
$("circBackBtn").addEventListener("click", () => selectCircuitTab("main"));

function selectCircuitTab(cname) {
  state.activeCircuit = cname;
  document.querySelectorAll("#circuitTabs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.circ === cname);
  });
  renderLogisimSchematic(cname, state.latestHwSnap, true);
}

document.querySelectorAll("#circuitTabs .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => selectCircuitTab(btn.dataset.circ));
});

function buildSboxGrid(sboxHex) {
  const grid = $("sboxGrid");
  grid.innerHTML = "";
  sboxHex.forEach((val, idx) => {
    const cell = document.createElement("div");
    cell.className = "sbox-cell";
    cell.id = `sbox-cell-${idx}`;
    cell.textContent = val;
    grid.appendChild(cell);
  });
}

function updateHardwareVisuals(snap) {
  state.latestHwSnap = snap;
  renderLogisimSchematic(state.activeCircuit, snap, false);

  $("hwRegFsm").textContent = `${snap.fsm_state} (${snap.fsm_state_bin})`;
  $("hwRegOp").textContent = snap.bit_shift_desc;
  $("hwRegLfsr").textContent = (snap.lfsr_lanes_hex || []).join(" ");
  $("hwRegSpn").textContent = snap.spn_state_hex || "--";
  $("hwRegOut").textContent = snap.data_out_hex || "--";

  document.querySelectorAll(".sbox-cell.hit").forEach((el) => el.classList.remove("hit"));
  const hits = snap.sbox_samples || [];
  if (hits.length > 0) {
    hits.forEach((h) => {
      const el = $(`sbox-cell-${parseInt(h.in, 16)}`);
      if (el) el.classList.add("hit");
    });
    $("sboxLookupSummary").textContent = hits.map((h) => `${h.lane}: ${h.in}->${h.out}`).join(" | ");
  } else {
    $("sboxLookupSummary").textContent = "Active lookups highlighted";
  }
}

function appendHwTrace(steps) {
  const tbody = $("hwTraceBody");
  if (state.hwTrace.length === 0) tbody.innerHTML = "";
  for (const s of steps) {
    state.hwTrace.push(s);
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="mono">${s.cycle}</td>
      <td><span class="pill ${s.done ? "pill-emerald" : "pill-cyan"}">${s.fsm_state}</span></td>
      <td class="mono">${s.round_num}/4</td>
      <td style="font-size:11px;color:var(--orange-deep);">${s.bit_shift_desc}</td>
    `;
    tbody.appendChild(tr);
  }
}

async function loadHwBus() {
  state.hwTrace = [];
  $("hwTraceBody").innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--orange-muted);padding:14px;">Bus loaded in IDLE (000).</td></tr>`;
  const resp = await fetch("/api/hw/load", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      key_hex: $("hwKeyHex").value.trim(),
      nonce_hex: $("hwNonceHex").value.trim(),
      counter: parseInt($("hwCounter").value, 10) || 2,
      plaintext_hex: $("hwPayloadHex").value.trim(),
    }),
  });
  const data = await resp.json();
  if (!resp.ok) { alert(data.detail || "Invalid bus inputs"); return false; }
  updateHardwareVisuals(data);
  return true;
}

$("hwLoadBtn").addEventListener("click", loadHwBus);
$("hwStepBtn").addEventListener("click", async () => {
  const resp = await fetch("/api/hw/step?cycles=1", { method: "POST" });
  const data = await resp.json();
  appendHwTrace(data.steps);
  updateHardwareVisuals(data.latest);
});
$("hwRunAllBtn").addEventListener("click", async () => {
  if (!(await loadHwBus())) return;
  const resp = await fetch("/api/hw/step?cycles=8", { method: "POST" });
  const data = await resp.json();
  appendHwTrace(data.steps);
  updateHardwareVisuals(data.latest);
});
$("hwResetBtn").addEventListener("click", async () => {
  state.hwTrace = [];
  const resp = await fetch("/api/hw/reset", { method: "POST" });
  const data = await resp.json();
  $("hwTraceBody").innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--orange-muted);padding:14px;">Hardware reset (RST=1).</td></tr>`;
  updateHardwareVisuals(data);
});

/* ---------------- Initialization ---------------- */
async function init() {
  try {
    const [healthResp, circResp, netlistResp] = await Promise.all([
      fetch("/api/health"),
      fetch("/api/circuit/info"),
      fetch("/api/circuit/netlist"),
      generateKeys(),
    ]);
    const health = await healthResp.json();
    const circ = await circResp.json();
    const netlistData = await netlistResp.json();

    state.netlist = netlistData.circuits;
    $("hwBadgeText").textContent = `Logisim .circ Ready (${health.circuits.length} Circuits)`;
    buildSboxGrid(circ.sbox_rom_hex || []);
    renderLogisimSchematic("main", null, true);

    const roles = {
      main: "Top-level Co-Processor Bus & Pins",
      FSM_Controller: "Sequential 3-bit State Machine",
      LFSR_Keystream_32: "32-bit Galois LFSR (x^32+x^22+x^2+x+1)",
      SPN_SBox_Permute: "256x8 AES S-Box ROM + Bit-Shifter",
    };
    const tbody = $("circInventoryBody");
    tbody.innerHTML = "";
    for (const cname of circ.circuits) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="mono" style="color:var(--blue-main);font-weight:600;">${cname}</td>
        <td style="color:var(--orange-deep);">${roles[cname] || "Subcircuit"}</td>
        <td class="mono">${circ.component_counts[cname]}</td>
        <td class="mono">${circ.wire_counts[cname]}</td>
      `;
      tbody.appendChild(tr);
    }

    await loadSample("hardware_chip_diagram.png");
  } catch (err) {
    console.error("Init error:", err);
  }
}

init();
