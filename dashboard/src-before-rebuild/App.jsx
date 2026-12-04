import { useState } from "react";
import axios from "axios";
import "./App.css";

import IncidentCard from "./components/IncidentCard";
import MetricChart from "./components/MetricChart";
import ServiceGraph from "./components/ServiceGraph";
import EvidencePanel from "./components/EvidencePanel";

const incidents = [
  {
    id: "INC-1024",
    name: "High CPU Utilization",
    service: "API Gateway",
    severity: "Critical",
    status: "Investigating",
    time: "2 min ago",
  },
  {
    id: "INC-1023",
    name: "Unusual Memory Spike",
    service: "Auth Service",
    severity: "High",
    status: "Monitoring",
    time: "12 min ago",
  },
  {
    id: "INC-1022",
    name: "API Response Delay",
    service: "Payment Service",
    severity: "Medium",
    status: "Resolved",
    time: "35 min ago",
  },
  {
    id: "INC-1021",
    name: "Database Connection Warning",
    service: "Database",
    severity: "Low",
    status: "Resolved",
    time: "1 hr ago",
  },
  {
    id: "INC-1020",
    name: "Network Traffic Anomaly",
    service: "Network",
    severity: "High",
    status: "Investigating",
    time: "2 hrs ago",
  },
];

const navItems = [
  { name: "Overview", icon: "\u25c9" },
  { name: "Incidents", icon: "\u26a0" },
  { name: "Anomalies", icon: "\u25b3" },
  { name: "Services", icon: "\u25a6" },
  { name: "Analytics", icon: "\u25a5" },
];

const cpuData = [35, 48, 40, 62, 51, 70, 56, 65, 48, 78, 61, 72];
const memoryData = [42, 45, 43, 50, 48, 57, 53, 61, 58, 66, 62, 70];
const latencyData = [25, 32, 28, 40, 35, 48, 38, 55, 43, 50, 42, 60];

function Icon({ children }) {
  return <span className="nav-icon">{children}</span>;
}

function MetricCard({ title, value, change, description, icon, color }) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span className="metric-title">{title}</span>
        <span className={`metric-icon ${color}`}>{icon}</span>
      </div>

      <div className="metric-value">{value}</div>

      <div className="metric-bottom">
        <span className="metric-change">{change}</span>
        <span>{description}</span>
      </div>
    </div>
  );
}

function AreaChart({ data, color, label, unit }) {
  const points = data
    .map((value, index) => {
      const x = (index / (data.length - 1)) * 600;
      const y = 150 - value * 1.35;
      return `${x},${y}`;
    })
    .join(" ");

  const areaPoints = `0,150 ${points} 600,150`;

  return (
    <div className="chart-container">
      <svg
        viewBox="0 0 600 170"
        className="chart-svg"
        preserveAspectRatio="none"
        role="img"
        aria-label={`${label} chart`}
      >
        {[30, 70, 110, 150].map((y) => (
          <line
            key={y}
            x1="0"
            y1={y}
            x2="600"
            y2={y}
            stroke="#263348"
            strokeDasharray="4 5"
          />
        ))}

        <defs>
          <linearGradient
            id={`gradient-${label}`}
            x1="0"
            y1="0"
            x2="0"
            y2="1"
          >
            <stop offset="0%" stopColor={color} stopOpacity="0.3" />
            <stop offset="100%" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>

        <polygon
          points={areaPoints}
          fill={`url(#gradient-${label})`}
        />

        <polyline
          points={points}
          fill="none"
          stroke={color}
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {data.map((value, index) => {
          const x = (index / (data.length - 1)) * 600;
          const y = 150 - value * 1.35;

          return (
            <circle
              key={index}
              cx={x}
              cy={y}
              r="3"
              fill={color}
            />
          );
        })}
      </svg>

      <div className="chart-labels">
        {["10 AM", "11 AM", "12 PM", "1 PM", "2 PM", "3 PM"].map(
          (time) => <span key={time}>{time}</span>
        )}
      </div>

      <div className="chart-unit">{unit}</div>
    </div>
  );
}

