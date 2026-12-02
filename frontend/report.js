/* RASD - unified inspection report. All displayed evidence comes from the saved report. */
document.addEventListener("DOMContentLoaded", async () => {
  const get = (id) => document.getElementById(id);
  const inspectionId = new URLSearchParams(window.location.search).get(
    "inspection_id",
  );
  if (inspectionId && get("backLink"))
    get("backLink").href =
      `history.html?inspection_id=${encodeURIComponent(inspectionId)}`;
  const printButton = get("printReportBtn");
  const downloadButton = get("downloadReportBtn");
  if (!inspectionId) return;

  const setText = (id, value) => {
    get(id).textContent = value ?? "Not available";
  };
  const list = (value) => (Array.isArray(value) ? value : []);
  const text = (value) => (typeof value === "string" ? value.trim() : "");
  const key = (value) =>
    text(value)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  const element = (tag, className, value) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (value !== undefined) node.textContent = value;
    return node;
  };
  function formatDate(value) {
    if (!value) return "Not available";
    const date = new Date(value);
    return Number.isNaN(date.getTime())
      ? String(value)
      : date.toLocaleString("en-GB");
  }
  function state(status) {
    if (status === "Potentially Blocked") return "blocked";
    if (status === "Requires Review") return "review";
    if (status === "No Obstruction Detected") return "clear";
    return "unknown";
  }
  function confidence(obj) {
    const n = obj.confidence_score;
    return typeof n === "number" && Number.isFinite(n) && n >= 0 && n <= 1
      ? (n * 100).toFixed(2) + "%"
      : null;
  }
  function displayName(obj) {
    return (
      text(obj.detected_class).replace(/_/g, " ") || "Unspecified object"
    ).replace(/\b\w/g, (letter) => letter.toUpperCase());
  }
  function observation(obj) {
    const reason =
      text(obj.status_reason) || "No assessment reason was recorded.";
    const names = [
      ...new Set(
        list(obj.significant_obstacles)
          .map((item) => text(item?.obstacle_class).replace(/_/g, " "))
          .filter(Boolean),
      ),
    ];
    return names.length
      ? `${reason} Candidate obstacles: ${names.join(", ")}.`
      : reason;
  }
  function fallbackAssessment(obj) {
    if (obj.status === "Potentially Blocked")
      return "Possible access restriction; physical clearance remains unverified.";
    if (obj.status === "Requires Review")
      return "The reported condition requires physical verification.";
    if (obj.status === "No Obstruction Detected")
      return "No qualifying obstruction was identified in this image; actual conditions remain unverified.";
    return "The supplied evidence does not establish a physical safety condition.";
  }
  function fallbackAction(obj) {
    if (obj.status === "Potentially Blocked")
      return "Verify physical accessibility and clearance. Remove or relocate obstacles only if obstruction is confirmed.";
    if (
      key(obj.detected_class) === "exit sign" &&
      obj.status === "Requires Review"
    )
      return "Verify exit sign visibility and line of sight on site.";
    return "Verify the reported condition on site before making a safety decision.";
  }
  /* No stable shared detection ID exists in the current contract. Match only an
       unambiguous class + confidence + status; never rely on list position alone.
       Repeated indistinguishable objects deliberately receive conservative guidance. */
  function pairFindings(objects, narratives) {
    function matches(obj, narrative) {
      const name = key(obj.detected_class);
      const title = key(narrative?.title);
      const score = confidence(obj);
      const note = text(narrative?.confidence_note);
      if (!name || !score || !(title === name || title.startsWith(name + " ")))
        return false;
      const percentages = [...note.matchAll(/(\d+(?:\.\d+)?)\s*%/g)];
      if (
        percentages.length !== 1 ||
        Number(percentages[0][1]).toFixed(2) + "%" !== score
      )
        return false;
      const observed = key(narrative?.observed_result);
      return (
        [
          "Potentially Blocked",
          "Requires Review",
          "No Obstruction Detected",
        ].includes(obj.status) &&
        ` ${observed} `.includes(` ${key(obj.status)} `)
      );
    }
    const candidates = objects.map((obj) =>
      narratives
        .map((n, i) => (matches(obj, n) ? i : -1))
        .filter((i) => i >= 0),
    );
    return candidates.map((indices) => {
      if (indices.length !== 1) return null;
      const i = indices[0];
      return candidates.filter((other) => other.includes(i)).length === 1
        ? narratives[i]
        : null;
    });
  }
  function field(label, value) {
    const wrapper = element("div", "rr-field");
    wrapper.append(element("h4", "", label), element("p", "", value));
    return wrapper;
  }
  function renderFinding(obj, narrative, index) {
    const article = element("article", "rr-finding");
    const header = element("div", "rr-finding-head");
    const identity = element("div", "rr-finding-identity");
    identity.append(
      element("span", "rr-number", String(index + 1).padStart(2, "0")),
    );
    const labels = element("div");
    const status = element(
      "p",
      "rr-finding-status",
      text(obj.status) || "Not available",
    );
    status.dataset.state = state(obj.status);
    labels.append(element("h3", "", displayName(obj)), status);
    identity.append(labels);
    const score = element("div", "rr-confidence");
    score.append(
      element("strong", "", confidence(obj) || "--"),
      element("span", "", "Detection confidence"),
    );
    header.append(identity, score);
    const fields = element("div", "rr-finding-fields");
    fields.append(
      field("Observation", observation(obj)),
      field(
        "Assessment",
        text(narrative?.interpretation) || fallbackAssessment(obj),
      ),
      field(
        "Recommended Action",
        text(narrative?.recommendation) || fallbackAction(obj),
      ),
    );
    article.append(header, fields);
    return article;
  }
  function alertAction(alert) {
    const type = key(alert.alert_type);
    if (type === "possible missing emergency exit")
      return "Verify emergency exit presence and accessibility on site.";
    if (type === "no safety objects detected")
      return "Obtain additional visual evidence or inspect the area on site.";
    return "Review the reported condition and verify it on site.";
  }
  function renderAlert(alert) {
    const article = element("article", "rr-alert");
    article.append(
      element("h3", "", text(alert.alert_type) || "Review alert"),
      element(
        "p",
        "",
        text(alert.reason) || "The reported condition requires review.",
      ),
      element("p", "", alertAction(alert)),
    );
    return article;
  }
  function showEmpty(container) {
    const empty = element("div", "rr-empty");
    empty.append(
      element("h3", "", "No object-level findings"),
      element(
        "p",
        "",
        "No safety objects were detected in the submitted image. Non-detection does not establish safety or physical absence.",
      ),
    );
    container.append(empty);
  }

  try {
    setText("reportNoticeTitle", "Loading Inspection Report");
    setText("reportNoticeText", "Retrieving saved inspection results.");
    const response = await fetch(
      `/api/inspections/${encodeURIComponent(inspectionId)}/report`,
    );
    const data = await response.json();
    if (!response.ok)
      throw new Error(
        typeof data.detail === "string" ? data.detail : "Unable to load report",
      );
    const { report, inspection, analysis_results: analysis } = data;
    const summary = analysis.inspection_summary;
    const content = data.generated_report?.content;
    const priority = {
      "Potentially Blocked": 0,
      "Requires Review": 1,
      "No Obstruction Detected": 2,
    };
    const objects = list(analysis.safety_analysis)
      .slice()
      .sort((a, b) => (priority[a.status] ?? 3) - (priority[b.status] ?? 3));
    const alerts = list(analysis.review_alerts);
    const narratives = list(content?.findings);
    const paired = pairFindings(objects, narratives);

    setText(
      "reportReference",
      report.report_id != null
        ? `RASD-RPT-${report.report_id}`
        : "Report reference unavailable",
    );
    setText("reportInspectionId", `RASD-INS-${inspection.inspection_id}`);
    setText("reportBuildingName", inspection.building_name);
    setText("reportBuildingType", inspection.building_type);
    setText("reportBuildingLocation", inspection.building_address);
    setText(
      "reportZoneName",
      `${inspection.zone_name ?? "Not available"} / Floor ${inspection.floor_number ?? "Not available"}`,
    );
    setText("reportInspectorName", inspection.inspector_name);
    setText("reportInspectionDate", formatDate(inspection.inspection_date));
    setText("reportTotalDetections", summary.total_safety_objects);
    setText("reportObstacleCount", summary.total_obstacles);
    setText("reportTotalHazards", summary.potentially_blocked);
    setText("reportReviewCount", summary.requires_review);
    setText("reportClearCount", summary.no_obstruction_detected);
    setText("reportAlertCount", summary.total_review_alerts);
    setText("reportDetectionStatus", analysis.overall_status);
    get("reportDetectionStatus").dataset.state = state(analysis.overall_status);
    if (objects.length === 0) {
      setText("reportEvidenceNote", "Insufficient Evidence");
      get("reportEvidenceNote").hidden = false;
    }
    setText(
      "reportExecutiveSummary",
      text(content?.executive_summary) ||
        (objects.length === 0
          ? "No safety objects were detected. Additional evidence or physical inspection is needed."
          : "Review the detected objects, reported conditions and verification actions below."),
    );
    setText(
      "reportFindingCount",
      `${objects.length} ${objects.length === 1 ? "finding" : "findings"}`,
    );
    const findingsContainer = get("reportFindingsContainer");
    findingsContainer.replaceChildren();
    if (!objects.length) showEmpty(findingsContainer);
    objects.forEach((obj, i) =>
      findingsContainer.append(renderFinding(obj, paired[i], i)),
    );
    if (objects.some((_, i) => !paired[i])) {
      findingsContainer.append(
        element(
          "p",
          "rr-image-caption",
          "Standard verification guidance is shown where an individual assessment could not be reliably linked to a detection.",
        ),
      );
    }
    if (alerts.length) {
      const container = get("reportAlertsContainer");
      container.replaceChildren(...alerts.map(renderAlert));
      get("reportAlertsSection").hidden = false;
    }
    const needsReview =
      analysis.requires_manual_review ||
      content?.inspector_review_required ||
      !objects.length ||
      alerts.length ||
      objects.some((obj) => obj.status !== "No Obstruction Detected");
    setText(
      "reportReviewTitle",
      needsReview
        ? "Inspector Verification Required"
        : "Inspector Verification",
    );
    const generatedAt =
      data.generated_report?.generated_at || report.report_date;
    const lineage = analysis.model_provenance;
    const release =
      typeof lineage?.release_id === "string" ? lineage.release_id : null;
    setText(
      "reportGeneratedAt",
      `Report generated: ${formatDate(generatedAt)} · Inspection record: ${inspection.inspection_status ?? "Not available"}`,
    );
    const versionNote = element(
      "p",
      "rr-image-caption",
      release
        ? `CV release: ${release.slice(0, 16)} · Contract ${analysis.contract_version ?? "Unknown"} · Spatial analysis ${analysis.analysis_version ?? "Unknown"}`
        : "CV release not recorded for this legacy inspection.",
    );
    if (release) versionNote.title = release;
    get("reportGeneratedAt").after(versionNote);

    // The report remains readable even if the image fails to load.
    const image = get("reportInspectionImage");
    if (data.annotated_image_url) {
      image.src = data.annotated_image_url;
      try {
        await image.decode();
        image.hidden = false;
        get("reportImagePlaceholder").hidden = true;
      } catch {
        get("reportImagePlaceholder").textContent =
          "Visual evidence could not be loaded.";
      }
    }
    get("reportDocument").hidden = false;
    window.RASDInspectionViewer?.mount({
      inspectionId,
      analysis,
      objects,
    }).catch((error) => {
      console.warn("Interactive viewer unavailable", error);
    });
    get("reportStatusNotice").hidden = true;
    setText("reportStatus", report.report_file ? "Ready" : "PDF not available");
    printButton.disabled = false;
    downloadButton.disabled = !content;
    printButton.addEventListener("click", () => window.print());
    downloadButton.addEventListener("click", async () => {
      downloadButton.disabled = true;
      const originalLabel = downloadButton.textContent;
      downloadButton.textContent = "Preparing PDF...";
      try {
        const response = await fetch(
          `/api/inspections/${encodeURIComponent(inspectionId)}/report/pdf?v=${Date.now()}`,
          { cache: "no-store" },
        );
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(
            typeof payload.detail === "string"
              ? payload.detail
              : "Unable to download PDF",
          );
        }
        if (!response.headers.get("content-type")?.includes("application/pdf"))
          throw new Error("Invalid PDF response");
        const blob = await response.blob();
        const objectUrl = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = objectUrl;
        link.download = `inspection_${inspectionId}_report.pdf`;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
        setText("reportStatus", "Ready");
      } catch (error) {
        alert(error.message || "Unable to download PDF");
      } finally {
        downloadButton.textContent = originalLabel;
        downloadButton.disabled = false;
      }
    });
  } catch (error) {
    get("reportDocument").hidden = true;
    get("reportStatusNotice").hidden = false;
    setText("reportNoticeTitle", "Unable to Load Report");
    setText("reportNoticeText", error.message || "Unable to load report");
    setText("reportStatus", "Unavailable");
    printButton.disabled = true;
    downloadButton.disabled = true;
    console.error(error);
  }
});
