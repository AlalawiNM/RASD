/* RASD — facility management and saved inspection summaries. */
(() => {
  "use strict";
  const get = (id) => document.getElementById(id);
  const node = (tag, cls, value) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value !== undefined) n.textContent = String(value);
    return n;
  };
  const same = (a, b) => a != null && b != null && String(a) === String(b);
  const statuses = {
    "Potentially Blocked": "blocked",
    "Requires Review": "review",
    "No Obstruction Detected": "clear",
  };
  const write = (id, v) => {
    get(id).textContent = String(v ?? "—");
  };
  const historyLink = (b, z) =>
    "history.html?" +
    new URLSearchParams({
      building_id: String(b),
      ...(z != null ? { zone_id: String(z) } : {}),
    });
  const link = (label, url) => {
    const a = node("a", "f-link", label);
    a.href = url;
    return a;
  };
  let buildings = [],
    records = null,
    selected = null,
    zoneToken = 0,
    loading = false,
    saving = false,
    zonesReady = false,
    modalFocus = null;
  function notice(message = "", error = false) {
    const n = get("facilityNotice");
    n.hidden = !message;
    n.textContent = message;
    n.classList.toggle("error", error);
  }
  async function request(url, options = {}) {
    const r = await fetch(url, { cache: "no-store", ...options });
    let data;
    try {
      data = await r.json();
    } catch {
      throw new Error("Unexpected server response.");
    }
    if (!r.ok)
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : `Request failed (${r.status}).`,
      );
    return data;
  }
  const subset = (id) =>
    records === null ? null : records.filter((r) => same(r.building_id, id));
  function date(v) {
    if (!v) return "Not available";
    const d = new Date(v);
    if (Number.isNaN(d.valueOf())) return String(v);
    return new Intl.DateTimeFormat("en-GB", {
      dateStyle: "medium",
      timeStyle: "short",
      ...(/Z$|[+-]\d\d:\d\d$/.test(v) ? { timeZone: "Asia/Riyadh" } : {}),
    }).format(d);
  }
  function renderList() {
    const q = get("buildingSearch").value.trim().toLowerCase();
    const list = get("buildingList");
    list.replaceChildren();
    const matched = buildings.filter((b) =>
      [b.building_name, b.building_type, b.building_address]
        .join(" ")
        .toLowerCase()
        .includes(q),
    );
    for (const b of matched) {
      const btn = node("button", "f-building");
      btn.type = "button";
      btn.setAttribute("aria-pressed", String(same(b.building_id, selected)));
      const data = subset(b.building_id);
      btn.append(
        node("strong", "", b.building_name),
        node(
          "small",
          "",
          [b.building_type, b.building_address].filter(Boolean).join(" · "),
        ),
        node(
          "small",
          "",
          `${b.zone_count ?? "—"} zones · ${data === null ? "Inspection count unavailable" : data.length + " saved inspections"}`,
        ),
      );
      btn.addEventListener("click", () => {
        if (!loading && !saving) select(b.building_id);
      });
      list.append(btn);
    }
    if (!matched.length)
      list.append(
        node(
          "p",
          "f-sub",
          buildings.length
            ? "No buildings match your search."
            : "No buildings registered.",
        ),
      );
  }
  function renderRecent(data) {
    const host = get("recentBuildingInspections");
    host.replaceChildren();
    if (data === null) {
      host.append(node("p", "f-sub", "Inspection history unavailable."));
      return;
    }
    if (!data.length) {
      host.append(
        node("p", "f-sub", "No saved inspections for this building."),
      );
      return;
    }
    for (const r of data.slice(0, 5)) {
      const row = node("div", "f-recent-row"),
        left = node("div"),
        right = node("div", "f-actions");
      left.append(
        node("strong", "", `RASD-INS-${r.inspection_id}`),
        node(
          "p",
          "f-sub",
          `${r.zone_name || "Zone unavailable"} · ${date(r.inspection_date)}`,
        ),
        node(
          "p",
          `f-status ${statuses[r.safety_status] || ""}`,
          r.safety_status || "Not assessed",
        ),
      );
      if (r.analysis_available)
        right.append(
          link(
            "View analysis",
            `history.html?inspection_id=${encodeURIComponent(r.inspection_id)}`,
          ),
        );
      if (r.report_available)
        right.append(
          link(
            "View report",
            `report.html?inspection_id=${encodeURIComponent(r.inspection_id)}`,
          ),
        );
      if (!r.analysis_available && !r.report_available)
        right.append(node("span", "f-sub", "Details unavailable"));
      row.append(left, right);
      host.append(row);
    }
  }
  function renderStats(b) {
    const data = subset(b.building_id);
    write("buildingInspectionCount", data?.length);
    write(
      "buildingLastInspection",
      data === null
        ? "—"
        : data.length
          ? date(data[0].inspection_date)
          : "No inspections",
    );
    for (const [id, s] of [
      ["buildingBlocked", "Potentially Blocked"],
      ["buildingReview", "Requires Review"],
      ["buildingClear", "No Obstruction Detected"],
    ])
      write(
        id,
        data === null ? "—" : data.filter((r) => r.safety_status === s).length,
      );
    write(
      "assessmentNote",
      data === null
        ? "Inspection statistics unavailable. Registration data can still be viewed."
        : ((n) => (n ? `${n} not assessed` : ""))(
            data.filter((r) => !statuses[r.safety_status]).length,
          ),
    );
    renderRecent(data);
  }
  function renderZones(zones, id) {
    const host = get("zonesList");
    host.replaceChildren();
    const data = subset(id);
    for (const z of zones) {
      const row = node("div", "f-zone"),
        info = node("div");
      info.append(
        node("strong", "", z.zone_name),
        node(
          "p",
          "",
          `${z.floor_number == null ? "Floor not specified" : "Floor " + z.floor_number} · Zone ${z.zone_id}`,
        ),
      );
      const matches = data?.filter((r) => same(r.zone_id, z.zone_id));
      info.append(
        node(
          "p",
          "",
          matches === undefined
            ? "Inspection count unavailable"
            : `${matches.length} saved inspection${matches.length === 1 ? "" : "s"}`,
        ),
      );
      row.append(info, link("Zone history", historyLink(id, z.zone_id)));
      host.append(row);
    }
    if (!zones.length)
      host.append(node("p", "f-sub", "No inspection zones registered."));
  }
  async function select(id) {
    const b = buildings.find((x) => same(x.building_id, id));
    if (!b) return;
    selected = b.building_id;
    const token = ++zoneToken;
    zonesReady = false;
    get("addZoneBtn").disabled = true;
    get("facilityDetail").hidden = false;
    get("noSelection").hidden = true;
    get("registeredStatus").hidden = false;
    write("selectedBuildingName", b.building_name);
    write("selectedBuildingSubtitle", "");
    write("buildingType", b.building_type);
    write("buildingLocation", b.building_address);
    write("buildingZoneCount", b.zone_count);
    get("buildingHistory").href = historyLink(b.building_id);
    renderList();
    renderStats(b);
    get("zonesList").textContent = "Loading zones…";
    try {
      const data = await request(
        `/api/buildings/${encodeURIComponent(id)}/zones`,
      );
      if (token !== zoneToken) return;
      if (!Array.isArray(data)) throw new Error("Invalid zone list.");
      write("buildingZoneCount", data.length);
      renderZones(data, id);
      zonesReady = true;
    } catch (e) {
      if (token === zoneToken)
        get("zonesList").textContent = "Unable to load zones: " + e.message;
    } finally {
      if (token === zoneToken)
        get("addZoneBtn").disabled = loading || saving || !zonesReady;
    }
  }
  async function load(preferred = selected, success = "") {
    if (loading) return;
    loading = true;
    get("refreshFacilities").disabled = true;
    get("addBuildingBtn").disabled = true;
    get("addZoneBtn").disabled = true;
    notice("Loading registered facilities…");
    try {
      const [b, h] = await Promise.allSettled([
        request("/api/buildings"),
        request("/api/inspections"),
      ]);
      if (b.status !== "fulfilled" || !Array.isArray(b.value))
        throw new Error(b.reason?.message || "Unable to load buildings.");
      buildings = b.value;
      records =
        h.status === "fulfilled" && Array.isArray(h.value.inspections)
          ? h.value.inspections
          : null;
      write("allBuildings", buildings.length);
      write(
        "allZones",
        buildings.reduce((sum, b) => sum + Number(b.zone_count || 0), 0),
      );
      write(
        "allTypes",
        new Set(buildings.map((b) => b.building_type).filter(Boolean)).size,
      );
      const chosen =
        buildings.find((b) => same(b.building_id, preferred)) || buildings[0];
      if (chosen) await select(chosen.building_id);
      else {
        selected = null;
        zonesReady = false;
        ++zoneToken;
        get("facilityDetail").hidden = true;
        get("noSelection").hidden = false;
        get("registeredStatus").hidden = true;
        write("selectedBuildingName", "Select a building");
        write("selectedBuildingSubtitle", "");
        renderList();
      }
      notice(
        [
          success,
          records === null
            ? "Inspection history unavailable. Refresh to retry."
            : "",
        ]
          .filter(Boolean)
          .join("\n"),
        records === null,
      );
    } catch (e) {
      buildings = [];
      records = null;
      selected = null;
      zonesReady = false;
      ++zoneToken;
      for (const id of ["allBuildings", "allZones", "allTypes"]) write(id, "—");
      get("facilityDetail").hidden = true;
      get("registeredStatus").hidden = true;
      get("noSelection").hidden = false;
      get("buildingList").replaceChildren(
        node("p", "f-sub", "Facility data unavailable."),
      );
      write("selectedBuildingName", "Facilities unavailable");
      write("selectedBuildingSubtitle", "");
      notice([success, e.message].filter(Boolean).join("\n"), true);
    } finally {
      loading = false;
      get("refreshFacilities").disabled = false;
      get("addBuildingBtn").disabled = false;
      get("addZoneBtn").disabled = !zonesReady || selected === null || saving;
    }
  }
  function formError(kind, msg = "") {
    const n = get(kind + "FormError");
    n.textContent = msg;
    n.hidden = !msg;
  }
  function open(kind) {
    if (loading || saving) return;
    modalFocus = document.activeElement;
    formError(kind);
    get(kind + "FormOverlay").hidden = false;
    get(kind + "Form")
      .querySelector("input,select")
      ?.focus();
  }
  function close(kind, force = false) {
    if (saving && !force) return;
    get(kind + "FormOverlay").hidden = true;
    formError(kind);
    modalFocus?.focus();
  }
  get("addBuildingBtn").addEventListener("click", () => open("building"));
  get("addZoneBtn").addEventListener("click", () => {
    if (selected != null && zonesReady) open("zone");
  });
  for (const kind of ["building", "zone"]) {
    const cap = kind[0].toUpperCase() + kind.slice(1);
    get("close" + cap + "Form").addEventListener("click", () => close(kind));
    get("cancel" + cap + "Form").addEventListener("click", () => close(kind));
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape")
      for (const k of ["building", "zone"])
        if (!get(k + "FormOverlay").hidden) close(k);
  });
  async function save(kind, evt) {
    evt.preventDefault();
    if (saving || loading) return;
    const form = get(kind + "Form"),
      btn = form.querySelector("[type=submit]");
    let payload,
      path,
      preferred = selected;
    if (kind === "building") {
      payload = {
        building_name: get("newBuildingName").value.trim(),
        building_type: get("newBuildingType").value,
        building_address: get("newBuildingLocation").value.trim(),
      };
      path = "/api/buildings";
      if (
        !payload.building_name ||
        !payload.building_address ||
        !payload.building_type
      ) {
        formError(kind, "Complete all fields.");
        return;
      }
    } else {
      const raw = get("newZoneFloor").value.trim();
      payload = {
        zone_name: get("newZoneName").value.trim(),
        floor_number: Number(raw),
      };
      if (selected == null || !zonesReady) return;
      if (
        !payload.zone_name ||
        !raw ||
        !Number.isSafeInteger(payload.floor_number) ||
        payload.floor_number < -2147483648 ||
        payload.floor_number > 2147483647
      ) {
        formError(kind, "Enter a zone name and a valid integer floor.");
        return;
      }
      path = `/api/buildings/${encodeURIComponent(selected)}/zones`;
    }
    saving = true;
    btn.disabled = true;
    get("addBuildingBtn").disabled = true;
    get("addZoneBtn").disabled = true;
    formError(kind);
    let saved = false;
    try {
      const result = await request(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      saved = true;
      if (kind === "building") {
        preferred = result.building_id;
        get("buildingSearch").value = "";
      }
      form.reset();
      close(kind, true);
      await load(
        preferred,
        kind === "building"
          ? "Building registered successfully."
          : "Zone registered successfully.",
      );
    } catch (e) {
      formError(kind, e.message);
    } finally {
      saving = false;
      btn.disabled = false;
      get("addBuildingBtn").disabled = loading;
      get("addZoneBtn").disabled = loading || !zonesReady || selected === null;
      if (saved)
        get(kind === "building" ? "addBuildingBtn" : "addZoneBtn").focus();
    }
  }
  get("buildingForm").addEventListener("submit", (e) => save("building", e));
  get("zoneForm").addEventListener("submit", (e) => save("zone", e));
  get("buildingSearch").addEventListener("input", renderList);
  get("refreshFacilities").addEventListener("click", () => load());
  load();
})();
