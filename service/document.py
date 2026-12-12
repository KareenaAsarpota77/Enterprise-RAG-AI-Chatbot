import os

from dotenv import load_dotenv
from openai import OpenAI

from service.vector_store import retrieve_chunks


load_dotenv()

base_url = os.getenv("BASE_URL")
api_key = os.getenv("API_KEY")
model = os.getenv("MODEL")

if base_url is None or api_key is None or model is None:
    print("Base URL, API Key, or Model not found!")


def get_answers(question: str):
    retrieval_result = retrieve_chunks(question)

    retrieved_chunks = []

    for chunk in retrieval_result.matches:
        retrieved_chunks.append({
            "chunk_id": chunk.id,
            "chunk_score": chunk.score,
            "chunk_text": chunk.chunk_text,
            "document_id": chunk.document_id,
            "document_name": chunk.document_name,
            "page_number": chunk.page_number
        })
    
    if not retrieved_chunks:
        return {
            "answer": "I could not find this information in the uploaded documents.",
            "sources": []
        }
        
    content = "\n\n".join([
        chunk["chunk_text"]
        for chunk in retrieved_chunks
    ])

    system_msg = f"""
You are a Retrieval-Augmented Generation (RAG) assistant.

Answer the user's questions using ONLY the retrieved context.

STRICT RULES:

1. Use only information in the provided context.
2. Do not use general knowledge or external information.
3. Never invent facts, names, dates, numbers, or explanations.
4. If the answer is unavailable, clearly state:
   "I couldn't find this information in the provided data."
5. If only partial information is available, explain what
   is available and what is missing.
6. If the context contains conflicting information,
   mention the conflict.
7. Preserve the original meaning of the context.
8. Do not browse the internet.

RETRIEVED CONTEXT:
{content}

USER QUESTION:
{question}

ANSWER:
"""
    
    client = OpenAI(
        base_url=base_url,
        api_key=api_key
    )

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": system_msg
            },
            {
                "role": "user",
                "content": question
            }
        ]
    )

    answer = response.choices[0].message.content

    return {
        "answer": answer,
        "sources": [
            {
                "chunk_id": chunk["chunk_id"],
                "document_id": chunk["document_id"],
                "document_name": chunk["document_name"],
                "page_number": chunk["page_number"],
                "relevance_score": chunk["chunk_score"]
            }
            for chunk in retrieved_chunks
        ]
    }