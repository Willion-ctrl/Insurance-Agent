# app/rag/vector_store.py
from langchain_milvus import BM25BuiltInFunction, Milvus
from langchain_openai import OpenAIEmbeddings

from app.core.config import settings


def create_vector_store() -> Milvus:
    embeddings = OpenAIEmbeddings(
        model=settings.rag.embedding_model,
        api_key=settings.llm.dashscope_api_key,
        base_url=settings.llm.dashscope_base_url,
        dimensions=settings.rag.embedding_dimensions,
        chunk_size=10,
        check_embedding_ctx_length=False,
        model_kwargs={"encoding_format": "float"},
    )
    return Milvus(
        embedding_function=embeddings,
        collection_name=settings.rag.collection_name,
        builtin_function=BM25BuiltInFunction(
            analyzer_params={"type": "chinese"}
        ),
        vector_field=["dense", "sparse"],
        connection_args={"uri": settings.rag.milvus_url},
        auto_id=True,
    )