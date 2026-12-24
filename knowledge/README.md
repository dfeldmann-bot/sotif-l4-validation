# Knowledge base

What the research behind RX-1 found, in files that code and people can read. State: 2026-12-24: 115 sources, 67 routes in 15 process steps, 23 contradictions, 5 corrections.

| File | Content |
|---|---|
| `sources.yaml` | Every source with identifier and reading status |
| `routes.yaml` | Alternative routes for each process step. RX-1 executed 55 of them; the results against the truth are in [routes.json](../mock-l4/evidence/audit/routes.json) and on the [method map](../mock-l4/site/sotif-map.html) |
| `contradictions.yaml` | Where sources disagree, and how RX-1 treats it |
| `edges.tsv` | Links between the nine stages of the SOTIF process, other documents and the steps with alternatives |
| `corrections.yaml` | Errors found in our own earlier documents |
| `kb.py` | Full-text search over these files, `docs/` and `mock-l4/` |
| `check_sources.py` | Consistency check |

```
python3 knowledge/kb.py ask "Is subset simulation conservative?"
python3 knowledge/check_sources.py
python3 -m pytest knowledge/tests
```

How far to trust it:

- Read the `status` of a source before you use a claim. `abstract`, `secondary` and `not_read` do not support details.
- Web pages were mostly read through a summarising tool. Check numbers against the original before you use them.
- In `edges.tsv`, `source_id` names the document a link is about. The link itself is our reading, not a quotation.
- `executed_in` names the module that runs a route. Whether a result exists stands in `routes.json`, not here.
- ISO text is paraphrased. Check the standard itself for the exact wording.
