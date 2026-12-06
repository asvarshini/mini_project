
import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import {
  FiActivity, FiDownload, FiAlertCircle, FiAlertTriangle, FiBarChart2, FiCheckCircle,
  FiChevronRight, FiClock, FiDatabase, FiGitBranch, FiLayers, FiLifeBuoy,
  FiLoader, FiRefreshCw, FiSearch, FiSettings, FiShield, FiZap
} from "react-icons/fi";
import "./App.css";
import { jsPDF } from "jspdf";
import autoTable from "jspdf-autotable";
const DEFAULT_APPLICATION_ID = "rootiq-incident-demo";

const NAV_ITEMS = [
  { id: "Overview", label: "Overview", icon: FiLayers },
  { id: "Incidents", label: "Incidents", icon: FiAlertTriangle },
  { id: "Anomalies", label: "Anomalies", icon: FiActivity },
  { id: "Services", label: "Services", icon: FiGitBranch },
  { id: "Analytics", label: "Analytics", icon: FiBarChart2 },
  { id: "RCA Investigation", label: "RCA Investigation", icon: FiZap },
];

const SECONDARY_ITEMS = [
  { id: "Settings", label: "Settings", icon: FiSettings },
  { id: "Help", label: "Help & Support", icon: FiLifeBuoy },
];

function safeArray(value) {
  return Array.isArray(value) ? value : [];
}

function formatNumber(value, digits = 0) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toFixed(digits)
    : "—";
}


function formatTimestamp(value) {
  if (!value) return "Timestamp unavailable";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);

  return date.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: "UTC"
  }) + " UTC";
}


function InlineText({ children }) {
  const text = String(children ?? "");
  const parts = text.split(/(\*\*.*?\*\*)/g);

  return parts.map((part, index) =>
    part.startsWith("**") && part.endsWith("**")
      ? <strong key={index}>{part.slice(2, -2)}</strong>
      : <span key={index}>{part}</span>
  );
}

