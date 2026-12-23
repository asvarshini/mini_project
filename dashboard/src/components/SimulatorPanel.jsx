import { useEffect, useState } from "react";
import axios from "axios";
import { FiAlertCircle, FiCheckCircle, FiLoader, FiPlay, FiXCircle } from "react-icons/fi";

export default function SimulatorPanel({ onSimulationComplete }) {
  const [scenarios, setScenarios] = useState([]);
  const [scenario, setScenario] = useState("database_exhaustion");
  const [intensity, setIntensity] = useState(1.2);
  const [duration, setDuration] = useState(20);
  const [seed, setSeed] = useState(42);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    axios
      .get("/api/v1/simulation/scenarios")
      .then((response) => setScenarios(response.data?.scenarios || []))
      .catch(() => {
        setScenarios([
          { id: "database_exhaustion", label: "Database connection exhaustion" },
          { id: "high_cpu", label: "High CPU usage" },
          { id: "memory_pressure", label: "Memory pressure" },
          { id: "slow_api", label: "Slow API response" },
          { id: "external_timeout", label: "External service timeout" },
          { id: "payment_failure", label: "Payment service failure" },
        ]);
      });
  }, []);

  async function runSimulation() {
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await axios.post("/api/v1/simulation/run", {
        scenario,
        intensity: Number(intensity),
        duration_minutes: Number(duration),
        seed: Number(seed),
      });
      setResult(response.data);
      onSimulationComplete?.(response.data);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "Simulation failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="simulator-shell">
      <div className="panel simulator-controls">
        <div className="panel-heading">
          <div>
            <h3>Controlled failure simulation</h3>
            <p>
              Generate reproducible synthetic telemetry in an isolated application.
              The expected cause is stored separately and never given to the RCA engine.
            </p>
          </div>
        </div>

        <div className="sim-form">
          <label>
            <span>Failure scenario</span>
            <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
              {scenarios.map((item) => (
                <option key={item.id} value={item.id}>{item.label}</option>
              ))}
            </select>
          </label>

          <label>
            <span>Intensity ({Number(intensity).toFixed(1)}x)</span>
            <input
              type="range"
              min="0.2"
              max="3"
              step="0.1"
              value={intensity}
              onChange={(e) => setIntensity(e.target.value)}
            />
          </label>

          <label>
            <span>Duration (minutes)</span>
            <input
              type="number"
              min="5"
              max="120"
              value={duration}
              onChange={(e) => setDuration(e.target.value)}
            />
          </label>

          <label>
            <span>Random seed (reproducibility)</span>
            <input
              type="number"
              min="0"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
          </label>
        </div>

        <button className="primary-button" onClick={runSimulation} disabled={loading}>
          {loading ? <FiLoader className="spin" /> : <FiPlay />}
          {loading ? "Running simulation and RCA…" : "Run simulation"}
        </button>

        {error && (
          <div className="error-banner simulator-error">
            <FiAlertCircle />
            <div>
              <strong>Simulation could not be completed</strong>
              <p>{error}</p>
            </div>
          </div>
        )}
      </div>

      {result && (
        <div className="panel simulator-result">
          <div className="sim-result-head">
            <div>
              <span className="eyebrow">SIMULATION RESULT</span>
              <h3>{result.label}</h3>
              <p>
                Isolated application <code>{result.application_id}</code> ·
                incident <code>{result.incident_id}</code>
              </p>
            </div>
            <span className={`sim-verdict ${result.top1_correct ? "correct" : "incorrect"}`}>
              {result.top1_correct ? <FiCheckCircle /> : <FiXCircle />}
              {result.top1_correct ? "Top-1 matched" : "Top-1 did not match"}
            </span>
          </div>

          <div className="sim-compare">
            <div>
              <span>Expected root cause (stored separately)</span>
              <strong>{result.expected_root_cause}</strong>
            </div>
            <div>
              <span>Engine top-ranked candidate</span>
              <strong>{result.predicted_root_cause || "Insufficient evidence"}</strong>
            </div>
            <div>
              <span>Expected in top 3</span>
              <strong>{result.expected_in_top3 ? "Yes" : "No"}</strong>
            </div>
            <div>
              <span>Detected anomalies</span>
              <strong>{result.diagnosis?.pipeline_metadata?.detected_anomalies ?? "—"}</strong>
            </div>
          </div>

          <h4 className="subsection-heading">Engine candidate ranking</h4>
          <div className="sim-candidates">
            {(result.diagnosis?.probable_root_causes || []).slice(0, 5).map((candidate) => (
              <div className="sim-candidate" key={candidate.service}>
                <span className="rank-badge">#{candidate.rank}</span>
                <strong>{candidate.service}</strong>
                <span className="sim-score">{candidate.score}</span>
                <small>{candidate.explanation}</small>
              </div>
            ))}
            {!(result.diagnosis?.probable_root_causes || []).length && (
              <p className="muted-empty">The engine returned insufficient evidence for this simulation.</p>
            )}
          </div>

          <p className="sim-note">{result.note}</p>
        </div>
      )}
    </div>
  );
}
