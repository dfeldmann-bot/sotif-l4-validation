# Raw rows of the audits

One line per computed drive, programme or condition, compressed. The results in the folder above are computed from them. The rows of the `verdict_*` files and of `false_alarms` were computed before the files of the process got their present names; the programme is the same (LEDGER R-20).

| Files | Study | Result |
|---|---|---|
| `verdict_*.jsonl.xz` | are the verdicts true (M5a, M5b, M6, M8, M13, M14) | `oc.json`, `blindzone.json`, `field.json` |
| `defects.jsonl.xz`, `false_alarms.jsonl.xz` | planted defects and clean programmes (M7) | `defects.json` |

```bash
# from mock-l4/: compute the results again from the rows, without the hours of simulation
W=$(mktemp -d); for f in evidence/audit/raw/verdict_*.xz; do n=${f##*/verdict_}; xz -dc "$f" > "$W/${n%.xz}"; done
for s in oc blindzone field; do python3 -m rx1.audit.$s --stage summary --work "$W"; done
git diff --stat evidence/audit      # empty: the published results follow from the rows
```
