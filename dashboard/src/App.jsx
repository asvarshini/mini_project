
import { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import {
  FiActivity, FiDownload, FiAlertCircle, FiAlertTriangle, FiBarChart2, FiCheckCircle,
  FiChevronRight, FiClock, FiDatabase, FiGitBranch, FiLayers, FiLifeBuoy,
  FiLoader, FiSearch, FiSettings, FiShield, FiZap, FiPlay,
  FiSun, FiMoon, FiCheckSquare
} from "react-icons/fi";
import "./App.css";
import { jsPDF } from "jspdf";
import autoTable from "jspdf-autotable";
import Topology3D from "./components/Topology3D";
import SimulatorPanel from "./components/SimulatorPanel";
import IncidentHistory from "./components/IncidentHistory";
import GalaxyBackground from "./components/GalaxyBackground";
const DEFAULT_APPLICATION_ID = "rootiq-incident-demo";
const THEME_STORAGE_KEY = "rootiq.theme";
const SOURCE_LOCATION_UNAVAILABLE_TEXT =
  "Exact source-code location unavailable. Investigate the identified service and operation.";

function applicationDisplayName(item) {
  if (!item) return DEFAULT_APPLICATION_ID;
  if (item.application_id === DEFAULT_APPLICATION_ID) return "RootIQ Incident Investigation";
  return item.name || item.application_id;
}

function formatSourceLocation(location) {
  if (!location) return SOURCE_LOCATION_UNAVAILABLE_TEXT;
  const parts = [];
  if (location.file_path) parts.push(`File: ${location.file_path}`);
  if (location.function_name) parts.push(`Function: ${location.function_name}`);
  if (location.exception_type) parts.push(`Exception: ${location.exception_type}`);
  if (location.line_number !== null && location.line_number !== undefined) {
    parts.push(`Line: ${location.line_number}`);
  }
  if (location.error_code) parts.push(`Error code: ${location.error_code}`);
  if (location.http_status !== null && location.http_status !== undefined) {
    parts.push(`HTTP status: ${location.http_status}`);
  }
  if (location.endpoint) parts.push(`Endpoint: ${location.endpoint}`);
  if (location.operation) parts.push(`Operation: ${location.operation}`);
  return parts.length ? parts.join(" · ") : SOURCE_LOCATION_UNAVAILABLE_TEXT;
}

function buildFallbackProblems(anomalies, evidence) {
  const groups = new Map();
  const severityRank = { critical: 4, high: 3, medium: 2, low: 1, unknown: 0 };

  function add(key, base, item, kind) {
    const existing = groups.get(key) || {
      ...base,
      kind,
      observation_count: 0,
      max_severity: "unknown",
      first_observed_at: item.timestamp || null,
      last_observed_at: item.timestamp || null,
      evidence_ids: [],
      sample_evidence: null,
    };
    existing.observation_count += 1;
    if (item.timestamp) {
      const first = existing.first_observed_at;
      const last = existing.last_observed_at;
      if (!first || String(item.timestamp) < String(first)) existing.first_observed_at = item.timestamp;
      if (!last || String(item.timestamp) > String(last)) existing.last_observed_at = item.timestamp;
    }
    if (item.evidence_id) existing.evidence_ids.push(item.evidence_id);
    groups.set(key, existing);
  }

  safeArray(anomalies).forEach((item) => {
    const service = item.service || "unknown service";
    const metric = item.metric || "unknown metric";
    const key = `metric:${service}:${metric}`;
    add(key, {
      problem_id: key,
      service,
      metric,
      problem: `Anomalous metric '${metric}' on ${service}`,
    }, item, "anomaly_metric");
    const group = groups.get(key);
    group.sample_evidence = group.sample_evidence || item.detection_explanation || `${metric} anomaly on ${service}`;
    const label = item.anomaly_severity || "unknown";
    if ((severityRank[label] || 0) > (severityRank[group.max_severity] || 0)) {
      group.max_severity = label;
    }
  });

  safeArray(evidence).forEach((item) => {
    if (!["failure_event", "failure_log", "failure_trace"].includes(item.evidence_type)) return;
    const service = item.service || "unknown service";
    const name = item.name || item.metric || "failure event";
    const key = `failure:${service}:${name}`;
    add(key, {
      problem_id: key,
      service,
      metric: null,
      operation: item.operation || item.endpoint || null,
      problem: `Failure evidence '${name}' on ${service}`,
    }, item, "failure");
    const group = groups.get(key);
    group.max_severity = "high";
    group.sample_evidence = group.sample_evidence || item.message || `${name} on ${service}`;
  });

  return [...groups.values()].sort(
    (a, b) =>
      (severityRank[b.max_severity] || 0) - (severityRank[a.max_severity] || 0) ||
      b.observation_count - a.observation_count
  );
}

function formatPercent(value) {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

function resolveProblemGuidance(problem, recommendations = [], candidates = []) {
  const serviceRecommendations = safeArray(recommendations).filter(
    (rec) => rec.related_service === problem.service
  );
  const linked = problem.recommendation_id
    ? serviceRecommendations.find((rec) => rec.recommendation_id === problem.recommendation_id)
    : null;
  const specific = serviceRecommendations.find(
    (rec) => ![
      "high_application_latency", "generic_investigation",
      "service_dependency_failure", "missing_telemetry",
    ].includes(rec.rule_id)
  );
  const usable = serviceRecommendations.find(
    (rec) => rec.rule_id !== "service_dependency_failure"
  );
  const rec = linked || specific || usable || serviceRecommendations[0] || null;
  const steps = safeArray(problem.rectification_steps).length
    ? safeArray(problem.rectification_steps)
    : safeArray(rec?.troubleshooting_steps);
  const verificationSteps = safeArray(problem.verification_steps).length
    ? safeArray(problem.verification_steps)
    : safeArray(rec?.verification_steps);
  const evidenceLines = safeArray(problem.evidence_lines).length
    ? safeArray(problem.evidence_lines)
    : [problem.sample_evidence].filter(Boolean);
  const candidate = problem.related_candidate || safeArray(candidates).find(
    (item) => item.service === problem.service
  ) || null;
  return {
    cause: problem.probable_cause || rec?.probable_reason || rec?.reason || "",
    why: problem.why_suspected || rec?.why_suspected || "",
    action: problem.recommended_action || rec?.recommended_action || rec?.action || "",
    steps,
    verificationSteps,
    verification: problem.verification || rec?.verification || "",
    ruleLabel: problem.matched_rule_label || rec?.label || problem.category || "",
    confidence: problem.confidence || rec?.confidence || "",
    sourceLocation: problem.source_location || rec?.source_location || null,
    evidenceLines,
    uncertainty: problem.uncertainty || rec?.uncertainty || "",
    candidate,
  };
}

function SourceLocationText({ location }) {
  return <span>{formatSourceLocation(location)}</span>;
}

function SourceCodeContent({ diagnosis, candidates }) {
  const context = diagnosis.source_context || {};
  let locations = safeArray(context.locations);
  if (!locations.length) {
    locations = safeArray(candidates).flatMap((candidate) =>
      safeArray(candidate.source_locations).map((location) => ({
        ...location,
        service: candidate.service,
      }))
    );
  }

  const withLocation = locations.filter((location) => location.has_source_location);
  const additionalContext = locations.filter((location) => !location.has_source_location);

  if (!withLocation.length) {
    return (
      <div className="source-unavailable">
        <FiAlertCircle />
        <div>
          <strong>Exact source-code location unavailable.</strong>
          <p>
            Investigate the identified service and operation. Source-code fields are
            optional telemetry fields; RootIQ does not invent file paths, line numbers
            or exception types.
          </p>
          {context.source_field_note && <p>{context.source_field_note}</p>}
        </div>
      </div>
    );
  }

  return (
    <>
      {context.note && <p className="muted-note">{context.note}</p>}
      <div className="source-list">
        {withLocation.map((location, index) => (
          <article className="source-card" key={location.evidence_id || index}>
            <div className="source-topline">
              <strong>{location.service || "Unknown service"}</strong>
              {location.name && <span>{String(location.name).replaceAll("_", " ")}</span>}
              {location.evidence_id && <code>{location.evidence_id}</code>}
            </div>
            <dl className="source-fields">
              {location.file_path && (<><dt>File</dt><dd>{location.file_path}</dd></>)}
              {location.function_name && (<><dt>Function</dt><dd>{location.function_name}</dd></>)}
              {location.line_number !== null && location.line_number !== undefined && (<><dt>Line</dt><dd>{location.line_number}</dd></>)}
              {location.exception_type && (<><dt>Exception</dt><dd>{location.exception_type}</dd></>)}
              {location.error_code && (<><dt>Error code</dt><dd>{location.error_code}</dd></>)}
              {location.http_status !== null && location.http_status !== undefined && (<><dt>HTTP status</dt><dd>{location.http_status}</dd></>)}
              {location.endpoint && (<><dt>Endpoint</dt><dd>{location.endpoint}</dd></>)}
              {location.operation && (<><dt>Operation</dt><dd>{location.operation}</dd></>)}
              {location.error_message && (<><dt>Error message</dt><dd>{location.error_message}</dd></>)}
            </dl>
            {location.stack_trace && (
              <details className="stack-details">
                <summary>Stack trace supplied in telemetry</summary>
                <pre className="stack-trace">{location.stack_trace}</pre>
              </details>
            )}
          </article>
        ))}
      </div>
      {additionalContext.length > 0 && (
        <div className="source-extra">
          <h4>Additional telemetry context (no exact source location)</h4>
          {additionalContext.map((location, index) => (
            <p key={location.evidence_id || index}>
              <strong>{location.service || "Unknown service"}:</strong>{" "}
              {formatSourceLocation(location)}
            </p>
          ))}
        </div>
      )}
    </>
  );
}

function TimelineContent({ timeline }) {
  const items = safeArray(timeline);
  if (!items.length) {
    return (
      <EmptyState
        icon={FiClock}
        title="No incident timeline available"
        description="Timeline entries appear when anomaly and failure evidence is collected."
      />
    );
  }
  const visible = items.slice(0, 40);
  return (
    <div className="timeline-list">
      {visible.map((entry, index) => {
        const isFailure = ["failure_event", "failure_log", "failure_trace"].includes(entry.evidence_type);
        const label = entry.metric || entry.name || "observation";
        const details = [];
        if (entry.status) details.push(`status: ${entry.status}`);
        if (entry.anomaly_severity) details.push(`severity: ${entry.anomaly_severity}`);
        if (entry.message) details.push(entry.message);
        if (entry.exception_type) details.push(`exception: ${entry.exception_type}`);
        if (entry.trace_id) details.push(`trace: ${entry.trace_id}`);
        return (
          <div className={`timeline-row ${isFailure ? "failure" : "anomaly"}`} key={entry.evidence_id || index}>
            <span className="timeline-time">{formatTimestamp(entry.timestamp)}</span>
            <span className={`timeline-kind ${isFailure ? "failure" : "anomaly"}`}>
              {isFailure ? "failure" : "anomaly"}
            </span>
            <strong>{entry.service || "unknown"}</strong>
            <span className="timeline-signal">{String(label).replaceAll("_", " ")}</span>
            <span className="timeline-detail">{details.join(" · ") || "No additional fields"}</span>
          </div>
        );
      })}
      {items.length > visible.length && (
        <p className="table-footnote">
          Showing first {visible.length} of {items.length} timeline entries.
        </p>
      )}
    </div>
  );
}

function VerificationContent({ verification, hasAnalysis, runButton }) {
  if (!hasAnalysis) {
    return (
      <EmptyState
        icon={FiCheckSquare}
        title="No analysis to verify"
        description="Run the analysis first, then rerun it after changes to compare observations."
        action={runButton}
      />
    );
  }

  if (!verification) {
    return (
      <div className="verification-empty">
        <p>
          No verification comparison is stored for this run. Run the analysis again to
          compare new observations with this result.
        </p>
        <p className="muted-note">
          A rerun compares observations. It does not prove that a problem is resolved.
        </p>
      </div>
    );
  }

  if (!verification.available) {
    return (
      <div className="verification-empty">
        <p>{verification.reason || verification.summary}</p>
        <p className="muted-note">{verification.note}</p>
      </div>
    );
  }

  const signals = safeArray(verification.signals);
  const newSignals = safeArray(verification.new_signals);
  const counts = verification.counts || {};
  const statusLabel = (value) => ({
    improved: "Improved",
    remains_abnormal: "Remains abnormal",
    cannot_verify: "Cannot be verified",
    new_abnormality: "New abnormality",
  }[value] || String(value || "unknown").replaceAll("_", " "));

  return (
    <div className="verification-shell">
      <div className="verification-summary">
        <strong>{verification.summary}</strong>
        <p>{verification.note}</p>
        {verification.previous_run_id && (
          <small>
            Compared with previous run <code>{verification.previous_run_id}</code>
            {verification.previous_created_at ? ` (${formatTimestamp(verification.previous_created_at)})` : ""}
          </small>
        )}
      </div>
      <div className="verification-counts">
        <div><span>Improved</span><strong>{counts.improved ?? 0}</strong></div>
        <div><span>Remain abnormal</span><strong>{counts.remains_abnormal ?? 0}</strong></div>
        <div><span>Cannot be verified</span><strong>{counts.cannot_verify ?? 0}</strong></div>
        <div><span>New signals</span><strong>{counts.new ?? 0}</strong></div>
      </div>
      {signals.length > 0 && (
        <div className="verification-list">
          {signals.map((signal, index) => (
            <article className={`verification-row status-${signal.status}`} key={`${signal.service}-${signal.metric}-${index}`}>
              <div className="verification-row-top">
                <strong>{signal.service}</strong>
                <span>{String(signal.metric || "signal").replaceAll("_", " ")}</span>
                <span className={`verification-status status-${signal.status}`}>{statusLabel(signal.status)}</span>
              </div>
              <div className="verification-row-meta">
                <span>Previous count: {signal.previous_count ?? 0}</span>
                <span>Current count: {signal.current_count ?? 0}</span>
                {signal.previous_max_severity && <span>Previous severity: {signal.previous_max_severity}</span>}
                {signal.current_max_severity && <span>Current severity: {signal.current_max_severity}</span>}
              </div>
              <p>{signal.note}</p>
            </article>
          ))}
        </div>
      )}
      {newSignals.length > 0 && (
        <div className="verification-new">
          <h4>New signals in the current run</h4>
          {newSignals.map((signal, index) => (
            <div className="verification-new-row" key={`${signal.service}-${signal.metric}-${index}`}>
              <strong>{signal.service}</strong>
              <span>{String(signal.metric || "signal").replaceAll("_", " ")}</span>
              <span className="verification-status status-new_abnormality">New abnormality</span>
              <small>{signal.note}</small>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}


const NAV_ITEMS = [
  { id: "Overview", label: "Overview", icon: FiLayers },
  { id: "Services", label: "Service Topology", icon: FiGitBranch },
  { id: "Incidents", label: "Incident Investigation", icon: FiAlertTriangle },
  { id: "Anomalies", label: "Anomaly Explorer", icon: FiActivity },
  { id: "RCA Investigation", label: "Root-Cause Analysis", icon: FiZap },
  { id: "Analytics", label: "Analytics", icon: FiBarChart2 },
  { id: "Failure Simulator", label: "Failure Simulator", icon: FiPlay },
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

function ConsistencyPanel({ metrics, compact = false }) {
  if (!metrics) {
    return <p className="muted-empty">Consistency checks are loading.</p>;
  }

  const checks = safeArray(metrics.checks);
  if (!checks.length) {
    return <p className="muted-empty">No consistency checks are available.</p>;
  }

  const iconFor = (status) => {
    if (status === "passed") return <FiCheckCircle />;
    if (status === "failed") return <FiAlertTriangle />;
    return <FiClock />;
  };

  return (
    <div className="consistency-panel">
      {checks.map((check) => (
        <div className={`consistency-row status-${check.status}`} key={check.id}>
          <span className="consistency-badge">{iconFor(check.status)}</span>
          <div className="consistency-body">
            <div className="consistency-topline">
              <strong>{check.label}</strong>
              <span className={`consistency-status status-${check.status}`}>{check.status}</span>
            </div>
            <code>{check.equation}</code>
            {!compact && check.note && <p>{check.note}</p>}
            {!compact && (
              <div className="consistency-values">
                <span>Left side: {check.left ?? "—"}</span>
                <span>Right side: {check.right ?? "—"}</span>
                {check.difference !== null && check.difference !== undefined && (
                  <span>Difference: {check.difference}</span>
                )}
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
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

          {candidate.explanation && (
            <p className="candidate-explanation">{candidate.explanation}</p>
          )}

          {candidate.first_abnormal_timestamp && (
            <p className="muted-note">
              First abnormal evidence: {formatTimestamp(candidate.first_abnormal_timestamp)}
              {typeof candidate.linked_evidence_count === "number" &&
                ` · ${candidate.linked_evidence_count} linked evidence item(s)`}
            </p>
          )}

          {safeArray(candidate.supporting_evidence).length > 0 && (
            <div className="candidate-evidence-block supporting">
              <span>Supporting evidence</span>
              <ul>
                {safeArray(candidate.supporting_evidence).slice(0, 6).map((item, i) => (
                  <li key={i}>{String(item)}</li>
                ))}
              </ul>
            </div>
          )}

          {safeArray(candidate.contradictory_evidence).length > 0 && (
            <div className="candidate-evidence-block contradictory">
              <span>Contradictory evidence</span>
              <ul>
                {safeArray(candidate.contradictory_evidence).map((item, i) => (
                  <li key={i}>{String(item)}</li>
                ))}
              </ul>
            </div>
          )}

          {safeArray(candidate.missing_evidence).length > 0 && (
            <div className="candidate-evidence-block missing">
              <span>Missing evidence</span>
              <ul>
                {safeArray(candidate.missing_evidence).map((item, i) => (
                  <li key={i}>{String(item)}</li>
                ))}
              </ul>
            </div>
          )}

          {candidate.recommended_investigation && (
            <p className="candidate-investigation">
              <strong>Next investigation:</strong> {candidate.recommended_investigation}
            </p>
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
      {recommendations.map((item, index) => {
        const steps = safeArray(item.troubleshooting_steps);
        const verificationSteps = safeArray(item.verification_steps);
        return (
          <article className="recommendation-item" key={item.recommendation_id || index}>
            <div className="recommendation-icon"><FiZap /></div>
            <div className="recommendation-body">
              <div className="recommendation-meta">
                <strong>{item.related_service || "Service not specified"}</strong>
                {item.priority && (
                  <span className={`priority priority-${String(item.priority).toLowerCase()}`}>
                    {item.priority} priority
                  </span>
                )}
                {item.confidence && (
                  <span className={`confidence-chip confidence-${String(item.confidence).toLowerCase()}`}>
                    {item.confidence} confidence
                  </span>
                )}
                {item.category && (
                  <span className="rule-chip">{String(item.category).replaceAll("_", " ")}</span>
                )}
              </div>
              {item.related_operation && (
                <p className="recommendation-operation">
                  Operation / signal: {item.related_operation}
                </p>
              )}
              {item.problem_description && (
                <p className="recommendation-problem">
                  <strong>Problem:</strong> {item.problem_description}
                </p>
              )}
              {item.probable_reason && (
                <p className="recommendation-reason">
                  <strong>Probable reason:</strong> {item.probable_reason}
                </p>
              )}
              {item.why_suspected && (
                <p className="recommendation-why">
                  <strong>Why suspected:</strong> {item.why_suspected}
                </p>
              )}
              <p className="recommendation-action">
                <strong>Recommended action:</strong>{" "}
                {item.recommended_action || item.action || "No action description provided."}
              </p>
              {steps.length > 0 && (
                <details className="recommendation-details">
                  <summary>Step-by-step troubleshooting ({steps.length})</summary>
                  <ol>
                    {steps.map((step, stepIndex) => (
                      <li key={stepIndex}>{String(step)}</li>
                    ))}
                  </ol>
                </details>
              )}
              {verificationSteps.length > 0 && (
                <details className="recommendation-details">
                  <summary>Verification procedure ({verificationSteps.length})</summary>
                  <ol>
                    {verificationSteps.map((step, stepIndex) => (
                      <li key={stepIndex}>{String(step)}</li>
                    ))}
                  </ol>
                </details>
              )}
              {item.source_location && (
                <p className="recommendation-source">
                  <strong>Source context:</strong> <SourceLocationText location={item.source_location} />
                </p>
              )}
              {safeArray(item.supporting_evidence).length > 0 && (
                <div className="evidence-tags">
                  {item.supporting_evidence.map((e, i) => (
                    <span key={i}>{String(e)}</span>
                  ))}
                </div>
              )}
              {item.uncertainty && <p className="muted-note">{item.uncertainty}</p>}
            </div>
          </article>
        );
      })}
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
            <th>Baseline median</th>
            <th>Robust z</th>
            <th>Severity</th>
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

              <td>
                {typeof item.baseline_median === "number"
                  ? formatNumber(item.baseline_median, 3)
                  : "—"}
              </td>

              <td>
                {typeof item.robust_z === "number"
                  ? formatNumber(item.robust_z, 2)
                  : "—"}
              </td>

              <td>
                <span className={`severity-chip severity-${item.anomaly_severity || "unknown"}`}>
                  {item.anomaly_severity || "—"}
                </span>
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
  onReturnHome,
  theme = "light",
  onToggleTheme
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
  const [anomalyService, setAnomalyService] = useState("all");
  const [anomalySeverity, setAnomalySeverity] = useState("all");
  const [anomalyMetric, setAnomalyMetric] = useState("all");
  const [lastRunAt, setLastRunAt] = useState(null);
  const [topology, setTopology] = useState({ nodes: [], dependencies: [] });
  const [topologyLoading, setTopologyLoading] = useState(false);
  const [topologyError, setTopologyError] = useState("");
  const [selectedService, setSelectedService] = useState(null);
  const [incidentsRefresh, setIncidentsRefresh] = useState(0);
  const [rcaHistory, setRcaHistory] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [metricsError, setMetricsError] = useState("");
  const [liveMonitoring, setLiveMonitoring] = useState(false);
  const [liveStatus, setLiveStatus] = useState(null);
  const [liveError, setLiveError] = useState("");
  const [evaluationSummary, setEvaluationSummary] = useState(null);
  const [evaluationLoading, setEvaluationLoading] = useState(false);
  const [evaluationError, setEvaluationError] = useState("");
  const rcaLoadingRef = useRef(false);
  const lastAutoRunRef = useRef("");
useEffect(() => {
  setActivePage("Overview");
  setLiveMonitoring(false);
  setLiveStatus(null);
  setLiveError("");
  lastAutoRunRef.current = "";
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

        const list = allApplications
          .filter((item) => item.application_id !== "rootiq-normal-demo")
          .sort((a, b) => {
            if (a.application_id === DEFAULT_APPLICATION_ID) return -1;
            if (b.application_id === DEFAULT_APPLICATION_ID) return 1;
            return String(a.name || a.application_id).localeCompare(String(b.name || b.application_id));
          });

        if (!list.length) {
          throw new Error(
            "No applications were found in the applications API."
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
    setMetrics(null);
    setMetricsError("");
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

  async function loadTopology() {
    if (!applicationId) return;
    setTopologyLoading(true);
    setTopologyError("");
    try {
      const response = await axios.get(
        `/api/v1/services/${encodeURIComponent(applicationId)}/topology`
      );
      setTopology({
        nodes: safeArray(response.data?.nodes),
        dependencies: safeArray(response.data?.dependencies),
        relationship_counts: response.data?.relationship_counts || {},
      });
    } catch (error) {
      setTopologyError(
        error.response?.data?.detail || error.message || "Could not load topology."
      );
      setTopology({ nodes: [], dependencies: [] });
    } finally {
      setTopologyLoading(false);
    }
  }

  useEffect(() => {
    if (!applicationId) return;
    loadTopology();
    axios
      .get(`/api/v1/rca/${encodeURIComponent(applicationId)}/history`, {
        params: { limit: 10 },
      })
      .then((response) => setRcaHistory(safeArray(response.data?.items)))
      .catch(() => setRcaHistory([]));
  }, [applicationId, rcaResult]);

  // Authoritative backend counts for every KPI shown in the dashboard.
  useEffect(() => {
    if (!applicationId) return undefined;
    let cancelled = false;
    setMetricsLoading(true);
    setMetricsError("");

    axios
      .get(`/api/v1/metrics/${encodeURIComponent(applicationId)}`)
      .then((response) => {
        if (!cancelled) setMetrics(response.data || null);
      })
      .catch((error) => {
        if (!cancelled) {
          setMetrics(null);
          setMetricsError(
            error.response?.data?.detail ||
            error.message ||
            "Could not load data consistency metrics."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setMetricsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [applicationId, rcaResult, incidentsRefresh]);

  // Load the latest stored diagnosis so counts are visible after a refresh.
  useEffect(() => {
    if (!applicationId) return undefined;
    let cancelled = false;

    axios
      .get(`/api/v1/rca/${encodeURIComponent(applicationId)}/latest`)
      .then((response) => {
        if (cancelled) return;
        const run = response.data?.run;
        if (run?.diagnosis) {
          setRcaResult({
            application_id: applicationId,
            status: "analysis_completed",
            run_id: run.run_id,
            incident_id: run.incident_id || null,
            diagnosis: run.diagnosis,
          });
          setLastRunAt(run.created_at ? new Date(run.created_at) : null);
        }
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [applicationId]);

  useEffect(() => {
    if (!liveMonitoring || !applicationId) return undefined;
    let cancelled = false;

    async function pollMonitoring() {
      try {
        const response = await axios.get(
          `/api/v1/monitoring/${encodeURIComponent(applicationId)}`
        );
        if (cancelled) return;
        const data = response.data || {};
        setLiveStatus(data);
        setLiveError("");
        if (data.needs_analysis && data.can_analyze) {
          const key = `${data.total_records}:${data.baseline_records}:${data.incident_records}:${data.latest_run?.run_id || "none"}`;
          if (lastAutoRunRef.current !== key && !rcaLoadingRef.current) {
            lastAutoRunRef.current = key;
            runRcaAnalysis();
          }
        }
      } catch (error) {
        if (!cancelled) {
          setLiveError(
            error.response?.data?.detail ||
            error.message ||
            "Live monitoring check failed."
          );
        }
      }
    }

    pollMonitoring();
    const timer = window.setInterval(pollMonitoring, 5000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [liveMonitoring, applicationId]);

  useEffect(() => {
    if (activePage !== "Analytics") return undefined;
    let cancelled = false;
    setEvaluationLoading(true);
    setEvaluationError("");
    axios
      .get("/api/v1/evaluation/summary")
      .then((response) => {
        if (!cancelled) setEvaluationSummary(response.data || null);
      })
      .catch((error) => {
        if (!cancelled) {
          setEvaluationSummary(null);
          setEvaluationError(
            error.response?.data?.detail ||
            error.message ||
            "Could not load evaluation results."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setEvaluationLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activePage]);

  const selectedApplication = applications.find(
    (item) => item.application_id === applicationId
  );

  const applicationName = selectedApplication
    ? applicationDisplayName(selectedApplication)
    : applicationDisplayName({ application_id: applicationId });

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

  const storedMetrics = metrics?.stored || null;
  const latestRunMetrics = metrics?.latest_run || null;
  const incidentBreakdown = metrics?.incident_breakdown || null;
  const storedTotalRecords = storedMetrics?.total_records ?? telemetryRecords.length;
  const baselineRecordCount = storedMetrics?.baseline_records ?? null;
  const incidentInputCount = storedMetrics?.incident_records ?? null;
  const anomalyObservationCount = latestRunMetrics?.anomaly_observations ?? null;
  const servicesAnalyzedCount = latestRunMetrics?.services_analyzed ?? null;

  const anomalies = safeArray(diagnosis.anomalies);
  const candidates = safeArray(diagnosis.probable_root_causes);
  const recommendations = safeArray(diagnosis.recommendations);
  const storedDetectedProblems = safeArray(diagnosis.detected_problems);
  const detectedProblems = storedDetectedProblems.length
    ? storedDetectedProblems
    : buildFallbackProblems(anomalies, diagnosis.evidence);
  const verification = diagnosis.verification || null;
  const diagnosticLimitations = safeArray(diagnosis.diagnostic_limitations);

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

    return anomalies.filter((item) => {
      if (anomalyService !== "all" && item.service !== anomalyService) return false;
      if (anomalySeverity !== "all" && item.anomaly_severity !== anomalySeverity) return false;
      if (anomalyMetric !== "all" && item.metric !== anomalyMetric) return false;
      if (!query) return true;
      return `${item.service || ""} ${item.metric || ""} ${item.timestamp || ""}`
        .toLowerCase()
        .includes(query);
    });
  }, [anomalies, anomalySearch, anomalyService, anomalySeverity, anomalyMetric]);

  async function runRcaAnalysis() {
    rcaLoadingRef.current = true;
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
      setSelectedService(null);
      setIncidentsRefresh((value) => value + 1);
    } catch (error) {
      const detail = error.response?.data?.detail;

      setRcaError(
        typeof detail === "string"
          ? detail
          : (error.message || "RCA analysis failed.")
      );
    } finally {
      rcaLoadingRef.current = false;
      setRcaLoading(false);
    }
  }

  function toggleLiveMonitoring() {
    if (liveMonitoring) {
      setLiveStatus(null);
      setLiveError("");
    }
    setLiveMonitoring((current) => !current);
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
      ["Incident status", text(diagnosis.incident_status || diagnosis.status)],
      ["Incident severity", text(diagnosis.incident_severity || diagnosis.severity)],
      ["Severity basis", text(diagnosis.severity_basis)],
      ["Input records", text(metadata.input_records)],
      ["Baseline records", text(metadata.baseline_records)],
      ["Detected anomaly observations", totalAnomalies],
      ["Services analyzed", services.length],
      ["Dependency relationships", text(metadata.dependency_relationships)],
    ]
  );

  addParagraph(
    `Summary: ${text(diagnosis.summary || rcaResult?.summary)}`
  );
  addParagraph(`Problem detected: ${text(diagnosis.problem_detected)}`);
  addParagraph(`Affected services: ${affectedServices}`);

  // 3. Detected problems and anomaly summary
  addSection(
    "03. Detected Problems and Anomalies",
    `A total of ${totalAnomalies} anomaly observation(s) were identified. The following table groups observations by service and metric instead of listing every individual timestamp.`
  );

  const pdfProblems = safeArray(diagnosis.detected_problems).length
    ? safeArray(diagnosis.detected_problems)
    : buildFallbackProblems(anomalies, diagnosis.evidence);

  addTable(
    ["Service", "Problem", "Kind", "Observations", "Severity"],
    pdfProblems.map((problem) => [
      text(problem.service),
      text(problem.problem),
      problem.kind === "failure" ? "Failure" : "Metric anomaly",
      text(problem.observation_count),
      text(problem.max_severity),
    ])
  );

  addTable(
    ["Service", "Metric", "Observations"],
    anomalyRows
  );

  pdfProblems.slice(0, 12).forEach((problem) => {
    const guidance = resolveProblemGuidance(problem, recommendations, candidates);
    addParagraph(
      `${text(problem.service)} / ${text(problem.metric || problem.operation || "signal")} — ${text(problem.problem)}`,
      9
    );
    addParagraph(`Probable cause: ${text(guidance.cause, "Not available for this run.")}`, 8);
    addParagraph(`How to rectify: ${text(guidance.action, "Not available for this run.")}`, 8);
    safeArray(guidance.steps).slice(0, 5).forEach((step, stepIndex) => {
      addParagraph(`   ${stepIndex + 1}. ${text(step)}`, 7);
    });
    safeArray(guidance.verificationSteps).slice(0, 3).forEach((step, stepIndex) => {
      addParagraph(`   Verify ${stepIndex + 1}: ${text(step)}`, 7);
    });
  });

  // 4. Root cause candidates
  addSection(
    "04. Probable Root-Cause Candidates",
    "Candidates are ranked using relative heuristic scores. Scores are not probabilities or proof of causation."
  );

  const candidateRows = candidates.map((candidate, index) => [
    index + 1,
    text(candidate.service),
    text(candidate.score),
    text(candidate.explanation || candidate.hypothesis || candidate.reason),
    text(candidate.uncertainty),
  ]);

  addTable(
    ["Rank", "Service", "Relative score", "Why identified", "Uncertainty"],
    candidateRows
  );

  candidates.forEach((candidate, index) => {
    const evidence = unique([
      ...safeArray(candidate.supporting_evidence),
      ...safeArray(candidate.reasons),
    ]);

    addParagraph(
      `${index + 1}. ${text(candidate.service)} — relative score ${text(candidate.score)}`
    );
    addParagraph(
      `Why identified: ${text(candidate.explanation || candidate.hypothesis)}`
    );
    addParagraph(
      `First abnormal evidence: ${text(candidate.first_abnormal_timestamp)}`
    );

    const selectedEvidence = evidence
      .slice(0, 5)
      .map((item) => [getEvidenceDescription(item)]);

    if (selectedEvidence.length) {
      addTable(["Selected supporting evidence"], selectedEvidence);
    } else {
      addParagraph("No supporting evidence details available.");
    }

    if (safeArray(candidate.contradictory_evidence).length) {
      addParagraph(`Contradictory evidence: ${safeArray(candidate.contradictory_evidence).join("; ")}`);
    }
    if (safeArray(candidate.missing_evidence).length) {
      addParagraph(`Missing evidence: ${safeArray(candidate.missing_evidence).join("; ")}`);
    }
    addParagraph(text(candidate.uncertainty), 8);
  });

  // 5. Source-code investigation
  addSection(
    "05. Source-Code Investigation",
    "Source context is shown only when supplied by telemetry. RootIQ does not invent file paths, line numbers or exceptions."
  );

  const sourceContext = diagnosis.source_context || {};
  let sourceLocations = safeArray(sourceContext.locations).filter(
    (location) => location.has_source_location
  );
  if (!sourceLocations.length) {
    sourceLocations = candidates.flatMap((candidate) =>
      safeArray(candidate.source_locations).filter((location) => location.has_source_location)
    );
  }

  if (sourceLocations.length) {
    addTable(
      ["Service", "File", "Function", "Exception", "Line", "Error code", "HTTP status", "Endpoint"],
      sourceLocations.map((location) => [
        text(location.service),
        text(location.file_path),
        text(location.function_name),
        text(location.exception_type),
        text(location.line_number),
        text(location.error_code),
        text(location.http_status),
        text(location.endpoint),
      ])
    );
    const withStack = sourceLocations.filter((location) => location.stack_trace);
    withStack.forEach((location) => {
      addParagraph(`${text(location.service)} stack trace: ${text(location.stack_trace)}`, 7);
    });
  } else {
    addParagraph(SOURCE_LOCATION_UNAVAILABLE_TEXT);
  }

  // 6. Recommended solutions
  addSection(
    "06. Recommended Solutions",
    "Probable explanations and actionable remediation steps generated from matched diagnostic rules and actual evidence. These are not confirmed fixes."
  );

  const recommendationRows = recommendations.map((item) => [
    text(item.related_service || item.service),
    text(item.priority),
    text(item.related_operation),
    text(item.problem_description || item.action || item.recommendation),
    text(item.recommended_action || item.action || item.recommendation),
    text(item.probable_reason || item.reason),
  ]);

  addTable(
    ["Service", "Priority", "Operation", "Problem", "Recommended Action", "Probable Reason"],
    recommendationRows
  );

  recommendations.forEach((item, index) => {
    addParagraph(
      `${index + 1}. ${text(item.related_service || item.service)} — ${text(item.problem_description || item.reason)}`
    );
    safeArray(item.troubleshooting_steps).forEach((step, stepIndex) => {
      addParagraph(`   ${stepIndex + 1}. ${text(step)}`, 8);
    });
    safeArray(item.verification_steps).forEach((step, stepIndex) => {
      addParagraph(`   Verify ${stepIndex + 1}: ${text(step)}`, 8);
    });
    if (item.source_location) {
      addParagraph(
        `   Source context: File ${text(item.source_location.file_path)}, Function ${text(item.source_location.function_name)}, Exception ${text(item.source_location.exception_type)}, Line ${text(item.source_location.line_number)}`,
        8
      );
    }
    if (item.uncertainty) addParagraph(`   Uncertainty: ${text(item.uncertainty)}`, 8);
  });

  // 7. Verification
  addSection(
    "07. Verification",
    "A rerun compares observations with the previous run. It does not prove that a problem is resolved."
  );
  const pdfVerification = diagnosis.verification || null;
  if (!pdfVerification) {
    addParagraph("No verification comparison is stored for this run.");
  } else if (!pdfVerification.available) {
    addParagraph(text(pdfVerification.reason || pdfVerification.summary));
  } else {
    addParagraph(text(pdfVerification.summary));
    addParagraph(text(pdfVerification.note));
    addTable(
      ["Service", "Signal", "Previous", "Current", "Status", "Note"],
      safeArray(pdfVerification.signals).map((signal) => [
        text(signal.service),
        text(signal.metric),
        text(signal.previous_count),
        text(signal.current_count),
        text(String(signal.status || "").replaceAll("_", " ")),
        text(signal.note),
      ])
    );
    if (safeArray(pdfVerification.new_signals).length) {
      addParagraph(
        `New signals: ${safeArray(pdfVerification.new_signals)
          .map((signal) => `${text(signal.service)} / ${text(signal.metric)}`)
          .join(", ")}`
      );
    }
  }

  // 8. AI explanation
  addSection(
    "08. AI-Generated Explanation",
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

  // 9. Limitations and disclaimer
  addSection("09. Diagnostic Limitations and Demonstration Disclaimer");

  const pdfLimitations = safeArray(diagnosis.diagnostic_limitations);
  if (pdfLimitations.length) {
    pdfLimitations.forEach((item) => addParagraph(`- ${text(item)}`, 8));
  }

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
    "RCA Investigation": "Review the incident summary, detected problems, root causes, source context, solutions, timeline and verification.",
    "Failure Simulator": "Run reproducible synthetic failures and check whether the RCA engine identifies the expected cause.",
    Settings: "Project configuration and integration details.",
    Help: "How to interpret RootIQ analysis results."
  };

  const runButton = (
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
  );

  function renderOverview() {
    return (
      <>
        <section className="hero-panel">
          <div className="hero-copy">
            <div className="hero-kicker">
              <span className="hero-pulse" />
              ROOT CAUSE INTELLIGENCE
            </div>

            <h2>Find the signal behind the failure.</h2>

            <p>
              Compare incident telemetry against a healthy baseline, identify unusual
              behaviour, and inspect evidence-backed root-cause candidates.
            </p>

            <div className="hero-actions">
              {runButton}
              <span className="hero-hint">
                <FiDatabase />
                Synthetic baseline + incident replay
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

        <Panel
          title="Real-time monitoring"
          subtitle="Polls stored telemetry and reruns analysis when new data arrives"
          action={
            <button
              type="button"
              className={`secondary-button live-panel-button ${liveMonitoring ? "active" : ""}`}
              onClick={toggleLiveMonitoring}
            >
              {liveMonitoring ? <FiActivity /> : <FiPlay />}
              {liveMonitoring ? "Monitoring on" : "Start live monitor"}
            </button>
          }
        >
          {liveError ? (
            <div className="error-banner">
              <FiAlertCircle />
              <div><strong>Live monitoring error</strong><p>{liveError}</p></div>
            </div>
          ) : (
            <>
              <div className="stats-grid">
                <StatCard
                  label="Monitor state"
                  value={liveMonitoring ? "Live" : "Paused"}
                  detail={liveMonitoring ? "Checks every 5 seconds" : "Turn on to poll for new telemetry"}
                  icon={FiActivity}
                  tone={liveMonitoring ? "green" : "violet"}
                />
                <StatCard
                  label="Stored records"
                  value={liveStatus?.total_records ?? storedTotalRecords ?? "—"}
                  detail="Current stored telemetry snapshot"
                  icon={FiDatabase}
                  tone="blue"
                />
                <StatCard
                  label="Latest telemetry time"
                  value={liveStatus?.latest_telemetry_timestamp ? formatTimestamp(liveStatus.latest_telemetry_timestamp) : "—"}
                  detail={liveStatus?.latest_signal ? `${liveStatus.latest_signal.service || "unknown"} · ${String(liveStatus.latest_signal.name || "signal").replaceAll("_", " ")}` : "Waiting for monitor check"}
                  icon={FiClock}
                  tone="amber"
                />
                <StatCard
                  label="Pending analysis"
                  value={liveStatus ? (liveStatus.needs_analysis ? "New data" : "Up to date") : "—"}
                  detail={liveStatus?.latest_run?.run_id ? `Latest run ${liveStatus.latest_run.run_id}` : "No stored RCA run yet"}
                  icon={FiShield}
                  tone={liveStatus?.needs_analysis ? "amber" : "green"}
                />
              </div>
              <p className="live-note">
                {liveMonitoring
                  ? "Live monitoring checks for new baseline or incident telemetry and reruns analysis once when stored data changes. " +
                    (liveStatus?.unanalyzed_incident_records
                      ? `${liveStatus.unanalyzed_incident_records} incident record(s) are not yet in the latest run.`
                      : "The latest RCA run matches current stored data.")
                  : "Live monitoring is off. The dashboard shows stored telemetry replay until you start it."}
              </p>
            </>
          )}
        </Panel>

        <Panel
          title="Service topology"
          subtitle="Dynamic 3D dependency view generated from backend telemetry"
          action={
            <button className="text-button" onClick={() => setActivePage("Services")}>
              Open services <FiChevronRight />
            </button>
          }
        >
          {topologyLoading ? (
            <div className="loading-banner"><FiLoader className="spin" /> Loading topology…</div>
          ) : topologyError ? (
            <div className="error-banner"><FiAlertCircle /><div><p>{topologyError}</p></div></div>
          ) : (
            <Topology3D
              nodes={topology.nodes}
              edges={topology.dependencies}
              anomalies={anomalies}
              candidates={candidates}
              incidentId={rcaResult?.incident_id}
              selectedService={selectedService}
              onSelectService={setSelectedService}
              height={320}
              compact
              theme={theme}
            />
          )}
        </Panel>

        <>
            <div className="stats-grid stats-grid-five">
              <StatCard
                label="Total telemetry records"
                value={storedTotalRecords ?? "—"}
                detail="Unique records stored for this application"
                icon={FiDatabase}
                tone="violet"
              />
              <StatCard
                label="Baseline reference records"
                value={baselineRecordCount ?? "—"}
                detail="Normal reference dataset"
                icon={FiLayers}
                tone="blue"
              />
              <StatCard
                label="Incident input records"
                value={incidentInputCount ?? "—"}
                detail="Records submitted to the RCA run"
                icon={FiAlertTriangle}
                tone="amber"
              />
              <StatCard
                label="Anomaly observations"
                value={anomalyObservationCount ?? "Not analyzed"}
                detail="Flagged observations, not separate incidents"
                icon={FiActivity}
                tone="amber"
              />
              <StatCard
                label="Services analyzed"
                value={servicesAnalyzedCount ?? "Not analyzed"}
                detail="Unique services in the analysis"
                icon={FiGitBranch}
                tone="green"
              />
            </div>

            <Panel
              title="Data consistency"
              subtitle="Backend validation of dataset counts for the loaded application"
            >
              {metricsError ? (
                <div className="error-banner">
                  <FiAlertCircle />
                  <div><strong>Metrics unavailable</strong><p>{metricsError}</p></div>
                </div>
              ) : metricsLoading && !metrics ? (
                <div className="loading-banner"><FiLoader className="spin" /> Loading metrics…</div>
              ) : (
                <ConsistencyPanel metrics={metrics} compact />
              )}
            </Panel>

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
            returned by the backend. Live monitoring polls stored telemetry for
            changes and reruns analysis; the demonstration dataset remains
            synthetic, not a production monitoring feed.
          </p>
        </div>
      </>
    );
  }

  function renderIncidents() {
    return (
      <>
        <Panel title="Incident history" subtitle="Stored RCA runs, status and developer feedback">
          <IncidentHistory
            applicationId={applicationId}
            refreshToken={incidentsRefresh}
            onSelectIncident={(incident) => {
              setRcaResult({
                application_id: incident.application_id,
                status: "loaded_from_history",
                run_id: incident.rca_run_id,
                incident_id: incident.incident_id,
                diagnosis: incident.diagnosis || {},
              });
              setLastRunAt(incident.created_at ? new Date(incident.created_at) : new Date());
              setActivePage("RCA Investigation");
            }}
          />
        </Panel>

        <div className="stats-grid stats-grid-five">
          <StatCard
            label="Incident input records"
            value={incidentBreakdown?.input_records ?? incidentInputCount ?? "—"}
            detail="Records supplied to the RCA run"
            icon={FiDatabase}
            tone="violet"
          />
          <StatCard
            label="Baseline reference records"
            value={incidentBreakdown?.baseline_records ?? baselineRecordCount ?? "—"}
            detail="Normal reference dataset"
            icon={FiLayers}
            tone="blue"
          />
          <StatCard
            label="Anomaly observations"
            value={incidentBreakdown?.anomaly_observations ?? "Not analyzed"}
            detail="Flagged scored observations"
            icon={FiAlertTriangle}
            tone="amber"
          />
          <StatCard
            label="Not flagged as anomalous"
            value={incidentBreakdown?.non_anomalous_observations ?? "—"}
            detail="Not flagged is not confirmed healthy"
            icon={FiActivity}
            tone="green"
          />
          <StatCard
            label="Event records not scored"
            value={incidentBreakdown?.event_records ?? "—"}
            detail="Used as failure evidence"
            icon={FiGitBranch}
            tone="violet"
          />
        </div>

        <Panel
          title="Dataset reconciliation"
          subtitle="How incident input records relate to detector observations"
        >
          {metricsError ? (
            <div className="error-banner">
              <FiAlertCircle />
              <div><strong>Metrics unavailable</strong><p>{metricsError}</p></div>
            </div>
          ) : incidentBreakdown ? (
            <>
              <div className="reconciliation-grid">
                <div>
                  <span>Incident input records</span>
                  <strong>{incidentBreakdown.input_records}</strong>
                  <small>
                    {incidentBreakdown.metric_records} metric records +{" "}
                    {incidentBreakdown.event_records} event records
                  </small>
                </div>
                <div>
                  <span>Detector observations</span>
                  <strong>{incidentBreakdown.detector_observations}</strong>
                  <small>Metric observations scored by the detector</small>
                </div>
                <div>
                  <span>Flagged anomalous</span>
                  <strong>{incidentBreakdown.anomaly_observations}</strong>
                  <small>Anomaly observations</small>
                </div>
                <div>
                  <span>Not flagged</span>
                  <strong>{incidentBreakdown.non_anomalous_observations}</strong>
                  <small>Not flagged by the detector</small>
                </div>
              </div>

              <div className="notice-card">
                <FiAlertCircle />
                <div>
                  <strong>How to read these counts</strong>
                  <p>
                    Baseline records are a separate normal reference dataset and do not need to match the incident size.
                    Incident input records are {incidentBreakdown.input_records}:{" "}
                    {incidentBreakdown.metric_records} metric records form{" "}
                    {incidentBreakdown.detector_observations} scored observations, and{" "}
                    {incidentBreakdown.event_records} event records are failure evidence that the detector does not score.{" "}
                    Of the {incidentBreakdown.detector_observations} scored observations,{" "}
                    {incidentBreakdown.anomaly_observations} were flagged and{" "}
                    {incidentBreakdown.non_anomalous_observations} were not flagged.
                    Not flagged does not mean confirmed healthy. Anomaly observations are not separate incidents.
                  </p>
                </div>
              </div>

              <ConsistencyPanel metrics={metrics} />
            </>
          ) : (
            <EmptyState
              icon={FiDatabase}
              title="Anomaly breakdown not available"
              description={
                metrics?.latest_run && !metrics.latest_run.matches_current_stored_data
                  ? "Stored telemetry changed after the latest RCA run. Run analysis again to refresh the counts."
                  : "Run RCA analysis to compare incident input records with detector observations."
              }
              action={runButton}
            />
          )}
        </Panel>

        <Panel title="Incident data" subtitle="What the current API provides">
          {hasAnalysis ? (
            <>
              <div className="notice-card">
                <FiInfoIcon />
                <div>
                  <strong>Each RCA run creates a persistent incident record.</strong>
                  <p>
                    The table above lists stored incidents from the backend.
                    Select an incident to load its stored diagnosis into the
                    investigation workspace, or update its lifecycle status
                    and add developer feedback.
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
                  <strong>{incidentBreakdown?.input_records ?? incidentInputCount ?? "—"}</strong>
                </div>
                <div>
                  <span>Baseline input records</span>
                  <strong>{incidentBreakdown?.baseline_records ?? baselineRecordCount ?? "—"}</strong>
                </div>
                <div>
                  <span>Anomaly observations</span>
                  <strong>{incidentBreakdown?.anomaly_observations ?? "—"}</strong>
                </div>
                <div>
                  <span>Not flagged as anomalous</span>
                  <strong>{incidentBreakdown?.non_anomalous_observations ?? "—"}</strong>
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
            label="Anomaly observations"
            value={anomalyObservationCount ?? "—"}
            detail="Flagged scored observations from the latest RCA run"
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
            <div className="anomaly-filters">
              <select value={anomalyService} onChange={(e) => setAnomalyService(e.target.value)} aria-label="Filter by service">
                <option value="all">All services</option>
                {serviceCounts.map((item) => (
                  <option key={item.label} value={item.label}>{item.label}</option>
                ))}
              </select>
              <select value={anomalyMetric} onChange={(e) => setAnomalyMetric(e.target.value)} aria-label="Filter by metric">
                <option value="all">All metrics</option>
                {metricCounts.map((item) => (
                  <option key={item.label} value={item.label}>{item.label}</option>
                ))}
              </select>
              <select value={anomalySeverity} onChange={(e) => setAnomalySeverity(e.target.value)} aria-label="Filter by severity">
                <option value="all">All severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
              <div className="search-field">
                <FiSearch />
                <input
                  value={anomalySearch}
                  onChange={(event) => setAnomalySearch(event.target.value)}
                  placeholder="Search evidence…"
                />
              </div>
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
              anomaly observations with baseline median, robust z-score and
              severity from the anomaly detector.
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
            value={servicesAnalyzedCount ?? "—"}
            detail="Unique services in the analysis"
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

              <div className="dependency-graph-panel topology-panel-wide">
                <div className="panel-heading">
                  <div>
                    <h3>3D Service Dependency Topology</h3>
                    <p>
                      Generated from backend topology data. Declared, observed
                      and inferred relationships are shown separately.
                    </p>
                  </div>
                </div>

                {topologyLoading ? (
                  <div className="loading-banner"><FiLoader className="spin" /> Loading topology…</div>
                ) : topologyError ? (
                  <div className="error-banner">
                    <FiAlertCircle />
                    <div><strong>Topology unavailable</strong><p>{topologyError}</p></div>
                  </div>
                ) : (
                  <Topology3D
                    nodes={topology.nodes}
                    edges={topology.dependencies}
                    anomalies={anomalies}
                    candidates={candidates}
                    incidentId={rcaResult?.incident_id}
                    selectedService={selectedService}
                    onSelectService={setSelectedService}
                    height={480}
                    theme={theme}
                  />
                )}

                <p className="dependency-total">
                  {topology.nodes.length} services · {topology.dependencies.length} relationships
                  {" · "}declared {topology.relationship_counts?.declared ?? 0}
                  {" · "}observed {topology.relationship_counts?.observed ?? 0}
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
            value={anomalyObservationCount ?? "—"}
            detail="Flagged scored observations from the latest RCA run"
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

        <Panel
          title="Performance evaluation"
          subtitle="Saved offline evaluation from evaluation/evaluate_scenarios.py"
        >
          {evaluationError ? (
            <div className="error-banner">
              <FiAlertCircle />
              <div><strong>Evaluation unavailable</strong><p>{evaluationError}</p></div>
            </div>
          ) : evaluationLoading && !evaluationSummary ? (
            <div className="loading-banner"><FiLoader className="spin" /> Loading evaluation results…</div>
          ) : evaluationSummary?.available ? (
            <>
              <div className="stats-grid stats-grid-five">
                <StatCard
                  label="Root cause Top-1"
                  value={formatPercent(evaluationSummary.top1_accuracy)}
                  detail={`Top-3 ${formatPercent(evaluationSummary.top3_accuracy)} · ${evaluationSummary.total_runs || 0} controlled runs`}
                  icon={FiShield}
                  tone="green"
                />
                <StatCard
                  label="Anomaly precision"
                  value={formatPercent(evaluationSummary.anomaly_precision)}
                  detail={`Recall ${formatPercent(evaluationSummary.anomaly_recall)} · F1 ${formatPercent(evaluationSummary.anomaly_f1)}`}
                  icon={FiActivity}
                  tone="blue"
                />
                <StatCard
                  label="False-positive rate"
                  value={formatPercent(evaluationSummary.false_positive_rate)}
                  detail="Normal observations flagged as anomalies"
                  icon={FiAlertTriangle}
                  tone="amber"
                />
                <StatCard
                  label="Mean detection time"
                  value={evaluationSummary.detection_time_mean_seconds !== null && evaluationSummary.detection_time_mean_seconds !== undefined ? `${evaluationSummary.detection_time_mean_seconds} s` : "—"}
                  detail="First true positive after fault onset"
                  icon={FiClock}
                  tone="violet"
                />
                <StatCard
                  label="Detector latency"
                  value={evaluationSummary.detector_latency_mean_ms !== null && evaluationSummary.detector_latency_mean_ms !== undefined ? `${evaluationSummary.detector_latency_mean_ms} ms` : "—"}
                  detail="Mean prediction time per run"
                  icon={FiZap}
                  tone="green"
                />
              </div>
              <div className="evaluation-grid">
                {Object.entries(evaluationSummary.per_scenario || {}).map(([name, item]) => (
                  <div key={name}>
                    <strong>{String(name).replaceAll("_", " ")}</strong>
                    <small>
                      Top-1 {formatPercent(item.top1_accuracy)} · Precision {formatPercent(item.anomaly_precision)} · Recall {formatPercent(item.anomaly_recall)} · FPR {formatPercent(item.false_positive_rate)}
                    </small>
                  </div>
                ))}
              </div>
              <p className="live-note">
                Saved results from <code>{evaluationSummary.source}</code>. These are controlled synthetic checks, not live production accuracy.
              </p>
            </>
          ) : (
            <EmptyState
              icon={FiBarChart2}
              title="No saved evaluation results"
              description={evaluationSummary?.note || "Run evaluation/evaluate_scenarios.py to generate the evaluation summary."}
            />
          )}
        </Panel>

        <Panel
          title="Historical RCA runs"
          subtitle="Live run history returned by the backend for this application"
        >
          {rcaHistory.length ? (
            <div className="history-list">
              {rcaHistory.map((run) => (
                <div className="history-row" key={run.run_id}>
                  <code>{run.run_id}</code>
                  <span>{formatTimestamp(run.created_at)}</span>
                  <strong>{run.top_candidate || "insufficient evidence"}</strong>
                  <span className="muted-mini">{run.incident_status || "—"}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted-empty">No stored RCA runs yet.</p>
          )}
        </Panel>

        <div className="provenance-note">
          <FiInfoIcon />
          <p>
            These analytics are computed from records returned by the RCA API.
            The offline performance evaluation shows saved results from
            <code>evaluation/evaluate_scenarios.py</code>, including anomaly
            precision, recall, false-positive rate, detection time and ranking
            accuracy. These are controlled synthetic checks, not fabricated
            live production metrics.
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
            <Panel
              title="Incident summary"
              subtitle="Status, affected scope, anomaly count, severity and last analysis time"
            >
              <div className="detail-grid investigation-summary-grid">
                <div>
                  <span>Incident status</span>
                  <strong>{diagnosis.incident_status || rcaResult.status || "completed"}</strong>
                  <small className="tile-note">{diagnosis.summary || "Analysis completed"}</small>
                </div>
                <div>
                  <span>Affected application</span>
                  <strong>{applicationName}</strong>
                  <small className="tile-note">{applicationId}</small>
                </div>
                <div>
                  <span>Affected services</span>
                  <strong>{services.length ? services.join(", ") : "None identified"}</strong>
                  <small className="tile-note">{diagnosis.evidence_count ?? 0} evidence item(s)</small>
                </div>
                <div>
                  <span>Anomaly observations</span>
                  <strong>{anomalies.length}</strong>
                  <small className="tile-note">Flagged observations, not separate incidents</small>
                </div>
                <div>
                  <span>Severity</span>
                  <strong>
                    <span className={`severity-chip severity-${diagnosis.incident_severity || diagnosis.severity || "unknown"}`}>
                      {diagnosis.incident_severity || diagnosis.severity || "unknown"}
                    </span>
                  </strong>
                  <small className="tile-note">
                    {diagnosis.severity_basis || "Severity is based on observed anomaly and failure evidence."}
                  </small>
                </div>
                <div>
                  <span>Last analysis time</span>
                  <strong>{formatTimestamp(lastRunAt)}</strong>
                  <small className="tile-note">
                    {rcaResult?.incident_id ? `Incident ${rcaResult.incident_id}` : "No stored incident id"}
                  </small>
                </div>
              </div>
            </Panel>

            {diagnosis.incident_status === "insufficient_evidence" || diagnosis.incident_status === "insufficient_baseline" || diagnosis.incident_status === "no_anomalies_detected" ? (
              <div className="notice-card">
                <FiAlertTriangle />
                <div>
                  <strong>
                    {diagnosis.incident_status === "no_anomalies_detected"
                      ? "No anomalies detected"
                      : "Insufficient evidence"}
                  </strong>
                  <p>
                    {diagnosis.root_cause_assessment?.reason || diagnosis.summary ||
                      "The engine did not find enough evidence to rank a root cause."}
                  </p>
                </div>
              </div>
            ) : null}

            <Panel
              title="Detected problems"
              subtitle="Actual anomaly observations and failure evidence grouped by service and signal"
            >
              {detectedProblems.length ? (
                <div className="detected-problem-list">
                  {detectedProblems.map((problem, index) => {
                    const isFailureProblem = problem.kind === "failure";
                    const guidance = resolveProblemGuidance(problem, recommendations, candidates);
                    return (
                      <article
                        className={`detected-problem ${isFailureProblem ? "failure" : "anomaly"}`}
                        key={problem.problem_id || `${problem.service}-${problem.metric || problem.operation}-${index}`}
                      >
                        <div className="detected-problem-top">
                          <span className={`timeline-kind ${isFailureProblem ? "failure" : "anomaly"}`}>
                            {isFailureProblem ? "failure" : "metric anomaly"}
                          </span>
                          <strong>{problem.service || "unknown service"}</strong>
                          <span className="detected-problem-signal">
                            {String(problem.metric || problem.operation || "signal").replaceAll("_", " ")}
                          </span>
                          {problem.max_severity && (
                            <span className={`severity-chip severity-${problem.max_severity}`}>
                              {problem.max_severity}
                            </span>
                          )}
                          <span className="detected-problem-count">
                            {problem.observation_count ?? 0} observation(s)
                          </span>
                        </div>
                        <p className="detected-problem-summary">{problem.problem}</p>
                        {guidance.evidenceLines.length > 0 && (
                          <div className="problem-evidence-block">
                            <span className="problem-block-label">Evidence</span>
                            <ul className="problem-evidence-list">
                              {guidance.evidenceLines.slice(0, 2).map((line, lineIndex) => (
                                <li key={lineIndex}>{String(line)}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        <div className="problem-guidance-grid">
                          <div className="problem-guidance-block cause">
                            <span className="problem-block-label">Probable cause</span>
                            <p>
                              {guidance.cause ||
                                "No probable cause is stored for this run. Run analysis again to refresh field guidance."}
                            </p>
                            {guidance.why && <small>{guidance.why}</small>}
                          </div>
                          <div className="problem-guidance-block fix">
                            <span className="problem-block-label">How to rectify</span>
                            <p>
                              {guidance.action ||
                                "No rectification guidance is stored for this run. Run analysis again to refresh field guidance."}
                            </p>
                            {guidance.steps.length > 0 && (
                              <details className="problem-steps">
                                <summary>Rectification steps ({guidance.steps.length})</summary>
                                <ol>
                                  {guidance.steps.map((step, stepIndex) => (
                                    <li key={stepIndex}>{String(step)}</li>
                                  ))}
                                </ol>
                              </details>
                            )}
                          </div>
                        </div>
                        <div className="problem-footer-row">
                          {guidance.ruleLabel && (
                            <span className="rule-chip">{guidance.ruleLabel}</span>
                          )}
                          {guidance.confidence && (
                            <span className={`confidence-chip confidence-${String(guidance.confidence).toLowerCase()}`}>
                              {guidance.confidence} confidence
                            </span>
                          )}
                          {guidance.candidate?.rank && (
                            <span className="problem-rank">Root-cause candidate #{guidance.candidate.rank}</span>
                          )}
                          <span>First: {formatTimestamp(problem.first_observed_at)}</span>
                          <span>Last: {formatTimestamp(problem.last_observed_at)}</span>
                        </div>
                        {guidance.verificationSteps.length > 0 && (
                          <details className="problem-steps">
                            <summary>How to verify the fix ({guidance.verificationSteps.length})</summary>
                            <ol>
                              {guidance.verificationSteps.map((step, stepIndex) => (
                                <li key={stepIndex}>{String(step)}</li>
                              ))}
                            </ol>
                          </details>
                        )}
                        {guidance.sourceLocation && (
                          <small className="problem-source-note">
                            Source context: {formatSourceLocation(guidance.sourceLocation)}
                          </small>
                        )}
                        {guidance.uncertainty && (
                          <small className="problem-uncertainty">{guidance.uncertainty}</small>
                        )}
                      </article>
                    );
                  })}
                </div>
              ) : (
                <p className="muted-empty">
                  No anomaly observations or failure events were detected in this analysis.
                </p>
              )}
            </Panel>

            <Panel
              title="Root-cause analysis"
              subtitle="Ranked probable candidates with why they were identified, supporting evidence, timeline and uncertainty"
            >
              <CandidateList candidates={candidates} />
            </Panel>

            <Panel
              title="Source-code investigation"
              subtitle="File path, function, exception, line and stack trace appear only when supplied by telemetry"
            >
              <SourceCodeContent diagnosis={diagnosis} candidates={candidates} />
            </Panel>

            <Panel
              title="Recommended solutions"
              subtitle="Actionable remediation from matched diagnostic rules and actual evidence"
            >
              <RecommendationList recommendations={recommendations} />
            </Panel>

            <Panel
              title="Incident timeline"
              subtitle="Sequence of observed anomaly and failure evidence sorted by timestamp"
            >
              <TimelineContent timeline={diagnosis.timeline} />
            </Panel>

            {safeArray(diagnosis.failure_propagation?.sequence).length > 0 && (
              <Panel
                title="Failure propagation sequence"
                subtitle={diagnosis.failure_propagation.note || "Possible propagation inferred from dependency edges and timing"}
              >
                <div className="propagation-chain">
                  {diagnosis.failure_propagation.sequence.map((stage, index) => (
                    <div className={`propagation-stage ${stage.evidence_kind}`} key={`${stage.service}-${index}`}>
                      <div className="propagation-index">{index + 1}</div>
                      <div className="propagation-body">
                        <div className="propagation-topline">
                          <strong>{stage.service}</strong>
                          <span className={`stage-kind ${stage.evidence_kind}`}>{stage.evidence_kind}</span>
                          {stage.delta_seconds_from_previous !== null && stage.delta_seconds_from_previous !== undefined && index > 0 && (
                            <span className="stage-delta">+{Math.round(stage.delta_seconds_from_previous)}s</span>
                          )}
                        </div>
                        <p>{stage.note || `${stage.evidence_count} evidence item(s) observed`}</p>
                        {stage.link_kind?.length > 0 && (
                          <small>Dependency link: {stage.link_kind.join(", ")}</small>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </Panel>
            )}

            {safeArray(diagnosis.temporal_analysis?.onset_deltas).length > 0 && (
              <Panel
                title="Anomaly onset timing"
                subtitle="Time differences between service-wise first abnormal observations"
              >
                <div className="onset-list">
                  {diagnosis.temporal_analysis.onset_deltas.slice(0, 6).map((item, index) => (
                    <div className="onset-row" key={index}>
                      <span>{item.earlier_service}</span>
                      <strong>→ {item.later_service}</strong>
                      <small>+{Math.round(item.delta_seconds)}s</small>
                    </div>
                  ))}
                </div>
              </Panel>
            )}

            <Panel
              title="Verification"
              subtitle="Compare previously abnormal signals with the current run"
            >
              <VerificationContent
                verification={verification}
                hasAnalysis={hasAnalysis}
                runButton={runButton}
              />
            </Panel>

            <Panel
              title="AI-generated explanation"
              subtitle={
                explanation.model
                  ? `Generated with ${explanation.model}`
                  : "Natural-language interpretation of the structured diagnosis"
              }
            >
              {explanation.explanation ? (
                <>
                  {explanation.fallback && (
                    <p className="muted-note">
                      The language model was unavailable. This deterministic report is built from the structured RCA findings.
                    </p>
                  )}
                  <Explanation value={explanation.explanation} />
                </>
              ) : (
                <EmptyState
                  icon={FiZap}
                  title="AI explanation unavailable"
                  description="Structured RCA findings are still available above."
                />
              )}
            </Panel>

            {diagnosticLimitations.length > 0 && (
              <Panel
                title="Diagnostic limitations"
                subtitle="What this analysis cannot confirm from the supplied telemetry"
              >
                <ul className="limitation-list">
                  {diagnosticLimitations.map((item, index) => (
                    <li key={index}>{String(item)}</li>
                  ))}
                </ul>
              </Panel>
            )}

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

  function renderSimulator() {
    return (
      <>
        <SimulatorPanel
          onSimulationComplete={() => setIncidentsRefresh((value) => value + 1)}
        />
        <Panel
          title="Simulation and analysis incidents"
          subtitle="All stored incidents, including isolated simulation runs"
        >
          <IncidentHistory
            applicationId={null}
            refreshToken={incidentsRefresh}
            onSelectIncident={(incident) => {
              setRcaResult({
                application_id: incident.application_id,
                status: "loaded_from_history",
                run_id: incident.rca_run_id,
                incident_id: incident.incident_id,
                diagnosis: incident.diagnosis || {},
              });
              setLastRunAt(new Date());
              setActivePage("RCA Investigation");
            }}
          />
        </Panel>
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

        <h4 className="subsection-heading">Appearance</h4>
        <div className="settings-row">
          <div>
            <strong>Theme</strong>
            <span>Choose light or dark mode. The preference is saved in this browser.</span>
          </div>
          {onToggleTheme && (
            <button type="button" className="secondary-button" onClick={onToggleTheme}>
              {theme === "dark" ? <FiSun /> : <FiMoon />}
              {theme === "dark" ? "Switch to light" : "Switch to dark"}
            </button>
          )}
        </div>

        {metrics?.definitions && (
          <>
            <h4 className="subsection-heading">Metric definitions</h4>
            <div className="definition-grid">
              {Object.entries(metrics.definitions).map(([key, text]) => (
                <div key={key}>
                  <code>{key.replaceAll("_", " ")}</code>
                  <p>{text}</p>
                </div>
              ))}
            </div>
          </>
        )}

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
                healthy baseline and returns a diagnosis.
              </p>
            </div>
          </article>

          <article>
            <span>02</span>
            <div>
              <strong>Inspect detected problems</strong>
              <p>
                Review the anomaly observations, failure events, affected
                services and incident timeline returned by the engine.
              </p>
            </div>
          </article>

          <article>
            <span>03</span>
            <div>
              <strong>Review root causes and source context</strong>
              <p>
                Scores are relative heuristic rankings, not probabilities.
                Source file, function and line appear only when telemetry
                supplies them.
              </p>
            </div>
          </article>

          <article>
            <span>04</span>
            <div>
              <strong>Follow recommended solutions</strong>
              <p>
                Use the probable reason, ordered troubleshooting steps and
                verification procedure as investigation leads. They are not
                confirmed fixes.
              </p>
            </div>
          </article>

          <article>
            <span>05</span>
            <div>
              <strong>Verify with a rerun</strong>
              <p>
                Run the analysis again to compare previously abnormal signals.
                A rerun shows improvement or persistence; it does not prove
                that the problem is resolved.
              </p>
            </div>
          </article>
        </div>

        <div className="provenance-note">
          <FiInfoIcon />
          <p>
            The demo uses synthetic telemetry. Live monitoring polls stored
            telemetry changes and reruns analysis; it is not a production
            monitoring agent.
          </p>
        </div>
      </Panel>
    );
  }

  const pageRenderer = {
    Overview: renderOverview,
    Incidents: renderIncidents,
    Anomalies: renderAnomalies,
    Services: renderServices,
    Analytics: renderAnalytics,
    "RCA Investigation": renderInvestigation,
    "Failure Simulator": renderSimulator,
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
              onClick={onReturnHome}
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

            <button
              type="button"
              className={`theme-toggle live-toggle ${liveMonitoring ? "active" : ""}`}
              onClick={toggleLiveMonitoring}
              aria-label={liveMonitoring ? "Stop live monitoring" : "Start live monitoring"}
              title={liveMonitoring ? "Stop live monitoring" : "Start live monitoring"}
            >
              {liveMonitoring ? <FiActivity /> : <FiPlay />}
              <span>{liveMonitoring ? "Live on" : "Live monitor"}</span>
            </button>

            {onToggleTheme && (
              <button
                type="button"
                className="theme-toggle"
                onClick={onToggleTheme}
                aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
                title={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              >
                {theme === "dark" ? <FiSun /> : <FiMoon />}
                <span>{theme === "dark" ? "Light" : "Dark"}</span>
              </button>
            )}

            <label
              className="application-picker"
              aria-label="Select application"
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
                    {applicationDisplayName(item)} · {item.application_id}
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
                activePage !== "Failure Simulator" &&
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

function Welcome({ onGetStarted, theme = "light", onToggleTheme }) {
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
        {onToggleTheme && (
          <button
            type="button"
            className="theme-toggle welcome-theme-toggle"
            onClick={onToggleTheme}
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          >
            {theme === "dark" ? <FiSun /> : <FiMoon />}
            <span>{theme === "dark" ? "Light" : "Dark"}</span>
          </button>
        )}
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
          RootIQ investigates incident telemetry against a healthy baseline,
          detects unusual patterns, and explains probable root causes with
          evidence, source context and actionable remediation steps.
        </p>

        <button
          className="welcome-primary"
          onClick={() => onGetStarted(DEFAULT_APPLICATION_ID)}
        >
          Start investigation <FiChevronRight />
        </button>

        <div className="welcome-trust-row">
          <span><FiShield /> Evidence-first analysis</span>
          <span><FiGitBranch /> Source-aware investigation</span>
          <span><FiDatabase /> Baseline comparison</span>
        </div>
      </section>

      <footer className="welcome-footer">
        © 2026 RootIQ · Intelligent Root Cause Analysis
        <span>Incident investigation platform</span>
      </footer>
    </main>
  );
}

function readStoredTheme() {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Ignore storage access errors and use the light default.
  }
  return "light";
}

function App() {
  const [selectedApplicationId, setSelectedApplicationId] = useState(null);
  const [theme, setTheme] = useState(readStoredTheme);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Theme still applies for this session when storage is unavailable.
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", theme === "dark" ? "#211F1C" : "#F5F0E8");
    }
  }, [theme]);

  const toggleTheme = () => setTheme((current) => (current === "dark" ? "light" : "dark"));

  if (!selectedApplicationId) {
    return (
      <>
        <GalaxyBackground theme={theme} />
        <Welcome
          onGetStarted={setSelectedApplicationId}
          theme={theme}
          onToggleTheme={toggleTheme}
        />
      </>
    );
  }

  return (
    <>
      <GalaxyBackground theme={theme} />
      <Dashboard
        initialApplicationId={selectedApplicationId}
        onReturnHome={() => setSelectedApplicationId(null)}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
    </>
  );
}

export default App;
