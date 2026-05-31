# Data Notes

`data/documents/` contains small operational documents used by the local RAG tool. Production deployments can replace these files with policy docs, product docs, runbooks, or domain-specific knowledge bases.

The document retriever uses deterministic local embeddings for tests. In production, switch to OpenAI embeddings, a managed vector database, or FAISS over a larger corpus.
