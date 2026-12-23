import pandas as pd
import networkx as nx


class FailurePropagationAnalyzer:
    """
    Builds a possible failure propagation sequence from observed telemetry
    and known dependency edges.

    Direct evidence and inferred propagation are distinguished explicitly.
    No propagation link is invented when the dependency graph has no path.
    """

    FAILURE_TYPES = {"failure_event", "failure_log"}

    def analyze(self, evidence, dependency_graph, temporal=None):
        if not evidence:
            return {
                "sequence": [],
                "affected_services": [],
                "earliest_supported_service": None,
                "note": "No evidence available to construct a propagation sequence.",
            }

        oriented_graph = dependency_graph
        if oriented_graph is not None and not isinstance(oriented_graph, nx.DiGraph):
            # Support passing a DependencyAnalyzer instance directly.
            oriented_graph = getattr(oriented_graph, "graph", None)

        by_service = {}
        for item in evidence:
            service = item.get("service")
            if not service:
                continue
            bucket = by_service.setdefault(service, {"timestamps": [], "items": [], "failure": False})
            parsed = pd.to_datetime(item.get("timestamp"), utc=True, errors="coerce")
            if not pd.isna(parsed):
                bucket["timestamps"].append(parsed)
            bucket["items"].append(item)
            if item.get("evidence_type") in self.FAILURE_TYPES:
                bucket["failure"] = True

        if not by_service:
            return {
                "sequence": [],
                "affected_services": [],
                "earliest_supported_service": None,
                "note": "Evidence has no usable service or timestamp information.",
            }

        first_seen = {}
        for service, bucket in by_service.items():
            if bucket["timestamps"]:
                first_seen[service] = min(bucket["timestamps"])

        if not first_seen:
            return {
                "sequence": [],
                "affected_services": sorted(by_service),
                "earliest_supported_service": None,
                "note": "No valid timestamps are available.",
            }

        # Prefer supported candidates (failure events or repeated anomalies)
        # over a single isolated anomaly when choosing the origin.
        supported = []
        for service, bucket in by_service.items():
            anomaly_count = sum(
                1 for item in bucket["items"]
                if item.get("evidence_type") == "anomaly"
            )
            if bucket["failure"] or anomaly_count >= 2:
                supported.append(service)

        pool = [s for s in supported if s in first_seen] or list(first_seen)
        earliest_service = min(pool, key=first_seen.get)
        earliest_time = first_seen[earliest_service]

        sequence = [self._stage(earliest_service, by_service[earliest_service], first_seen, None, "root_candidate")]

        reachable = {}
        if oriented_graph is not None and earliest_service in oriented_graph:
            # Propagation flows from a dependency to its callers, so expand
            # along reverse edges (dependency -> caller).
            reverse_graph = oriented_graph.reverse(copy=False)
            for target in by_service:
                if target == earliest_service:
                    continue
                try:
                    path = nx.shortest_path(reverse_graph, earliest_service, target)
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    continue
                if len(path) > 1:
                    reachable[target] = path

        # Include reachable services first, ordered by first observation time.
        ordered = sorted(
            [s for s in by_service if s != earliest_service],
            key=lambda s: first_seen.get(s, pd.Timestamp.max.tz_localize("UTC")),
        )

        previous_time = earliest_time
        previous_service = earliest_service

        for service in ordered:
            path = reachable.get(service)
            bucket = by_service[service]
            delta = None
            if service in first_seen:
                delta = round((first_seen[service] - previous_time).total_seconds(), 3)

            if path:
                relation = "inferred_propagation"
                link_kind = self._path_evidence(oriented_graph, path)
                note = (
                    "Dependency path exists from "
                    f"{earliest_service} to {service}: {' -> '.join(path)}"
                )
            else:
                relation = "direct_evidence"
                link_kind = None
                note = (
                    "Telemetry evidence exists for this service, but no known "
                    "dependency path links it to the earliest service."
                )

            stage = self._stage(
                service,
                bucket,
                first_seen,
                delta,
                relation,
                link_kind=link_kind,
                path=path,
                note=note,
                previous_service=previous_service,
            )
            sequence.append(stage)

            if service in first_seen:
                previous_time = first_seen[service]
                previous_service = service

        return {
            "sequence": sequence,
            "affected_services": sorted(by_service),
            "earliest_supported_service": earliest_service,
            "earliest_observation": earliest_time.isoformat(),
            "note": (
                "Progressions marked 'inferred_propagation' follow known dependency "
                "edges plus observed timing. They are hypotheses, not proof of causation."
            ),
        }

    @staticmethod
    def _path_evidence(graph, path):
        kinds = []
        if graph is None:
            return None
        for i in range(len(path) - 1):
            first, second = path[i], path[i + 1]
            # path is in reverse (dependency -> caller) order, while graph
            # edges point caller -> dependency.
            if graph.has_edge(second, first):
                data = graph[second][first]
                kinds.extend(sorted(data.get("evidence_types", [])))
        return sorted(set(kinds)) if kinds else ["edge_without_provenance"]

    @staticmethod
    def _stage(service, bucket, first_seen, delta, relation, link_kind=None, path=None, note=None, previous_service=None):
        items = bucket["items"]
        failure_items = [i for i in items if i.get("evidence_type") in {"failure_event", "failure_log"}]
        anomaly_items = [i for i in items if i.get("evidence_type") == "anomaly"]

        return {
            "service": service,
            "role": relation,
            "first_observed_at": first_seen[service].isoformat() if service in first_seen else None,
            "delta_seconds_from_previous": delta,
            "previous_service": previous_service,
            "evidence_count": len(items),
            "anomaly_count": len(anomaly_items),
            "failure_event_count": len(failure_items),
            "has_failure_event": bool(failure_items),
            "sample_metrics": sorted({
                str(i.get("metric")) for i in anomaly_items if i.get("metric")
            }),
            "trace_ids": sorted({
                str(i.get("trace_id")) for i in items if i.get("trace_id")
            }),
            "link_kind": link_kind,
            "dependency_path": path,
            "evidence_kind": "direct" if relation in {"root_candidate", "direct_evidence"} else "inferred",
            "note": note,
        }
