"""Reusable diagnostic rules and evidence helpers for RootIQ.

Rules describe reusable failure categories. They only produce a probable
explanation. Every supporting evidence item is taken from the supplied
telemetry evidence. No file path, line number, exception, API error or quota
value is invented here.
"""

SOURCE_LOCATION_UNAVAILABLE = (
    "Exact source-code location unavailable. "
    "Investigate the identified service and operation."
)

FAILURE_STATUSES = {
    "error", "timeout", "failed", "failure", "exception", "panic", "fatal",
    "denied", "unavailable", "refused",
}

SOURCE_FIELD_ALIASES = {
    "file_path": ("file_path", "file", "source_file", "path"),
    "function_name": ("function_name", "function", "method", "source_function"),
    "line_number": ("line_number", "line", "source_line"),
    "exception_type": ("exception_type", "exception", "exception_name"),
    "error_code": ("error_code", "code"),
    "stack_trace": ("stack_trace", "traceback", "stack"),
    "http_status": ("http_status", "status_code", "http_code"),
    "endpoint": ("endpoint", "request_endpoint", "route"),
    "error_message": ("error_message",),
    "operation": ("operation",),
}


def _pick_value(item, keys):
    attributes = item.get("attributes") or {}
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
        if isinstance(attributes, dict) and key in attributes:
            value = attributes.get(key)
            if value not in (None, ""):
                return value
    return None


def effective_status(item):
    status = item.get("status")
    if status in (None, ""):
        attributes = item.get("attributes") or {}
        status = attributes.get("status") if isinstance(attributes, dict) else None
    return str(status or "").strip().lower()


def is_failure_evidence(item):
    evidence_type = item.get("evidence_type")
    if evidence_type in {"failure_event", "failure_log", "failure_trace"}:
        return True

    status = effective_status(item)
    if status in FAILURE_STATUSES:
        return True

    text = " ".join(
        str(item.get(key, "") or "")
        for key in ("name", "metric", "message", "error_message", "exception_type")
    ).lower()
    return any(token in text for token in ("timeout", "failure", "error", "exception", "refused", "unauthorized", "forbidden"))


def diagnostic_context_from(item):
    """Return only diagnostic context that exists on the evidence item."""
    if not isinstance(item, dict):
        return None

    context = {}
    for field, aliases in SOURCE_FIELD_ALIASES.items():
        value = _pick_value(item, aliases)
        if value is None:
            continue
        if field == "line_number":
            try:
                value = int(value)
            except (TypeError, ValueError):
                continue
        if field == "http_status":
            try:
                value = int(value)
            except (TypeError, ValueError):
                continue
        context[field] = value

    if not context:
        return None

    context["has_source_location"] = bool(
        context.get("file_path")
        or context.get("function_name")
        or context.get("line_number") is not None
        or context.get("stack_trace")
    )
    if item.get("evidence_id"):
        context["evidence_id"] = item.get("evidence_id")
    if item.get("service"):
        context["service"] = item.get("service")
    return context


def evidence_text(item):
    attributes = item.get("attributes") or {}
    parts = []
    for key in (
        "evidence_type", "metric", "name", "message", "status",
        "exception_type", "error_code", "error_message", "endpoint",
        "operation", "http_status", "details",
    ):
        value = item.get(key)
        if value not in (None, ""):
            parts.append(str(value))
    if isinstance(attributes, dict):
        for key, value in attributes.items():
            if isinstance(value, (str, int, float)) and value not in (None, ""):
                parts.append(str(value))
    return " ".join(parts).lower()


