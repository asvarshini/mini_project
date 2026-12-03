# Root cause analysis
Planned modules:
- evidence_collector.py: collect related anomalies, logs, traces and events
- temporal_analysis.py: order evidence by timestamp
- root_cause_ranker.py: rank hypotheses and expose scoring reasons
- diagnosis.py: produce a structured incident diagnosis

Return hypotheses with evidence and uncertainty. Do not claim causal certainty
from correlation alone.