function Dashboard() {
  const [activePage, setActivePage] = useState("Overview");
  const [search, setSearch] = useState("");
  const [period, setPeriod] = useState("Last 6 hours");
  const [notificationOpen, setNotificationOpen] = useState(false);

  const [rcaResult, setRcaResult] = useState(null);
  const [rcaLoading, setRcaLoading] = useState(false);
  const [rcaError, setRcaError] = useState("");

  async function runRcaAnalysis() {
    setRcaLoading(true);
    setRcaError("");

    try {
      const response = await axios.post(
        "/api/v1/rca/rootiq-incident-demo/analyze"
      );
      setRcaResult(response.data);
    } catch (error) {
      setRcaError(
        error.response?.data?.detail || error.message || "RCA analysis failed."
      );
    } finally {
      setRcaLoading(false);
    }
  }

  const filteredIncidents = incidents.filter((incident) =>
    `${incident.id} ${incident.name} ${incident.service} ${incident.severity}`
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  const visibleIncidents =
    activePage === "Incidents"
      ? filteredIncidents
      : filteredIncidents.slice(0, 5);

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo">R</div>
          <div>
            <h2>RootIQ</h2>
            <span>INTELLIGENCE PLATFORM</span>
          </div>
        </div>

        <div className="workspace">
          <span className="workspace-dot"></span>
          <div>
            <strong>Production</strong>
            <small>Workspace</small>
          </div>
          <span className="workspace-arrow">{"\u2304"}</span>
        </div>

        <div className="menu-label">MAIN MENU</div>

        <nav className="navigation">
          {navItems.map((item) => (
            <button
              key={item.name}
              className={`nav-item ${
                activePage === item.name ? "active" : ""
              }`}
              onClick={() => setActivePage(item.name)}
            >
              <Icon>{item.icon}</Icon>
              <span>{item.name}</span>
              {item.name === "Incidents" && (
                <span className="nav-count">5</span>
              )}
            </button>
          ))}
        </nav>

        <div className="menu-label tools-label">PREFERENCES</div>

        <nav className="navigation">
          <button
            className={`nav-item ${
              activePage === "Settings" ? "active" : ""
            }`}
            onClick={() => setActivePage("Settings")}
          >
            <Icon>{"\u2699"}</Icon>
            <span>Settings</span>
          </button>

          <button
            className={`nav-item ${
              activePage === "Help" ? "active" : ""
            }`}
            onClick={() => setActivePage("Help")}
          >
            <Icon>?</Icon>
            <span>Help & Support</span>
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="upgrade-card">
            <div className="upgrade-icon">{"\u2726"}</div>
            <strong>RootIQ Intelligence</strong>
            <p>Monitor your infrastructure with smarter insights.</p>
            <button onClick={() => setActivePage("Analytics")}>
              Explore Analytics {"\u2192"}
            </button>
          </div>

          <div className="profile">
            <div className="avatar">AD</div>
            <div className="profile-info">
              <strong>Admin User</strong>
              <small>Administrator</small>
            </div>
            <span className="profile-menu">...</span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>RootIQ</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{activePage}</strong>
          </div>

          <div className="topbar-right">
            <div className="system-status">
              <span className="status-dot"></span>
              All systems operational
            </div>

            <button
              className="notification-button"
              onClick={() => setNotificationOpen(!notificationOpen)}
              aria-label="Toggle notifications"
            >
              {"\u2606"}
              <span className="notification-dot"></span>
            </button>

            {notificationOpen && (
              <div className="notification-panel">
                <strong>Notifications</strong>
                <p>You have 5 recent incidents to review.</p>
                <button
                  onClick={() => {
                    setActivePage("Incidents");
                    setNotificationOpen(false);
                  }}
                >
                  View incidents
                </button>
              </div>
            )}
          </div>
        </header>

        <section className="page-content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">MONITORING CENTER</div>
              <h1>
                {activePage === "Overview" ? "System Overview" : activePage}
              </h1>
              <p>
                Monitor your infrastructure health and detect issues in real
                time.
              </p>
            </div>

            <div className="heading-actions">
              <select
                value={period}
                onChange={(event) => setPeriod(event.target.value)}
              >
                <option>Last 6 hours</option>
                <option>Last 24 hours</option>
                <option>Last 7 days</option>
              </select>

              <button
                className="refresh-button"
                onClick={() => {
                  setSearch("");
                  setPeriod("Last 6 hours");
                }}
              >
                {"\u21bb"} Refresh
              </button>
            </div>
          </div>


          {/* ROOTIQ_SAFE_RCA_PANEL */}
          {activePage === "Overview" && (
            <section className="rca-panel" style={{
              margin: "24px 0",
              padding: "22px",
              background: "#111d30",
              border: "1px solid #35445c",
              borderRadius: "12px",
              color: "#e5eaf3"
            }}>
              <div style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "12px",
                flexWrap: "wrap"
              }}>
                <div>
                  <h2 style={{ margin: 0 }}>Root Cause Analysis</h2>
                  <p style={{ color: "#aab5c7" }}>
                    Analyze stored baseline and incident telemetry.
                  </p>
                </div>

                <button
                  onClick={runRcaAnalysis}
                  disabled={rcaLoading}
                  style={{
                    padding: "11px 18px",
                    border: 0,
                    borderRadius: "8px",
                    background: rcaLoading ? "#64748b" : "#7557e8",
                    color: "white",
                    cursor: rcaLoading ? "wait" : "pointer",
                    fontWeight: 600
                  }}
                >
                  {rcaLoading ? "Analyzing..." : "Run RCA Analysis"}
                </button>
              </div>

              {rcaError && (
                <p style={{ color: "#f87171" }}>
                  Analysis failed: {rcaError}
                </p>
              )}

              {rcaLoading && (
                <p>Analyzing stored telemetry. Please wait...</p>
              )}

              {rcaResult && (() => {
                const diagnosis = rcaResult.diagnosis || {};
                const metadata = diagnosis.pipeline_metadata || {};
                const candidates = Array.isArray(diagnosis.probable_root_causes)
                  ? diagnosis.probable_root_causes : [];
                const recommendations = Array.isArray(diagnosis.recommendations)
                  ? diagnosis.recommendations : [];
                const anomalies = Array.isArray(diagnosis.anomalies)
                  ? diagnosis.anomalies : [];
                const services = Array.isArray(diagnosis.affected_services)
                  ? diagnosis.affected_services : [];
                const explanation = diagnosis.ai_explanation || {};

                return (
                  <div style={{ marginTop: "22px" }}>
                    <p><strong>Analysis status:</strong> {rcaResult.status}</p>
                    <p>{typeof diagnosis.summary === "string"
                      ? diagnosis.summary : "Analysis completed."}</p>

                    <div style={{
                      display: "flex",
                      flexWrap: "wrap",
                      gap: "24px",
                      margin: "20px 0"
                    }}>
                      <div><strong>{metadata.input_records ?? 0}</strong><br/>Incident records</div>
                      <div><strong>{metadata.baseline_records ?? 0}</strong><br/>Baseline records</div>
                      <div><strong>{metadata.detected_anomalies ?? anomalies.length}</strong><br/>Detected anomalies</div>
                      <div><strong>{metadata.dependency_services ?? services.length}</strong><br/>Services analyzed</div>
                    </div>

                    <h3>Probable Root Causes</h3>
                    {candidates.length ? candidates.map((candidate, index) => (
                      <div key={candidate.service || index} style={{
                        padding: "13px",
                        marginBottom: "10px",
                        background: "#19263a",
                        borderRadius: "8px"
                      }}>
                        <strong>
                          #{candidate.rank ?? index + 1} {typeof candidate.service === "string" ? candidate.service : "Unknown service"}
                        </strong>
                        <p>Relative score: {typeof candidate.score === "number" ? candidate.score.toFixed(2) : "N/A"}</p>
                        {typeof candidate.hypothesis === "string" && <p>{candidate.hypothesis}</p>}
                        {typeof candidate.uncertainty === "string" && (
                          <small>{candidate.uncertainty}</small>
                        )}
                      </div>
                    )) : <p>No root-cause candidates returned.</p>}

                    <h3>Recommendations</h3>
                    {recommendations.length ? recommendations.map((item, index) => (
                      <div key={index} style={{
                        padding: "12px 0",
                        borderBottom: "1px solid #35445c"
                      }}>
                        <strong>
                          {typeof item.related_service === "string" ? item.related_service : "Service"}
                          {" ? "}
                          {typeof item.priority === "string" ? item.priority : "Priority unavailable"}
                        </strong>
                        {typeof item.action === "string" && <p>{item.action}</p>}
                        {typeof item.reason === "string" && <small>{item.reason}</small>}
                      </div>
                    )) : <p>No recommendations returned.</p>}

                    <h3>Affected Services</h3>
                    <p>{services.map((service, index) => (
                      typeof service === "string"
                        ? service
                        : (service && typeof service.service === "string" ? service.service : `Service ${index + 1}`)
                    )).join(", ") || "No affected services returned."}</p>

                    <h3>Detected Anomalies ({anomalies.length})</h3>
                    {anomalies.length > 0 && (
                      <details>
                        <summary style={{ cursor: "pointer", padding: "8px 0" }}>
                          View anomaly evidence
                        </summary>
                        <div style={{ maxHeight: "350px", overflowY: "auto" }}>
                          {anomalies.map((anomaly, index) => (
                            <pre key={index} style={{
                              whiteSpace: "pre-wrap",
                              overflowWrap: "anywhere",
                              padding: "10px",
                              background: "#19263a",
                              borderRadius: "6px",
                              fontSize: "12px"
                            }}>
                              {JSON.stringify(anomaly, null, 2)}
                            </pre>
                          ))}
                        </div>
                      </details>
                    )}

                    <h3>AI Explanation</h3>
                    {explanation.status === "success" &&
                    typeof explanation.explanation === "string" ? (
                      <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.6 }}>
                        {explanation.explanation}
                      </p>
                    ) : (
                      <p style={{ color: "#fbbf24" }}>
                        AI explanation unavailable. The core RCA results are still displayed.
                      </p>
                    )}

                    {typeof diagnosis.confidence_note === "string" && (
                      <p style={{ color: "#aab5c7", fontSize: "12px" }}>
                        {diagnosis.confidence_note}
                      </p>
                    )}
                  </div>
                );
              })()}
            </section>
          )}

          {activePage === "Settings" || activePage === "Help" ? (
            <div className="empty-page">
              <div className="empty-icon">
                {activePage === "Settings" ? "\u2699" : "?"}
              </div>
              <h2>{activePage}</h2>
              <p>
                {activePage === "Settings"
                  ? "Workspace configuration and monitoring preferences."
                  : "RootIQ support and documentation."}
              </p>
              <button onClick={() => setActivePage("Overview")}>
                Return to Overview
              </button>
            </div>
          ) : (
            <>
              <div className="metrics-grid">
                <MetricCard
                  title="Total Incidents"
                  value="128"
                  change="+12.5%"
                  description="vs previous period"
                    icon={"\u26a0"}
                  color="purple"
                />

                <MetricCard
                  title="Detected Anomalies"
                  value="34"
                  change="+8.2%"
                  description="vs previous period"
                    icon={"\u25b3"}
                  color="orange"
                />

                <MetricCard
                  title="Affected Services"
                  value="06"
                  change="-2.4%"
                  description="vs previous period"
                    icon={"\u25a6"}
                  color="blue"
                />

                <div className="metric-card health-card">
                  <div className="metric-top">
                    <span className="metric-title">System Health</span>
                    <span className="metric-icon green">{"\u2665"}</span>
                  </div>
                  <div className="health-value">98.5%</div>
                  <div className="health-progress">
                    <div className="health-progress-fill"></div>
                  </div>
                  <div className="health-caption">
                    <span className="health-dot"></span>
                    Excellent performance
                  </div>
                </div>
              </div>

              <div className="section-heading">
                <div>
                  <h2>Performance Metrics</h2>
                  <p>Infrastructure performance over time</p>
                </div>
                <span className="live-indicator">
                  <span className="status-dot"></span> LIVE DATA
                </span>
              </div>

              <div className="charts-grid">
                <div className="chart-card">
                  <div className="chart-header">
                    <div>
                      <h3>CPU Usage</h3>
                      <p>Processor utilization</p>
                    </div>
                    <span className="chart-icon purple">{"\u25a5"}</span>
                  </div>
                  <div className="chart-stat">
                    68.4% <span>+4.2%</span>
                  </div>
                  <AreaChart
                    data={cpuData}
                    color="#9B83FF"
                    label="cpu"
                    unit="CPU utilization (%)"
                  />
                </div>

                <div className="chart-card">
                  <div className="chart-header">
                    <div>
                      <h3>Memory Usage</h3>
                      <p>RAM utilization</p>
                    </div>
                    <span className="chart-icon blue">{"\u25a5"}</span>
                  </div>
                  <div className="chart-stat">
                    72.8% <span>+2.1%</span>
                  </div>
                  <AreaChart
                    data={memoryData}
                    color="#42B9F4"
                    label="memory"
                    unit="Memory utilization (%)"
                  />
                </div>

                <div className="chart-card full-chart">
                  <div className="chart-header">
                    <div>
                      <h3>API Latency</h3>
                      <p>Average response time</p>
                    </div>
                    <span className="chart-icon orange">{"\u25f7"}</span>
                  </div>
                  <div className="chart-stat">
                    124 ms <span>+3.8%</span>
                  </div>
                  <AreaChart
                    data={latencyData}
                    color="#F6A45C"
                    label="latency"
                    unit="Response time (ms)"
                  />
                </div>
              </div>

              <div className="section-heading">
                <div>
                  <h2>RootIQ Components</h2>
                  <p>Additional monitoring and investigation panels</p>
                </div>
              </div>

              <div className="charts-grid">
                <MetricChart
                  title="System Performance"
                  value="92"
                  unit="%"
                  data={[40, 60, 50, 80, 70, 90, 92]}
                />

                <ServiceGraph
                  services={[
                    { name: "API Server", status: "Online" },
                    { name: "Database", status: "Online" },
                    { name: "Network", status: "Warning" },
                  ]}
                />

                <IncidentCard
                  incident={{
                    title: "Unusual Network Activity",
                    description: "Suspicious traffic detected.",
                    severity: "High",
                    status: "Investigating",
                  }}
                />

                <EvidencePanel
                  evidence={[
                    {
                      title: "Network Log",
                      description: "Sample network activity record",
                    },
                    {
                      title: "System Report",
                      description: "Sample system report",
                    },
                  ]}
                />
              </div>

              <div className="section-heading incidents-heading">
                <div>
                  <h2>Recent Incidents</h2>
                  <p>Latest detected infrastructure events</p>
                </div>

                <button
                  className="view-all"
                  onClick={() => setActivePage("Incidents")}
                >
                  View all incidents {"\u2192"}
                </button>
              </div>

              <div className="incident-card">
                <div className="table-toolbar">
                  <div className="table-title">
                    <span className="table-live-dot"></span>
                    Incident Activity
                  </div>

                  <input
                    type="search"
                    placeholder="Search incidents..."
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                </div>

                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>INCIDENT ID</th>
                        <th>INCIDENT</th>
                        <th>SERVICE</th>
                        <th>SEVERITY</th>
                        <th>STATUS</th>
                        <th>TIME</th>
                      </tr>
                    </thead>

                    <tbody>
                      {visibleIncidents.map((incident) => (
                        <tr key={incident.id}>
                          <td className="incident-id">{incident.id}</td>
                          <td className="incident-name">{incident.name}</td>
                          <td>{incident.service}</td>
                          <td>
                            <span
                              className={`severity ${incident.severity.toLowerCase()}`}
                            >
                              {incident.severity}
                            </span>
                          </td>
                          <td>
                            <span
                              className={`incident-status ${incident.status.toLowerCase()}`}
                            >
                              {incident.status}
                            </span>
                          </td>
                          <td className="incident-time">{incident.time}</td>
                        </tr>
                      ))}

                      {visibleIncidents.length === 0 && (
                        <tr>
                          <td colSpan="6" className="no-results">
                            No incidents found.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>

                <div className="table-footer">
                  Showing {visibleIncidents.length} of{" "}
                  {filteredIncidents.length} incidents
                  <span>Demo monitoring data</span>
                </div>
              </div>

              <footer className="footer">
                <span>{"\u00a9"} 2026 RootIQ. All rights reserved.</span>
                <span>System Monitoring Platform {"\u00b7"} v1.0.0</span>
              </footer>
            </>
          )}
        </section>
      </main>
    </div>
  );
}

export default Dashboard;