def describe_evidence(item):
    """Create a factual evidence line from actual evidence values only."""
    if not isinstance(item, dict):
        return ""

    service = item.get("service") or "unknown service"
    timestamp = item.get("timestamp") or "timestamp unavailable"
    evidence_type = item.get("evidence_type")

    if evidence_type == "anomaly":
        metric = item.get("metric") or item.get("name") or "unknown metric"
        parts = [f"Anomalous metric {metric} on {service} at {timestamp}"]
        details = item.get("details")
        if isinstance(details, dict):
            if details.get("mean") is not None:
                parts.append(f"window mean={details.get('mean')}")
            if details.get("count") is not None:
                parts.append(f"samples={details.get('count')}")
        if item.get("anomaly_severity"):
            parts.append(f"severity={item.get('anomaly_severity')}")
        if item.get("robust_z") is not None:
            parts.append(f"robust_z={item.get('robust_z')}")
        if item.get("baseline_median") is not None:
            parts.append(f"baseline_median={item.get('baseline_median')}")
        if item.get("trace_id"):
            parts.append(f"trace={item.get('trace_id')}")
        return ", ".join(parts) + "."

    status = effective_status(item) or "failure"
    name = item.get("name") or item.get("metric") or "event"
    parts = [f"{status} evidence {name} on {service} at {timestamp}"]
    if item.get("message"):
        parts.append(f"message={item.get('message')}")
    if item.get("exception_type"):
        parts.append(f"exception={item.get('exception_type')}")
    if item.get("error_code"):
        parts.append(f"error_code={item.get('error_code')}")
    if item.get("http_status") is not None:
        parts.append(f"http_status={item.get('http_status')}")
    if item.get("endpoint"):
        parts.append(f"endpoint={item.get('endpoint')}")
    if item.get("operation"):
        parts.append(f"operation={item.get('operation')}")
    if item.get("trace_id"):
        parts.append(f"trace={item.get('trace_id')}")
    return ", ".join(parts) + "."


def operation_from(item):
    value = _pick_value(
        item, ("operation", "endpoint", "metric", "name")
    )
    return str(value) if value not in (None, "") else None


def _has_http_status(item, statuses):
    value = _pick_value(item, SOURCE_FIELD_ALIASES["http_status"])
    try:
        return int(value) in statuses
    except (TypeError, ValueError):
        return False


