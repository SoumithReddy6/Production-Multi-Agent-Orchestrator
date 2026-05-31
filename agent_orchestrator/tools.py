from __future__ import annotations

import ast
import math
import operator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from agent_orchestrator.memory import MemoryStore


ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in ALLOWED_OPERATORS:
        return float(ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right)))
    if isinstance(node, ast.UnaryOp) and type(node.op) in ALLOWED_OPERATORS:
        return float(ALLOWED_OPERATORS[type(node.op)](_safe_eval(node.operand)))
    raise ValueError("Unsupported calculation expression")


def execute_calculation(expression: str) -> dict[str, Any]:
    parsed = ast.parse(expression, mode="eval")
    result = _safe_eval(parsed)
    if not math.isfinite(result):
        raise ValueError("Calculation result is not finite")
    return {"expression": expression, "result": result}


@dataclass
class Document:
    title: str
    path: str
    text: str


class DocumentRetriever:
    def __init__(self, document_dir: str | Path = "data/documents"):
        self.document_dir = Path(document_dir)
        self.vectorizer = HashingVectorizer(n_features=384, alternate_sign=False, norm="l2")
        self.documents = self._load_documents()
        self.matrix = self.vectorizer.transform([doc.text for doc in self.documents])
        self._faiss_index = self._build_faiss_index()

    def _load_documents(self) -> list[Document]:
        docs = []
        for path in sorted(self.document_dir.glob("*.md")):
            docs.append(Document(title=path.stem.replace("_", " ").title(), path=str(path), text=path.read_text(encoding="utf-8")))
        if not docs:
            docs.append(Document(title="Empty Knowledge Base", path="", text="No documents loaded."))
        return docs

    def _build_faiss_index(self):
        try:
            import faiss  # type: ignore

            dense = self.matrix.astype(np.float32).toarray()
            index = faiss.IndexFlatIP(dense.shape[1])
            index.add(dense)
            return index
        except Exception:
            return None

    def query(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        query_vec = self.vectorizer.transform([query])
        if self._faiss_index is not None:
            dense = query_vec.astype(np.float32).toarray()
            scores, indices = self._faiss_index.search(dense, min(top_k, len(self.documents)))
            pairs = zip(indices[0].tolist(), scores[0].tolist())
        else:
            scores = (self.matrix @ query_vec.T).toarray().ravel()
            ranked = np.argsort(scores)[::-1][:top_k]
            pairs = [(int(idx), float(scores[idx])) for idx in ranked]
        results = []
        for idx, score in pairs:
            if idx < 0:
                continue
            doc = self.documents[idx]
            snippet = doc.text.strip().replace("\n", " ")[:260]
            results.append({"title": doc.title, "path": doc.path, "score": float(score), "snippet": snippet})
        return results


class ToolRegistry:
    def __init__(self, memory: MemoryStore | None = None, document_dir: str | Path = "data/documents"):
        self.memory = memory or MemoryStore()
        self.retriever = DocumentRetriever(document_dir)

    def web_search(self, query: str) -> dict[str, Any]:
        results = self.retriever.query(query, top_k=3)
        return {"query": query, "provider": "offline_document_search", "results": results}

    def query_documents(self, query: str, top_k: int = 3) -> dict[str, Any]:
        return {"query": query, "results": self.retriever.query(query, top_k=top_k)}

    def execute_calculation(self, expression: str) -> dict[str, Any]:
        return execute_calculation(expression)

    def save_to_memory(self, user_id: str, fact: str) -> dict[str, Any]:
        memory_id = self.memory.save(user_id, fact)
        return {"memory_id": memory_id, "fact": fact}

    def fetch_from_memory(self, user_id: str, query: str = "", limit: int = 5) -> dict[str, Any]:
        return {"memories": self.memory.fetch(user_id=user_id, query=query, limit=limit)}

    def call(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        if not hasattr(self, tool_name):
            raise ValueError(f"Unknown tool: {tool_name}")
        tool = getattr(self, tool_name)
        return tool(**kwargs)

    def manifest(self) -> list[dict[str, str]]:
        return [
            {"name": "web_search", "description": "Search web-like indexed content in local/offline mode."},
            {"name": "query_documents", "description": "Retrieve relevant document chunks from the RAG store."},
            {"name": "execute_calculation", "description": "Run safe arithmetic computation."},
            {"name": "save_to_memory", "description": "Persist a user fact across sessions."},
            {"name": "fetch_from_memory", "description": "Retrieve prior context for the user."},
        ]
