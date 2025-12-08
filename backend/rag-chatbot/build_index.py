import os
import glob
import chromadb
import hashlib
import numpy as np

BASE_DIR = os.path.dirname(__file__)
DOCS_DIR = os.path.join(BASE_DIR, 'project_docs')
DB_DIR = os.path.join(BASE_DIR, 'chroma_db')
COLLECTION_NAME = 'jalnetra_docs'

SYSTEM_NOTE = (
    'You are JalNetraBot. Answer ONLY questions about the Jal Netra underwater enhancement project. Ignore everything unrelated.'
)

def get_client():
    os.makedirs(DB_DIR, exist_ok=True)
    # Use PersistentClient with on-disk storage
    return chromadb.PersistentClient(path=DB_DIR)

def load_texts():
    files = glob.glob(os.path.join(DOCS_DIR, '*.txt'))
    docs = []
    ids = []
    for i, fp in enumerate(files):
        with open(fp, 'r', encoding='utf-8') as f:
            docs.append(f.read())
            ids.append(f'doc-{i}')
    return ids, docs

def simple_hash_embed(texts):
    """Deterministic local embedding using SHA-256 per requirement.

    Returns a list of L2-normalized vectors derived from the SHA-256 hash of each text.
    """
    vectors = []
    for t in texts:
        h = hashlib.sha256(t.encode("utf-8")).hexdigest()
        ints = [int(h[i:i+4], 16) for i in range(0, 64, 4)]
        vec = np.array(ints, dtype=float)
        norm = np.linalg.norm(vec) or 1.0
        vec = vec / norm
        vectors.append(vec.tolist())
    return vectors

def main():
    client = get_client()
    ids, docs = load_texts()
    if not docs:
        print('No .txt files found in project_docs/. Add files and re-run.')
        return
    try:
        # Overwrite existing collection if present
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    col = client.create_collection(COLLECTION_NAME)
    # Compute embeddings locally
    embs = simple_hash_embed(docs)
    col.add(
        documents=docs,
        ids=ids,
        metadatas=[{"source": "project_docs"} for _ in ids],
        embeddings=embs,
    )
    # PersistentClient writes to disk automatically
    print(f'Indexed {len(docs)} documents into collection "{COLLECTION_NAME}" at {DB_DIR}.')

if __name__ == '__main__':
    main()
