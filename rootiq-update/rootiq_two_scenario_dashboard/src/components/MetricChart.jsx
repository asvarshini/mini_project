
function MetricChart({ title, value, unit, data = [] }) {
  const max = Math.max(...data, 1);

  return (
    <div className="metric-card">
      <h3>{title}</h3>
      <h2>{value}{unit}</h2>

      <div className="metric-bars">
        {data.map((item, index) => (
          <div
            key={index}
            className="metric-bar"
            style={{ height: `${(item / max) * 100}%` }}
          />
        ))}
      </div>
    </div>
  );
}

export default MetricChart;
