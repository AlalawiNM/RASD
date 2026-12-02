/* RASD dashboard — read-only aggregation of existing Buildings and History APIs. */
(() => {
  "use strict";
  const get = (id) => document.getElementById(id);
  const el = (tag, cls, value) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value !== undefined) n.textContent = String(value);
    return n;
  };
  const categories = [
    { name: "Potentially Blocked", cls: "blocked", color: "#b65046" },
    { name: "Requires Review", cls: "review", color: "#c6933f" },
    { name: "No Obstruction Detected", cls: "clear", color: "#368575" },
    { name: "Not assessed", cls: "", color: "#a9b4ae" },
  ];
  const category = (status) =>
    categories.find((c) => c.name === status) || categories[3];
  const set = (id, value) => {
    get(id).textContent = String(value);
  };
  const status = (message, error = false) => {
    const n = get("dashNotice");
    n.hidden = !message;
    n.textContent = message || "";
    n.classList.toggle("error", error);
  };
  const count = (items, predicate) => items.filter(predicate).length;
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
  async function request(path) {
    const response = await fetch(path, { cache: "no-store" });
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
  function renderBuildings(buildings) {
    if (
      !Array.isArray(buildings) ||
      buildings.some(
        (b) =>
          !b ||
          b.zone_count == null ||
          !Number.isSafeInteger(Number(b.zone_count)) ||
          Number(b.zone_count) < 0,
      )
    )
      throw new Error("Invalid building records.");
    set("dashBuildings", buildings.length);
    set(
      "dashZones",
      buildings.reduce((sum, b) => sum + Number(b.zone_count), 0),
    );
  }
  function distribution(records) {
    const chart = get("dashChart"),
      legend = get("dashLegend");
    chart.replaceChildren();
    legend.replaceChildren();
    for (const c of categories) {
      const n = count(records, (r) => category(r.safety_status) === c);
      const pct = records.length ? (100 * n) / records.length : 0;
      if (!n && c.name === "Not assessed") continue;
      if (n) {
        const segment = el("div", "d-segment");
        segment.style.backgroundColor = c.color;
        segment.style.width = `${pct}%`;
        chart.append(segment);
      }
      const row = el("div", "d-status-row"),
        dot = el("span", "d-dot");
      dot.style.backgroundColor = c.color;
      dot.setAttribute("aria-hidden", "true");
      row.append(
        dot,
        el("span", "", c.name),
        el("span", "d-count", n),
        el("span", "d-pct", `${pct.toFixed(1)}%`),
      );
      legend.append(row);
    }
    set(
      "dashDistributionNote",
      records.length
        ? `${records.length} saved inspection${records.length === 1 ? "" : "s"}`
        : "No inspections have been saved yet.",
    );
  }
  function link(label, path) {
    const a = el("a", "d-link", label);
    a.href = path;
    return a;
  }
  function recent(records) {
    const body = get("dashRecent");
    body.replaceChildren();
    if (!records.length) {
      const tr = el("tr"),
        td = el(
          "td",
          "d-empty",
          "No saved inspections yet. Start a new image analysis.",
        );
      td.colSpan = 6;
      tr.append(td);
      body.append(tr);
      return;
    }
    const rows = records
      .slice()
      .sort(
        (a, b) =>
          String(b.inspection_date || "").localeCompare(
            String(a.inspection_date || ""),
          ) || Number(b.inspection_id) - Number(a.inspection_id),
      )
      .slice(0, 6);
    for (const r of rows) {
      const tr = el("tr");
      const cell = () => {
        const td = el("td");
        tr.append(td);
        return td;
      };
      const id = encodeURIComponent(r.inspection_id);
      cell().append(
        el("strong", "", `RASD-INS-${r.inspection_id}`),
        el("small", "", r.inspection_status || "Unknown"),
        el(
          "small",
          "",
          `${r.image_count} image${r.image_count === 1 ? "" : "s"}`,
        ),
      );
      cell().append(
        el("strong", "", r.building_name || "Not available"),
        el(
          "small",
          "",
          `${r.zone_name || "Not available"}${r.floor_number != null ? " · Floor " + r.floor_number : ""}`,
        ),
      );
      cell().textContent = fmtDate(r.inspection_date);
      const c = category(r.safety_status);
      cell().append(el("span", `d-status ${c.cls}`, c.name));
      const report = cell();
      report.append(el("span", "d-status", r.report_state || "Not available"));
      const actions = cell();
      if (r.analysis_available) {
        actions.append(
          link("View analysis", `history.html?inspection_id=${id}`),
        );
      }
      if (r.report_available) {
        const wrap = el("div");
        wrap.append(
          link(
            "View report",
            `${r.image_count > 1 ? "batch_report.html" : "report.html"}?inspection_id=${id}`,
          ),
        );
        actions.append(wrap);
      }
      if (!actions.childNodes.length)
        actions.append(el("small", "", "Details unavailable"));
      body.append(tr);
    }
  }
  function renderInspections(data) {
    if (
      !data ||
      !Array.isArray(data.inspections) ||
      data.inspections.some(
        (r) =>
          !r ||
          !Number.isSafeInteger(Number(r.inspection_id)) ||
          Number(r.inspection_id) < 1,
      )
    )
      throw new Error("Invalid inspection records.");
    const records = data.inspections;
    set("dashTotal", records.length);
    set(
      "dashReports",
      count(records, (r) => r.report_available === true),
    );
    set(
      "dashAnalyses",
      count(records, (r) => r.analysis_available === true),
    );
    set(
      "dashPending",
      count(
        records,
        (r) => r.analysis_available === true && r.report_available !== true,
      ),
    );
    set(
      "dashPDF",
      count(records, (r) => r.pdf_available === true),
    );
    set(
      "dashUnavailable",
      count(records, (r) => r.analysis_available !== true),
    );
    distribution(records);
    recent(records);
  }
  function clearBuildings() {
    set("dashBuildings", "—");
    set("dashZones", "—");
  }
  function clearInspections() {
    for (const id of [
      "dashTotal",
      "dashReports",
      "dashAnalyses",
      "dashPending",
      "dashPDF",
      "dashUnavailable",
    ])
      set(id, "—");
    get("dashChart").replaceChildren();
    get("dashLegend").replaceChildren();
    set("dashDistributionNote", "Inspection data unavailable.");
    const tr = el("tr"),
      td = el(
        "td",
        "d-empty",
        "Unable to load saved inspections. Use Refresh to try again.",
      );
    td.colSpan = 6;
    tr.append(td);
    get("dashRecent").replaceChildren(tr);
  }
  let busy = false;
  async function load() {
    if (busy) return;
    busy = true;
    get("dashRefresh").disabled = true;
    status("Loading dashboard…");
    set("dashSource", "Connecting…");
    set("dashUpdated", "Not updated yet");
    try {
      const [buildings, inspections] = await Promise.allSettled([
        request("/api/buildings").then(renderBuildings),
        request("/api/inspections").then(renderInspections),
      ]);
      const failed = [];
      if (buildings.status === "rejected") {
        clearBuildings();
        failed.push("Buildings and zones");
      }
      if (inspections.status === "rejected") {
        clearInspections();
        failed.push("Inspections and reports");
      }
      if (failed.length) {
        status(`Unable to load: ${failed.join("; ")}. Refresh to retry.`, true);
        set("dashSource", failed.length === 2 ? "Unavailable" : "Partial data");
      } else {
        status("");
        set("dashSource", "Live database data");
      }
      if (failed.length < 2)
        set(
          "dashUpdated",
          `Updated ${new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Riyadh", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date())} (UTC+03:00)`,
        );
    } finally {
      busy = false;
      get("dashRefresh").disabled = false;
    }
  }
  get("dashRefresh").addEventListener("click", load);
  load();
})();
