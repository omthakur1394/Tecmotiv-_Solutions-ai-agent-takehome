# Incident Report: `transient_blip`

## 1. Timeline
- **[tc_0001]** `get_alerts({})`: Retrieved 1 alert(s) for services ['gateway'].
- **[tc_0002]** `get_deploys({'hours_back': 24})`: Checked recent deploys (1 found).
- **[tc_0003]** `get_metrics({'service': 'gateway', 'window': '30m'})`: Inspected metrics for gateway.
- **[tc_0004]** `get_logs({'service': 'gateway', 'level': 'WARN', 'limit': 20})`: Inspected WARN/ERROR logs for gateway (2 lines).
- **[tc_0005]** `get_metrics({'service': 'api', 'window': '30m'})`: Inspected metrics for api.
- **[tc_0006]** `get_logs({'service': 'api', 'level': 'WARN', 'limit': 20})`: Inspected WARN/ERROR logs for api (0 lines).
- **[tc_0007]** `get_metrics({'service': 'db', 'window': '30m'})`: Inspected metrics for db.
- **[tc_0008]** `get_logs({'service': 'db', 'level': 'WARN', 'limit': 20})`: Inspected WARN/ERROR logs for db (0 lines).
- **[tc_0009]** `get_metrics({'service': 'worker', 'window': '30m'})`: Inspected metrics for worker.
- **[tc_0010]** `get_logs({'service': 'worker', 'level': 'WARN', 'limit': 20})`: Inspected WARN/ERROR logs for worker (0 lines).
- **[tc_0011]** `get_metrics({'service': 'storage', 'window': '30m'})`: Inspected metrics for storage.
- **[tc_0012]** `get_logs({'service': 'storage', 'level': 'WARN', 'limit': 20})`: Inspected WARN/ERROR logs for storage (0 lines).
- **[tc_0013]** `get_metrics({'service': 'gateway', 'window': '30m'})`: Transient issue on gateway cleared by itself; waited and re-checked without acting.

## 2. Root Cause
- **Service:** `gateway` ([tc_0003])
- **Fault:** `degraded_metrics` ([tc_0003])
- **Justification:** Transient issue on gateway cleared by itself; waited and re-checked without acting. ([tc_0003])

## 3. Action Taken
- No automatic remediation executed ([tc_0013]).

## 4. Blast Radius
- Affected/potentially impacted scope: gateway (all inbound client & partner traffic) ([tc_0001]).

## 5. Verification Result
- Status: `recovered_transient` ([tc_0013]).

## 6. Confidence & Unknowns
- **Confidence:** `medium` ([tc_0003]).
- **Unknown:** Exact trigger of the upstream connect timeout to api ([tc_0013])
- **Unknown:** Whether the degradation will recur ([tc_0013])
