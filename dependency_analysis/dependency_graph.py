import networkx as nx
import pandas as pd


class DependencyAnalyzer:
    """
    Builds a service dependency graph with explicit provenance.

    Relationship types are kept separate:
      - declared:  attributes.depends_on in telemetry records
      - observed:  trace span links (parent_span_id -> span_id) inside one trace
      - inferred:  optional timestamp-order inference, never used by default

    Timestamp order alone is NOT treated as a dependency direction.
    """

    def __init__(self, allow_timestamp_inference=False):
        self.graph = nx.DiGraph()
        self.allow_timestamp_inference = allow_timestamp_inference
        self.missing_span_links = 0
        self.traces_with_spans = 0
        self.traces_without_spans = 0

    # -----------------------------------------
    # Internal helpers
    # -----------------------------------------

    def _add_edge(self, source, target, kind, trace_id=None, timestamp=None):
        if not source or not target or source == target:
            return

        self.graph.add_node(source)
        self.graph.add_node(target)

        if self.graph.has_edge(source, target):
            edge = self.graph[source][target]
            edge["evidence_types"].add(kind)
            if trace_id is not None:
                edge["trace_ids"].add(str(trace_id))
            if timestamp is not None:
                edge["timestamps"].add(str(timestamp))
        else:
            self.graph.add_edge(
                source,
                target,
                evidence_types={kind},
                trace_ids={str(trace_id)} if trace_id is not None else set(),
                timestamps={str(timestamp)} if timestamp is not None else set(),
                declared=(kind == "declared_dependency"),
            )

        edge = self.graph[source][target]
        edge["declared"] = "declared_dependency" in edge["evidence_types"]

    # -----------------------------------------
    # 1. OBSERVED DEPENDENCIES FROM SPANS
    # -----------------------------------------

    def add_observed_dependencies(self, telemetry_records):
        df = pd.DataFrame(telemetry_records)

        if df.empty:
            return self.graph

        for column in ("trace_id", "service", "timestamp", "span_id", "parent_span_id"):
            if column not in df.columns:
                df[column] = None

        df["timestamp"] = pd.to_datetime(
            df["timestamp"], utc=True, errors="coerce"
        )

        has_spans = bool(
            df["span_id"].notna().any() and df["parent_span_id"].notna().any()
        )

        if not has_spans:
            self.traces_without_spans = int(
                df["trace_id"].dropna().nunique()
            )
            self.missing_span_links += len(df)
            if self.allow_timestamp_inference:
                self._add_inferred_order_dependencies(df)
            return self.graph

        self.traces_with_spans = int(
            df.loc[df["span_id"].notna(), "trace_id"].dropna().nunique()
        )

        traced = df.dropna(subset=["trace_id", "service", "span_id"])

        for trace_id, group in traced.groupby("trace_id"):
            spans = {}

            for record in group.to_dict(orient="records"):
                span_id = str(record["span_id"])
                parent = record.get("parent_span_id")

                if span_id in spans:
                    continue

                spans[span_id] = {
                    "service": record.get("service"),
                    "parent_span_id": str(parent) if pd.notna(parent) and parent else None,
                    "timestamp": record.get("timestamp"),
                }

            for span_id, span in spans.items():
                parent_id = span["parent_span_id"]
                if not parent_id:
                    continue

                parent = spans.get(parent_id)

                if parent is None:
                    self.missing_span_links += 1
                    continue

                parent_service = parent.get("service")
                child_service = span.get("service")

                if not parent_service or not child_service:
                    continue

                # A caller span (parent) depends on the callee span (child).
                self._add_edge(
                    parent_service,
                    child_service,
                    "observed_span",
                    trace_id=trace_id,
                    timestamp=span.get("timestamp"),
                )

        return self.graph

    def _add_inferred_order_dependencies(self, df):
        traced = df.dropna(subset=["timestamp", "trace_id", "service"])

        for trace_id, group in traced.groupby("trace_id"):
            records = (
                group.sort_values("timestamp")
                .drop_duplicates(subset=["service"])
                .to_dict(orient="records")
            )

            for i in range(len(records) - 1):
                source = records[i]["service"]
                target = records[i + 1]["service"]
                if source == target:
                    continue
                self._add_edge(
                    source,
                    target,
                    "inferred_trace_order",
                    trace_id=trace_id,
                    timestamp=records[i + 1].get("timestamp"),
                )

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

                self._add_edge(
                    service,
                    dependency,
                    "declared_dependency",
                )

        return self.graph

    # -----------------------------------------
    # 3. BUILD COMPLETE GRAPH
    # -----------------------------------------

    def build_graph(self, telemetry_records):
        self.graph.clear()
        self.missing_span_links = 0
        self.traces_with_spans = 0
        self.traces_without_spans = 0

        self.add_observed_dependencies(telemetry_records)
        self.add_declared_dependencies(telemetry_records)

        return self.graph

    # -----------------------------------------
    # 4. SERVICE LOOKUPS
    # -----------------------------------------

    def get_dependencies(self, service):
        """Direct services that `service` depends on (downstream)."""
        if service not in self.graph:
            return []
        return list(self.graph.successors(service))

    def get_upstream_services(self, service):
        """Direct services that call / depend on `service` (upstream)."""
        if service not in self.graph:
            return []
        return list(self.graph.predecessors(service))

    def get_downstream_transitive(self, service):
        if service not in self.graph:
            return []
        return list(nx.descendants(self.graph, service))

    def get_upstream_transitive(self, service):
        if service not in self.graph:
            return []
        return list(nx.ancestors(self.graph, service))

    def get_impacted_services(self, root_service):
        """Services that transitively depend on root_service (callers)."""
        return self.get_upstream_transitive(root_service)

    def get_critical_dependencies(self, service):
        """Services directly invoked by `service` that have no other callers or many dependents."""
        if service not in self.graph:
            return []

        critical = []
        for dependency in self.graph.successors(service):
            callers = list(self.graph.predecessors(dependency))
            critical.append({
                "service": dependency,
                "callers": callers,
                "is_single_caller": len(callers) <= 1,
            })
        return critical

    # -----------------------------------------
    # 5. GRAPH DETAILS
    # -----------------------------------------

    def get_graph_details(self):
        edges = []
        counts = {"declared": 0, "observed": 0, "inferred": 0}

        for source, target, data in self.graph.edges(data=True):
            types = set(data.get("evidence_types", set()))
            evidence_types = sorted(types)

            has_observed = bool(types & {"observed_span", "observed_trace"})
            has_declared = "declared_dependency" in types
            has_inferred = "inferred_trace_order" in types

            if has_observed and has_declared:
                evidence = "observed_trace_and_declared"
            elif has_observed:
                evidence = "observed_trace"
            elif has_declared and not has_inferred:
                evidence = "declared"
            elif has_inferred:
                evidence = "inferred_trace_order"
            else:
                evidence = "declared"

            if has_declared:
                counts["declared"] += 1
            if has_observed:
                counts["observed"] += 1
            if has_inferred:
                counts["inferred"] += 1

            edges.append({
                "source": source,
                "target": target,
                "evidence": evidence,
                "evidence_types": evidence_types,
                "provenance": evidence_types,
                "declared": has_declared,
                "observed": has_observed,
                "inferred": has_inferred,
                "observations": len(data.get("trace_ids", set())),
                "trace_ids": sorted(data.get("trace_ids", set())),
                "timestamps": sorted(data.get("timestamps", set())),
            })

        nodes = []
        for service in self.graph.nodes():
            nodes.append({
                "service": service,
                "upstream": sorted(self.get_upstream_services(service)),
                "downstream": sorted(self.get_dependencies(service)),
            })

        incomplete = self.missing_span_links > 0 or self.traces_without_spans > 0
        missing_reasons = []
        if self.traces_without_spans > 0:
            missing_reasons.append(
                "Telemetry contains traces without span_id/parent_span_id; "
                "trace-observed relationships cannot be derived for them."
            )
        if self.missing_span_links > 0 and self.traces_with_spans > 0:
            missing_reasons.append(
                "Some spans reference a parent span that is missing from the trace."
            )
        if not edges:
            missing_reasons.append(
                "No declared or observed dependency information is available."
            )

        return {
            "services": list(self.graph.nodes()),
            "nodes": nodes,
            "dependencies": edges,
            "relationship_counts": counts,
            "span_evidence": {
                "traces_with_spans": self.traces_with_spans,
                "traces_without_spans": self.traces_without_spans,
                "missing_span_links": self.missing_span_links,
            },
            "incomplete": incomplete or not edges,
            "missing_information": missing_reasons,
        }

    # -----------------------------------------
    # 6. FIND DEPENDENCY PATH
    # -----------------------------------------

    def find_dependency_path(self, source, target):
        try:
            return nx.shortest_path(self.graph, source=source, target=target)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []
