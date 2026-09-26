# Study notes — the RAG core

Two functions in the RAG layer are written by the leader as a learning exercise.
Everything around them (schemas, embedder, Chroma store, ingest CLI, tests) is done,
so you can focus on the ideas. This guide gives the concept, questions to think about,
and official docs — **no solution code**.

## Workflow

```bash
# 1. run only your tests, stop at the first failure
uv run pytest tests/unit/test_chunking.py -m needs_rag_core -x
uv run pytest tests/unit/test_retriever.py -m needs_rag_core -x

# 2. when both files are green, run the end-to-end test
uv run pytest tests/integration/test_rag_e2e.py -m needs_rag_core

# 3. then ingest the real data (downloads MiniLM once, ~90 MB)
uv run python -m ielts_coach.scripts.ingest
```

The two functions are independent: `test_retriever.py` fills the store with a simple
paragraph splitter, so you can do them in either order. Suggested order: chunking first.

Stuck? Start from the first failing test and read its assertion message,
then re-read the matching concept section below.

---

## 1. `chunk_passage` — `src/ielts_coach/rag/chunking.py`

### Concept

An embedding model compresses a text into one fixed-size vector (384 numbers for
MiniLM). Feed it a whole 400-word passage and five different ideas get averaged into
one blurry vector; feed it one sentence and the vector has no context. **Chunking**
picks the unit in between. Two practical limits shape it: MiniLM only reads the first
~256 word-pieces of its input (the rest is silently ignored), and a chunk returned to
a learner should read as a complete thought — hence "never split a sentence".
**Overlap** repeats the edge of one chunk at the start of the next, so an idea that
straddles a boundary is still fully present in at least one chunk.

### Guiding questions

1. How will you find sentence boundaries? What would break a naive rule (think
   "Dr. Smith", "e.g.", "3.5 million")? The tests avoid those cases — but write down
   what you would do if the real data contained them.
2. You have two opposite forces: merge (too short) and split (too long). In what order
   will you apply them, and what happens to a leftover short piece at the very end?
3. Overlap is measured in words but must consist of whole sentences. How do you choose
   which trailing sentences to carry over, and what if the last sentence alone is longer
   than `overlap_words`?

### Docs

- Python `re` (sentence splitting): <https://docs.python.org/3/library/re.html>
- MiniLM model card (input length, training data):
  <https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2>
- Sentence-Transformers overview: <https://sbert.net/>

---

## 2. `retrieve` — `src/ielts_coach/rag/retriever.py`

### Concept

**Dense retrieval**: embed the query with the *same* model used for the chunks, then
ask the vector database for the stored vectors closest to it. "Closest" is measured by
**cosine distance** (the collection is configured for it; Chroma's default would be L2).
Cosine similarity = 1 − cosine distance: 1.0 means the same direction, around 0 means
unrelated. Because our vectors are normalised, cosine and dot product agree.
**Metadata filters** (`topic`, `difficulty`) restrict *which* vectors are searched
before ranking — that is how the app will ask for "a band 7–8 health passage".
A **score threshold** (`min_score`) turns "the top k, however bad" into "the top k
that are actually relevant".

### Guiding questions

1. `query_by_embedding` takes a Chroma `where` filter. How do you express one condition
   vs. two conditions that must both hold? (Look for `$and` in the filtering docs.)
2. Where should `k` and `min_score` be applied — in the database query, or afterwards
   in Python? What does each choice mean if many results fall below `min_score`?
3. Which inputs are the caller's mistake (raise `ValueError`) and which are simply
   "no results" (return `[]`)? Why does that distinction matter for the API layer later?

### Docs

- Chroma — query and get: <https://docs.trychroma.com/docs/querying-collections/query-and-get>
- Chroma — metadata filtering (`where`, `$and`):
  <https://docs.trychroma.com/docs/querying-collections/metadata-filtering>
- Chroma — collection configuration (distance functions):
  <https://docs.trychroma.com/docs/collections/configure>
- Sentence-Transformers — semantic search:
  <https://sbert.net/examples/sentence_transformer/applications/semantic-search/README.html>
- Sentence-Transformers — similarity functions:
  <https://sbert.net/docs/sentence_transformer/usage/semantic_textual_similarity.html>

---

## When you are done

- `uv run pytest` (no marker filter) should be fully green.
- Phase 7 adds a retrieval evaluation (hit@3, MRR on 20 hand-written queries). That is
  where you will see whether your chunk sizes and overlap actually help — try a few
  settings and compare the numbers.
