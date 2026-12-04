
import json
import sys
from pathlib import Path

# Project root
project_root = Path(__file__).resolve().parent.parent

# Import dependency graph module
sys.path.append(str(project_root / "dependency analysis"))

from dependency_graph import DependencyAnalyzer


# Load abnormal telemetry dataset
data_path = (
    project_root
    / "platform_backend"
    / "sample_data"
    / "saferoute_abnormal_telemetry.json"
)

with open(data_path, "r", encoding="utf-8") as file:
    telemetry_records = json.load(file)

# Support both JSON structures:
# 1. List of records
# 2. Dictionary containing "records"
if isinstance(telemetry_records, dict):
    telemetry_records = telemetry_records.get("records", [])

if not isinstance(telemetry_records, list):
    raise ValueError("Invalid telemetry JSON format.")

print("Total telemetry records:", len(telemetry_records))


# Build dependency graph
analyzer = DependencyAnalyzer()

graph = analyzer.build_graph(telemetry_records)


# Display graph summary
print("\n========== DEPENDENCY GRAPH ==========")

print("Total services:", graph.number_of_nodes())
print("Total dependencies:", graph.number_of_edges())

print("\nServices:")
for service in graph.nodes():
    print("-", service)


# Display all dependency relationships
print("\n========== DEPENDENCY RELATIONSHIPS ==========")

details = analyzer.get_graph_details()

for edge in details["dependencies"]:
    print(f"\n{edge['source']} -> {edge['target']}")
    print("Evidence:", edge["evidence"])
    print("Observations:", edge["observations"])
    print("Trace IDs:", edge["trace_ids"])
    print("Timestamps:", edge["timestamps"])


# Display downstream dependencies
print("\n========== SERVICE DEPENDENCIES ==========")

for service in graph.nodes():
    print(service, "->", analyzer.get_dependencies(service))


# Display upstream services
print("\n========== UPSTREAM SERVICES ==========")

for service in graph.nodes():
    print(service, "<-", analyzer.get_upstream_services(service))


# Display dependency path example
print("\n========== DEPENDENCY PATH ==========")

services = list(graph.nodes())

if len(services) >= 2:
    path = analyzer.find_dependency_path(
        services[0],
        services[-1]
    )

    print("Path:", path if path else "No path found.")

print("\nDependency graph test completed.")
