# empty-result-evidence-checker

Offline pure-function verdicts on whether an empty / not-found result
actually proves absence — and when it proves nothing at all.

## Why this exists

"Not found" gets misreported as "does not exist / was deleted / never
ran" all the time. The query may have failed with permission denied, a
transport error, or a timeout that some layer swallowed into an empty
list. Or nobody ever explicitly inspected the target location — it was
merely absent from some list that was never guaranteed complete. Or the
search only covered part of the space where the target could live.

Absence of evidence is evidence of absence only when the search was
**explicit, complete, error-free, and authoritative**. This shell does
exactly that judgment and nothing else: it does not query any API,
read files, or store credentials. Callers collect evidence fields
themselves and pass them in.

## Verdicts

| verdict | meaning |
|---|---|
| `absence_confirmed` | `empty_list`/`not_found` **and** explicitly inspected **and** coverage complete **and** error-masking ruled out (`error_masked_as_empty=False`) **and** source authoritative — the only path to this verdict |
| `absence_unproven` | empty/not-found, but at least one gate is false or not established (no explicit inspection, non-authoritative source, masking not ruled out) |
| `error_masked_as_absence` | an underlying error was swallowed and surfaced as an empty result |
| `partial_coverage` | `partial` result, or an explicitly inspected empty/not-found result whose complete coverage is false or not established |
| `presence_confirmed` | `present` result (unless it contradicts `error_masked_as_empty=True`, which is `insufficient_evidence`) |
| `insufficient_evidence` | error kinds (`error`/`timeout`/`permission_denied`/`transport_error`), malformed or contradictory evidence |

Hard rules: **permission/transport/timeout errors never prove absence**,
and **an empty result without explicit inspection of the target
location is not absence evidence**.

## Functions (`src/empty_result_evidence.py`, stdlib only, pure)

- `assess_empty_result(evidence)` — evidence is a dict with
  `result_kind` (str) and bool fields `inspected_explicitly`,
  `coverage_complete`, `error_masked_as_empty`,
  `source_authoritative`. Bool fields must be exactly `bool`
  (`0`/`1`/`"true"` are malformed → `insufficient_evidence`); a missing
  bool field means "not established"; missing required evidence can
  never produce `absence_confirmed`.
  `result_kind` must be exactly `str` and a known kind. Unknown fields
  are ignored and never echoed; reasons are fixed phrases.
- `summarize(verdicts)` — counts per verdict; unknown/malformed
  entries count as `insufficient_evidence`. If iteration fails
  partway, the whole input counts as one `insufficient_evidence`.

## Example

```sh
PYTHONPATH=src python3 your_script.py
```

```python
from empty_result_evidence import assess_empty_result

# A list query came back empty, but nobody checked the target itself
# and coverage is unknown (example values):
print(assess_empty_result({"result_kind": "empty_list"}))
# {'verdict': 'absence_unproven', ...}  # not "does not exist"
```

## How this differs from neighbours

- `cron-evidence-window-checker` audits whether a scheduler's rolling
  runs window can support a "did not run" conclusion — a time-window
  evidence problem. This project is the general case for any
  empty/not-found query result: explicit inspection, coverage,
  error-masking, and source authority.
- Healthchecks / uptime monitors observe a live service; this judges
  evidence you already collected, offline.
- Generic 404 / not-found handling returns a status; this decides
  whether that status may be promoted to a business-level "it does not
  exist" conclusion.

## Config

`config.example.yaml` is an illustrative configuration for callers; the
library does not read configuration files. All numbers in the example
file are **examples only**.

## Tests

33 tests, including adversarial cases (bool borrowed from `0`/`1`,
unhashable values, huge integers, unknown-field echo, raising
generators) and a 648-combination invariant sweep proving only the
two fully-established empty/not-found combinations confirm absence:

```sh
python3 -m py_compile src/empty_result_evidence.py
python3 -m unittest discover -s tests
```

No network, no I/O. MIT licensed.
