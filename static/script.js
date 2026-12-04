(() => {
  "use strict";

  const MAX_PICK_BYTES = 25 * 1024 * 1024;  // biggest file a person may pick (we shrink it)
  const MAX_SEND_BYTES = 8 * 1024 * 1024;   // biggest file we send to the server
  const MAX_SIDE = 1280;                    // longest side after shrinking, in pixels
  const TYPES = ["image/jpeg", "image/png", "image/webp"];
  const TIMEOUT_MS = 4 * 60 * 1000;         // the model queue can be slow

  const form = document.getElementById("tryon-form");
  const submitBtn = document.getElementById("submit");
  const statusEl = document.getElementById("status");
  const resultBox = document.getElementById("result");
  const resultImg = document.getElementById("result-img");
  const actions = document.getElementById("result-actions");
  const downloadLink = document.getElementById("download");
  const resetBtn = document.getElementById("reset");
  const againBtn = document.getElementById("again");
  const compareToggle = document.getElementById("compare-toggle");
  const compareBox = document.getElementById("compare");
  const compareBefore = document.getElementById("compare-before");
  const compareAfter = document.getElementById("compare-after");
  const compareRange = document.getElementById("compare-range");
  const stageEl = document.getElementById("stage");
  const elapsedEl = document.getElementById("elapsed");
  const descInput = document.getElementById("description");
  const consent = document.getElementById("consent");

  const files = { human: null, garment: null };
  let busy = false;
  let timer = null;
  let beforeUrl = null;   // temporary link to the original photo for the slider
  let comparing = false;

  // ------------------------------------------------------------ small helpers
  function setStatus(text, isError = false) {
    statusEl.textContent = text;
    statusEl.classList.toggle("is-error", isError);
  }

  function readyMessage() {
    if (!(files.human && files.garment)) return "Add both photos to start.";
    if (!consent.checked) return "Tick the box below to confirm, then press Try on.";
    return "Ready. Press Try on.";
  }

  function updateSubmit() {
    submitBtn.disabled = !(files.human && files.garment && consent.checked && !busy);
    submitBtn.textContent = busy ? "Working…" : "Try on";
    againBtn.disabled = busy;
  }

  function validate(file) {
    if (!TYPES.includes(file.type)) return "Use a JPG, PNG or WEBP image.";
    if (file.size > MAX_PICK_BYTES) return "This image is bigger than 25 MB.";
    return null;
  }

  // ------------------------------------------------------------ upload zones
  function setupZone(zone) {
    const key = zone.dataset.key;
    const input = zone.querySelector(".zone__input");
    const preview = zone.querySelector(".zone__preview");
    const clearBtn = zone.querySelector(".zone__clear");
    const drop = zone.querySelector(".zone__drop");
    let objectUrl = null;

    function announce(file) {
      document.dispatchEvent(new CustomEvent("zonechange", { detail: { key, file } }));
    }

    function setFile(file) {
      const error = validate(file);
      if (error) { setStatus(error, true); return; }
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = URL.createObjectURL(file);
      files[key] = file;
      preview.src = objectUrl;
      preview.hidden = false;
      clearBtn.hidden = false;
      drop.hidden = true;
      zone.classList.add("has-file");
      setStatus(readyMessage());
      updateSubmit();
      announce(file);
    }

    function clear() {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = null;
      files[key] = null;
      input.value = "";
      preview.hidden = true;
      preview.removeAttribute("src");
      clearBtn.hidden = true;
      drop.hidden = false;
      zone.classList.remove("has-file");
      setStatus(readyMessage());
      updateSubmit();
      announce(null);
    }
    zone._clear = clear;
    zone._setFile = setFile;

    input.addEventListener("change", () => { if (input.files[0]) setFile(input.files[0]); });
    clearBtn.addEventListener("click", clear);

    ["dragenter", "dragover"].forEach(evt =>
      zone.addEventListener(evt, e => { e.preventDefault(); zone.classList.add("is-drag"); }));
    ["dragleave", "drop"].forEach(evt =>
      zone.addEventListener(evt, e => { e.preventDefault(); zone.classList.remove("is-drag"); }));
    zone.addEventListener("drop", e => {
      const file = e.dataTransfer.files[0];
      if (file) setFile(file);
    });
  }

  const zones = [...document.querySelectorAll(".zone")];
  zones.forEach(setupZone);
  const garmentZone = document.querySelector('.zone[data-key="garment"]');

  consent.addEventListener("change", () => {
    updateSubmit();
    if (!busy && resultBox.dataset.state !== "done") setStatus(readyMessage());
  });

  // ------------------------------------------------------------ shrink big photos before upload
  // Phone photos are often 5-12 MB. We shrink them to max 1280 px (JPEG). This is faster,
  // avoids the 8 MB limit, and fixes phone photos that are rotated by hidden EXIF data.
  async function prepareImage(file) {
    try {
      let bitmap;
      try {
        bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
      } catch {
        bitmap = await createImageBitmap(file);   // older browsers
      }
      const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
      const w = Math.max(1, Math.round(bitmap.width * scale));
      const h = Math.max(1, Math.round(bitmap.height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";            // PNG with see-through parts would turn black in JPEG
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(bitmap, 0, 0, w, h);
      if (bitmap.close) bitmap.close();
      const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.92));
      if (!blob) return file;
      const base = (file.name || "photo").replace(/\.[^.]+$/, "") || "photo";
      return new File([blob], base + ".jpg", { type: "image/jpeg" });
    } catch {
      return file;   // if shrinking fails, send the original. The server checks it again.
    }
  }

  // ------------------------------------------------------------ timer
  function startTimer() {
    const start = Date.now();
    elapsedEl.textContent = "0";
    timer = setInterval(() => {
      elapsedEl.textContent = Math.floor((Date.now() - start) / 1000);
    }, 1000);
  }
  function stopTimer() { clearInterval(timer); timer = null; }

  // ------------------------------------------------------------ result + before/after slider
  function setCompare(on) {
    comparing = on;
    compareBox.hidden = !on;
    resultImg.hidden = on || resultBox.dataset.state !== "done";
    compareToggle.setAttribute("aria-pressed", String(on));
    compareToggle.textContent = on ? "Show result only" : "Compare with original";
  }

  function setSlider(value) {
    compareBox.style.setProperty("--pos", value + "%");
  }

  function showResult(payload) {
    const src = payload.image_data;
    resultImg.onload = () => {
      resultBox.dataset.state = "done";
      resultImg.hidden = false;
      resultImg.classList.remove("reveal");
      void resultImg.offsetWidth;   // restart the animation
      resultImg.classList.add("reveal");
    };
    resultImg.src = src;
    downloadLink.href = src;
    downloadLink.download = "try-on." + (payload.ext || "png");

    // Slider: original photo on the left, result on the right.
    if (beforeUrl) URL.revokeObjectURL(beforeUrl);
    beforeUrl = files.human ? URL.createObjectURL(files.human) : null;
    if (beforeUrl) compareBefore.src = beforeUrl;
    compareAfter.src = src;
    compareRange.value = 50;
    setSlider(50);
    compareToggle.hidden = !beforeUrl;
    setCompare(false);

    actions.hidden = false;
  }

  function resetResult() {
    resultBox.dataset.state = "empty";
    resultImg.hidden = true;
    resultImg.removeAttribute("src");
    compareAfter.removeAttribute("src");
    compareBefore.removeAttribute("src");
    if (beforeUrl) { URL.revokeObjectURL(beforeUrl); beforeUrl = null; }
    setCompare(false);
    compareBox.hidden = true;
    actions.hidden = true;
  }

  compareRange.addEventListener("input", () => setSlider(compareRange.value));
  compareToggle.addEventListener("click", () => setCompare(!comparing));

  // ------------------------------------------------------------ send to the server
  async function runTryOn(newVariation) {
    if (busy || !files.human || !files.garment || !consent.checked) return;

    busy = true;
    updateSubmit();
    resetResult();
    resultBox.dataset.state = "loading";
    stageEl.textContent = "Preparing photos";
    setStatus("Preparing your photos. Keep this tab open.");
    startTimer();

    let abortTimer = null;
    try {
      const [human, garment] = await Promise.all([prepareImage(files.human), prepareImage(files.garment)]);
      if (human.size > MAX_SEND_BYTES || garment.size > MAX_SEND_BYTES) {
        throw new Error("This image is still bigger than 8 MB after shrinking. Use a smaller photo.");
      }

      stageEl.textContent = "Fitting in progress";
      setStatus("Sending your photos. Keep this tab open.");

      const data = new FormData();
      data.append("human", human, human.name);
      data.append("garment", garment, garment.name);
      data.append("description", descInput.value.trim());
      data.append("consent", "1");
      if (newVariation) data.append("seed", "random");   // empty seed = the default seed

      const controller = new AbortController();
      abortTimer = setTimeout(() => controller.abort(), TIMEOUT_MS);

      const res = await fetch("/api/tryon", { method: "POST", body: data, signal: controller.signal });
      let payload = null;
      try { payload = await res.json(); } catch { /* not JSON */ }

      if (!res.ok || !payload || !payload.ok) {
        throw new Error((payload && payload.error) || "Something went wrong. Try again.");
      }
      showResult(payload);
      setStatus(`Done in ${payload.duration}s (seed ${payload.seed}). Use "Try another variation" for a different result.`);
    } catch (err) {
      resultBox.dataset.state = "empty";
      const msg = err.name === "AbortError"
        ? "This took too long. The model server may be busy. Try again in a few minutes."
        : (err instanceof TypeError ? "Cannot reach the server. Check your internet and try again." : err.message);
      setStatus(msg, true);
    } finally {
      if (abortTimer) clearTimeout(abortTimer);
      stopTimer();
      busy = false;
      updateSubmit();
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    runTryOn(false);
  });

  againBtn.addEventListener("click", () => runTryOn(true));

  resetBtn.addEventListener("click", () => {
    zones.forEach(z => z._clear());
    descInput.value = "";
    resetResult();
    setStatus(readyMessage());
  });

  // ------------------------------------------------------------ image zoom
  const modal = document.getElementById("image-modal");
  const modalImg = document.getElementById("modal-img");
  const modalClose = document.querySelector(".modal-close");

  function openModal(imgSrc) {
    if (!imgSrc) return;
    modalImg.src = imgSrc;
    modal.classList.add("active");
  }

  document.addEventListener("click", (e) => {
    if (e.target.classList.contains("zone__preview") || e.target.classList.contains("result__img")) {
      if (!e.target.hidden) openModal(e.target.src);
    }
    if (e.target === modal) modal.classList.remove("active");
  });

  modalClose.addEventListener("click", () => modal.classList.remove("active"));

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && modal.classList.contains("active")) modal.classList.remove("active");
  });

  // ------------------------------------------------------------ sample gallery + Surprise Me
  // The samples are listed by the server (every picture in static/samples/), so adding
  // a new picture to that folder is all you need to do.
  const sampleBtns = [...document.querySelectorAll(".sample")];
  const surpriseBtn = document.getElementById("surprise-btn");

  async function useSample(btn) {
    const src = btn.dataset.src;
    const response = await fetch(src);
    if (!response.ok) throw new Error("Could not load that sample. Please try another one.");
    const blob = await response.blob();
    const type = TYPES.includes(blob.type) ? blob.type : "image/jpeg";
    const file = new File([blob], src.split("/").pop(), { type });
    file.sampleSrc = src;   // lets the gallery highlight the picked sample
    garmentZone._setFile(file);
  }

  sampleBtns.forEach(btn => btn.addEventListener("click", async () => {
    try { await useSample(btn); } catch (err) { setStatus(err.message, true); }
  }));

  document.addEventListener("zonechange", (e) => {
    if (e.detail.key !== "garment") return;
    const picked = e.detail.file && e.detail.file.sampleSrc;
    sampleBtns.forEach(btn => {
      const on = btn.dataset.src === picked;
      btn.classList.toggle("is-selected", on);
      btn.setAttribute("aria-pressed", String(on));
    });
  });

  surpriseBtn.addEventListener("click", async () => {
    if (!sampleBtns.length) { setStatus("No sample tops found.", true); return; }
    try {
      surpriseBtn.textContent = "Finding…";
      surpriseBtn.disabled = true;
      const others = sampleBtns.filter(b => !b.classList.contains("is-selected"));
      const pool = others.length ? others : sampleBtns;
      await useSample(pool[Math.floor(Math.random() * pool.length)]);
    } catch (err) {
      setStatus(err.message, true);
    } finally {
      surpriseBtn.textContent = "✨ Surprise Me";
      surpriseBtn.disabled = false;
    }
  });

  updateSubmit();
})();
