# Outputs

`concept_property_graph.json` is generated, not committed — the build is
deterministic, so regenerating it is cheaper than reviewing 2,550 lines of JSON in
a diff. It is also what the web app's ingest reads, so it has to exist locally:

```bash
python Knowledge_Graph/scripts/build_graph.py
```
