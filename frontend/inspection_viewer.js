/* RASD — interactive visual evidence. Does not modify stored inspection data. */
(() => {
  "use strict";
  const make = (tag, cls, text) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
  };
  const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
  const colors = {
    "Potentially Blocked": "#e45247",
    "Requires Review": "#e9ae43",
    "No Obstruction Detected": "#43b78d",
  };
  const css = `
.rasd-report .rr-overview:has(.iv-viewer) {grid-template-columns:minmax(0,1.65fr) minmax(0,1fr)}
.rasd-report .rr-overview > *, .rasd-analysis .results-panel, .rasd-analysis .image-preview-container {min-width:0}
.iv-viewer {width:100%;max-width:100%}
.rasd-analysis .iv-locate {font:inherit;font-size:12px;font-weight:600;color:#174c43;background:white;border:1px solid #c9d7cf;padding:6px 9px;border-radius:4px;cursor:pointer;margin-top:8px}
.rasd-analysis .iv-active {outline:2px solid #368575}
.iv-viewport {scrollbar-width:thin}
.iv-viewer {min-width:0;border:1px solid #d5dfda;background:#f5f7f5;color:#20332e}
.iv-toolbar {display:flex;align-items:center;flex-wrap:wrap;gap:6px;padding:9px;border-bottom:1px solid #d5dfda;background:#fff}
.iv-viewer button,.rasd-report .iv-locate {font:inherit;font-size:12px;font-weight:600;color:#174c43;background:#fff;border:1px solid #c9d7cf;border-radius:4px;padding:7px 10px;cursor:pointer;line-height:1.3}
.iv-viewer button:hover,.rasd-report .iv-locate:hover {background:#edf4f0}
.iv-viewer button:focus-visible,.iv-locate:focus-visible {outline:2px solid #174c43;outline-offset:2px}
.iv-viewer button[aria-pressed=true] {background:#174c43;color:#fff;border-color:#174c43}
.iv-viewer button:disabled {opacity:.4;cursor:default}
.iv-evidence-list {background:#fff;border-top:1px solid #d5dfda;padding:8px 12px;font-size:12px}
.iv-evidence-list summary {cursor:pointer;font-weight:600;color:#174c43;padding:5px 0}
.iv-evidence-rows {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:6px 14px;max-height:180px;overflow:auto;padding:6px 0}
.iv-evidence-item {display:flex;gap:8px;align-items:flex-start;min-width:0;overflow-wrap:anywhere}
.iv-evidence-id {border-left:3px solid var(--iv-color);padding-left:6px;font-weight:700;flex:none;min-width:35px}
.iv-label {z-index:2}
.iv-label.iv-compact {font-size:11px;padding:2px 4px}
.iv-viewer:fullscreen .iv-evidence-rows {max-height:100px}
@media screen and (max-width:600px){.iv-viewer .iv-viewport{height:clamp(240px,48vh,420px)}.iv-viewer:fullscreen .iv-viewport{height:auto}.iv-viewer .iv-toolbar{gap:5px;padding:7px}.iv-viewer button{min-height:38px;padding:6px 8px}.iv-viewer .iv-footer{font-size:11px;gap:5px}.iv-viewer .iv-legend{gap:6px 10px}.iv-viewer .iv-evidence-rows{grid-template-columns:1fr}}
.iv-zoom {font-size:12px;font-weight:600;min-width:43px;text-align:center;font-variant-numeric:tabular-nums}
.iv-viewport {position:relative;height:clamp(360px,60vh,650px);overflow:auto;background:#202c29;cursor:grab;touch-action:pan-x pan-y;overscroll-behavior:contain;user-select:none}
.iv-viewport.iv-dragging {cursor:grabbing}
.iv-canvas {position:relative;min-width:100%;min-height:100%}
.iv-stage {position:absolute;overflow:hidden;isolation:isolate}
.iv-photo {display:block!important;width:100%!important;height:100%!important;max-width:none!important;max-height:none!important;object-fit:fill!important;border-radius:0!important;pointer-events:none;user-select:none}
.iv-layer {position:absolute;inset:0;pointer-events:none}
.iv-box,.iv-region,.iv-label {position:absolute;box-sizing:border-box;pointer-events:none}
.iv-box {border:2px solid var(--iv-color);box-shadow:0 0 0 1px #15211e80}
.iv-box.iv-obstacle {border-color:var(--iv-color)}
.iv-box.iv-conflict {border-style:dotted;border-width:3px}
.iv-label.iv-obstacle,.iv-label.iv-conflict {color:#14222a}
.iv-swatch.iv-conflict {border-style:dotted}
.iv-region {border:2px dashed var(--iv-color);background:color-mix(in srgb,var(--iv-color) 13%,transparent)}
.iv-label {font:600 12px/1.3 system-ui,sans-serif;background:var(--iv-color);color:#17221f;padding:3px 6px;white-space:nowrap;max-width:100%;overflow:hidden;text-overflow:ellipsis;box-shadow:0 1px 2px #0005}
.iv-box.iv-selected {border-width:4px;box-shadow:0 0 0 2px #fff}
.iv-dim {opacity:.28}
.iv-footer {display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;padding:9px;font-size:12px;background:#fff;line-height:1.5}
.iv-legend {display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.iv-legend span {display:inline-flex;align-items:center;gap:5px}
.iv-swatch {width:10px;height:10px;display:inline-block;border:2px solid var(--iv-color)}
.iv-viewer:fullscreen {display:flex;flex-direction:column;background:#202c29;width:100%;height:100%}
.iv-viewer:fullscreen .iv-viewport {flex:1;height:auto;min-height:0}
.rasd-report .iv-locate {margin-top:7px;padding:5px 9px}
.rasd-report .rr-finding.iv-active {background:#f0f5f1}
@media(max-width:800px){.rasd-report .rr-overview:has(.iv-viewer){grid-template-columns:minmax(0,1fr)}}
@media screen {.iv-static-fallback.iv-ready{display:none!important}}
@media print {.iv-viewer,.iv-locate,.iv-caption{display:none!important}.iv-static-fallback.iv-ready{display:flex!important}.rasd-report .rr-overview:has(.iv-viewer){grid-template-columns:1fr 1fr}}
`;
  window.RASDInspectionViewer = {
    async mount({
      inspectionId,
      originalImageUrl,
      analysis,
      objects,
      frameId = "reportImageBox",
      rowSelector = "#reportFindingsContainer .rr-finding",
    }) {
      const frame = document.getElementById(frameId);
      if (!frame || frame.dataset.viewerMounted) return;
      const w = Number(analysis.image_width),
        h = Number(analysis.image_height);
      if (!(Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0)) return;
      const img = make("img", "iv-photo");
      img.alt = "Original inspection evidence";
      img.draggable = false;
      img.src =
        originalImageUrl ||
        `/api/inspections/${encodeURIComponent(inspectionId)}/image`;
      await img.decode();
      if (img.naturalWidth !== w || img.naturalHeight !== h)
        throw new Error("Image dimensions do not match saved detections.");
      frame.dataset.viewerMounted = "true";
      if (!document.getElementById("iv-styles")) {
        const style = make("style");
        style.id = "iv-styles";
        style.textContent = css;
        document.head.append(style);
      }
      const viewer = make("section", "iv-viewer");
      viewer.setAttribute("aria-label", "Interactive inspection image");
      const toolbar = make("div", "iv-toolbar");
      const viewport = make("div", "iv-viewport");
      viewport.tabIndex = 0;
      viewport.setAttribute(
        "aria-label",
        "Inspection image. Drag or scroll to pan.",
      );
      const canvas = make("div", "iv-canvas"),
        stage = make("div", "iv-stage");
      const layer = make("div", "iv-layer");
      stage.append(img, layer);
      canvas.append(stage);
      viewport.append(canvas);
      const footer = make("div", "iv-footer"),
        message = make("span", "", "Drag to pan after zooming.");
      message.setAttribute("role", "status");
      const legend = make("div", "iv-legend");
      for (const [status, color] of Object.entries(colors)) {
        const item = make("span"),
          swatch = make("i", "iv-swatch");
        swatch.style.setProperty("--iv-color", color);
        item.append(swatch, document.createTextNode(status));
        legend.append(item);
      }
      for (const [title, color, kind] of [
        ["Candidate obstacles", "#6db9ff", "iv-obstacle"],
        ["Conflicting detections", "#c5a2f5", "iv-conflict"],
      ]) {
        const item = make("span"),
          swatch = make("i", `iv-swatch ${kind}`);
        swatch.style.setProperty("--iv-color", color);
        item.append(swatch, document.createTextNode(title));
        legend.append(item);
      }
      const hint = make(
        "span",
        "",
        "Dashed: estimated access region · Candidate obstacles are not confirmed hazards.",
      );
      legend.append(hint);
      footer.append(message, legend);
      viewer.append(toolbar, viewport, footer);
      frame.after(viewer);
      frame.classList.add("iv-static-fallback", "iv-ready");
      const oldCaption = frame.parentElement.querySelector(".rr-image-caption");
      if (oldCaption) {
        oldCaption.textContent =
          "Original inspection image with interactive detection overlays.";
      }
      const asRect = (o) => {
        if (!o) return null;
        const v = [o.bbox_x, o.bbox_y, o.bbox_width, o.bbox_height];
        if (!v.every(Number.isFinite) || v[2] <= 0 || v[3] <= 0) return null;
        const x = clamp(v[0], 0, w),
          y = clamp(v[1], 0, h),
          r = clamp(v[0] + v[2], 0, w),
          b = clamp(v[1] + v[3], 0, h);
        return r > x && b > y ? { x, y, w: r - x, h: b - y } : null;
      };
      const detections = objects.map((o, i) => ({
        o,
        i,
        rect: asRect(o),
        region: asRect(o.access_region),
        color: colors[o.status] || "#aab5af",
      }));
      // Independent evidence layers: never merge candidates into safety findings.
      const evidence = (items, color, prefix, kind) =>
        (Array.isArray(items) ? items : [])
          .map((o, i) => ({ o, i, rect: asRect(o), color, prefix, kind }))
          .filter((d) => d.rect);
      const obstacles = evidence(
        analysis.obstacles,
        "#6db9ff",
        "O",
        "iv-obstacle",
      );
      const conflicts = evidence(
        analysis.conflicting_detections,
        "#c5a2f5",
        "C",
        "iv-conflict",
      );
      const rows = [...document.querySelectorAll(rowSelector)];
      const keyFor = (d) =>
        `${d.prefix || ""}${String(d.i + 1).padStart(2, "0")}`;
      const descriptionFor = (d) =>
        `${String(d.o.detected_class || "Object").replace(/_/g, " ")}${Number.isFinite(d.o.confidence_score) ? ` · ${(d.o.confidence_score * 100).toFixed(2)}%` : ""}`;
      const evidenceList = make("details", "iv-evidence-list");
      const listSummary = make(
        "summary",
        "",
        "Detection labels and confidence",
      );
      const evidenceRows = make("div", "iv-evidence-rows");
      evidenceList.append(listSummary, evidenceRows);
      viewer.append(evidenceList);
      for (const d of [
        ...detections.filter((d) => d.rect),
        ...obstacles,
        ...conflicts,
      ]) {
        const item = make("div", "iv-evidence-item");
        const id = make("span", "iv-evidence-id", keyFor(d));
        id.style.setProperty("--iv-color", d.color);
        const value = make(
          "span",
          "",
          descriptionFor(d) +
            (d.kind === "iv-obstacle"
              ? " · candidate obstacle"
              : d.kind === "iv-conflict"
                ? " · conflicting detection"
                : ` · ${d.o.status || "Safety object"}`),
        );
        item.append(id, value);
        evidenceRows.append(item);
      }
      if (!evidenceRows.children.length)
        evidenceRows.append(make("span", "", "No detection boxes available."));
      let zoom = 1,
        fit = 1,
        selected = null,
        showBoxes = true,
        showRegions = false,
        showObstacles = obstacles.length > 0,
        showConflicts = false,
        original = false,
        showLabels = true;
      const button = (label, action, aria) => {
        const b = make("button", "", label);
        b.type = "button";
        if (aria) b.setAttribute("aria-label", aria);
        b.addEventListener("click", action);
        toolbar.append(b);
        return b;
      };
      const minus = button("−", () => changeZoom(zoom / 1.25), "Zoom out");
      const readout = make("span", "iv-zoom", "100%");
      readout.setAttribute("aria-live", "polite");
      toolbar.append(readout);
      const plus = button("+", () => changeZoom(zoom * 1.25), "Zoom in");
      button(
        "Fit",
        () => {
          selected = null;
          changeZoom(1);
          render();
        },
        "Fit image",
      );
      const originalBtn = button("Original", () => {
        original = !original;
        render();
      });
      const boxesBtn = button("Boxes", () => {
        original = false;
        showBoxes = !showBoxes;
        render();
      });
      const regionsBtn = button("Access regions", () => {
        original = false;
        showRegions = !showRegions;
        render();
      });
      const obstaclesBtn = button(
        `Obstacles (${obstacles.length})`,
        () => {
          original = false;
          showObstacles = !showObstacles;
          render();
        },
        "Toggle candidate obstacles",
      );
      const conflictsBtn = button(
        `Conflicts (${conflicts.length})`,
        () => {
          original = false;
          showConflicts = !showConflicts;
          render();
        },
        "Toggle conflicting detections",
      );
      obstaclesBtn.disabled = !obstacles.length;
      conflictsBtn.disabled = !conflicts.length;
      const labelsBtn = button(
        "Labels",
        () => {
          original = false;
          showLabels = !showLabels;
          render();
        },
        "Toggle detection labels",
      );
      const full = button("Fullscreen", async () => {
        try {
          if (document.fullscreenElement === viewer)
            await document.exitFullscreen();
          else await viewer.requestFullscreen();
        } catch {
          message.textContent = "Fullscreen unavailable in this browser.";
        }
      });
      if (!viewer.requestFullscreen) full.disabled = true;
      function metrics() {
        const vw = viewport.clientWidth,
          vh = viewport.clientHeight;
        fit = Math.min(vw / w, vh / h);
        const sw = w * fit * zoom,
          sh = h * fit * zoom;
        return { vw, vh, sw, sh, cw: Math.max(vw, sw), ch: Math.max(vh, sh) };
      }
      function layout(cx = 0.5, cy = 0.5) {
        const fitted = zoom === 1;
        viewport.style.overflow = fitted ? "hidden" : "auto";
        const m = metrics();
        if (!(m.sw > 0 && m.sh > 0)) return;
        Object.assign(canvas.style, {
          width: fitted ? "100%" : `${m.cw}px`,
          height: fitted ? "100%" : `${m.ch}px`,
        });
        Object.assign(stage.style, {
          width: `${m.sw}px`,
          height: `${m.sh}px`,
          left: `${(m.cw - m.sw) / 2}px`,
          top: `${(m.ch - m.sh) / 2}px`,
        });
        viewport.scrollLeft = fitted
          ? 0
          : (m.cw - m.sw) / 2 + cx * m.sw - m.vw / 2;
        viewport.scrollTop = fitted
          ? 0
          : (m.ch - m.sh) / 2 + cy * m.sh - m.vh / 2;
        readout.textContent = `${Math.round(zoom * 100)}%`;
        minus.disabled = zoom <= 1;
        plus.disabled = zoom >= 4;
        render();
      }
      function center() {
        const sw = stage.offsetWidth,
          sh = stage.offsetHeight;
        return sw && sh
          ? [
              (viewport.scrollLeft +
                viewport.clientWidth / 2 -
                stage.offsetLeft) /
                sw,
              (viewport.scrollTop +
                viewport.clientHeight / 2 -
                stage.offsetTop) /
                sh,
            ]
          : [0.5, 0.5];
      }
      function changeZoom(next) {
        const c = center();
        zoom = clamp(next, 1, 4);
        layout(...(zoom === 1 ? [0.5, 0.5] : c));
      }
      function position(el, r) {
        Object.assign(el.style, {
          left: `${(r.x / w) * 100}%`,
          top: `${(r.y / h) * 100}%`,
          width: `${(r.w / w) * 100}%`,
          height: `${(r.h / h) * 100}%`,
        });
      }
      // Labels keep their detection IDs. Never change the geometry of a box.
      function placeLabel(d, kind, occupied) {
        const sw = stage.clientWidth,
          sh = stage.clientHeight;
        const x = (d.rect.x / w) * sw,
          y = (d.rect.y / h) * sh,
          r = ((d.rect.x + d.rect.w) / w) * sw,
          b = ((d.rect.y + d.rect.h) / h) * sh;
        const label = make(
          "div",
          `iv-label ${kind || ""}`,
          `${keyFor(d)} ${descriptionFor(d)}`,
        );
        label.style.setProperty("--iv-color", d.color);
        layer.append(label);
        for (const compact of [false, true]) {
          label.classList.toggle("iv-compact", compact);
          label.textContent = compact
            ? keyFor(d)
            : `${keyFor(d)} ${descriptionFor(d)}`;
          const lw = label.offsetWidth,
            lh = label.offsetHeight;
          if (!lw || !lh || lw > sw || lh > sh) continue;
          // Try the attached top edge, then the inside top and bottom corners.
          const choices = [
            [x, y - lh],
            [x, y],
            [r - lw, y],
            [x, b - lh],
            [r - lw, b - lh],
          ];
          for (const [px, py] of choices) {
            const left = clamp(px, 0, sw - lw),
              top = clamp(py, 0, sh - lh);
            const rect = { x: left, y: top, w: lw, h: lh };
            if (
              occupied.some(
                (o) =>
                  rect.x < o.x + o.w + 3 &&
                  rect.x + rect.w + 3 > o.x &&
                  rect.y < o.y + o.h + 3 &&
                  rect.y + rect.h + 3 > o.y,
              )
            )
              continue;
            // A label must touch or intersect its own rectangle, not drift to another object.
            if (left > r || left + lw < x || top > b || top + lh < y - 1)
              continue;
            label.style.left = `${left}px`;
            label.style.top = `${top}px`;
            occupied.push(rect);
            return;
          }
        }
        label.remove(); // Complete names remain accessible in the evidence list.
      }
      function renderEvidence(d) {
        const box = make("div", `iv-box ${d.kind}`);
        box.style.setProperty("--iv-color", d.color);
        position(box, d.rect);
        layer.append(box);
      }
      function render() {
        layer.replaceChildren();
        originalBtn.setAttribute("aria-pressed", String(original));
        boxesBtn.setAttribute("aria-pressed", String(!original && showBoxes));
        regionsBtn.setAttribute(
          "aria-pressed",
          String(!original && showRegions),
        );
        obstaclesBtn.setAttribute(
          "aria-pressed",
          String(!original && showObstacles),
        );
        conflictsBtn.setAttribute(
          "aria-pressed",
          String(!original && showConflicts),
        );
        labelsBtn.setAttribute("aria-pressed", String(!original && showLabels));
        rows.forEach((row, i) => {
          row.classList.toggle("iv-active", selected === i);
          const b = row.querySelector(".iv-locate");
          if (b)
            b.setAttribute("aria-pressed", String(selected === i && !original));
        });
        if (original) {
          message.textContent = "Original image — detection overlays hidden.";
          return;
        }
        if (showObstacles) obstacles.forEach(renderEvidence);
        if (showConflicts) conflicts.forEach(renderEvidence);
        const ordered = detections
          .slice()
          .sort((a, b) => Number(a.i === selected) - Number(b.i === selected));
        for (const d of ordered) {
          if (!d.rect) continue;
          const dim = selected !== null && selected !== d.i;
          if (showRegions && d.region) {
            const region = make("div", "iv-region" + (dim ? " iv-dim" : ""));
            region.style.setProperty("--iv-color", d.color);
            position(region, d.region);
            layer.append(region);
          }
          if (!showBoxes) continue;
          const box = make(
            "div",
            "iv-box" +
              (dim ? " iv-dim" : "") +
              (selected === d.i ? " iv-selected" : ""),
          );
          box.style.setProperty("--iv-color", d.color);
          position(box, d.rect);
          layer.append(box);
        }
        if (showLabels) {
          const occupied = [];
          if (showBoxes)
            for (const d of ordered.slice().reverse())
              if (d.rect)
                placeLabel(
                  d,
                  selected !== null && selected !== d.i ? "iv-dim" : "",
                  occupied,
                );
          if (showObstacles)
            for (const d of obstacles) placeLabel(d, d.kind, occupied);
          if (showConflicts)
            for (const d of conflicts) placeLabel(d, d.kind, occupied);
        }
        message.textContent =
          selected === null
            ? "Drag to pan after zooming. Open detection labels for complete evidence."
            : `Finding ${String(selected + 1).padStart(2, "0")} selected. Image-space estimate only.`;
      }
      function locate(i) {
        const d = detections[i];
        if (!d?.rect) return;
        selected = i;
        original = false;
        showBoxes = true;
        const r = d.rect;
        const m = metrics();
        const target = Math.min(
          m.vw / (r.w * fit * 1.65),
          m.vh / (r.h * fit * 1.65),
        );
        zoom = clamp(target, 1, 4);
        layout((r.x + r.w / 2) / w, (r.y + r.h / 2) / h);
        viewer.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      rows.forEach((row, i) => {
        if (!detections[i]?.rect) return;
        const target = make("button", "iv-locate", "Locate in image");
        target.type = "button";
        target.setAttribute("aria-pressed", "false");
        target.addEventListener("click", () => locate(i));
        (row.querySelector(".rr-finding-identity") || row).append(target);
      });
      let drag = null;
      viewport.addEventListener("pointerdown", (e) => {
        if (e.pointerType === "touch" || e.button !== 0 || zoom <= 1) return;
        drag = {
          id: e.pointerId,
          x: e.clientX,
          y: e.clientY,
          l: viewport.scrollLeft,
          t: viewport.scrollTop,
        };
        viewport.setPointerCapture(e.pointerId);
        viewport.classList.add("iv-dragging");
        e.preventDefault();
      });
      viewport.addEventListener("pointermove", (e) => {
        if (drag?.id !== e.pointerId) return;
        viewport.scrollLeft = drag.l + drag.x - e.clientX;
        viewport.scrollTop = drag.t + drag.y - e.clientY;
      });
      function stop() {
        drag = null;
        viewport.classList.remove("iv-dragging");
      }
      for (const event of ["pointerup", "pointercancel", "lostpointercapture"])
        viewport.addEventListener(event, stop);
      function onFullscreenChange() {
        full.textContent =
          document.fullscreenElement === viewer
            ? "Exit fullscreen"
            : "Fullscreen";
      }
      document.addEventListener("fullscreenchange", onFullscreenChange);
      const observer = new ResizeObserver(() => {
        const c = center();
        layout(...c);
      });
      observer.observe(viewport);
      layout();
      return function destroy() {
        observer.disconnect();
        document.removeEventListener("fullscreenchange", onFullscreenChange);
        rows.forEach((row) => {
          row.querySelector(".iv-locate")?.remove();
          row.classList.remove("iv-active");
        });
        viewer.remove();
        frame.classList.remove("iv-static-fallback", "iv-ready");
        delete frame.dataset.viewerMounted;
      };
    },
  };
})();
