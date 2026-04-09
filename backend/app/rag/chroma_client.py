"""
rag/chroma_client.py — Pipeline Stage 2: RAG Retrieval.

WHAT IS RAG (Retrieval Augmented Generation)?
  Instead of asking DeepSeek to generate XSLT from scratch every time,
  we first search our knowledge base for similar past XSLT examples,
  then inject those examples into DeepSeek's prompt.

  Result: DeepSeek generates XSLT that matches YOUR company's patterns
  rather than generic internet-sourced patterns.

HOW CHROMADB WORKS:
  1. You upload a sample XSLT or EDI schema to the Library page
  2. We split it into ~800 word chunks
  3. ChromaDB converts each chunk to a vector (list of 768 numbers)
     that captures its semantic meaning
  4. All vectors are stored in ChromaDB

  At generation time:
  1. We build a query from the extracted intent (segment codes + summary)
  2. ChromaDB finds the 3 most semantically similar stored chunks
  3. Those chunks become context injected into DeepSeek's prompt

WHY COSINE SIMILARITY?
  Cosine similarity measures the angle between two vectors.
  Two XSLT chunks about "mapping B3 to ShipmentDate" will have
  similar vectors — ChromaDB finds them even with different wording.

WHY FILTER BY TRANSACTION TYPE?
  A 210 (invoice) XSLT is not helpful context for a 990 (response).
  We filter retrieved results to the same transaction type as the request.
"""

import chromadb
from chromadb.config import Settings as ChromaSettings
from typing import Optional
from app.core.config import settings


class RAGClient:
    """
    ChromaDB client for storing and retrieving XSLT/schema snippets.
    This is Stage 2 of the pipeline.
    """

    def __init__(self):
        self.client = chromadb.HttpClient(
            host=settings.chroma_host,
            port=settings.chroma_port,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        # Get or create the collection — idempotent, safe to call many times
        self.collection = self.client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},  # use cosine for text similarity
        )

    def add_documents(
        self,
        documents: list[str],    # the text chunks
        metadatas: list[dict],   # metadata per chunk (filename, doc_type, etc.)
        ids: list[str],          # unique ID per chunk
    ) -> int:
        """
        Add or update documents in ChromaDB.
        Called when user uploads a schema or sample XSLT to the Library.

        upsert: if a document with the same ID already exists, it is updated.
        This means re-uploading a file refreshes it rather than duplicating it.
        """
        self.collection.upsert(
            documents=documents,
            metadatas=metadatas,
            ids=ids,
        )
        return len(documents)

    def retrieve(
        self,
        query: str,
        n_results: int = 3,
        transaction_type: Optional[str] = None,
    ) -> str:
        """
        Retrieve the top n_results most similar documents for a query.

        Returns a formatted string block ready to inject into DeepSeek's prompt.
        Each result shows: similarity score, source file, and the text chunk.

        If transaction_type is provided, only chunks from that transaction
        type are searched (210, 214, or 990).
        """
        # Build optional metadata filter
        where_filter = None
        if transaction_type:
            where_filter = {"transaction_type": {"$in": [transaction_type, "general"]}}

        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, self.collection.count() or 1),
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )
        except Exception:
            # ChromaDB can fail if collection is empty — return empty string
            return ""

        docs      = results.get("documents", [[]])[0]
        metas     = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        if not docs:
            return ""

        # Format into a readable block for the DeepSeek prompt
        sections = []
        for i, (doc, meta, dist) in enumerate(zip(docs, metas, distances)):
            similarity_pct = round((1 - dist) * 100, 1)
            sections.append(
                f"=== Retrieved Example {i + 1} "
                f"(similarity: {similarity_pct}%) ===\n"
                f"File: {meta.get('filename', 'unknown')} | "
                f"Type: {meta.get('doc_type', 'unknown')} | "
                f"Transaction: {meta.get('transaction_type', 'unknown')}\n\n"
                f"{doc}\n"
            )

        return "\n".join(sections)

    def count(self) -> int:
        """Total number of chunks in the collection."""
        return self.collection.count()

    def delete_by_ids(self, ids: list[str]) -> None:
        """
        Delete specific chunks by their IDs.
        Called when user removes a document from the Library.
        We store the chunk IDs in PostgreSQL (SchemaDocument.chroma_ids)
        so we can find and delete them later.
        """
        if ids:
            self.collection.delete(ids=ids)

    def health_check(self) -> bool:
        """Returns True if ChromaDB server is reachable."""
        try:
            self.client.heartbeat()
            return True
        except Exception:
            return False
