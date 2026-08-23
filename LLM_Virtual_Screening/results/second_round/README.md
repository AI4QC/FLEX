# Second-Round Results

Status: **in progress**.

The publication handoff will contain:

```text
second_round/
|-- accepted/    # one consolidated JSONL per model and P1-P4 arm
|-- summary/     # Top20, consensus, prompt-change, space, usage, and cost tables
`-- manifests/   # settings, source hashes, validation coverage, and provenance
```

Do not copy raw provider responses, request payloads, validation scratch files,
retry directories, logs, or credentials into this directory. Those artifacts
remain local and are represented by aggregate counts and SHA256 manifests.
