from app.rag.retriever import ParentChunkRetriever
from app.rag.vector_store import create_vector_store

vector_store = None
retriever = None


def init_rag() -> None:
    global vector_store, retriever
    vector_store = create_vector_store()
    retriever = ParentChunkRetriever(vector_store)


def get_retriever() -> ParentChunkRetriever:
    if retriever is None:
        raise RuntimeError("RAG 尚未初始化")
    return retriever


def close_rag() -> None:
    global vector_store, retriever
    if vector_store is not None:
        vector_store.client.close()
    vector_store = None
    retriever = None