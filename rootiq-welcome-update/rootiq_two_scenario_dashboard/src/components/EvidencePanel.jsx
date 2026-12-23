
function EvidencePanel({ evidence = [] }) {
  return (
    <div className="chart-card">
      <div className="chart-header">
        <div>
          <h3>Evidence Panel</h3>
          <p>System metrics and investigation evidence</p>
        </div>
      </div>

      {evidence.length === 0 ? (
        <p className="empty-chart">
          No investigation evidence available.
        </p>
      ) : (
        <div style={{
          display: "grid",
          gap: "14px",
          marginTop: "15px"
        }}>
          {evidence.map((item, index) => (
            <div
              key={item.title || index}
              style={{
                padding: "14px",
                background: "#172238",
                border: "1px solid #35445c",
                borderRadius: "8px"
              }}
            >
              <div style={{
                display: "flex",
                justifyContent: "space-between",
                gap: "10px",
                flexWrap: "wrap"
              }}>
                <strong>{item.title || "Evidence"}</strong>

                {item.value !== undefined && (
                  <strong style={{ color: "#9B83FF" }}>
                    {item.value}
                    {item.unit || ""}
                  </strong>
                )}
              </div>

              <p style={{
                color: "#AAB5C7",
                marginTop: "7px",
                fontSize: "13px"
              }}>
                {item.description || "No additional details available."}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default EvidencePanel;
