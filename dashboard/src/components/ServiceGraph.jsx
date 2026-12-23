function ServiceGraph({ services = [], dependencies = [] }) {
  return (
    <div className="chart-card">
      <div className="chart-header">
        <div>
          <h3>Service Dependency Graph</h3>
          <p>Relationships come only from declared or observed backend telemetry</p>
        </div>
      </div>

      {services.length === 0 ? (
        <p className="empty-chart">No service data available.</p>
      ) : (
        <div style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: "8px",
          padding: "15px 0"
        }}>
          {services.map((service, index) => (
            <div
              key={service.name || index}
              style={{
                width: "100%",
                maxWidth: "420px",
                padding: "13px 15px",
                border: "1px solid var(--line)",
                borderRadius: "10px",
                background: "var(--surface-2)",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "10px"
              }}
            >
              <strong>{service.name || service.service}</strong>
              <span style={{
                color: service.status === "Online" || service.health === "healthy"
                  ? "var(--sage)"
                  : "var(--amber)",
                fontWeight: "600",
                fontSize: "10px"
              }}>
                ● {service.status || service.health || "unknown"}
              </span>
            </div>
          ))}

          {dependencies.length > 0 ? (
            <div style={{
              width: "100%",
              maxWidth: "420px",
              marginTop: "8px",
              display: "grid",
              gap: "5px"
            }}>
              {dependencies.map((edge, index) => (
                <div
                  key={`${edge.source}-${edge.target}-${index}`}
                  style={{
                    padding: "8px 10px",
                    border: "1px solid var(--line-soft)",
                    borderRadius: "8px",
                    background: "var(--surface)",
                    color: "var(--muted-2)",
                    fontSize: "9px"
                  }}
                >
                  <strong>{edge.source}</strong> → <strong>{edge.target}</strong>
                  {" · "}
                  {edge.evidence || (edge.evidence_types || []).join(", ") || "relationship"}
                </div>
              ))}
            </div>
          ) : (
            <p style={{
              color: "var(--muted)",
              fontSize: "10px",
              textAlign: "center",
              marginTop: "8px"
            }}>
              No declared or observed dependency relationships are available for this application.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export default ServiceGraph;
