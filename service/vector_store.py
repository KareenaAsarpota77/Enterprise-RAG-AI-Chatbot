import os
import re
from dotenv import load_dotenv
from pinecone import Pinecone
from langchain_text_splitters import RecursiveCharacterTextSplitter
from types import SimpleNamespace
from models.document_model import DocumentChunk
from sqlalchemy.orm import Session

load_dotenv()

pinecone_api_key = os.getenv("PINECONE_API_KEY")

if not pinecone_api_key:
    raise ValueError("Please provide the Pinecone API key.")

pc = Pinecone(api_key=pinecone_api_key)

index = pc.Index("chatbot")

def recursive_parent_chunking(text, chunk_size= 1000, chunk_overlap=100):
    recursive_splitter = RecursiveCharacterTextSplitter(
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            ""
        ],
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )
    chunks = recursive_splitter.split_text(text=text)
    return chunks

def recursive_child_chunking(text, chunk_size=400, chunk_overlap=40):
    recursive_splitter = RecursiveCharacterTextSplitter(
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            ""
        ],
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )
    chunks = recursive_splitter.split_text(text=text)
    return chunks

def clean_document(text: str):
    text = re.sub(r"\n+", " ", text)
    text = re.sub(r"\s+", " ", text)
    text = text.strip()
    return text

def parent_child_chunking(text, parent_chunker, child_chunker, document_id, document_name):
    parent_chunks = {}
    children_chunks = []

    parents = parent_chunker(text)

    for parent_id, content in enumerate(parents):
        parent_chunks[parent_id] = content
        child_chunks = child_chunker(
            content,
            chunk_size=400,
            chunk_overlap=40
        )
        for child in child_chunks:
            children_chunks.append({
                "parent_id": parent_id,
                "content": child,
                "document_id": document_id,
                "document_name": document_name,
                "page_number": None
            })
                 
    return parent_chunks, children_chunks


def store_document(document, document_id, document_name, db: Session):
    document = clean_document(document)

    parent_chunks, children_chunks = parent_child_chunking(
        text=document,
        parent_chunker=recursive_parent_chunking,
        child_chunker=recursive_child_chunking,
        document_id=document_id,
        document_name=document_name
    )

    chunks_result = children_chunks
    chunks = []

    for i, chunk in enumerate(chunks_result):

        chunk_id = f"chunk_{document_id}_{i}"

        new_chunk = DocumentChunk(
            chunk_id=chunk_id,
            document_id=document_id,
            chunk_text=chunk["content"],
            parent_id=str(chunk["parent_id"]),
            page_number=chunk["page_number"]
        )

        db.add(new_chunk)

        chunks.append({
            "_id": chunk_id,
            "chunk_text": chunk["content"],
            "source": document_name,
            "parent_id": chunk["parent_id"],
            "document_id": document_id,
            "document_name": document_name,
            "page_number": chunk["page_number"]
        })

    db.commit()

    index.documents.upsert(
        namespace="policy",
        documents=chunks
    )

    return {
        "message": "Document stored successfully",
        "parent_chunks": len(parent_chunks),
        "child_chunks": len(children_chunks)
    }

def semantic_search(query: str):
    response = index.documents.search(
        namespace="policy",
        top_k=10,
        score_by=[
            {
                "type": "embed",
                "fields": ["chunk_text"],
                "query": query
            }
        ],
        include_fields=["chunk_text", "source", "parent_id", "document_id", "document_name", "page_number"]
    )

    return response.matches

def keyword_search(query: str):
    response = index.documents.search(
        namespace="policy",
        top_k=10,
        score_by=[
            {
                "type": "text",
                "fields": ["chunk_text"],
                "query": query
            }
        ],
        include_fields=["chunk_text", "source", "parent_id", "document_id", "document_name", "page_number"]
    )

    return response.matches

def get_id(match):
    return getattr(match, "id", None)


def get_text(match):
    return getattr(match, "chunk_text", "")


def reciprocal_rank_fusion(result_list, weights=None, k=60):
    if weights is None:
        weights = [1.0] * len(result_list)

    fused = {}

    for result, weight in zip(result_list, weights):
        for rank, match in enumerate(result, start=1):
            chunk_id = get_id(match)

            if chunk_id not in fused:
                fused[chunk_id] = {
                    "text": get_text(match),
                    "score": 0.0,
                    "document_id": getattr(match, "document_id", None),       
                    "document_name": getattr(match, "document_name", None),   
                    "page_number": getattr(match, "page_number", None)        
                }

            fused[chunk_id]["score"] += weight / (k + rank)

    return sorted(
        fused.items(),
        key=lambda x: x[1]["score"],
        reverse=True
    )

def hybrid_search(
    query: str,
    top_k: int = 5,
    keyword_weight: float = 1.0,
    semantic_weight: float = 1.0
):

    semantic_chunk = semantic_search(query)
    keyword_chunk = keyword_search(query)

    result = reciprocal_rank_fusion(
        result_list=[semantic_chunk, keyword_chunk],
        weights=[semantic_weight, keyword_weight]
    )

    return result[:top_k]


RERANK_MODEL = "bge-reranker-v2-m3"

def rerank(query: str, candidates, top_n: int = 5):
    if not candidates:
        return []

    documents = [
        {
            "id": chunk_id,
            "text": data["text"],
            "document_id": data.get("document_id"),
            "document_name": data.get("document_name"),
            "page_number": data.get("page_number")
        }
        for chunk_id, data in candidates
    ]

    result = pc.inference.rerank(
        model=RERANK_MODEL,
        query=query,
        documents=documents,
        top_n=top_n,
        return_documents=False
    )

    reranked = []

    for ranked in result.data:
        chunk_id, data = candidates[ranked.index]

        reranked.append({
            "id": chunk_id,
            "score": ranked.score,
            "rrf_score": data["score"],
            "chunk_text": data["text"],
            "document_id": data["document_id"],
            "document_name": data["document_name"],
            "page_number": data["page_number"]
        })

    return reranked

def retrieve_chunks(query: str):
    candidate = hybrid_search(
        query,
        top_k=5
    )

    reranked_result = rerank(
        query=query,
        candidates=candidate,
        top_n=3
    )
    matches = [
        SimpleNamespace(
            id=chunk["id"],
            score=chunk["score"],
            chunk_text=chunk["chunk_text"],
             document_id=chunk["document_id"],
            document_name=chunk["document_name"],
            page_number=chunk["page_number"]
        )
        for chunk in reranked_result
    ]

    return SimpleNamespace(matches=matches)
