# Finding papers

Every route below stores into the same paper store, where the preprint, the proceedings version and the
journal version of a work become one paper, tagged with every probe it matches.

## Search sources (`eidothea discover`)

| source | default | what |
|---|---|---|
| `arxiv`, `openalex`, `s2`, `europepmc` | yes | the main indexes |
| `openreview`, `preprints` | yes | submissions under review; bioRxiv, medRxiv, SSRN, Research Square |
| `crossref`, `hal`, `doaj`, `zenodo`, `osf`, `dblp` | opt-in | more indexes and repositories |
| `ieee`, `springer` | opt-in, free key | publisher APIs with the abstracts OpenAlex lacks |
| `clinicaltrials`, `datacite` | opt-in | clinical studies; datasets and software |
| `scholar` | opt-in, SerpAPI key | Google Scholar results through SerpAPI |

## Early discovery (`eidothea feeds`)

arXiv's daily RSS, Hugging Face daily papers, bioRxiv and medRxiv by category, journal early-access
tables of contents, Hacker News stories that link papers, Bluesky accounts you follow
(`feeds add-bluesky`), and researchers you follow (`feeds add-author "Name"`). `feeds watch` lists what
is new since the last watch; `feeds lead` measures how many recent feed papers OpenAlex does not have yet.
Feeds record attention signals (points, upvotes, likes), which `eidothea trending` ranks by.

## Following citations and similarity

- `eidothea snowball --set X [--via openalex opencitations]`: references and citations of the field's
  most cited papers. A paper that matches no probe is kept only when several seeds cite it.
- `eidothea recommend --set X`: Semantic Scholar's recommendations for the field's best papers.
- `eidothea semantic find --set X`: papers in the store that read like the field but matched no probe.
  Embeddings with `eidothea[semantic]` (the first pass embeds every paper once, about a minute per
  thousand on a laptop CPU), TF-IDF otherwise.

## Whole venues (`eidothea venues`)

Proceedings read completely: PMLR (CoRL, ICML), RSS, CVF, NeurIPS, ACL, MICCAI, and journals through
OpenAlex (ICRA, IROS, RA-L, T-MRB, IJCARS, Medical Image Analysis, ...).

## Coverage (`eidothea recall`)

The share of a reference set, built from survey reference lists, that the store holds: the number to
watch when changing probes, sources or venues.
