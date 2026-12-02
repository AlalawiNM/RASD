/* RASD — image selection, upload and image-level results. */
document.addEventListener("DOMContentLoaded", () => {
  const $ = (id) => document.getElementById(id);
  const form = $("analysisForm");
  if (!form) return;
  const building = $("analysisBuilding"),
    zone = $("analysisZone");
  const input = $("inspectionImage"),
    analyze = $("analyzeImageBtn");
  const report = $("generateReportBtn"),
    preview = $("imagePreview");
  const placeholder = $("previewPlaceholder"),
    drop = $("uploadArea");
  const list = $("findingsResultsList"),
    workspace = document.querySelector(".analysis-workspace");
  const label = document.querySelector(".preview-label");
  const reportHint = document.querySelector(".analysis-report-action p");
  const defaultHint = reportHint.textContent;
  const progress = $("uploadProgress");
  const metrics = {
    totalDetections: "total_safety_objects",
    totalHazards: "potentially_blocked",
    obstacleCount: "total_obstacles",
    reviewCount: "requires_review",
    clearCount: "no_obstruction_detected",
    alertCount: "total_review_alerts",
  };
  const priority = {
    "Potentially Blocked": 0,
    "Requires Review": 1,
    "No Obstruction Detected": 2,
  };
  const MB = 1024 * 1024;
  let files = [],
    selected = 0,
    busy = false,
    viewerCleanup,
    previewUrl,
    zoneRequest = 0,
    result = null;
  function element(tag, cls, value) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (value !== undefined) el.textContent = value;
    return el;
  }
  function message(value = "", error = false) {
    const el = $("analysisMessage");
    el.textContent = value;
    el.hidden = !value;
    el.dataset.error = String(error);
  }
  function status(value, state) {
    const el = $("analysisStatus");
    el.textContent = value;
    el.classList.remove("pending", "analyzing", "completed", "failed");
    el.classList.add(state);
  }
  function enableReport(enabled) {
    report.setAttribute("aria-disabled", String(!enabled));
    report.tabIndex = enabled ? 0 : -1;
  }
  function lock(value) {
    busy = value;
    [building, input, analyze].forEach((el) => (el.disabled = value));
    zone.disabled = value || !building.value || zone.options.length < 2;
    document
      .querySelectorAll(".batch-file button")
      .forEach((el) => (el.disabled = value));
    enableReport(!value && !!result?.images.length);
  }
  function clearViewer() {
    if (viewerCleanup) {
      viewerCleanup();
      viewerCleanup = null;
    }
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }
    preview.removeAttribute("src");
    preview.hidden = true;
    placeholder.hidden = false;
    placeholder.querySelector("h3").textContent = "No Images Selected";
    placeholder.querySelector("p").textContent =
      "Selected images will appear here.";
  }
  function reset() {
    result = null;
    clearViewer();
    workspace.classList.remove("has-results");
    Object.keys(metrics).forEach((id) => ($(id).textContent = "--"));
    $("summaryStatus").textContent = "Pending";
    $("summaryLabel").textContent = "Awaiting Analysis";
    status("Pending", "pending");
    list.replaceChildren(element("p", "", "No analysis results yet."));
    $("analysisAlerts").hidden = true;
    $("analysisAlertList").replaceChildren();
    $("analysisReviewNote").hidden = true;
    $("batchSummary").hidden = true;
    $("resultImages").hidden = true;
    $("resultImages").replaceChildren();
    enableReport(false);
    reportHint.textContent = defaultHint;
    report.href = "report.html";
    delete report.dataset.inspectionId;
  }
  async function request(url, options) {
    const response = await fetch(url, options);
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error("Server returned an unexpected response.");
    }
    if (!response.ok)
      throw new Error(
        typeof data.detail === "string" ? data.detail : "Request failed.",
      );
    return data;
  }
  function validate(selection) {
    if (!selection.length) return "Please select at least one image.";
    if (selection.length > 10) return "Select up to 10 images.";
    if (
      selection.some(
        (f) => !/\.(jpe?g|jfif|png|heic|heif)$/i.test(f.name),
      )
    )
      return "Unsupported image extension.";
    if (selection.some((f) => f.size === 0 || f.size > 20 * MB))
      return "Each image must be nonempty and at most 20 MB.";
    if (selection.reduce((n, f) => n + f.size, 0) > 80 * MB)
      return "Images exceed the 80 MB batch limit.";
    return "";
  }
  function showPreview() {
    clearViewer();
    label.textContent = "Image Preview";
    const file = files[selected];
    if (!file) return;
    previewUrl = URL.createObjectURL(file);
    preview.alt = `Selected image: ${file.name}`;
    preview.src = previewUrl;
    preview.hidden = false;
    placeholder.hidden = true;
  }
  preview.addEventListener("error", () => {
    preview.hidden = true;
    placeholder.hidden = false;
    placeholder.querySelector("h3").textContent = "Preview unavailable";
    placeholder.querySelector("p").textContent =
      "The browser cannot display this image. The server will validate and decode it during analysis.";
  });
  function renderFiles() {
    const container = $("selectedImages");
    container.replaceChildren();
    $("selectedFile").hidden = !files.length;
    $("selectedFileName").textContent =
      `${files.length} image(s) · ${(files.reduce((n, f) => n + f.size, 0) / MB).toFixed(1)} MB`;
    files.forEach((file, index) => {
      const row = element("div", "batch-file");
      row.setAttribute("aria-current", String(index === selected));
      const choose = element(
        "button",
        "batch-choose",
        `${index + 1}. ${file.name}`,
      );
      choose.type = "button";
      choose.onclick = () => {
        if (busy) return;
        reset();
        selected = index;
        renderFiles();
        showPreview();
        message();
      };
      const remove = element("button", "batch-remove", "Remove");
      remove.type = "button";
      remove.setAttribute("aria-label", `Remove ${file.name}`);
      remove.onclick = () => {
        if (busy) return;
        reset();
        files.splice(index, 1);
        selected = Math.max(0, Math.min(selected, files.length - 1));
        renderFiles();
        showPreview();
        message();
      };
      row.append(choose, remove);
      container.append(row);
    });
  }
  function addFiles(incoming) {
    if (busy) return;
    // Do not silently discard previous selections when browsing again.
    const candidate = [...files, ...incoming];
    const error = validate(candidate);
    if (error) {
      message(error, true);
      return;
    }
    reset();
    files = candidate;
    selected = files.length - incoming.length;
    renderFiles();
    showPreview();
    message();
  }
  input.addEventListener("change", () => {
    const incoming = Array.from(input.files);
    input.value = "";
    if (incoming.length) addFiles(incoming);
  });
  for (const event of ["dragenter", "dragover"])
    drop.addEventListener(event, (e) => {
      e.preventDefault();
      if (!busy) drop.classList.add("aw-drag");
    });
  drop.addEventListener("dragleave", () => drop.classList.remove("aw-drag"));
  drop.addEventListener("drop", (e) => {
    e.preventDefault();
    drop.classList.remove("aw-drag");
    if (e.dataTransfer.files.length) addFiles(Array.from(e.dataTransfer.files));
  });
  async function loadZones() {
    const token = ++zoneRequest;
    zone.replaceChildren(new Option("Choose an inspection zone", ""));
    zone.disabled = true;
    if (!building.value) return;
    try {
      const zones = await request(
        `/api/buildings/${encodeURIComponent(building.value)}/zones`,
      );
      if (token !== zoneRequest) return;
      zones.forEach((z) =>
        zone.add(
          new Option(`${z.zone_name} - Floor ${z.floor_number}`, z.zone_id),
        ),
      );
      zone.disabled = busy || !zones.length;
    } catch (e) {
      if (token === zoneRequest) message(e.message, true);
    }
  }
  function locationChanged() {
    reset();
    renderFiles();
    showPreview();
    message();
  }
  building.addEventListener("change", () => {
    locationChanged();
    loadZones();
  });
  zone.addEventListener("change", locationChanged);
  zone.disabled = true;
  request("/api/buildings")
    .then((data) => {
      building.replaceChildren(new Option("Choose a building", ""));
      data.forEach((b) =>
        building.add(
          new Option(`${b.building_name} - ${b.building_type}`, b.building_id),
        ),
      );
    })
    .catch((e) => message(`Unable to load buildings: ${e.message}`, true));
  function renderObject(obj, i) {
    const card = element("article", "ai-finding-card aw-object"),
      head = element("div", "aw-finding-head"),
      left = element("div");
    const name = String(obj.detected_class || "Unspecified object")
      .replace(/_/g, " ")
      .replace(/\b\w/g, (c) => c.toUpperCase());
    left.append(
      element("h4", "", `${String(i + 1).padStart(2, "0")}  ${name}`),
    );
    const state =
      {
        "Potentially Blocked": "blocked",
        "Requires Review": "review",
        "No Obstruction Detected": "clear",
      }[obj.status] || "";
    left.append(
      element("span", `ai-finding-status ${state}`, obj.status || "Unknown"),
    );
    const score = element(
      "div",
      "aw-confidence",
      Number.isFinite(obj.confidence_score)
        ? `${(obj.confidence_score * 100).toFixed(2)}%`
        : "--",
    );
    score.append(element("small", "", "Detection confidence"));
    head.append(left, score);
    const candidates = [
      ...new Set(
        (obj.significant_obstacles || [])
          .map((o) => o.obstacle_class)
          .filter(Boolean),
      ),
    ];
    card.append(
      head,
      element(
        "p",
        "",
        (obj.status_reason || "No assessment reason recorded.") +
          (candidates.length
            ? ` Candidate obstacles: ${candidates.join(", ")}.`
            : ""),
      ),
    );
    return card;
  }
  function renderNavigation(index) {
    const container = $("resultImages");
    container.replaceChildren();
    container.hidden = result.images.length < 2;
    result.images.forEach((item, i) => {
      const row = element("div", "batch-file");
      row.setAttribute("aria-current", String(i === index));
      const button = element(
        "button",
        "batch-choose",
        `Image ${i + 1}: ${item.original_filename || item.stored_filename}`,
      );
      button.type = "button";
      button.disabled = busy;
      button.onclick = async () => {
        if (busy) return;
        lock(true);
        try {
          await showResult(i);
        } catch (e) {
          message(e.message, true);
        } finally {
          lock(false);
        }
      };
      row.append(button);
      container.append(row);
    });
  }
  async function showResult(index) {
    clearViewer();
    const item = result.images[index],
      analysis = item.analysis_results,
      summary = analysis.inspection_summary;
    const objects = [...analysis.safety_analysis].sort(
      (a, b) => (priority[a.status] ?? 3) - (priority[b.status] ?? 3),
    );
    for (const [id, key] of Object.entries(metrics))
      $(id).textContent = summary[key] ?? "--";
    $("summaryStatus").textContent = analysis.overall_status;
    $("summaryLabel").textContent =
      `Image ${index + 1} of ${result.images.length}`;
    list.replaceChildren(...objects.map(renderObject));
    if (!objects.length)
      list.append(
        element(
          "p",
          "",
          "No safety objects detected. Non-detection does not establish physical absence or safety.",
        ),
      );
    const alerts = analysis.review_alerts || [];
    $("analysisAlertList").replaceChildren();
    alerts.forEach((a) => {
      const row = element("article");
      row.append(
        element("strong", "", a.alert_type),
        element("p", "", a.reason),
      );
      $("analysisAlertList").append(row);
    });
    $("analysisAlerts").hidden = !alerts.length;
    $("analysisReviewNote").textContent =
      "Preliminary image-based assessment. Detection confidence is not hazard probability. " +
      (analysis.requires_manual_review
        ? "Inspector verification required."
        : "No manual review flagged; actual conditions remain unverified.");
    $("analysisReviewNote").hidden = false;
    workspace.classList.add("has-results");
    preview.src = item.annotated_image_url;
    preview.alt = "Annotated inspection image";
    preview.hidden = false;
    placeholder.hidden = true;
    label.textContent = "Annotated image";
    renderNavigation(index);
    try {
      viewerCleanup = await window.RASDInspectionViewer?.mount({
        inspectionId: result.inspection_id,
        originalImageUrl:
          result.images.length > 1
            ? `/api/inspections/${result.inspection_id}/images/${item.image_id}/image`
            : undefined,
        analysis,
        objects,
        frameId: "imagePreviewBox",
        rowSelector: "#findingsResultsList .aw-object",
      });
      if (viewerCleanup) label.textContent = "Interactive visual evidence";
    } catch (e) {
      console.warn(e);
      message("Interactive viewer unavailable; annotated image is shown.");
    }
    status("Completed", "completed");
  }
  function displaySummary() {
    const box = $("batchSummary");
    box.replaceChildren();
    box.hidden = result.images.length < 2;
    if (box.hidden) return;
    box.append(
      element(
        "strong",
        "",
        `Inspection #${result.inspection_id} · ${result.images.length} images`,
      ),
    );
    const analyses = result.images.map((x) => x.analysis_results),
      sum = (k) =>
        analyses.reduce((n, a) => n + Number(a.inspection_summary[k] || 0), 0);
    const blocked = analyses.some(
      (a) =>
        a.overall_status === "Potentially Blocked" ||
        a.inspection_summary.potentially_blocked,
    );
    const review = analyses.some(
      (a) =>
        a.overall_status === "Requires Review" ||
        a.requires_manual_review ||
        a.review_alerts?.length ||
        !a.safety_analysis.length,
    );
    box.append(
      element(
        "p",
        "",
        `Overall: ${blocked ? "Potentially Blocked" : review ? "Requires Review" : "No Obstruction Detected"}`,
      ),
      element(
        "p",
        "",
        `${sum("total_safety_objects")} safety-object observations · ${sum("potentially_blocked")} potential obstruction observations · ${sum("total_review_alerts")} alerts`,
      ),
      element(
        "p",
        "",
        "Counts are image-level observations, not unique physical objects.",
      ),
    );
  }
  function upload(data, path) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", path);
      progress.hidden = false;
      progress.removeAttribute("value");
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) {
          progress.max = e.total;
          progress.value = e.loaded;
          message(
            `Uploading images: ${Math.round((e.loaded / e.total) * 100)}%`,
          );
        }
      };
      xhr.upload.onload = () => {
        progress.removeAttribute("value");
        message(`Analyzing ${files.length} image(s) and saving results…`);
      };
      xhr.onerror = () =>
        reject(
          new Error(
            "Connection interrupted. Check inspection history before retrying.",
          ),
        );
      xhr.onload = () => {
        let data;
        try {
          data = JSON.parse(xhr.responseText);
        } catch {
          reject(
            new Error(
              "Unexpected server response. Check saved inspections before retrying.",
            ),
          );
          return;
        }
        if (xhr.status >= 200 && xhr.status < 300) resolve(data);
        else
          reject(
            new Error(
              typeof data.detail === "string" ? data.detail : "Upload failed.",
            ),
          );
      };
      xhr.send(data);
    });
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (busy) return;
    const error = validate(files);
    if (error) {
      message(error, true);
      return;
    }
    if (!building.value || !zone.value) {
      message("Select a building and inspection zone.", true);
      return;
    }
    reset();
    showPreview();
    lock(true);
    status("Analyzing…", "analyzing");
    analyze.textContent = "Analyzing Images…";
    message("Uploading images…");
    const data = new FormData();
    data.append("building_id", building.value);
    data.append("zone_id", zone.value);
    const multiple = files.length > 1;
    files.forEach((f) => data.append(multiple ? "images" : "image", f));
    try {
      const response = await upload(
        data,
        multiple ? "/api/upload/batch" : "/api/upload",
      );
      const images = multiple ? response.images : [response];
      if (
        response.inspection_id == null ||
        !Array.isArray(images) ||
        images.length !== files.length ||
        images.some((x) => !x.analysis_results || !x.annotated_image_url)
      )
        throw new Error(
          "Incomplete response. Check saved inspections before retrying.",
        );
      result = { inspection_id: response.inspection_id, images };
      message();
      displaySummary();
      await showResult(0);
      report.dataset.inspectionId = String(result.inspection_id);
      report.href = `${multiple ? "batch_report.html" : "report.html"}?inspection_id=${encodeURIComponent(result.inspection_id)}`;
      reportHint.textContent = multiple
        ? "Generate one report for all images in this inspection."
        : defaultHint;
    } catch (err) {
      if (result) {
        status("Saved", "completed");
        message(`Inspection saved. Display issue: ${err.message}`, true);
      } else {
        reset();
        showPreview();
        status("Failed", "failed");
        message(err.message, true);
      }
    } finally {
      progress.hidden = true;
      analyze.textContent = "Analyze Images";
      lock(false);
    }
  });
  report.addEventListener("click", async (e) => {
    e.preventDefault();
    if (busy || !result?.images.length) return;
    const id = result.inspection_id;
    lock(true);
    report.textContent = "Generating Report…";
    message("Generating inspection report…");
    try {
      const multiple = result.images.length > 1;
      await request(
        `/api/inspections/${encodeURIComponent(id)}/report${multiple ? "/batch/publish" : ""}`,
        { method: "POST" },
      );
      window.location.href = `${multiple ? "batch_report.html" : "report.html"}?inspection_id=${encodeURIComponent(id)}`;
    } catch (err) {
      message(err.message, true);
    } finally {
      report.textContent = "Generate Inspection Report";
      lock(false);
    }
  });
  enableReport(false);
});