function Explanation({ value }) {
  if (typeof value !== "string" || !value.trim()) {
    return (
      <EmptyState
        icon={FiZap}
        title="AI explanation unavailable"
        description="Structured RCA findings are still available above."
      />
    );
  }

  const normalized = value
    .replace(/\\`/g, "`")
    .replace(/\\\*/g, "*")
    .replace(/\\-/g, "-")
    .replace(/\\_/g, "_")
    .replace(/\\#/g, "#")
    .replace(/\\\./g, ".")
    .replace(/\\n/g, "\n")
    .trim();

  const lines = normalized
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);

  return (
    <div className="explanation-content">
      {lines.map((line, index) => {
        if (/^#{1,3}\s/.test(line)) {
          return (
            <h4 key={index}>
              <InlineText>{line.replace(/^#{1,3}\s*/, "")}</InlineText>
            </h4>
          );
        }

        if (/^\*\*[^*]+\*\*$/.test(line)) {
          return <h4 key={index}><InlineText>{line}</InlineText></h4>;
        }

        if (/^(?:[-*•]|\\u2022)\s*/.test(line)) {
          return (
            <div className="explanation-bullet" key={index}>
              <span>•</span>
              <p>
                <InlineText>
                  {line.replace(/^(?:[-*•]|\\u2022)\s*/, "")}
                </InlineText>
              </p>
            </div>
          );
        }

        if (/^\d+\.\s/.test(line)) {
          return (
            <div className="explanation-numbered" key={index}>
              <span>{line.match(/^\d+/)[0]}</span>
              <p>
                <InlineText>{line.replace(/^\d+\.\s*/, "")}</InlineText>
              </p>
            </div>
          );
        }

        return <p key={index}><InlineText>{line}</InlineText></p>;
      })}
    </div>
  );
}

function EmptyState({
  icon: Icon = FiActivity,
  title,
  description,
  action
}) {
  return (
    <div className="empty-state">
      <div className="empty-state-icon"><Icon /></div>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}

function SectionTitle({ eyebrow, title, description, action }) {
  return (
    <div className="section-title-row">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}

function StatCard({ label, value, detail, icon: Icon, tone = "violet" }) {
  return (
    <article className="stat-card">
      <div className={`stat-icon ${tone}`}><Icon /></div>
      <div className="stat-copy">
        <span className="stat-label">{label}</span>
        <strong className="stat-value">{value}</strong>
        <span className="stat-detail">{detail}</span>
      </div>
    </article>
  );
}

function Panel({ title, subtitle, action, className = "", children }) {
  return (
    <section className={`panel ${className}`}>
      {(title || subtitle || action) && (
        <div className="panel-heading">
          <div>
            {title && <h3>{title}</h3>}
            {subtitle && <p>{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

function ScoreBar({ value }) {
  const score =
    typeof value === "number" ? Math.max(0, Math.min(100, value)) : 0;

  return (
    <div className="score-track">
      <span style={{ width: `${score}%` }} />
    </div>
  );
}

/* Compact evidence display */
function CandidateEvidence({ reasons }) {
  const [expanded, setExpanded] = useState(false);
  const items = safeArray(reasons);

  if (!items.length) return null;

  const visibleItems = expanded ? items : items.slice(0, 3);

  return (
    <div className="candidate-evidence">
      <div className="reason-list">
        {visibleItems.map((reason, i) => {
          if (typeof reason === "string") {
            return <span key={i}>{reason}</span>;
          }

          const details = [];

          if (reason?.evidence) details.push(reason.evidence);
          if (reason?.metric) {
            details.push(String(reason.metric).replaceAll("_", " "));
          }
          if (reason?.event) {
            details.push(String(reason.event).replaceAll("_", " "));
          }
          if (reason?.status) details.push(`status: ${reason.status}`);
          if (typeof reason?.count === "number") {
            details.push(`count: ${reason.count}`);
          }
          if (typeof reason?.severity === "number") {
            details.push(`severity: ${formatNumber(reason.severity, 3)}`);
          }
          if (reason?.related_service) {
            details.push(`related service: ${reason.related_service}`);
          }

          return (
            <span key={i}>
              {reason?.description ||
                reason?.reason ||
                details.join(" · ") ||
                "Supporting evidence"}
            </span>
          );
        })}
      </div>

      {items.length > 3 && (
        <button
          type="button"
          className="evidence-toggle"
          onClick={() => setExpanded((current) => !current)}
        >
          {expanded
            ? "Show less evidence"
            : `Show all ${items.length} evidence items`}
        </button>
      )}
    </div>
  );
}

function CandidateList({ candidates }) {
  if (!candidates.length) {
    return (
      <EmptyState
        icon={FiShield}
        title="No root-cause candidates"
        description="Run an analysis to see ranked candidates from the RCA engine."
      />
    );
  }

  return (
    <div className="candidate-list">
      {candidates.map((candidate, index) => (
        <article
          className={`candidate-card ${index === 0 ? "candidate-primary" : ""}`}
          key={`${candidate.service || "service"}-${index}`}
        >
          <div className="candidate-topline">
            <span className="rank-badge">
              #{candidate.rank ?? index + 1}
            </span>
            <span className="candidate-service">
              {candidate.service || "Unknown service"}
            </span>
            {index === 0 && (
              <span className="candidate-tag">Top-ranked candidate</span>
            )}
          </div>

          <div className="candidate-score-row">
            <div>
              <strong>{formatNumber(candidate.score, 2)}</strong>
              <span>Relative score</span>
            </div>
            <div className="candidate-bar">
              <ScoreBar value={candidate.score} />
            </div>
          </div>

          {candidate.hypothesis && (
            <p className="candidate-hypothesis">{candidate.hypothesis}</p>
          )}

          <CandidateEvidence reasons={candidate.reasons} />

          {candidate.uncertainty && (
            <p className="muted-note">{candidate.uncertainty}</p>
          )}
        </article>
      ))}
    </div>
  );
}

function RecommendationList({ recommendations }) {
  if (!recommendations.length) {
    return (
      <p className="muted-empty">
        No recommendations were returned by this analysis.
      </p>
    );
  }

  return (
    <div className="recommendation-list">
      {recommendations.map((item, index) => (
        <article className="recommendation-item" key={index}>
          <div className="recommendation-icon"><FiZap /></div>
          <div className="recommendation-body">
            <div className="recommendation-meta">
              <strong>{item.related_service || "Service not specified"}</strong>
              {item.priority && (
                <span className={`priority priority-${String(item.priority).toLowerCase()}`}>
                  {item.priority} priority
                </span>
              )}
            </div>
            <p>{item.action || "No action description provided."}</p>
            {item.reason && <small>{item.reason}</small>}
            {safeArray(item.supporting_evidence).length > 0 && (
              <div className="evidence-tags">
                {item.supporting_evidence.map((e, i) => (
                  <span key={i}>{String(e)}</span>
                ))}
              </div>
            )}
          </div>
        </article>
      ))}
    </div>
  );
}


function AnomalyTable({ anomalies, compact = false }) {
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 10;

  if (!anomalies.length) {
    return (
      <EmptyState
        icon={FiActivity}
        title="No anomaly evidence available"
        description="Run RCA to populate this table with anomaly observations returned by the engine."
      />
    );
  }

  const totalPages = Math.ceil(anomalies.length / pageSize);

  const rows = compact
    ? anomalies.slice(0, 6)
    : anomalies.slice(
        (currentPage - 1) * pageSize,
        currentPage * pageSize
      );

  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th>Service</th>
            <th>Metric</th>
            <th>Observed at</th>
            <th>Mean</th>
            <th>Samples</th>
          </tr>
        </thead>

        <tbody>
          {rows.map((item, index) => (
            <tr
              key={`${item.service || "service"}-${item.metric || "metric"}-${item.timestamp || index}`}
            >
              <td>
                <span className="service-cell">
                  <span className="tiny-dot" />
                  {item.service || "—"}
                </span>
              </td>

              <td className="metric-name">{item.metric || "—"}</td>

              <td className="timestamp-cell">
                {formatTimestamp(item.timestamp)}
              </td>

              <td>
                {item.details && typeof item.details.mean === "number"
                  ? formatNumber(item.details.mean, 3)
                  : "—"}
              </td>

              <td>{item.details?.count ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {compact && anomalies.length > rows.length && (
        <div className="table-footnote">
          Showing {rows.length} of {anomalies.length} anomaly observations.
        </div>
      )}

      {!compact && totalPages > 1 && (
        <div className="pagination">
          <span className="table-footnote">
            Showing {(currentPage - 1) * pageSize + 1}–
            {Math.min(currentPage * pageSize, anomalies.length)} of{" "}
            {anomalies.length} observations
          </span>

          <div className="pagination-controls">
            <button
              type="button"
              className="pagination-btn"
              disabled={currentPage === 1}
              onClick={() => setCurrentPage((page) => page - 1)}
            >
              Previous
            </button>

            <span className="pagination-page">
              {currentPage} / {totalPages}
            </span>

            <button
              type="button"
              className="pagination-btn"
              disabled={currentPage === totalPages}
              onClick={() => setCurrentPage((page) => page + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}


function TelemetryTable({ records }) {
  if (!records.length) {
    return (
      <EmptyState
        icon={FiDatabase}
        title="No telemetry records"
        description="No telemetry has been stored for this application yet."
      />
    );
  }

  const rows = records.slice(0, 12);

  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th>Service</th>
            <th>Signal</th>
            <th>Metric / Event</th>
            <th>Value</th>
            <th>Timestamp</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((record, index) => (
            <tr key={`${record.trace_id || "trace"}-${record.name || "record"}-${index}`}>
              <td>
                <span className="service-cell">
                  <span className="tiny-dot" />
                  {record.service || "—"}
                </span>
              </td>
              <td>{record.signal_type || "—"}</td>
              <td className="metric-name">{record.name || "—"}</td>
              <td>
                {record.value ?? "—"}
                {record.unit ? ` ${record.unit}` : ""}
              </td>
              <td className="timestamp-cell">
                {formatTimestamp(record.timestamp)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {records.length > rows.length && (
        <div className="table-footnote">
          Showing {rows.length} of {records.length} stored telemetry records.
        </div>
      )}
    </div>
  );
}

function DistributionBars({ items, emptyText }) {
  if (!items.length) {
    return (
      <p className="muted-empty">
        {emptyText || "No distribution data available yet."}
      </p>
    );
  }

  const max = Math.max(...items.map((item) => item.count), 1);

  return (
    <div className="distribution-list">
      {items.map((item) => (
        <div className="distribution-row" key={item.label}>
          <div className="distribution-label">
            <span>{item.label}</span>
            <strong>{item.count}</strong>
          </div>
          <div className="distribution-track">
            <span style={{ width: `${(item.count / max) * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

function buildCounts(records, key) {
  const counts = new Map();

  records.forEach((record) => {
    const label = record?.[key] || "Unspecified";
    counts.set(label, (counts.get(label) || 0) + 1);
  });

  return [...counts.entries()]
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count);
}

function Dashboard({
  initialApplicationId = DEFAULT_APPLICATION_ID,
  onChangeScenario
}) {
  const [activePage, setActivePage] = useState("Overview");
  const [applications, setApplications] = useState([]);
  const [applicationsLoading, setApplicationsLoading] = useState(true);
  const [applicationsError, setApplicationsError] = useState("");
  const [applicationId, setApplicationId] = useState(initialApplicationId);

  const [telemetryRecords, setTelemetryRecords] = useState([]);
  const [telemetryLoading, setTelemetryLoading] = useState(false);
  const [telemetryError, setTelemetryError] = useState("");

  const [rcaResult, setRcaResult] = useState(null);
  const [rcaLoading, setRcaLoading] = useState(false);
  const [rcaError, setRcaError] = useState("");

  const [anomalySearch, setAnomalySearch] = useState("");
  const [lastRunAt, setLastRunAt] = useState(null);
useEffect(() => {
  setActivePage("Overview");
  window.scrollTo({
    top: 0,
    behavior: "smooth"
  });
}, [applicationId]);
  useEffect(() => {
    let cancelled = false;

    async function loadApplications() {
      setApplicationsLoading(true);
      setApplicationsError("");

      try {
        const response = await axios.get("/api/v1/applications");
        const payload = response.data;
        const allApplications = Array.isArray(payload)
          ? payload
          : safeArray(payload?.value);

        const list = allApplications.filter((item) =>
          ["rootiq-normal-demo", "rootiq-incident-demo"].includes(item.application_id)
        );

        if (!list.length) {
          throw new Error(
            "The Normal and Abnormal demo applications were not found in the applications API."
          );
        }

        if (cancelled) return;

        setApplications(list);

        if (!list.some((item) => item.application_id === DEFAULT_APPLICATION_ID)) {
          setApplicationId(list[0].application_id);
        }
      } catch (error) {
        if (!cancelled) {
          setApplicationsError(
            error.response?.data?.detail ||
            error.message ||
            "Could not load applications."
          );
        }
      } finally {
        if (!cancelled) setApplicationsLoading(false);
      }
    }

    loadApplications();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!applicationId) return undefined;

    let cancelled = false;

    setRcaResult(null);
    setRcaError("");
    setLastRunAt(null);
    setTelemetryRecords([]);
    setTelemetryError("");
    setTelemetryLoading(true);

    async function loadTelemetry() {
      try {
        const response = await axios.get(
          `/api/v1/telemetry/${encodeURIComponent(applicationId)}`
        );

        if (!cancelled) {
          setTelemetryRecords(safeArray(response.data?.records));
        }
      } catch (error) {
        if (!cancelled) {
          setTelemetryError(
            error.response?.data?.detail ||
            error.message ||
            "Could not load telemetry."
          );
        }
      } finally {
        if (!cancelled) setTelemetryLoading(false);
      }
    }

    loadTelemetry();

    return () => {
      cancelled = true;
    };
  }, [applicationId]);

  const selectedApplication = applications.find(
    (item) => item.application_id === applicationId
  );

  const applicationName = selectedApplication?.name || applicationId;
  const isAbnormalScenario = applicationId === "rootiq-incident-demo";

  const telemetryServices = useMemo(
    () => buildCounts(telemetryRecords, "service"),
    [telemetryRecords]
  );

  const telemetrySignals = useMemo(
    () => buildCounts(telemetryRecords, "signal_type"),
    [telemetryRecords]
  );

  const telemetryMetrics = useMemo(
    () => buildCounts(telemetryRecords, "name"),
    [telemetryRecords]
  );

  const diagnosis = rcaResult?.diagnosis || {};
  const metadata = diagnosis.pipeline_metadata || {};

  const anomalies = safeArray(diagnosis.anomalies);
  const candidates = safeArray(diagnosis.probable_root_causes);
  const recommendations = safeArray(diagnosis.recommendations);

  const services = safeArray(diagnosis.affected_services).map((item) =>
    typeof item === "string"
      ? item
      : (item?.service || item?.name || "Unknown service")
  );

  const explanation = diagnosis.ai_explanation || {};
  const dependencyGraph = diagnosis.dependency_graph || {};

  const dependencyServices = safeArray(dependencyGraph.services);
  const dependencyEdges = safeArray(dependencyGraph.dependencies);

  const serviceCounts = useMemo(
    () => buildCounts(anomalies, "service"),
    [anomalies]
  );

  const metricCounts = useMemo(
    () => buildCounts(anomalies, "metric"),
    [anomalies]
  );

  const filteredAnomalies = useMemo(() => {
    const query = anomalySearch.trim().toLowerCase();

    if (!query) return anomalies;

    return anomalies.filter((item) =>
      `${item.service || ""} ${item.metric || ""} ${item.timestamp || ""}`
        .toLowerCase()
        .includes(query)
    );
  }, [anomalies, anomalySearch]);

  async function runRcaAnalysis() {
    if (!isAbnormalScenario) {
      setRcaError(
        "RCA is currently configured for the Abnormal Scenario, which has both baseline and incident telemetry."
      );
      return;
    }

    setRcaLoading(true);
    setRcaError("");

    try {
      const response = await axios.post(
        `/api/v1/rca/${encodeURIComponent(applicationId)}/analyze`
      );

      if (
        !response.data ||
        typeof response.data !== "object" ||
        !response.data.diagnosis
      ) {
        throw new Error(
          "The RCA API response did not contain a diagnosis object."
        );
      }

      setRcaResult(response.data);
      setLastRunAt(new Date());
    } catch (error) {
      const detail = error.response?.data?.detail;

      setRcaError(
        typeof detail === "string"
          ? detail
          : (error.message || "RCA analysis failed.")
      );
    } finally {
      setRcaLoading(false);
    }
  }


 
const downloadRcaReport = () => {
  const doc = new jsPDF("p", "mm", "a4");
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 15;
  const contentWidth = pageWidth - margin * 2;

  const text = (value, fallback = "N/A") => {
    if (value === null || value === undefined || value === "") {
      return fallback;
    }
    return String(value);
  };

  const cleanText = (value) =>
    text(value, "")
      .replace(/\*\*/g, "")
      .replace(/[`#]/g, "")
      .replace(/\s+/g, " ")
      .trim();

  const getEvidenceDescription = (item) => {
    if (typeof item === "string") return cleanText(item);

    const type = text(item.type || item.evidence_type, "");
    const metric = text(item.metric, "");
    const event = text(item.event || item.event_type, "");
    const severity = item.severity;

    if (metric) {
      return `Anomalous metric: ${metric}${
        severity !== undefined ? ` | Severity: ${severity}` : ""
      }`;
    }

    if (event) return `Failure event: ${event}`;

    return cleanText(
      item.description ||
      item.reason ||
      item.message ||
      item.name ||
      type ||
      JSON.stringify(item)
    );
  };

  let y = 20;

  const addSection = (heading, description = "") => {
    if (y > 255) {
      doc.addPage();
      y = 20;
    }

    doc.setFont("helvetica", "bold");
    doc.setFontSize(13);
    doc.text(heading, margin, y);
    y += 7;

    if (description) {
      doc.setFont("helvetica", "normal");
      doc.setFontSize(9);
      const lines = doc.splitTextToSize(description, contentWidth);
      doc.text(lines, margin, y);
      y += lines.length * 4.5 + 3;
    }
  };

  const addParagraph = (value, fontSize = 9) => {
    const content = cleanText(value);
    if (!content) return;

    doc.setFont("helvetica", "normal");
    doc.setFontSize(fontSize);

    const lines = doc.splitTextToSize(content, contentWidth);

    if (y + lines.length * 4.5 > 270) {
      doc.addPage();
      y = 20;
    }

    doc.text(lines, margin, y);
    y += lines.length * 4.5 + 3;
  };

  const addTable = (columns, rows, options = {}) => {
    autoTable(doc, {
      startY: y,
      head: [columns],
      body: rows.length ? rows : [["No data available"]],
      margin: { left: margin, right: margin },
      theme: "grid",
      styles: {
        font: "helvetica",
        fontSize: 8,
        cellPadding: 2.5,
        overflow: "linebreak",
        valign: "middle",
      },
      headStyles: {
        fillColor: [35, 55, 85],
        textColor: 255,
        fontStyle: "bold",
      },
      alternateRowStyles: {
        fillColor: [244, 247, 251],
      },
      ...options,
    });

    y = doc.lastAutoTable.finalY + 8;
  };

  const unique = (items) => {
    const seen = new Set();

    return items.filter((item) => {
      const key =
        typeof item === "string"
          ? item.trim()
          : JSON.stringify(item);

      if (seen.has(key)) return false;

      seen.add(key);
      return true;
    });
  };

  const anomalyGroups = {};

  anomalies.forEach((item) => {
    const service = text(item.service, "Unknown");
    const metric = text(item.metric, "Unknown");
    const key = `${service}|||${metric}`;

    anomalyGroups[key] = (anomalyGroups[key] || 0) + 1;
  });

  const anomalyRows = Object.entries(anomalyGroups).map(
    ([key, count]) => {
      const [service, metric] = key.split("|||");
      return [service, metric, count];
    }
  );

  const totalAnomalies = anomalies.length;
  const affectedServices = services.length
    ? services.join(", ")
    : "Not available";

  const timestamp = lastRunAt
    ? new Date(lastRunAt).toISOString()
    : new Date().toISOString();

  // 1. Report header
  doc.setFillColor(22, 35, 58);
  doc.rect(0, 0, pageWidth, 43, "F");

  doc.setTextColor(255, 255, 255);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(21);
  doc.text("RootIQ", margin, 17);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(9);
  doc.text("INTELLIGENT ROOT CAUSE ANALYSIS", margin, 24);

  doc.setFont("helvetica", "bold");
  doc.setFontSize(14);
  doc.text("RCA Investigation Report", margin, 35);

  doc.setTextColor(35, 45, 60);
  y = 55;
   addSection("01. Application Info");
  addParagraph(`Application: ${applicationName}`);
  addParagraph(`Application ID: ${applicationId}`);
  addParagraph(`Generated: ${timestamp}`);

  // 2. Analysis summary
  addSection("02. Analysis Summary");

  addTable(
    ["Analysis Metric", "Value"],
    [
      ["Analysis status", text(metadata.status || rcaResult?.status)],
      ["Incident status", text(diagnosis.status)],
      ["Input records", text(metadata.input_records)],
      ["Baseline records", text(metadata.baseline_records)],
      ["Detected anomalies", totalAnomalies],
      ["Services analyzed", services.length],
      ["Dependency relationships", text(metadata.dependency_relationships)],
    ]
  );

  addParagraph(
    `Summary: ${text(diagnosis.summary || rcaResult?.summary)}`
  );

  addParagraph(`Affected services: ${affectedServices}`);

  // 3. Anomaly summary
  addSection(
    "03. Detected Anomaly Summary",
    `A total of ${totalAnomalies} anomaly observations were identified. The following table groups observations by service and metric instead of listing every individual timestamp.`
  );

  addTable(
    ["Service", "Metric", "Observations"],
    anomalyRows
  );

  // 4. Root cause candidates
  addSection(
    "04. Probable Root-Cause Candidates",
    "Candidates are ranked using relative heuristic scores. Scores are not probabilities or proof of causation."
  );

  const candidateRows = candidates.map((candidate, index) => [
    index + 1,
    text(candidate.service),
    text(candidate.score),
    text(candidate.hypothesis || candidate.reason),
  ]);

  addTable(
    ["Rank", "Service", "Score", "Hypothesis"],
    candidateRows
  );

  // 5. Supporting evidence
  addSection(
    "05. Supporting Evidence",
    "A maximum of five distinct evidence items is included for each candidate to keep the report focused."
  );

  candidates.forEach((candidate, index) => {
    const evidence = unique(
      safeArray(candidate.evidence)
    );

    addParagraph(
      `${index + 1}. ${text(candidate.service)} — ${text(candidate.score)}`
    );

    const selectedEvidence = evidence
      .slice(0, 5)
      .map((item) => [getEvidenceDescription(item)]);

    if (selectedEvidence.length) {
      addTable(["Selected Evidence"], selectedEvidence);
    } else {
      addParagraph("No supporting evidence details available.");
    }

    addParagraph(
      text(candidate.uncertainty),
      8
    );
  });

  // 6. Recommendations
  addSection(
    "06. Recommended Corrective Actions",
    "Suggested investigation and remediation steps generated from the collected evidence."
  );

  const recommendationRows = recommendations.map((item) => [
    text(item.service),
    text(item.priority),
    text(item.action || item.recommendation),
    text(item.reason),
  ]);

  addTable(
    ["Service", "Priority", "Recommended Action", "Reason"],
    recommendationRows
  );

  // 7. AI explanation
  // 7. AI explanation
addSection(
  "07. AI-Generated Explanation",
  `Status: ${text(explanation.status)} | Model: ${text(explanation.model)}`
);

const explanationText = String(
  explanation.explanation ||
  explanation.content ||
  explanation.text ||
  "No AI-generated explanation is available."
);

const explanationLines = explanationText
  .replace(/\\n/g, "\n")
  .replace(/\s+(\d+\.\s)/g, "\n$1")
  .replace(/\s+-\s+/g, "\n- ")
  .split(/\r?\n/)
  .map((line) => line.trim())
  .filter(Boolean);

explanationLines.forEach((line) => {
  const numberedHeading = line.match(/^(\d+\.)\s*(.*)$/);

  if (numberedHeading) {
    doc.setFont("helvetica", "bold");
    addParagraph(`${numberedHeading[1]} ${numberedHeading[2]}`, 10);
  } else if (line.startsWith("- ")) {
    doc.setFont("helvetica", "normal");
    addParagraph(`   ${line}`, 9);
  } else {
    doc.setFont("helvetica", "normal");
    addParagraph(line, 9);
  }
});
  // 8. Disclaimer
  addSection("08. Evaluation and Demonstration Disclaimer");

  addParagraph(
    "RootIQ is an academic demonstration platform using synthetic telemetry replay. Its results should not be interpreted as live production monitoring."
  );

  addParagraph(
    "Root-cause scores represent relative heuristic rankings, not probabilities or proof of causation. Correlation does not establish causation. Findings and recommended actions should be independently validated."
  );

  // Page footer
  const pageCount = doc.internal.getNumberOfPages();

  for (let page = 1; page <= pageCount; page++) {
    doc.setPage(page);

    doc.setDrawColor(215, 222, 232);
    doc.line(
      margin,
      pageHeight - 14,
      pageWidth - margin,
      pageHeight - 14
    );

    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(110, 120, 135);

    doc.text(
      "RootIQ | RCA Investigation Report",
      margin,
      pageHeight - 8
    );

    doc.text(
      `Page ${page} of ${pageCount}`,
      pageWidth - margin,
      pageHeight - 8,
      { align: "right" }
    );
  }

  const safeName = applicationId.replace(/[^a-zA-Z0-9_-]/g, "_");

  doc.save(`RootIQ_RCA_Report_${safeName}.pdf`);
};



  const hasAnalysis = Boolean(rcaResult);

  const pageDescriptions = {
    Overview: "Inspect telemetry and analysis results for the selected application.",
    Incidents: "Review the telemetry supplied to the incident analysis—without inventing incident records.",
    Anomalies: "Inspect the anomaly observations identified by the RCA engine.",
    Services: "Explore affected services and their ranked root-cause evidence.",
    Analytics: "Compare anomaly distribution and relative RCA rankings from the latest analysis.",
    "RCA Investigation": "Review ranked hypotheses, evidence, recommendations and the AI explanation.",
    Settings: "Project configuration and integration details.",
    Help: "How to interpret RootIQ analysis results."
  };

  const runButton = isAbnormalScenario ? (
    <button
      className="primary-button"
      onClick={runRcaAnalysis}
      disabled={rcaLoading}
    >
      {rcaLoading ? <FiLoader className="spin" /> : <FiZap />}
      {rcaLoading
        ? "Analyzing telemetry…"
        : hasAnalysis
          ? "Run analysis again"
          : "Run RCA analysis"}
    </button>
  ) : null;

  function renderOverview() {
    return (
      <>
        <section className="hero-panel">
          <div className="hero-copy">
            <div className="hero-kicker">
              <span className="hero-pulse" />
              ROOT CAUSE INTELLIGENCE
            </div>

            <h2>
              {isAbnormalScenario
                ? "Find the signal behind the failure."
                : "Understand healthy system behaviour."}
            </h2>

            <p>
              {isAbnormalScenario
                ? "Compare incident telemetry against a normal baseline, identify unusual behaviour, and inspect evidence-backed root-cause candidates."
                : "Explore the healthy baseline telemetry across services and metrics before comparing it with an incident scenario."}
            </p>

            <div className="hero-actions">
              {runButton}
              <span className="hero-hint">
                <FiDatabase />
                {isAbnormalScenario
                  ? "Synthetic baseline + incident replay"
                  : `${telemetryRecords.length} stored telemetry records`}
              </span>
            </div>
          </div>

          <div className="hero-visual" aria-hidden="true">
            <div className="orbit orbit-one" />
            <div className="orbit orbit-two" />
            <div className="core-orb"><FiActivity /></div>
            <span className="orbit-node node-a"><FiDatabase /></span>
            <span className="orbit-node node-b"><FiGitBranch /></span>
            <span className="orbit-node node-c"><FiZap /></span>
          </div>
        </section>

        {rcaError && (
          <div className="error-banner">
            <FiAlertCircle />
            <div>
              <strong>Analysis could not be completed</strong>
              <p>{rcaError}</p>
            </div>
          </div>
        )}

        {isAbnormalScenario ? (
          <>
            <div className="stats-grid">
              <StatCard
                label="Stored telemetry"
                value={telemetryRecords.length || "—"}
                detail="All records registered to this application"
                icon={FiDatabase}
                tone="violet"
              />
              <StatCard
                label="Baseline telemetry"
                value={metadata.baseline_records ?? "—"}
                detail="Records used for normal comparison"
                icon={FiLayers}
                tone="blue"
              />
              <StatCard
                label="Anomalies detected"
                value={metadata.detected_anomalies ?? (hasAnalysis ? anomalies.length : "—")}
                detail="Observations returned by RCA"
                icon={FiActivity}
                tone="amber"
              />
              <StatCard
                label="Services analyzed"
                value={metadata.dependency_services ?? (hasAnalysis ? services.length : "—")}
                detail="Services in the analysis result"
                icon={FiGitBranch}
                tone="green"
              />
            </div>

            <div className="content-grid overview-grid">
              <Panel
                title="Root-cause candidates"
                subtitle="Relative heuristic ranking from the RCA engine"
                action={
                  <button
                    className="text-button"
                    onClick={() => setActivePage("RCA Investigation")}
                  >
                    Full investigation <FiChevronRight />
                  </button>
                }
              >
                {hasAnalysis ? (
                  <CandidateList candidates={candidates.slice(0, 3)} />
                ) : (
                  <EmptyState
                    icon={FiShield}
                    title="Analysis has not been run"
                    description="Run RCA to see ranked probable root-cause candidates."
                    action={runButton}
                  />
                )}
              </Panel>

              <Panel
                title="Anomaly distribution"
                subtitle="Count of returned observations by service"
              >
                {hasAnalysis ? (
                  <DistributionBars
                    items={serviceCounts}
                    emptyText="No anomaly distribution was returned."
                  />
                ) : (
                  <EmptyState
                    icon={FiBarChart2}
                    title="Waiting for analysis"
                    description="Service-level anomaly counts will appear here."
                  />
                )}
              </Panel>
            </div>

            <Panel
              title="Latest anomaly evidence"
              subtitle="A sample of anomaly observations returned by the engine"
              action={
                <button
                  className="text-button"
                  onClick={() => setActivePage("Anomalies")}
                >
                  View all <FiChevronRight />
                </button>
              }
            >
              {hasAnalysis ? (
                <AnomalyTable anomalies={anomalies} compact />
              ) : (
                <EmptyState
                  icon={FiActivity}
                  title="No analysis data yet"
                  description="Run RCA to populate anomaly evidence from the backend."
                />
              )}
            </Panel>
          </>
        ) : (
          <>
            <div className="stats-grid stats-grid-three">
              <StatCard
                label="Stored telemetry"
                value={telemetryRecords.length}
                detail="Records returned by the backend"
                icon={FiDatabase}
                tone="violet"
              />
              <StatCard
                label="Services represented"
                value={telemetryServices.length}
                detail="Distinct services in this application"
                icon={FiGitBranch}
                tone="blue"
              />
              <StatCard
                label="Signal types"
                value={telemetrySignals.length}
                detail="Metrics, logs, traces or events represented"
                icon={FiActivity}
                tone="green"
              />
            </div>

            <Panel
              title="Application telemetry"
              subtitle={`Stored records for ${applicationName}`}
            >
              {telemetryLoading ? (
                <div className="loading-banner">
                  <FiLoader className="spin" />
                  Loading application telemetry…
                </div>
              ) : telemetryError ? (
                <div className="error-banner">
                  <FiAlertCircle />
                  <div>
                    <strong>Telemetry could not be loaded</strong>
                    <p>{telemetryError}</p>
                  </div>
                </div>
              ) : (
                <TelemetryTable records={telemetryRecords} />
              )}
            </Panel>

            <div className="content-grid">
              <Panel
                title="Telemetry by service"
                subtitle="Distribution of the stored normal telemetry"
              >
                <DistributionBars
                  items={telemetryServices}
                  emptyText="No service data is available."
                />
              </Panel>

              <Panel
                title="Telemetry by metric"
                subtitle="Metric names present in the stored records"
              >
                <DistributionBars
                  items={telemetryMetrics}
                  emptyText="No metric data is available."
                />
              </Panel>
            </div>

            <div className="notice-card">
              <FiInfoIcon />
              <div>
                <strong>Normal baseline telemetry</strong>
                <p>
                  These 250 records are the healthy reference dataset. The
                  dashboard displays their actual stored values; it does not
                  run incident RCA on this scenario because no separate
                  incident dataset is assigned to it.
                </p>
              </div>
            </div>
          </>
        )}

        {applicationsError && (
          <div className="error-banner">
            <FiAlertCircle />
            <div>
              <strong>Application list could not be loaded</strong>
              <p>{applicationsError}</p>
            </div>
          </div>
        )}

        <div className="provenance-note">
          <FiShield />
          <p>
            <strong>Data integrity:</strong> this dashboard displays records
            returned by the backend. Synthetic telemetry is demonstration
            data, not live production monitoring.
          </p>
        </div>
      </>
    );
  }

  function renderIncidents() {
    return (
      <>
        <div className="stats-grid stats-grid-three">
          <StatCard
            label="Incident telemetry records"
            value={metadata.input_records ?? "—"}
            detail="Input records in the incident dataset"
            icon={FiDatabase}
            tone="violet"
          />
          <StatCard
            label="Baseline records"
            value={metadata.baseline_records ?? "—"}
            detail="Normal reference records"
            icon={FiLayers}
            tone="blue"
          />
          <StatCard
            label="Anomaly observations"
            value={hasAnalysis ? anomalies.length : "—"}
            detail="Evidence detected in the incident input"
            icon={FiAlertTriangle}
            tone="amber"
          />
        </div>

        <Panel title="Incident data" subtitle="What the current API provides">
          {hasAnalysis ? (
            <>
              <div className="notice-card">
                <FiInfoIcon />
                <div>
                  <strong>Telemetry records are not individual incidents.</strong>
                  <p>
                    The current RCA endpoint returns the number of incident
                    telemetry records and anomaly evidence. It does not return
                    incident IDs, incident titles, severity levels, lifecycle
                    status or incident timestamps as separate incident
                    objects. RootIQ therefore does not fabricate an incident
                    list.
                  </p>
                </div>
              </div>

              <div className="detail-grid">
                <div>
                  <span>Application</span>
                  <strong>{rcaResult.application_id || applicationId}</strong>
                </div>
                <div>
                  <span>Analysis status</span>
                  <strong>
                    {diagnosis.incident_status || rcaResult.status || "Completed"}
                  </strong>
                </div>
                <div>
                  <span>Incident input records</span>
                  <strong>{metadata.input_records ?? "—"}</strong>
                </div>
                <div>
                  <span>Baseline input records</span>
                  <strong>{metadata.baseline_records ?? "—"}</strong>
                </div>
              </div>

              <h4 className="subsection-heading">
                Anomaly evidence associated with this analysis
              </h4>
              <AnomalyTable anomalies={anomalies} />
            </>
          ) : (
            <EmptyState
              icon={FiDatabase}
              title="No incident analysis loaded"
              description="Run RCA to load the incident and baseline telemetry metadata."
              action={runButton}
            />
          )}
        </Panel>
      </>
    );
  }

  function renderAnomalies() {
    return (
      <>
        <div className="stats-grid stats-grid-three">
          <StatCard
            label="Detected observations"
            value={hasAnalysis ? anomalies.length : "—"}
            detail="Anomaly records returned by RCA"
            icon={FiActivity}
            tone="amber"
          />
          <StatCard
            label="Services represented"
            value={hasAnalysis ? serviceCounts.length : "—"}
            detail="Distinct services with anomaly evidence"
            icon={FiGitBranch}
            tone="blue"
          />
          <StatCard
            label="Metrics represented"
            value={hasAnalysis ? metricCounts.length : "—"}
            detail="Distinct metrics with anomaly evidence"
            icon={FiBarChart2}
            tone="violet"
          />
        </div>

        <Panel
          title="Anomaly observations"
          subtitle="Filter by service, metric or timestamp"
          action={
            <div className="search-field">
              <FiSearch />
              <input
                value={anomalySearch}
                onChange={(event) => setAnomalySearch(event.target.value)}
                placeholder="Search evidence…"
              />
            </div>
          }
        >
          {hasAnalysis ? (
            <AnomalyTable anomalies={filteredAnomalies} />
          ) : (
            <EmptyState
              icon={FiActivity}
              title="No anomaly data yet"
              description="Run RCA to populate anomaly evidence from the backend."
              action={runButton}
            />
          )}

          {hasAnalysis && (
            <div className="table-footnote">
              Showing {filteredAnomalies.length} of {anomalies.length} returned
              anomaly observations. Severity labels are not shown because the
              API does not currently provide them.
            </div>
          )}
        </Panel>
      </>
    );
  }

  function renderServices() {
    return (
      <>
        <div className="stats-grid stats-grid-three">
          <StatCard
            label="Services analyzed"
            value={metadata.dependency_services ?? (hasAnalysis ? services.length : "—")}
            detail="Services in RCA output"
            icon={FiGitBranch}
            tone="blue"
          />
          <StatCard
            label="Dependency relationships"
            value={metadata.dependency_relationships ?? "—"}
            detail="Relationship count returned by engine"
            icon={FiLayers}
            tone="violet"
          />
          <StatCard
            label="Affected services"
            value={hasAnalysis ? services.length : "—"}
            detail="Services identified in diagnosis"
            icon={FiAlertTriangle}
            tone="amber"
          />
        </div>

        <Panel
          title="Service investigation"
          subtitle="Service names and evidence from the latest RCA result"
        >
          {hasAnalysis ? (
            <>
              <div className="service-list">
                {services.map((service) => {
                  const candidate = candidates.find(
                    (item) => item.service === service
                  );

                  const anomalyCount = anomalies.filter(
                    (item) => item.service === service
                  ).length;

                  return (
                    <article className="service-row" key={service}>
                      <div className="service-avatar"><FiDatabase /></div>

                      <div className="service-main">
                        <strong>{service}</strong>
                        <span>{anomalyCount} anomaly observations</span>
                      </div>

                      <div className="service-result">
                        {candidate ? (
                          <>
                            <span className="service-rank">
                              Rank #{candidate.rank ?? candidates.indexOf(candidate) + 1}
                            </span>
                            <strong>{formatNumber(candidate.score, 2)}</strong>
                            <small>relative score</small>
                          </>
                        ) : (
                          <span className="muted-note">No ranked candidate</span>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>

              <div className="dependency-graph-panel">
                <h3>Service Dependency Topology</h3>
                <p>Live service relationships from the RCA engine</p>

                {dependencyEdges.length > 0 && (
                  <svg
                    viewBox="0 0 760 440"
                    className="dependency-svg"
                    role="img"
                    aria-label="Service dependency graph"
                  >
                    <defs>
                      <marker
                        id="dependencyArrow"
                        markerWidth="10"
                        markerHeight="10"
                        refX="8"
                        refY="3"
                        orient="auto"
                      >
                        <path
                          d="M0,0 L0,6 L9,3 z"
                          fill="#60a5fa"
                        />
                      </marker>
                    </defs>

                    {(() => {
                      const positions = {
                        backend: { x: 100, y: 185 },
                        serpapi: { x: 490, y: 45 },
                        weather: { x: 490, y: 145 },
                        travel_news: { x: 490, y: 245 },
                        database: { x: 490, y: 345 }
                      };

                      return (
                        <>
                          {dependencyEdges.map((edge, index) => {
                            const source = positions[edge.source];
                            const target = positions[edge.target];

                            if (!source || !target) return null;

                            return (
                              <line
                                key={`edge-${index}`}
                                x1={source.x + 115}
                                y1={source.y + 27}
                                x2={target.x - 8}
                                y2={target.y + 27}
                                stroke="#60a5fa"
                                strokeWidth="2.5"
                                markerEnd="url(#dependencyArrow)"
                              />
                            );
                          })}

                          {dependencyServices.map((service) => {
                            const point = positions[service];
                            if (!point) return null;

                            return (
                              <g key={service}>
                                <rect
                                  x={point.x}
                                  y={point.y}
                                  width="115"
                                  height="54"
                                  rx="10"
                                  fill={service === "backend" ? "#1d4ed8" : "#26364d"}
                                  stroke={service === "backend" ? "#60a5fa" : "#64748b"}
                                  strokeWidth="1.5"
                                />

                                <text
                                  x={point.x + 57}
                                  y={point.y + 32}
                                  textAnchor="middle"
                                  fill="#ffffff"
                                  fontSize="13"
                                  fontWeight="600"
                                >
                                  {service}
                                </text>
                              </g>
                            );
                          })}
                        </>
                      );
                    })()}
                  </svg>
                )}

                <p className="dependency-total">
                  {dependencyServices.length} services · {dependencyEdges.length} relationships
                </p>
              </div>
            </>
          ) : (
            <EmptyState
              icon={FiGitBranch}
              title="No service analysis loaded"
              description="Run RCA to inspect affected services and ranked candidates."
              action={runButton}
            />
          )}
        </Panel>
      </>
    );
  }

  function renderAnalytics() {
    return (
      <>
        <div className="stats-grid stats-grid-three">
          <StatCard
            label="Anomaly observations"
            value={hasAnalysis ? anomalies.length : "—"}
            detail="Total returned observations"
            icon={FiActivity}
            tone="amber"
          />
          <StatCard
            label="Distinct services"
            value={hasAnalysis ? serviceCounts.length : "—"}
            detail="Services with anomaly observations"
            icon={FiGitBranch}
            tone="blue"
          />
          <StatCard
            label="Distinct metrics"
            value={hasAnalysis ? metricCounts.length : "—"}
            detail="Metrics represented in evidence"
            icon={FiBarChart2}
            tone="violet"
          />
        </div>

        <div className="content-grid">
          <Panel
            title="Anomalies by service"
            subtitle="Distribution of returned anomaly observations"
          >
            {hasAnalysis ? (
              <DistributionBars items={serviceCounts} />
            ) : (
              <EmptyState
                title="No analytics yet"
                description="Run RCA to calculate distributions."
                action={runButton}
              />
            )}
          </Panel>

          <Panel
            title="Anomalies by metric"
            subtitle="Metric names present in the RCA evidence"
          >
            {hasAnalysis ? (
              <DistributionBars items={metricCounts} />
            ) : (
              <EmptyState
                title="No analytics yet"
                description="Run RCA to calculate metric distributions."
              />
            )}
          </Panel>
        </div>

        <Panel
          title="Root-cause ranking"
          subtitle="Relative heuristic scores—not probabilities"
        >
          {hasAnalysis ? (
            <CandidateList candidates={candidates} />
          ) : (
            <EmptyState
              icon={FiShield}
              title="No ranking available"
              description="Candidate rankings will appear after analysis."
            />
          )}
        </Panel>

        <div className="provenance-note">
          <FiInfoIcon />
          <p>
            These analytics are computed from the anomaly records and
            candidate scores returned by the RCA API. The current response
            does not provide a continuous time-series dataset, so no
            fabricated latency or CPU trend charts are shown.
          </p>
        </div>
      </>
    );
  }

  function renderInvestigation() {
    return (
      <>
        <div className="investigation-banner">
          <div>
            <div className="eyebrow">DIAGNOSTIC WORKSPACE</div>
            <h2>Root-cause investigation</h2>
            <p>
              Evidence, ranking and recommended next actions for the selected
              telemetry replay.
            </p>
          </div>
          <div className="investigation-actions">
  {hasAnalysis && (
    <button
      type="button"
      className="text-button"
      onClick={downloadRcaReport}
    >
      <FiDownload />
      Download PDF Report
    </button>
  )}
</div>

        </div>

        {rcaError && (
          <div className="error-banner">
            <FiAlertCircle />
            <div>
              <strong>Analysis error</strong>
              <p>{rcaError}</p>
            </div>
          </div>
        )}

        {hasAnalysis ? (
          <>
            <div className="diagnosis-summary">
              <div className="summary-icon"><FiZap /></div>
              <div>
                <span className="eyebrow">ENGINE SUMMARY</span>
                <h3>{diagnosis.summary || "Analysis completed"}</h3>
                <p>
                  Application: {rcaResult.application_id || applicationId} ·
                  Status: {rcaResult.status || "completed"}
                </p>
              </div>
            </div>

            <Panel
              title="Probable root causes"
              subtitle="Ordered by relative heuristic score"
            >
              <CandidateList candidates={candidates} />
            </Panel>

            <Panel
              title="Recommended actions"
              subtitle="Suggested investigation steps from the recommendation engine"
            >
              <RecommendationList recommendations={recommendations} />
            </Panel>

            <Panel
              title="AI-generated explanation"
              subtitle={
                explanation.model
                  ? `Generated with ${explanation.model}`
                  : "Natural-language interpretation of the structured diagnosis"
              }
            >
              {explanation.status === "success" ? (
                <Explanation value={explanation.explanation} />
              ) : (
                <EmptyState
                  icon={FiZap}
                  title="AI explanation unavailable"
                  description="Structured RCA findings are available; the language-model explanation was not returned successfully."
                />
              )}
            </Panel>

            <div className="provenance-note">
              <FiShield />
              <p>
                {diagnosis.confidence_note ||
                  "Root-cause scores are heuristic rankings. Correlation does not establish causation."}
              </p>
            </div>
          </>
        ) : (
          <Panel>
            <EmptyState
              icon={FiShield}
              title="No investigation to display"
              description="Run the analysis to generate root-cause candidates, supporting evidence and recommendations."
              action={runButton}
            />
          </Panel>
        )}
      </>
    );
  }

  function renderSettings() {
    return (
      <Panel
        title="Project configuration"
        subtitle="Current demonstration integration"
      >
        <div className="detail-grid">
          <div><span>Project</span><strong>RootIQ</strong></div>
          <div><span>Application</span><strong>{applicationName}</strong></div>
          <div><span>Application ID</span><strong>{applicationId}</strong></div>
          <div>
            <span>Analysis endpoint</span>
            <strong>POST /api/v1/rca/{applicationId}/analyze</strong>
          </div>
          <div><span>Data source</span><strong>Synthetic telemetry replay</strong></div>
          <div><span>Frontend</span><strong>React + Vite</strong></div>
          <div><span>Backend</span><strong>FastAPI</strong></div>
        </div>

        <div className="notice-card">
          <FiShield />
          <div>
            <strong>Backend connection is preserved.</strong>
            <p>
              The dashboard calls the existing RCA endpoint through the Vite
              /api proxy. No backend route or RCA engine code is modified by
              this frontend.
            </p>
          </div>
        </div>
      </Panel>
    );
  }

  function renderHelp() {
    return (
      <Panel
        title="Using RootIQ"
        subtitle="A quick guide to interpreting the dashboard"
      >
        <div className="help-list">
          <article>
            <span>01</span>
            <div>
              <strong>Run RCA analysis</strong>
              <p>
                The backend compares stored incident telemetry with the
                normal baseline and returns a diagnosis.
              </p>
            </div>
          </article>

          <article>
            <span>02</span>
            <div>
              <strong>Inspect anomalies</strong>
              <p>
                Review the service, metric, timestamp and statistical details
                returned for each anomaly observation.
              </p>
            </div>
          </article>

          <article>
            <span>03</span>
            <div>
              <strong>Review candidate ranking</strong>
              <p>
                Scores are relative heuristic rankings. They are not
                probabilities or proof of causation.
              </p>
            </div>
          </article>

          <article>
            <span>04</span>
            <div>
              <strong>Follow recommendations</strong>
              <p>
                Use the suggested actions as investigation leads and validate
                them against the real system.
              </p>
            </div>
          </article>
        </div>

        <div className="provenance-note">
          <FiInfoIcon />
          <p>
            The current demo uses synthetic historical telemetry replay. It
            should not be described as live production monitoring.
          </p>
        </div>
      </Panel>
    );
  }

  function renderNormalScenarioNotice() {
    return (
      <Panel
        title="RCA investigation is not available in this scenario"
        subtitle="You are viewing the healthy baseline dataset."
      >
        <EmptyState
          icon={FiShield}
          title="Switch to Abnormal Scenario"
          description="The Abnormal Scenario contains both baseline and incident telemetry and is the scenario used to demonstrate anomaly detection and root-cause ranking."
          action={
            <button
              className="primary-button"
              onClick={() => {
                setApplicationId("rootiq-incident-demo");
                setActivePage("Overview");
              }}
            >
              Open Abnormal Scenario
            </button>
          }
        />
      </Panel>
    );
  }

  const pageRenderer = {
    Overview: renderOverview,
    Incidents: isAbnormalScenario ? renderIncidents : renderNormalScenarioNotice,
    Anomalies: isAbnormalScenario ? renderAnomalies : renderNormalScenarioNotice,
    Services: isAbnormalScenario ? renderServices : renderNormalScenarioNotice,
    Analytics: isAbnormalScenario ? renderAnalytics : renderNormalScenarioNotice,
    "RCA Investigation": isAbnormalScenario ? renderInvestigation : renderNormalScenarioNotice,
    Settings: renderSettings,
    Help: renderHelp,
  };

  const activeNav = [...NAV_ITEMS, ...SECONDARY_ITEMS].find(
    (item) => item.id === activePage
  );

  const ActiveIcon = activeNav?.icon || FiActivity;

  return (
    <div className="rootiq-app">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark"><FiActivity /></div>
          <div>
            <strong>RootIQ</strong>
            <span>INTELLIGENT RCA PLATFORM</span>
          </div>
        </div>

        <div className="workspace-switcher">
          <div className="workspace-symbol"><FiLayers /></div>
          <div>
            <span>SELECTED APPLICATION</span>
            <strong>{applicationName}</strong>
          </div>
          <span className="workspace-chevron">⌄</span>
        </div>

        <div className="nav-caption">WORKSPACE</div>

        <nav className="side-nav" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;

            return (
              <button
                key={item.id}
                className={`nav-link ${activePage === item.id ? "selected" : ""}`}
                onClick={() => setActivePage(item.id)}
              >
                <Icon />
                <span>{item.label}</span>
                {activePage === item.id && <span className="nav-active-mark" />}
              </button>
            );
          })}
        </nav>

        <div className="nav-caption preferences-caption">PREFERENCES</div>

        <nav className="side-nav" aria-label="Preferences">
          {SECONDARY_ITEMS.map((item) => {
            const Icon = item.icon;

            return (
              <button
                key={item.id}
                className={`nav-link ${activePage === item.id ? "selected" : ""}`}
                onClick={() => setActivePage(item.id)}
              >
                <Icon />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-status-card">
            <div className="status-card-icon"><FiShield /></div>
            <strong>Evidence first.</strong>
            <p>
              Every displayed finding is tied to the analysis response.
            </p>
            <button onClick={() => setActivePage("RCA Investigation")}>
              Open investigation <FiChevronRight />
            </button>
          </div>

          <div className="sidebar-footer">
            <span className="footer-avatar">R</span>
            <div>
              <strong>RootIQ workspace</strong>
              <small>Demonstration environment</small>
            </div>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="breadcrumb-home"
              onClick={onChangeScenario}
              type="button"
            >
              RootIQ
            </button>
            <FiChevronRight />
            <strong>{activePage}</strong>
          </div>

          <div className="topbar-meta">
            <span
              className={`connection-pill ${!telemetryLoading && !telemetryError ? "connected" : ""}`}
            >
              <span />
              {telemetryLoading
                ? "Loading data"
                : hasAnalysis
                  ? "Analysis loaded"
                  : "Data connected"}
            </span>

            <label
              className="application-picker"
              aria-label="Select demonstration scenario"
            >
              <FiDatabase />
              <select
                value={applicationId}
                onChange={(event) => {
                  setApplicationId(event.target.value);
                  setActivePage("Overview");
                }}
                disabled={
                  applicationsLoading ||
                  !applications.length ||
                  rcaLoading
                }
              >
                {applicationsLoading && (
                  <option value={applicationId}>
                    Loading applications…
                  </option>
                )}

                {applications.map((item) => (
                  <option
                    key={item.application_id}
                    value={item.application_id}
                  >
                    {item.name} · {item.application_id}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </header>

        <div className="page-shell">
          <div className="page-heading">
            <div className="page-heading-icon"><ActiveIcon /></div>

            <div className="page-heading-copy">
              <div className="eyebrow">ROOTIQ / MONITORING CENTER</div>
              <h1>{activePage}</h1>
              <p>{pageDescriptions[activePage]}</p>
            </div>

            <div className="page-heading-actions">
              {lastRunAt && (
                <span className="last-run">
                  <FiClock />
                  Last run {lastRunAt.toLocaleTimeString()}
                </span>
              )}

              {activePage !== "Overview" &&
                activePage !== "Settings" &&
                activePage !== "Help" &&
                runButton}
            </div>
          </div>

          {rcaLoading && (
            <div className="loading-banner">
              <FiLoader className="spin" />
              <span>
                Running the RCA pipeline against stored baseline and incident
                telemetry…
              </span>
            </div>
          )}

          {pageRenderer[activePage]?.()}

          <footer className="app-footer">
            <span>© 2026 RootIQ · Intelligent Root Cause Analysis</span>
            <span>Built for evidence-led investigation</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

function FiInfoIcon() {
  return <FiAlertCircle />;
}

function Welcome({ onGetStarted }) {
  const [showScenarios, setShowScenarios] = useState(false);

  return (
    <main className="welcome-screen">
      <div className="welcome-topbar">
        <div className="welcome-brand-mark"><FiActivity /></div>
        <div>
          <strong>RootIQ</strong>
          <span>INTELLIGENT RCA PLATFORM</span>
        </div>
        <span className="welcome-demo-label">
          DEMONSTRATION ENVIRONMENT
        </span>
      </div>

      <section className="welcome-hero">
        <div className="welcome-eyebrow">
          <span />
          EVIDENCE-LED ROOT CAUSE INTELLIGENCE
        </div>

        <h1>
          Find the signal.<br />
          <em>Understand the failure.</em>
        </h1>

        <p>
          RootIQ compares healthy system behaviour with abnormal telemetry,
          detects unusual patterns, and ranks probable root-cause candidates
          with supporting evidence.
        </p>

        {!showScenarios ? (
          <button
            className="welcome-primary"
            onClick={() => setShowScenarios(true)}
          >
            Get Started <FiChevronRight />
          </button>
        ) : (
          <div className="welcome-scenario-panel">
            <div className="welcome-scenario-heading">
              <span>SELECT A DEMONSTRATION</span>
              <h2>Choose a scenario to explore</h2>
              <p>
                Start with healthy baseline behaviour or investigate a
                simulated incident.
              </p>
            </div>

            <div className="welcome-scenario-grid">
              <button
                className="welcome-scenario-card normal"
                onClick={() => onGetStarted("rootiq-normal-demo")}
              >
                <span className="scenario-icon"><FiCheckCircle /></span>
                <strong>Normal Scenario</strong>
                <small>250 baseline telemetry records</small>
                <span className="scenario-action">
                  Explore healthy behaviour <FiChevronRight />
                </span>
              </button>

              <button
                className="welcome-scenario-card abnormal"
                onClick={() => onGetStarted("rootiq-incident-demo")}
              >
                <span className="scenario-icon"><FiActivity /></span>
                <strong>Abnormal Scenario</strong>
                <small>250 baseline + 154 incident records</small>
                <span className="scenario-action">
                  Investigate anomalies <FiChevronRight />
                </span>
              </button>
            </div>
          </div>
        )}

        <div className="welcome-trust-row">
          <span><FiShield /> Evidence-first analysis</span>
          <span><FiGitBranch /> Service-level investigation</span>
          <span><FiDatabase /> Synthetic telemetry replay</span>
        </div>
      </section>

      <footer className="welcome-footer">
        © 2026 RootIQ · Intelligent Root Cause Analysis
        <span>Academic demonstration platform</span>
      </footer>
    </main>
  );
}

function App() {
  const [selectedApplicationId, setSelectedApplicationId] = useState(null);

  if (!selectedApplicationId) {
    return <Welcome onGetStarted={setSelectedApplicationId} />;
  }

  return (
    <Dashboard
      initialApplicationId={selectedApplicationId}
      onChangeScenario={() => setSelectedApplicationId(null)}
    />
  );
}

export default App;
