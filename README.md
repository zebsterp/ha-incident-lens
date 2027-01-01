# HA Incident Lens

Offline, dependency-free Home Assistant Core log triage and before/after comparison. Intended for maintainers and users who have exported logs and want a compact report without sending raw logs to an AI service or installing anything on Home Assistant.

## Quick start

Requires Python 3.10 or later. No third-party packages. Download raw Core logs from Settings → System → Logs, or export them using your installation's CLI. See [HA log documentation](https://www.home-assistant.io/common-tasks/general/logs/).

```sh
python3 ha_incident_lens.py scan examples/before.log
python3 ha_incident_lens.py compare examples/before.log examples/after.log
python3 ha_incident_lens.py scan my-export.log --json > report.json
python3 -m unittest discover -s tests -v
```

Windows: use `py -3` in place of `python3`. `-` can be used once as an input for stdin. The sample logs are invented, not collected from a real home.

## What the numbers mean

The parser handles standard Home Assistant Core log headers (with optional color escapes or Docker timestamp prefix). It counts warning/error/critical events by integration and fixed heuristic category, and shows relative minute buckets. The category is a clue, not a diagnosis. Unrecognized or continuation lines are counted, not copied. The hourly rate is a count divided by the span between earliest and latest parsed timestamps, not uptime; zero-duration samples have no rate. Use equivalent logging levels and comparable activity before/after a change. The tool does not deduplicate overlapping files, infer gaps, or judge causal improvement.

## Privacy and limitations

No network connections or HA credentials. Report fields are generated from a restricted schema; no raw messages, URLs, token strings, hostnames, file paths or stack traces are emitted. Integration domain names that match the Core/custom-component namespace pattern, relative timing and counts are retained, so review any report before sharing. Inputs are never modified. The tool deliberately does not attempt to support all log formats, JSON system journal exports, HA Supervisor logs, or decode integration-specific payloads. Unknown categories remain unknown. A syntactically valid but adversarial log could put arbitrary identifiers into a namespace; treat reports as potentially sensitive nonetheless.

See [Russian guide](README.ru.md), [SPEC](SPEC.md), [CONTRIBUTING](CONTRIBUTING.md) and [SECURITY](SECURITY.md). Prototype 0.1.1; no claim of Home Assistant affiliation or production adoption.

For sharing, `--anonymous` substitutes source aliases consistently across one comparison. This removes integration names; counts, categories and relative timing are still visible. Aliases intentionally are not stable across independent reports.
