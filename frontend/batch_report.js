/* RASD combined report: render saved image-linked evidence, never rerun AI. */
document.addEventListener("DOMContentLoaded", async () => {
  const $ = (id) => document.getElementById(id);
  const id = new URLSearchParams(location.search).get("inspection_id");
  if (id && $("backLink"))
    $("backLink").href = `history.html?inspection_id=${encodeURIComponent(id)}`;
  const status = $("batchStatus"),
    download = $("batchDownload"),
    print = $("batchPrint");
  const el = (tag, value, cls) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (value != null) node.textContent = value;
    return node;
  };
  const field = (label, value) => {
    const node = el("div", null, "rr-field");
    node.append(el("h4", label), el("p", value ?? "Not available"));
    return node;
  };
  const state = (value) =>
    value === "Potentially Blocked"
      ? "blocked"
      : value === "Requires Review"
        ? "review"
        : "clear";
  if (!id || !/^\d+$/.test(id)) {
    status.textContent = "Invalid inspection reference.";
    return;
  }
  const endpoint = `/api/inspections/${encodeURIComponent(id)}/report/batch`;
  try {
    const response = await fetch(endpoint, { cache: "no-store" });
    const report = await response.json();
    if (!response.ok)
      throw new Error(report.detail || "Unable to load report.");
    const { source_data: source, inspection: meta, content } = report;
    if (report.report_type !== "batch-v1" || String(meta.inspection_id) !== id)
      throw new Error("Invalid report reference.");
    $("batchReference").textContent =
      `RASD-INS-${id} | ${source.image_count} images`;
    [
      ["Building", meta.building_name],
      ["Zone", meta.zone],
      ["Floor", meta.floor],
      ["Inspected at", meta.inspection_date],
      ["Building type", meta.building_type],
      ["Inspector", meta.inspector_name],
    ].forEach(([label, value]) => $("batchMeta").append(field(label, value)));
    $("batchOverall").textContent = source.overall_status;
    $("batchOverall").dataset.state = state(source.overall_status);
    $("batchSummaryText").textContent = content.executive_summary;
    Object.entries({
      total_safety_objects: "Safety-object observations",
      total_obstacles: "Candidate obstacles",
      potentially_blocked: "Potential obstruction observations",
      requires_review: "Objects to review",
      no_obstruction_detected: "No obstruction detected",
      total_review_alerts: "Review alerts",
    }).forEach(([key, label]) => {
      const metric = el("div", null, "rr-metric");
      metric.append(
        el("strong", source.inspection_summary[key]),
        el("span", label),
      );
      $("batchMetrics").append(metric);
    });
    for (const item of source.images) {
      const a = item.analysis_results,
        section = el("section", null, "rr-section");
      section.append(
        el(
          "h2",
          `Image ${String(item.image_number).padStart(2, "0")} — Visual Evidence`,
        ),
      );
      const imageStatus = el("p", a.overall_status, "rr-finding-status");
      imageStatus.dataset.state = state(a.overall_status);
      section.append(imageStatus);
      const image = el("img", null, "batch-evidence");
      const name = item.stored_filename;
      if (!/^[0-9a-f]{32}\.(jpg|png)$/.test(name))
        throw new Error("Invalid saved image reference.");
      image.src = `/inspection-images/${name.replace(/\.(jpg|png)$/, "")}_inspection.jpg`;
      image.alt = `Annotated inspection image ${item.image_number}`;
      image.loading = "lazy";
      image.addEventListener("error", () =>
        image.replaceWith(
          el("p", "Saved annotated image unavailable.", "rr-empty"),
        ),
      );
      section.append(
        image,
        el(
          "p",
          `CV release: ${a.model_provenance?.release_id?.slice(0, 16) || "not recorded (legacy)"} | Contract: ${a.contract_version || "not recorded"}`,
          "rr-image-caption",
        ),
      );
      const findings = content.findings.filter(
        (f) => f.image_id === item.image_id,
      );
      if (!findings.length)
        section.append(
          el(
            "p",
            "No supported safety objects detected. Non-detection is not evidence of absence.",
            "rr-empty",
          ),
        );
      for (const f of findings) {
        const entry = el("article", null, "rr-finding");
        entry.append(el("h3", `${f.finding_id} — ${f.title}`));
        const findingStatus = el(
          "p",
          `${f.evidence.status} · ${f.confidence_note}`,
          "rr-finding-status",
        );
        findingStatus.dataset.state = state(f.evidence.status);
        entry.append(findingStatus);
        const fields = el("div", null, "rr-finding-fields");
        const candidates = [
          ...new Set(
            (f.evidence.significant_obstacles || [])
              .map((o) => o.obstacle_class)
              .filter(Boolean),
          ),
        ];
        fields.append(
          field(
            "Observation",
            f.observed_result +
              (candidates.length
                ? ` Associated candidate obstacles: ${candidates.join(", ")}.`
                : ""),
          ),
          field("Assessment", f.interpretation),
          field("Verification", f.recommendation),
        );
        entry.append(fields);
        section.append(entry);
      }
      for (const alert of content.alerts.filter(
        (a) => a.image_id === item.image_id,
      )) {
        const entry = el("div", null, "rr-alert");
        entry.append(
          el("h3", `${alert.alert_id} — ${alert.evidence.alert_type}`),
          el("p", alert.evidence.reason),
          el("p", `Verification: ${alert.recommendation}`),
        );
        section.append(entry);
      }
      $("batchEvidence").append(section);
    }
    $("batchReview").textContent = content.inspector_review_required
      ? "Inspector Verification Required"
      : "No Automatic Review Flag";
    content.alerts_and_limitations.forEach((line) =>
      $("batchLimitations").append(el("li", line)),
    );
    $("batchConclusion").textContent = content.conclusion;
    $("batchModel").textContent =
      `Generated: ${report.generated_at} | Report model: ${report.model}`;
    $("batchDocument").hidden = false;
    status.textContent = "Report ready";
    download.disabled = false;
    print.disabled = false;
  } catch (error) {
    status.textContent = error.message;
  }
  print.addEventListener("click", () => window.print());
  download.addEventListener("click", async () => {
    download.disabled = true;
    status.textContent = "Preparing PDF…";
    try {
      const response = await fetch(endpoint + "/pdf", { cache: "no-store" });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || "Unable to download PDF.");
      }
      if (
        !(response.headers.get("content-type") || "").includes(
          "application/pdf",
        )
      )
        throw new Error("Unexpected PDF response.");
      const url = URL.createObjectURL(await response.blob());
      const link = el("a");
      link.href = url;
      link.download = `inspection_${id}_report.pdf`;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      status.textContent = "Report ready";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      download.disabled = false;
    }
  });
});
