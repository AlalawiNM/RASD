/* RASD — saved inspections. Read-only except explicit report creation. */
(() => {
  "use strict";
  const get = (id) => document.getElementById(id);
  const el = (tag, cls, value) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value !== undefined) n.textContent = String(value);
    return n;
  };
  const list = (v) => (Array.isArray(v) ? v : []);
  const state = (s) =>
    ({
      "Potentially Blocked": "blocked",
      "Requires Review": "review",
      "No Obstruction Detected": "clear",
    })[s] || "";
  const statusBadge = (s) =>
    el("span", `h-status ${state(s)}`, s || "Not assessed");
  const fmtDate = (v) => {
    if (!v) return "Not available";
    const d = new Date(v);
    if (Number.isNaN(d.valueOf())) return String(v);
    const tz = /Z$|[+-]\d\d:\d\d$/.test(v);
    return (
      new Intl.DateTimeFormat("en-GB", {
        dateStyle: "medium",
        timeStyle: "short",
        ...(tz ? { timeZone: "Asia/Riyadh" } : {}),
      }).format(d) + (tz ? " (UTC+03:00)" : "")
    );
  };
  const dateKey = (v) => {
    if (!v) return "";
    if (!/Z$|[+-]\d\d:\d\d$/.test(v)) return String(v).slice(0, 10);
    const d = new Date(v);
    if (Number.isNaN(d.valueOf())) return "";
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Riyadh",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(d);
    const part = (t) => parts.find((p) => p.type === t)?.value;
    return `${part("year")}-${part("month")}-${part("day")}`;
  };
  const notice = (message, error = false) => {
    const n = get("historyNotice");
    n.hidden = !message;
    n.textContent = message || "";
    n.classList.toggle("error", error);
  };
  const url = (id) => `/api/inspections/${encodeURIComponent(id)}`;
  const reportUrl = (row) =>
    `${row.image_count > 1 ? "batch_report.html" : "report.html"}?inspection_id=${encodeURIComponent(row.inspection_id)}`;
  const detailUrl = (id) =>
    `history.html?inspection_id=${encodeURIComponent(id)}`;
  const anchor = (label, href, main = false) => {
    const a = el("a", `h-button${main ? " main" : ""}`, label);
    a.href = href;
    return a;
  };
  const button = (label, handler) => {
    const b = el("button", "h-button", label);
    b.type = "button";
    b.addEventListener("click", handler);
    return b;
  };
  async function request(path, options) {
    const response = await fetch(path, { cache: "no-store", ...options });
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error("Invalid server response.");
    }
    if (!response.ok)
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : `Request failed (${response.status})`,
      );
    return data;
  }
  let generating = false;
  function generationButton(row, label) {
    const id = row.inspection_id;
    return button(label, async (e) => {
      if (generating) return;
      generating = true;
      const b = e.currentTarget;
      b.disabled = true;
      b.textContent = "Generating…";
      notice(
        "Generating the report from saved analysis. No new image analysis is performed.",
      );
      try {
        await request(
          `${url(id)}/report${row.image_count > 1 ? "/batch/publish" : ""}`,
          { method: "POST" },
        );
        window.location.assign(reportUrl(row));
      } catch (err) {
        notice(err.message, true);
        b.disabled = false;
        b.textContent = label;
        generating = false;
      }
    });
  }
  function actions(row, detail = false) {
    const a = el("div", "h-actions");
    const id = row.inspection_id;
    if (row.analysis_available && !detail)
      a.append(anchor("View analysis", detailUrl(id)));
    if (row.report_available)
      a.append(anchor("View report", reportUrl(row), true));
    if (row.pdf_available)
      a.append(
        anchor(
          "PDF",
          `${url(id)}/report${row.image_count > 1 ? "/batch" : ""}/pdf`,
        ),
      );
    if (row.analysis_available && !row.report_available)
      a.append(
        generationButton(
          row,
          row.report_state === "Incomplete"
            ? "Retry report"
            : "Generate report",
        ),
      );
    else if (row.report_available && !row.pdf_available)
      a.append(generationButton(row, "Prepare PDF"));
    if (!row.analysis_available)
      a.append(el("span", "h-subtle", "Details unavailable"));
    return a;
  }
  let records = [],
    page = 1;
  const pageSize = 15;
  const params = new URLSearchParams(location.search);
  const initialBuilding = /^\d+$/.test(params.get("building_id") || "")
    ? params.get("building_id")
    : "";
  const initialZone = /^\d+$/.test(params.get("zone_id") || "")
    ? params.get("zone_id")
    : "";
  let initialFilterPending = Boolean(initialBuilding || initialZone);
  function selectInitial(select, value, label) {
    if (!value) return;
    if (![...select.options].some((o) => o.value === value))
      select.add(new Option(label + " #" + value, value));
    select.value = value;
  }
  function options(select, entries, initial) {
    const prev = select.value;
    select.replaceChildren(new Option(initial, ""));
    for (const [id, name] of entries) select.append(new Option(name, id));
    if (prev && ![...select.options].some((o) => o.value === prev))
      select.add(
        new Option(
          (select.id === "building" ? "Building" : "Zone") + " #" + prev,
          prev,
        ),
      );
    if ([...select.options].some((o) => o.value === prev)) select.value = prev;
  }
  function fillZones() {
    const building = get("building").value;
    const zones = new Map();
    for (const r of records)
      if (
        r.zone_id != null &&
        (!building || String(r.building_id) === building)
      )
        zones.set(
          String(r.zone_id),
          `${r.zone_name}${r.floor_number != null ? " · Floor " + r.floor_number : ""}`,
        );
    options(
      get("zone"),
      [...zones].sort((a, b) => a[1].localeCompare(b[1])),
      "All zones",
    );
  }
  function rowElement(r) {
    const tr = el("tr");
    const td = () => {
      const t = el("td");
      tr.append(t);
      return t;
    };
    let t = td();
    t.append(
      el("strong", "", `RASD-INS-${r.inspection_id}`),
      el("small", "", r.inspection_status || "Unknown"),
      el(
        "small",
        "",
        `${r.image_count} image${r.image_count === 1 ? "" : "s"}`,
      ),
    );
    t = td();
    t.append(
      el("strong", "", r.building_name || "Not available"),
      el(
        "small",
        "",
        `${r.zone_name || "Not available"}${r.floor_number != null ? " · Floor " + r.floor_number : ""}`,
      ),
    );
    td().textContent = fmtDate(r.inspection_date);
    td().append(statusBadge(r.safety_status));
    t = td();
    t.append(el("span", "h-status", r.report_state));
    if (r.report_id != null)
      t.append(el("small", "", `RASD-RPT-${r.report_id}`));
    td().append(actions(r));
    return tr;
  }
  function render() {
    const search = get("search").value.trim().toLowerCase(),
      building = get("building").value,
      zone = get("zone").value,
      status = get("status").value,
      from = get("from").value,
      to = get("to").value;
    const invalid = from && to && from > to;
    const filtered = invalid
      ? []
      : records.filter((r) => {
          const key = dateKey(r.inspection_date);
          return (
            (!search ||
              [
                `RASD-INS-${r.inspection_id}`,
                r.building_name,
                r.zone_name,
                r.safety_status,
                r.report_id != null ? `RASD-RPT-${r.report_id}` : "",
              ]
                .join(" ")
                .toLowerCase()
                .includes(search)) &&
            (!building || String(r.building_id) === building) &&
            (!zone || String(r.zone_id) === zone) &&
            (!status || r.safety_status === status) &&
            (!from || (key && key >= from)) &&
            (!to || (key && key <= to))
          );
        });
    const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
    page = Math.min(page, pages);
    const start = (page - 1) * pageSize;
    const body = get("records");
    body.replaceChildren(
      ...filtered.slice(start, start + pageSize).map(rowElement),
    );
    if (!filtered.length) {
      const tr = el("tr"),
        td = el(
          "td",
          "h-subtle",
          invalid
            ? "From date must not be later than To date."
            : records.length
              ? "No inspections match these filters."
              : "No saved inspections yet.",
        );
      td.colSpan = 6;
      tr.append(td);
      body.append(tr);
    }
    get("filterNote").textContent = invalid
      ? "Check date range."
      : `${filtered.length} matching inspection${filtered.length === 1 ? "" : "s"}`;
    get("pageText").textContent = filtered.length
      ? `Showing ${start + 1}–${Math.min(start + pageSize, filtered.length)} of ${filtered.length}`
      : "0 records";
    get("prev").disabled = page <= 1;
    get("next").disabled = page >= pages;
  }
  async function loadList() {
    get("refresh").disabled = true;
    notice("Loading inspection history…");
    try {
      const data = await request("/api/inspections");
      if (!Array.isArray(data.inspections))
        throw new Error("Incomplete inspection history.");
      records = data.inspections;
      get("mTotal").textContent = records.length;
      get("mBlocked").textContent = records.filter(
        (r) => r.safety_status === "Potentially Blocked",
      ).length;
      get("mReview").textContent = records.filter(
        (r) => r.safety_status === "Requires Review",
      ).length;
      get("mReports").textContent = records.filter(
        (r) => r.report_available,
      ).length;
      options(
        get("building"),
        [
          ...new Map(
            records.map((r) => [String(r.building_id), r.building_name]),
          ).entries(),
        ].sort((a, b) => a[1].localeCompare(b[1])),
        "All buildings",
      );
      if (initialFilterPending)
        selectInitial(get("building"), initialBuilding, "Building");
      fillZones();
      if (initialFilterPending) {
        selectInitial(get("zone"), initialZone, "Zone");
        initialFilterPending = false;
      }
      page = 1;
      render();
      get("historyList").hidden = false;
      notice("");
    } catch (err) {
      notice(err.message, true);
      get("historyList").hidden = false;
    } finally {
      get("refresh").disabled = false;
    }
  }
  function finding(obj, i) {
    const article = el("article", "h-finding");
    article.append(
      el(
        "h3",
        "",
        `${String(i + 1).padStart(2, "0")} ${String(obj.detected_class || "Object").replace(/_/g, " ")}`,
      ),
      statusBadge(obj.status),
      el("p", "", obj.status_reason || "No assessment reason recorded."),
    );
    if (Number.isFinite(obj.confidence_score))
      article.append(
        el(
          "p",
          "h-subtle",
          `Detection confidence: ${(100 * obj.confidence_score).toFixed(2)}%`,
        ),
      );
    const obstacles = [
      ...new Set(
        list(obj.significant_obstacles)
          .map((o) => o.obstacle_class)
          .filter(Boolean),
      ),
    ];
    if (obstacles.length)
      article.append(
        el("p", "", "Candidate obstacles: " + obstacles.join(", ")),
      );
    return article;
  }
  let cleanupViewer = null,
    switching = false;
  async function showImage(data, index) {
    if (switching) return;
    switching = true;
    const choices = get("historyImageChoices");
    const buttons = [...choices.querySelectorAll("button")];
    buttons.forEach((b, i) => {
      b.disabled = true;
      b.setAttribute("aria-pressed", String(i === index));
    });
    try {
      if (cleanupViewer) {
        cleanupViewer();
        cleanupViewer = null;
      }
      const item = data.images[index],
        analysis = item.analysis_results;
      get("selectedImageStatus").textContent =
        `Image ${index + 1} of ${data.images.length} · ${analysis.overall_status}`;
      const objects = list(analysis.safety_analysis);
      get("historyFindings").replaceChildren(...objects.map(finding));
      if (!objects.length)
        get("historyFindings").append(
          el(
            "p",
            "h-subtle",
            "No safety objects were detected in this image. This does not establish safety.",
          ),
        );
      const alerts = list(analysis.review_alerts);
      get("historyAlerts").replaceChildren(
        ...alerts.map((a) => {
          const d = el("div", "h-notice");
          d.append(
            el("strong", "", a.alert_type || "Review alert"),
            el("p", "", a.reason || "Manual verification required."),
          );
          return d;
        }),
      );
      if (!alerts.length)
        get("historyAlerts").append(
          el(
            "p",
            "h-subtle",
            "No automated review alerts recorded for this image.",
          ),
        );
      const img = get("historyImage");
      img.hidden = false;
      img.src = item.annotated_image_url;
      get("imageNote").textContent = "";
      try {
        await img.decode();
      } catch {
        img.hidden = true;
        get("imageNote").textContent = "Annotated image unavailable.";
      }
      if (item.original_image_available && window.RASDInspectionViewer) {
        try {
          cleanupViewer = await window.RASDInspectionViewer.mount({
            inspectionId: data.inspection.inspection_id,
            originalImageUrl: item.original_image_url,
            analysis,
            objects,
            frameId: "historyImageBox",
            rowSelector: "#historyFindings .h-finding",
          });
          if (cleanupViewer)
            get("imageNote").textContent =
              "Original image with saved detection overlays.";
        } catch {
          get("imageNote").textContent =
            "Interactive view unavailable. Showing saved annotated evidence.";
        }
      }
    } finally {
      switching = false;
      buttons.forEach((b) => (b.disabled = false));
    }
  }
  async function loadDetail(id) {
    notice("Retrieving saved analysis…");
    try {
      const data = await request(`${url(id)}/history-detail`);
      const inspection = data.inspection,
        summary = data.inspection_summary;
      if (!Array.isArray(data.images) || !data.images.length || !data.history)
        throw new Error("Incomplete saved analysis.");
      get("detailTitle").textContent = `RASD-INS-${inspection.inspection_id}`;
      get("detailStatus").replaceChildren(statusBadge(data.overall_status));
      get("detailActions").replaceChildren(actions(data.history, true));
      for (const [name, value] of [
        ["Building", inspection.building_name],
        [
          "Zone",
          `${inspection.zone_name || "Not available"}${inspection.floor_number != null ? " · Floor " + inspection.floor_number : ""}`,
        ],
        ["Inspected at", fmtDate(inspection.inspection_date)],
        ["Building type", inspection.building_type],
        ["Location", inspection.building_address],
        ["Inspector", inspection.inspector_name],
      ]) {
        const d = el("div");
        d.append(
          el("span", "", name),
          el("strong", "", value || "Not available"),
        );
        get("detailMeta").append(d);
      }
      for (const [label, key] of [
        ["Safety objects", "total_safety_objects"],
        ["Candidate obstacles", "total_obstacles"],
        ["Potentially blocked", "potentially_blocked"],
        ["Objects to review", "requires_review"],
        ["No obstruction", "no_obstruction_detected"],
        ["Review alerts", "total_review_alerts"],
      ]) {
        const d = el("div", "h-metric");
        d.append(el("span", "", label), el("strong", "", summary[key] ?? "—"));
        get("detailMetrics").append(d);
      }
      const choices = get("historyImageChoices");
      choices.hidden = data.images.length < 2;
      get("observationNote").hidden = data.images.length < 2;
      choices.replaceChildren(
        ...data.images.map((item, i) =>
          button(`Image ${i + 1}`, () => showImage(data, i)),
        ),
      );
      get("historyDetail").hidden = false;
      notice("");
      await showImage(data, 0);
    } catch (err) {
      notice(err.message, true);
      get("historyNotice").after(anchor("‹ All inspections", "history.html"));
    }
  }
  const id = new URLSearchParams(location.search).get("inspection_id");
  if (id !== null) {
    if (!/^\d+$/.test(id) || Number(id) < 1) {
      notice("Invalid inspection reference.", true);
      get("historyNotice").after(anchor("‹ All inspections", "history.html"));
    } else loadDetail(id);
    return;
  }
  get("refresh").addEventListener("click", loadList);
  get("building").addEventListener("change", () => {
    get("zone").value = "";
    fillZones();
    page = 1;
    render();
  });
  for (const key of ["search", "zone", "status", "from", "to"])
    get(key).addEventListener(key === "search" ? "input" : "change", () => {
      page = 1;
      render();
    });
  get("clear").addEventListener("click", () => {
    for (const key of ["search", "building", "zone", "status", "from", "to"])
      get(key).value = "";
    fillZones();
    page = 1;
    render();
  });
  get("prev").addEventListener("click", () => {
    page--;
    render();
  });
  get("next").addEventListener("click", () => {
    page++;
    render();
  });
  loadList();
})();