# Rules are ordered from specific categories to broader categories.
DIAGNOSTIC_RULES = [
    {
        "id": "api_auth_failure",
        "category": "api_auth_failure",
        "label": "API authentication failure",
        "priority": "high",
        "failure_only": True,
        "keywords_any": [
            "unauthorized", "forbidden", "authentication", "auth failure",
            "invalid api key", "invalid_api_key", "access denied",
            "credential", "token expired", "401", "403",
        ],
        "http_status_any": [401, 403],
        "problem": "{service} is returning API authentication or authorization failures.",
        "probable_reason": (
            "Requests from {service} were rejected because credentials are missing, "
            "expired, invalid, or lack permission for the called API."
        ),
        "why": (
            "Authentication-related failure evidence was observed for {service} "
            "during the incident period."
        ),
        "action": (
            "Verify the API credential, token lifetime and permission scope used by "
            "{service}, then rotate or correct the credential if it is invalid."
        ),
        "troubleshooting_steps": [
            "Confirm which endpoint and operation returned the rejected response.",
            "Check whether the API key, token or service account is present and not expired.",
            "Verify the credential has the required permission scope for the endpoint.",
            "Compare environment configuration between this service and working environments.",
            "Rotate or correct the credential and redeploy or restart the affected service.",
            "Retry the failing request and inspect the response status.",
        ],
        "verification_steps": [
            "Send a test request to the affected endpoint with the corrected credential.",
            "Confirm that the request no longer returns HTTP 401 or 403.",
            "Run the RootIQ analysis again and check whether the authentication failure evidence is gone.",
        ],
        "limitations": (
            "Authentication failures can also be caused by provider-side policy changes "
            "or clock skew; verify the identity provider configuration separately."
        ),
        "verification": (
            "Send a test request to the affected endpoint and confirm it is accepted. "
            "Then rerun the analysis and compare the result."
        ),
    },
    {
        "id": "quota_or_rate_limit",
        "category": "quota_or_rate_limit",
        "label": "API quota or rate limit exhaustion",
        "priority": "high",
        "failure_only": True,
        "keywords_any": [
            "quota", "rate limit", "rate_limit", "429", "too many requests",
            "throttl", "limit exceeded", "usage limit", "requests per",
        ],
        "http_status_any": [429],
        "problem": "{service} is failing because an API quota or rate limit appears to be exhausted.",
        "probable_reason": (
            "Requests from {service} were rejected or throttled after exceeding an "
            "API quota or rate limit."
        ),
        "why": (
            "Quota or rate-limit style failure evidence was observed for {service} "
            "during the incident period."
        ),
        "action": (
            "Inspect the quota and rate-limit status for {service}, reduce request pressure "
            "or request a quota increase, and verify retry and backoff behaviour."
        ),
        "troubleshooting_steps": [
            "Check the provider response headers or error body for rate-limit and reset details.",
            "Compare current request volume with the configured quota or rate limit.",
            "Identify retry storms, duplicate requests or missing caching that increase call volume.",
            "Check that retry logic uses backoff and respects reset times.",
            "Apply throttling, caching or a quota increase appropriate to the workload.",
            "Retry the operation after the quota window resets or the limit is raised.",
        ],
        "verification_steps": [
            "Send a small number of test requests and confirm they complete without HTTP 429 or quota errors.",
            "Monitor request volume and quota usage over the next window.",
            "Run the analysis again and compare the quota-related failure evidence with the previous run.",
        ],
        "limitations": (
            "The telemetry may not include the provider quota dashboard. Confirm the "
            "actual limit and usage in the provider console before changing configuration."
        ),
        "verification": (
            "Retry the request after reducing volume or increasing the limit. Confirm it "
            "succeeds and rerun the analysis to compare observations."
        ),
    },
    {
        "id": "external_api_timeout",
        "category": "external_api_timeout",
        "label": "External API timeout",
        "priority": "high",
        "failure_only": True,
        "keywords_any": [
            "timeout", "timed out", "gateway_timeout", "504",
            "provider_timeout", "external_timeout", "upstream_timeout",
        ],
        "requires_context_any": [
            "provider", "external", "upstream", "third-party", "third party",
        ],
        "problem": "{service} is experiencing external API request timeouts.",
        "probable_reason": (
            "The external provider is responding beyond the configured request timeout, "
            "or the connection to the provider is slower than expected."
        ),
        "why": (
            "Timeout evidence and elevated request duration were observed for {service} "
            "around the same incident period."
        ),
        "action": (
            "Investigate external provider response delays for {service}. Review timeout "
            "configuration, retry and backoff policy, authentication, quota and provider availability."
        ),
        "troubleshooting_steps": [
            "Verify the external provider's current status and availability.",
            "Check API authentication and account quota for the provider integration.",
            "Inspect the configured request timeout for the affected integration.",
            "Review retry and backoff settings so failed requests do not amplify load.",
            "Check whether the provider returns HTTP errors or slow responses in provider logs.",
            "Retry the request after the provider or timeout configuration issue is corrected.",
        ],
        "verification_steps": [
            "Run another request through the affected operation and measure its duration.",
            "Confirm the request completes successfully within the configured timeout.",
            "Rerun the analysis and compare timeout evidence and response duration with the previous result.",
        ],
        "limitations": (
            "A timeout can be caused by the provider, the network path, or an internal "
            "queue before the request is sent. Check each layer before changing the timeout."
        ),
        "verification": (
            "Run the affected request again and check whether it completes successfully "
            "within the configured timeout. Then rerun the analysis."
        ),
    },
    {
        "id": "database_connection_failure",
        "category": "database_connection_failure",
        "label": "Database connection failure",
        "priority": "high",
        "failure_only": True,
        "keywords_any": [
            "connection refused", "connection pool exhausted", "pool exhausted",
            "too many connections", "cannot connect", "database unavailable",
            "db_connection_failed", "database_connection_failed",
            "connection reset", "connection failure", "connection failed",
        ],
        "problem": "{service} cannot establish or maintain a database connection.",
        "probable_reason": (
            "Database connections are unavailable, refused, or exhausted before the "
            "query can run."
        ),
        "why": (
            "Connection failure evidence was observed for {service} during the incident period."
        ),
        "action": (
            "Inspect database availability, connection-pool limits and active connection "
            "usage for {service}, then correct the connection configuration or capacity."
        ),
        "troubleshooting_steps": [
            "Confirm the database host and port are reachable from the affected service.",
            "Check database process health, restarts and maintenance activity.",
            "Inspect connection-pool size, active connections, waiting requests and timeouts.",
            "Look for leaked or long-lived transactions that hold connections open.",
            "Verify credentials and TLS settings used by the connection string.",
            "Increase capacity or fix the connection leak, then retry the database operation.",
        ],
        "verification_steps": [
            "Open a fresh database connection through the application path and run a simple query.",
            "Confirm connection-pool usage returns to a normal range.",
            "Rerun the analysis and check whether connection failure evidence is still present.",
        ],
        "limitations": (
            "Connection failures may come from network policy or database-side limits that "
            "are not visible in application telemetry."
        ),
        "verification": (
            "Run a simple query through the application connection path and confirm it "
            "succeeds. Then rerun the analysis and compare the result."
        ),
    },
    {
        "id": "database_query_timeout",
        "category": "database_query_timeout",
        "label": "Database query timeout",
        "priority": "high",
        "failure_only": True,
        "keywords_any": [
            "database_query_timeout", "db_timeout", "query timeout",
            "slow query", "deadlock", "lock wait", "statement timeout",
            "query_duration",
        ],
        "problem": "{service} is experiencing database query timeouts or slow queries.",
        "probable_reason": (
            "A database query exceeded its execution timeout because it is slow, "
            "blocked by a lock, or competing for limited database resources."
        ),
        "why": (
            "Database query timeout evidence was observed for {service} around the same "
            "incident period as elevated query duration."
        ),
        "action": (
            "Investigate slow queries, execution time and database connection-pool usage "
            "for {service}, and optimise or unblock the failing query."
        ),
        "troubleshooting_steps": [
            "Identify the slow or timed-out query operation from the database logs or query stats.",
            "Inspect the query plan and check for missing indexes or full table scans.",
            "Check for lock waits, long-running transactions and blocking sessions.",
            "Review database CPU, memory, I/O and connection-pool saturation.",
            "Optimise the query, add an index, or reduce concurrent load as appropriate.",
            "Retry the operation and confirm the query finishes within the configured timeout.",
        ],
        "verification_steps": [
            "Run the affected query or operation again and record its execution time.",
            "Confirm the query completes without timeout or lock-wait errors.",
            "Rerun the analysis and compare query timeout evidence and duration with the previous run.",
        ],
        "limitations": (
            "Application telemetry may not include the full SQL statement or query plan. "
            "Use database monitoring and logs to confirm the exact query."
        ),
        "verification": (
            "Run the affected query again and confirm it completes within the timeout. "
            "Then rerun the analysis and compare observations."
        ),
    },
    {
        "id": "invalid_input_or_schema",
        "category": "invalid_input_or_schema",
        "label": "Invalid input or schema error",
        "priority": "medium",
        "failure_only": True,
        "keywords_any": [
            "validation", "invalid input", "invalid_input", "schema",
            "bad request", "malformed", "unprocessable", "422",
            "missing field", "type error", "deserialization",
        ],
        "http_status_any": [400, 422],
        "problem": "{service} is rejecting requests because of invalid input or a schema mismatch.",
        "probable_reason": (
            "The request payload or upstream response does not match the expected "
            "schema, so validation fails before processing completes."
        ),
        "why": (
            "Validation, schema, or bad-request failure evidence was observed for {service} "
            "during the incident period."
        ),
        "action": (
            "Inspect the request payload and schema contract for {service}, compare it with "
            "the current producer, and correct the mismatched field or validation rule."
        ),
        "troubleshooting_steps": [
            "Locate a failing request and inspect the request or response payload.",
            "Compare the payload fields and types with the expected schema or API contract.",
            "Check whether an upstream service or recent deployment changed the payload format.",
            "Review validation rules for fields that are newly required or renamed.",
            "Correct the producer, contract, or validation rule and test with a representative payload.",
            "Retry the request and confirm validation succeeds.",
        ],
        "verification_steps": [
            "Send a representative valid payload and confirm it is accepted.",
            "Check that invalid payloads are still rejected with a clear validation message.",
            "Rerun the analysis and compare schema or validation failure evidence with the previous run.",
        ],
        "limitations": (
            "If the telemetry does not include the request payload, confirm the schema mismatch "
            "from application logs or a captured request."
        ),
        "verification": (
            "Send a valid representative request and confirm it succeeds. Then rerun the "
            "analysis and compare observations."
        ),
    },
    {
        "id": "network_connectivity",
        "category": "network_connectivity",
        "label": "Network connectivity problem",
        "priority": "high",
        "failure_only": True,
        "keywords_any": [
            "connection refused", "econnrefused", "econnreset", "dns",
            "name resolution", "network unreachable", "no route to host",
            "socket", "tls error", "ssl certificate", "connection reset by peer",
            "network",
        ],
        "problem": "{service} is experiencing network connectivity failures to another service or endpoint.",
        "probable_reason": (
            "A network path, DNS lookup, socket connection, or TLS handshake is failing "
            "between {service} and its dependency."
        ),
        "why": (
            "Network-related connection failure evidence was observed for {service} "
            "during the incident period."
        ),
        "action": (
            "Trace the network path from {service} to the target dependency, then check DNS, "
            "routing, firewall rules, load balancer health and TLS certificates."
        ),
        "troubleshooting_steps": [
            "Confirm the target hostname resolves correctly from the affected service.",
            "Test TCP connectivity and latency to the target host and port.",
            "Check firewall, security-group, network-policy and load-balancer configuration.",
            "Verify TLS certificate validity and trust-chain configuration if encryption is used.",
            "Check whether the target service or ingress is healthy and listening.",
            "Correct the network, DNS or certificate issue and retry the request.",
        ],
        "verification_steps": [
            "Retry the failed connection from the affected service and confirm it succeeds.",
            "Verify DNS resolution and TLS handshake complete without errors.",
            "Rerun the analysis and compare connectivity failure evidence with the previous run.",
        ],
        "limitations": (
            "Application telemetry may not identify which network hop failed. Use network "
            "tracing and infrastructure logs to confirm."
        ),
        "verification": (
            "Retry the failed connection from the service and confirm success. Then rerun "
            "the analysis and compare observations."
        ),
    },
    {
        "id": "repeated_exceptions",
        "category": "repeated_exceptions",
        "label": "Repeated application exceptions",
        "priority": "high",
        "failure_only": True,
        "min_matches": 2,
        "keywords_any": ["exception", "traceback", "stack trace", "unhandled error"],
        "problem": "{service} is repeatedly raising application exceptions.",
        "probable_reason": (
            "The same or related application exception is occurring repeatedly in {service}, "
            "which suggests a persistent defect or dependency failure rather than a single transient error."
        ),
        "why": (
            "Multiple exception events were observed for {service} during the incident period."
        ),
        "action": (
            "Group the repeating exceptions by type and message, inspect the supplied stack trace "
            "or source location when available, and fix the failing code path or its dependency."
        ),
        "troubleshooting_steps": [
            "Group exception events by type, message and operation to find the dominant failure.",
            "Open the source file, function and line when that context is present in the evidence.",
            "Inspect the failing request inputs and the dependency response at the exception point.",
            "Reproduce the exception in a test or staging environment with the same input.",
            "Correct the defective code path, input validation or dependency handling.",
            "Deploy the fix and retry the affected operation.",
        ],
        "verification_steps": [
            "Reproduce the previously failing request and confirm it no longer raises the exception.",
            "Check application logs for the exception after the fix is deployed.",
            "Rerun the analysis and compare exception evidence with the previous run.",
        ],
        "limitations": (
            "The exception type alone does not prove the root cause. Confirm the failing "
            "code path from application logs or stack traces."
        ),
        "verification": (
            "Re-run the failing operation and confirm no exception is raised. Then rerun "
            "the analysis and compare observations."
        ),
    },
    {
        "id": "database_connection_pressure",
        "category": "database_connection_pressure",
        "label": "Database connection pressure",
        "priority": "high",
        "failure_only": False,
        "keywords_any": [
            "db_connection_usage", "database_connection_usage", "connections_used",
            "connection_usage", "connection_pool_usage", "db_connections",
            "database_connections", "active_connections", "connection_saturation",
            "connection exhaustion", "connection exhausted", "connection pool exhausted",
        ],
        "problem": "{service} is using a high share of its database connection capacity.",
        "probable_reason": (
            "Database connections are close to the configured pool or database limit, "
            "leaving too few free connections for new queries."
        ),
        "why": (
            "A connection-usage metric for {service} moved above its healthy baseline "
            "during the incident period."
        ),
        "action": (
            "Check active and idle database connections for {service}, find leaked or long-lived "
            "connections, and raise the pool or database limit only after fixing leaks."
        ),
        "troubleshooting_steps": [
            "Compare current connection usage with the configured pool and database limits.",
            "List active, idle and waiting connections and find sessions held open for a long time.",
            "Check code paths that open connections for missing close or release calls.",
            "Inspect long-running transactions and lock waits that hold connections open.",
            "Fix connection leaks and reduce hold time, then adjust pool size within database limits.",
            "Retry the database operation and watch connection usage return to baseline.",
        ],
        "verification_steps": [
            "Confirm connection usage falls below the configured limit with free capacity.",
            "Run the affected operation and confirm it completes without connection errors.",
            "Rerun the analysis and compare connection-usage evidence with the previous run.",
        ],
        "limitations": (
            "The telemetry may report usage without showing which process holds each connection. "
            "Use database session statistics to find the exact holder."
        ),
        "verification": (
            "Confirm connection usage returns to a normal level, retry the operation, "
            "and rerun the analysis to compare observations."
        ),
    },
    {
        "id": "database_slow_query",
        "category": "database_slow_query",
        "label": "Slow database query",
        "priority": "high",
        "failure_only": False,
        "keywords_any": [
            "query_duration", "query_latency", "query_execution", "slow_query",
            "db_query_duration", "db_query_latency", "review_query_duration",
            "community_review_query",
        ],
        "problem": "{service} is taking longer than its baseline to run database queries.",
        "probable_reason": (
            "A database query is slow because of missing indexes, a poor query plan, lock waits, "
            "or competition for limited database resources such as connections or CPU."
        ),
        "why": (
            "A database query-duration metric for {service} moved above its healthy baseline "
            "during the incident period."
        ),
        "action": (
            "Identify the slow query for {service}, inspect its query plan and indexes, check "
            "lock waits and connection pressure, then optimise or unblock the query."
        ),
        "troubleshooting_steps": [
            "Find the slow query operation and when its duration started to rise.",
            "Inspect the query plan for full table scans, missing indexes or large sorts.",
            "Check for lock waits, blocking sessions and long-running transactions.",
            "Review database CPU, memory, I/O and connection-pool usage in the same window.",
            "Optimise the query, add an index or reduce concurrent load as appropriate.",
            "Retry the affected operation and confirm query duration returns toward baseline.",
        ],
        "verification_steps": [
            "Run the affected query or operation again and record its execution time.",
            "Confirm the query finishes without timeout or lock-wait errors.",
            "Rerun the analysis and compare query-duration evidence with the previous run.",
        ],
        "limitations": (
            "Metric telemetry may not include the exact SQL statement or query plan. "
            "Confirm the slow query in database logs or query statistics."
        ),
        "verification": (
            "Run the affected query again and confirm its duration returns to the normal range. "
            "Then rerun the analysis and compare observations."
        ),
    },
    {
        "id": "elevated_error_rate",
        "category": "elevated_error_rate",
        "label": "Elevated error rate",
        "priority": "high",
        "failure_only": False,
        "keywords_any": [
            "error_rate", "failure_rate", "5xx_rate", "http_error_rate",
            "error_ratio", "errors_percent",
        ],
        "problem": "{service} is returning more failed requests than its baseline.",
        "probable_reason": (
            "A larger share of requests handled by {service} is failing, which may come from "
            "downstream timeouts, exceptions, resource pressure or rejected requests."
        ),
        "why": (
            "An error-rate metric for {service} moved above its healthy baseline during the "
            "incident period."
        ),
        "action": (
            "Inspect failed requests and logs for {service} by status code, exception type and "
            "operation, trace the dominant failure to its dependency or code path, and correct it."
        ),
        "troubleshooting_steps": [
            "Break down failing requests by status code, endpoint and exception type.",
            "Find the first error timestamp and match it with logs and deployment changes.",
            "Check whether failed requests depend on a slow or failing downstream service.",
            "Inspect resource usage, queue depth and connection limits on the affected service.",
            "Correct the failing dependency, code path or capacity limit.",
            "Retry the failing requests and confirm the error rate returns to baseline.",
        ],
        "verification_steps": [
            "Send successful test requests to the affected operation and confirm no errors return.",
            "Monitor the error rate over the next window and compare it with baseline.",
            "Rerun the analysis and confirm the error-rate anomaly is no longer flagged.",
        ],
        "limitations": (
            "An increased error rate shows the symptom. Confirm the exact failing operation and "
            "cause from logs, traces and failure events."
        ),
        "verification": (
            "Retry the affected operation, confirm error responses stop, then rerun the analysis "
            "and compare observations."
        ),
    },
    {
        "id": "resource_exhaustion",
        "category": "resource_exhaustion",
        "label": "Resource exhaustion",
        "priority": "high",
        "failure_only": False,
        "keywords_any": [
            "cpu_usage", "cpu_saturation", "high_cpu", "cpu",
            "memory_usage", "memory_pressure", "memory", "oom",
            "out of memory", "disk", "thread pool", "garbage collection",
            "resource exhausted", "saturation",
        ],
        "problem": "{service} is showing signs of resource exhaustion.",
        "probable_reason": (
            "A CPU, memory, disk, or worker-pool resource in {service} exceeded normal "
            "capacity, leaving too little headroom to process requests."
        ),
        "why": (
            "Resource-related metric or failure evidence was observed for {service} "
            "during the incident period."
        ),
        "action": (
            "Check CPU and memory saturation on {service}, inspect hot loops or leaks, "
            "verify resource limits, and scale capacity if the pressure is sustained."
        ),
        "troubleshooting_steps": [
            "Inspect CPU, memory, disk and worker-pool usage for the affected service around the incident window.",
            "Compare the usage with the baseline to determine whether the pressure is sustained or transient.",
            "Identify expensive requests, hot loops, excessive allocation or memory leaks.",
            "Check container or process limits and whether the service is being throttled or restarted.",
            "Scale capacity or fix the inefficient code path, then watch resource usage.",
            "Retry the affected operation and confirm latency and errors return to normal.",
        ],
        "verification_steps": [
            "Confirm CPU and memory usage return to the normal baseline range after the change.",
            "Run the affected operation and check that latency and error rate are normal.",
            "Rerun the analysis and compare resource anomaly evidence with the previous run.",
        ],
        "limitations": (
            "A high CPU or memory reading can be a symptom of another failure such as a retry storm. "
            "Inspect upstream causes before scaling capacity."
        ),
        "verification": (
            "Observe resource usage and affected operation latency after the change, then "
            "rerun the analysis and compare observations."
        ),
    },
    {
        "id": "high_application_latency",
        "category": "high_application_latency",
        "label": "High application latency",
        "priority": "high",
        "failure_only": False,
        "generic": True,
        "keywords_any": [
            "latency", "duration", "response_time", "slow_response", "slow",
        ],
        "problem": "{service} is responding more slowly than its baseline.",
        "probable_reason": (
            "Request handling in {service} is taking longer than the baseline, which may be "
            "caused by a slow dependency, internal resource pressure, or inefficient processing."
        ),
        "why": (
            "Latency or duration evidence was observed above the baseline for {service} "
            "during the incident period."
        ),
        "action": (
            "Examine latency trends for {service} and trace slow requests through its "
            "dependencies to locate the slow step."
        ),
        "troubleshooting_steps": [
            "Compare the affected operation's latency with the baseline and identify when it increased.",
            "Break down request time across dependencies using traces when trace IDs are available.",
            "Check whether a downstream service or database is also slow at the same time.",
            "Inspect resource usage and queue depth on the affected service.",
            "Locate the slowest span or operation and investigate its code path or dependency.",
            "Apply the appropriate fix and retry the affected operation.",
        ],
        "verification_steps": [
            "Measure the affected operation's latency again and compare it with the baseline.",
            "Confirm the request completes within its expected service level or timeout.",
            "Rerun the analysis and compare latency anomaly evidence with the previous run.",
        ],
        "limitations": (
            "Latency evidence shows where the symptom is visible, not always where the "
            "cause is located. Use traces and dependency data to confirm the slow step."
        ),
        "verification": (
            "Measure the affected operation again and confirm latency returns toward baseline. "
            "Then rerun the analysis and compare observations."
        ),
    },
]

RULES_BY_ID = {rule["id"]: rule for rule in DIAGNOSTIC_RULES}


def rule_matches(item, rule):
    text = evidence_text(item)
    failure_only = rule.get("failure_only", False)

    if failure_only and not is_failure_evidence(item):
        return False

    if rule.get("http_status_any") and _has_http_status(item, rule["http_status_any"]):
        return True

    keywords = rule.get("keywords_any") or []
    if not any(keyword in text for keyword in keywords):
        return False

    required_context = rule.get("requires_context_any")
    if required_context and not any(token in text for token in required_context):
        return False

    return True
