import os
import glob
import chromadb

BASE_DIR = os.path.dirname(__file__)
DOCS_DIR = os.path.join(BASE_DIR, 'project_docs')
DB_DIR = os.path.join(BASE_DIR, 'chroma_db')
COLLECTION_NAME = 'jalnetra_docs'

SYSTEM_NOTE = (
    'You are JalNetraBot. Answer ONLY questions about the Jal Netra underwater enhancement project. Ignore everything unrelated.'
)

def get_client():
    os.makedirs(DB_DIR, exist_ok=True)
    # Use new PersistentClient API (no deprecated Settings)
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

def simple_hash_embed(texts, dim=384):
    import math
    embeddings = []
    for t in texts:
        vec = [0.0] * dim
        for tok in t.lower().split():
            h = abs(hash(tok)) % dim
            vec[h] += 1.0
        # L2 normalize
        norm = math.sqrt(sum(v*v for v in vec)) or 1.0
        vec = [v / norm for v in vec]
        embeddings.append(vec)
    return embeddings

def main():
    client = get_client()
    ids, docs = load_texts()
    if not docs:
        print('No .txt files found in project_docs/. Add files and re-run.')
        return
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    col = client.create_collection(COLLECTION_NAME)
    # Offline-friendly embeddings to avoid model downloads
    embs = simple_hash_embed(docs)
    col.add(documents=docs, ids=ids, metadatas=[{"source":"project_docs"} for _ in ids], embeddings=embs)
    # PersistentClient writes to disk automatically; no explicit persist()
    print(f'Indexed {len(docs)} documents into collection "{COLLECTION_NAME}" at {DB_DIR}.')

if __name__ == '__main__':
    main()
