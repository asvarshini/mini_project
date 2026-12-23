import { useEffect, useState } from "react";
import axios from "axios";
import { FiCheckCircle, FiClock, FiRefreshCw } from "react-icons/fi";

const STATUSES = ["open", "investigating", "mitigated", "resolved", "closed"];

export default function IncidentHistory({ applicationId, refreshToken, onSelectIncident }) {
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(null);
  const [feedback, setFeedback] = useState({ rating: "", comment: "" });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const params = { limit: 25 };
      if (applicationId) params.application_id = applicationId;
      const response = await axios.get("/api/v1/incidents", { params });
      setIncidents(response.data?.items || []);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "Could not load incidents.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [applicationId, refreshToken]);

  async function updateStatus(incidentId, status) {
    try {
      await axios.patch(`/api/v1/incidents/${incidentId}/status`, { status });
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "Could not update status.");
    }
  }

  async function submitFeedback(incidentId) {
    try {
      await axios.post(`/api/v1/incidents/${incidentId}/feedback`, {
        rating: feedback.rating ? Number(feedback.rating) : undefined,
        comment: feedback.comment || undefined,
      });
      setEditing(null);
      setFeedback({ rating: "", comment: "" });
      await load();
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "Could not save feedback.");
    }
  }

  return (
    <div className="incident-history">
      <div className="incident-history-head">
        <div>
          <h3>Persistent incident records</h3>
          <p>Stored RCA runs, lifecycle status and developer feedback.</p>
        </div>
        <button type="button" className="tiny-button" onClick={load} disabled={loading}>
          <FiRefreshCw className={loading ? "spin" : ""} /> Refresh
        </button>
      </div>

      {error && <div className="error-banner"><FiCheckCircle /><div><p>{error}</p></div></div>}

      {!loading && !incidents.length && (
        <p className="muted-empty">No stored incidents yet. Run an analysis to create one.</p>
      )}

      <div className="incident-list">
        {incidents.map((incident) => (
          <article className="incident-row" key={incident.incident_id}>
            <div className="incident-row-main">
              <div className="incident-row-top">
                <code>{incident.incident_id}</code>
                <span className={`severity-chip severity-${incident.severity || "unknown"}`}>
                  {incident.severity || "unknown"}
                </span>
                <span className={`status-chip status-${incident.status}`}>{incident.status}</span>
              </div>
              <strong
                className="incident-title-link"
                onClick={() => onSelectIncident?.(incident)}
              >
                {incident.title}
              </strong>
              <div className="incident-row-meta">
                <span><FiClock /> detected {incident.detected_at || incident.created_at}</span>
                <span>root candidate: {incident.probable_root_cause || "insufficient evidence"}</span>
              </div>
            </div>

            <div className="incident-row-actions">
              <select
                value={incident.status}
                onChange={(e) => updateStatus(incident.incident_id, e.target.value)}
                aria-label={`Status for ${incident.incident_id}`}
              >
                {STATUSES.map((status) => (
                  <option key={status} value={status}>{status}</option>
                ))}
              </select>
              {onSelectIncident && (
                <button type="button" className="tiny-button" onClick={() => onSelectIncident(incident)}>
                  Load diagnosis
                </button>
              )}
              <button
                type="button"
                className="tiny-button"
                onClick={() => setEditing(editing === incident.incident_id ? null : incident.incident_id)}
              >
                {incident.feedback?.length ? `Feedback (${incident.feedback.length})` : "Feedback"}
              </button>
            </div>

            {editing === incident.incident_id && (
              <div className="feedback-form">
                <select
                  value={feedback.rating}
                  onChange={(e) => setFeedback({ ...feedback, rating: e.target.value })}
                >
                  <option value="">No rating</option>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n} / 5</option>
                  ))}
                </select>
                <input
                  value={feedback.comment}
                  onChange={(e) => setFeedback({ ...feedback, comment: e.target.value })}
                  placeholder="Was this diagnosis useful? Any correction?"
                />
                <button type="button" className="tiny-button" onClick={() => submitFeedback(incident.incident_id)}>
                  Save feedback
                </button>
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
