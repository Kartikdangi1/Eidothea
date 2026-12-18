# Reading papers

- `eidothea fetch-fulltext --store --tag X --limit 100`: full texts from local files, S2ORC, arXiv
  (HTML, LaTeX source, PDF), PubMed Central and open-access copies.
- `eidothea find-free <doi>`: legal free versions of a paywalled paper (preprints, open-access copies,
  conference versions, authors' pages). A copy is accepted only if it shows the paper's title.
- `eidothea summarize`: an evidence card of each full text (its own key sentences), and with a model
  server a summary whose every quote and number is checked against the paper.
- `eidothea ask "question" --tag X`: the passages that answer a question, and with a model server an
  answer whose quotes are checked; unverified claims are marked.
- `eidothea enrich --tag X`: missing abstracts, Hugging Face models and datasets, GitHub stars.
- `eidothea cite --tag X --format bibtex|ris|csl-json`, or `--zotero` to create the items in your
  Zotero library.
