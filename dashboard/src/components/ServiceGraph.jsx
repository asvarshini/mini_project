
function ServiceGraph({ services = [] }) {
  return (
    <div className="chart-card">
      <div className="chart-header">
        <div>
          <h3>Service Dependency Graph</h3>
          <p>Service status and illustrative connections</p>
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
                maxWidth: "320px",
                padding: "15px",
                border: "1px solid #35445c",
                borderRadius: "10px",
                background: "#172238",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center"
              }}
            >
              <strong>{service.name}</strong>

              <span style={{
                color:
                  service.status === "Online"
                    ? "#35D49A"
                    : "#F6A45C",
                fontWeight: "600"
              }}>
                ● {service.status}
              </span>
            </div>
          ))}

          <p style={{
            color: "#AAB5C7",
            fontSize: "12px",
            textAlign: "center",
            marginTop: "8px"
          }}>
            Demo connections only — actual dependencies will come from the backend.
          </p>
        </div>
      )}
    </div>
  );
}

export default ServiceGraph;
