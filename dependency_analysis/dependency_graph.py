
import networkx as nx
import pandas as pd


class DependencyAnalyzer:

    def __init__(self):
        self.graph = nx.DiGraph()

    # -----------------------------------------
    # 1. OBSERVED DEPENDENCIES FROM TRACES
    # -----------------------------------------

    def add_observed_dependencies(self, telemetry_records):

        df = pd.DataFrame(telemetry_records)

        if df.empty or "trace_id" not in df.columns:
            return self.graph

        df["timestamp"] = pd.to_datetime(
            df["timestamp"],
            utc=True,
            errors="coerce"
        )

        df = df.dropna(subset=["timestamp", "trace_id", "service"])

        for trace_id, group in df.groupby("trace_id"):

            # Keep one record per service at each timestamp
            group = group.sort_values("timestamp")

            records = group.to_dict(orient="records")

            for record in records:
                self.graph.add_node(record["service"])

            # Only infer an edge when consecutive services
            # have strictly increasing timestamps.
            for i in range(len(records) - 1):

                source = records[i]["service"]
                target = records[i + 1]["service"]

                source_time = records[i]["timestamp"]
                target_time = records[i + 1]["timestamp"]

                if source == target:
                    continue

                if target_time <= source_time:
                    continue

                if self.graph.has_edge(source, target):

                    edge = self.graph[source][target]

                    edge["trace_ids"].add(str(trace_id))
                    edge["timestamps"].add(target_time.isoformat())

                else:

                    self.graph.add_edge(
                        source,
                        target,
                        evidence_types={"observed_trace"},
                        trace_ids={str(trace_id)},
                        timestamps={target_time.isoformat()},
                        declared=False
                    )

        return self.graph

    # -----------------------------------------
    # 2. DECLARED DEPENDENCIES
    # -----------------------------------------

    def add_declared_dependencies(self, telemetry_records):

        for record in telemetry_records:

            service = record.get("service")
            attributes = record.get("attributes") or {}

            dependencies = attributes.get("depends_on", [])

            if isinstance(dependencies, str):
                dependencies = [dependencies]

            if not service:
                continue

            self.graph.add_node(service)

            for dependency in dependencies:

                if not dependency or dependency == service:
                    continue

                self.graph.add_node(dependency)

                if self.graph.has_edge(service, dependency):

                    edge = self.graph[service][dependency]
                    edge["evidence_types"].add("declared_dependency")
                    edge["declared"] = True

                else:

                    self.graph.add_edge(
                        service,
                        dependency,
                        evidence_types={"declared_dependency"},
                        trace_ids=set(),
                        timestamps=set(),
                        declared=True
                    )

        return self.graph

    # -----------------------------------------
    # 3. BUILD COMPLETE GRAPH
    # -----------------------------------------

    def build_graph(self, telemetry_records):

        self.graph.clear()

        self.add_observed_dependencies(telemetry_records)

        self.add_declared_dependencies(telemetry_records)

        return self.graph

    # -----------------------------------------
    # 4. GET DOWNSTREAM DEPENDENCIES
    # -----------------------------------------

    def get_dependencies(self, service):

        if service not in self.graph:
            return []

        return list(self.graph.successors(service))

    # -----------------------------------------
    # 5. GET UPSTREAM SERVICES
    # -----------------------------------------

    def get_upstream_services(self, service):

        if service not in self.graph:
            return []

        return list(self.graph.predecessors(service))

    # -----------------------------------------
    # 6. GET GRAPH DETAILS
    # -----------------------------------------

    def get_graph_details(self):

        edges = []

        for source, target, data in self.graph.edges(data=True):

            evidence_types = sorted(data["evidence_types"])

            if len(evidence_types) == 2:
                evidence = "observed_trace_and_declared"
            elif "observed_trace" in evidence_types:
                evidence = "observed_trace"
            else:
                evidence = "declared"

            edges.append({
                "source": source,
                "target": target,
                "evidence": evidence,
                "observations": len(data["trace_ids"]),
                "trace_ids": sorted(data["trace_ids"]),
                "timestamps": sorted(data["timestamps"])
            })

        return {
            "services": list(self.graph.nodes()),
            "dependencies": edges
        }

    # -----------------------------------------
    # 7. FIND DEPENDENCY PATH
    # -----------------------------------------

    def find_dependency_path(self, source, target):

        try:
            return nx.shortest_path(
                self.graph,
                source=source,
                target=target
            )

        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []
