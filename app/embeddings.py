"""
Turns text into vectors for the vector role (pgvector).

The model is all-MiniLM-L6-v2 from the sentence-transformers library (the same model as the
Week 8 and 9 labs). It gives 384 numbers per text and runs on a normal laptop. Vectors are
normalised to length 1, so cosine distance in PostgreSQL (the <=> operator) compares meaning.
The model is downloaded once (about 90 MB) and then loaded from the local cache.
"""
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DIMENSIONS = 384

_model = None


def get_model():
    """Load the model once and reuse it. The saved copy is tried first, so no internet is needed
    after the first download (and a slow network cannot slow down the first search)."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        try:
            _model = SentenceTransformer(MODEL_NAME, local_files_only=True)
        except Exception:                  # not downloaded yet on this computer
            _model = SentenceTransformer(MODEL_NAME)
    return _model


def embed(texts, batch_size=64):
    """Return one normalised vector (numpy array of 384 floats) for each text."""
    texts = [str(t or "").strip() for t in texts]
    return list(get_model().encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                   show_progress_bar=False))


def embed_one(text):
    """One vector for one text, e.g. the words typed in the search box."""
    return embed([text])[0]
