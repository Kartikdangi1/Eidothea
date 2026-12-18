# Eidothea

![Eidothea logo](assets/logo.svg){ width="120" }

Eidothea finds the papers of a research field, from many sources at once, into one paper store; measures
how complete that store is; and turns it into ranked reading lists, full texts, quote-checked summaries
and answers.

```bash
pip install eidothea            # or: pip install -e . from a clone
eidothea doctor                 # what is set up
eidothea build medical_robotics # a whole field: search, venues, feeds, citations, a ranked catalog
eidothea ask "How is autonomy evaluated for suturing robots?" --tag medical_robotics
```

- **[Getting started](guide/getting-started.md)**: install, check the setup, build a first field.
- **[Finding papers](guide/finding.md)**: the sources, feeds, venues, citation routes and semantic search.
- **[Reading papers](guide/reading.md)**: full texts, free versions, summaries, questions, citations.
- **[Automation and MCP](guide/automation.md)**: daily digests, incremental runs, the MCP server.
- **[Configuration](guide/configuration.md)**: every setting and what it unlocks.
- **[Python API](api.md)**: one function per stage.
