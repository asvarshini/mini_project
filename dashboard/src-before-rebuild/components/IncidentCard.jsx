
function IncidentCard({ incident }) {
  if (!incident) {
    return null;
  }

  const severityColor = {
    Critical: "#FF5C5C",
    High: "#F6A45C",
    Medium: "#F5C451",
    Low: "#35D49A"
  };

  return (
    <div className="chart-card">
      <div className="chart-header">
        <div>
          <h3>Incident Details</h3>
          <p>Incident investigation information</p>
        </div>
      </div>

      <div style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        marginBottom: "15px"
      }}>
        <strong>{incident.id || "Incident ID unavailable"}</strong>

        <span style={{
          color: severityColor[incident.severity] || "#AAB5C7",
          fontWeight: "bold"
        }}>
          {incident.severity || "Unknown"}
        </span>
      </div>

      <h3>{incident.title || "Untitled Incident"}</h3>

      <p style={{
        color: "#AAB5C7",
        margin: "12px 0"
      }}>
        {incident.description || "No description available."}
      </p>

      <div style={{
        display: "grid",
        gap: "12px",
        marginTop: "18px"
      }}>
        <p>
          <strong>Affected Service: </strong>
          {incident.service || incident.affectedService || "Not available"}
        </p>

        <p>
          <strong>Status: </strong>
          {incident.status || "Unknown"}
        </p>

        <p>
          <strong>Probable Root Cause: </strong>
          {incident.rootCause || "Awaiting root-cause analysis"}
        </p>
      </div>
    </div>
  );
}

export default IncidentCard;
