import os
from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.orm import Session
from service.document import get_answers
from service.vector_store import store_document, retrieve_chunks
from service.database import get_db
from models.document_model import Document
from PyPDF2 import PdfReader
from io import BytesIO
from docx import Document as DocxDocument
from models.document_model import Document as DocumentModel, ChatMessage, ChatSession
from models.document_model import DocumentChunk
from service.vector_store import index

chat_router = APIRouter(
    prefix="/document"
)

def extract_text(file_content: bytes, filename) -> str:
    try:

        if filename.endswith(".pdf"):
            reader = PdfReader(BytesIO(file_content))
            text = ""

            for page in reader.pages:
                text += page.extract_text() or ""

            return text

        elif filename.endswith(".docx"):
            document = DocxDocument(BytesIO(file_content))
            text = ""

            for paragraph in document.paragraphs:
                text += paragraph.text + "\n"

            return text
        
        elif filename.endswith(".txt"):
            text = file_content.decode("utf-8")
            return text

    except Exception as e:
        print(f"Error extracting text: {e}")

        return ""

@chat_router.post("/upload")
def upload_document(file: UploadFile = File(...), db: Session = Depends(get_db)):

    file_content = file.file.read()

    os.makedirs("uploads", exist_ok=True)

    file_path = f"uploads/{file.filename}"

    try:
        with open(file_path, "wb") as f:
            f.write(file_content)
    except OSError:
        raise HTTPException(
            status_code=500,
            detail="Could not save uploaded file"
        )

    document = extract_text(file_content, file.filename)

    new_document = DocumentModel(
        filename=file.filename,
        file_type=file.filename.split(".")[-1].lower(),
        status="processed",
        file_size=len(file_content),
        file_path=file_path
    )

    db.add(new_document)

    db.commit()

    db.refresh(new_document)

    result = store_document(document, new_document.document_id, new_document.filename, db)

    return {
        "message": "Success",
        "document_id": new_document.document_id,
        "filename": new_document.filename,
        "status": new_document.status,
        "result": result
    }

@chat_router.get("/documents")
def get_documents(db: Session = Depends(get_db)):
    documents = db.query(Document).all()
    return documents

@chat_router.get("/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)):
    document = db.query(Document).filter(
        Document.document_id == document_id
    ).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    return document

@chat_router.delete("/documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):

    document = db.query(Document).filter(
        Document.document_id == document_id
    ).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    db.query(DocumentChunk).filter(
        DocumentChunk.document_id == document_id
    ).delete()

    db.commit()

    index.documents.delete(
        namespace="policy",
        filter={
            "document_id": {"$eq": document_id}
        })

    db.delete(document)
    db.commit()

    return {"message": "Document deleted successfully"}

@chat_router.post("/documents/{document_id}/reprocess")
def reprocess_document(document_id: int, db: Session = Depends(get_db)):

    document = db.query(DocumentModel).filter(
        DocumentModel.document_id == document_id
    ).first()

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    with open(document.file_path, "rb") as f:
        file_content = f.read()

    extracted_document = extract_text(
        file_content,
        document.filename
    )

    db.query(DocumentChunk).filter(
        DocumentChunk.document_id == document_id
    ).delete()

    db.commit()

    index.documents.delete(
    namespace="policy",
    filter={
        "document_id": {"$eq": document_id}
    })

    result = store_document(extracted_document, document.document_id, document.filename, db)

    document.status = "processed"
    db.commit()

    return {
        "message": "Document reprocessed successfully",
        "document_id": document.document_id,
        "result": result
    }

@chat_router.post("/ask")
def ask_document(question: str = Form(...), chat_id: int = Form(None), db: Session = Depends(get_db)):

    if chat_id is None or chat_id == 0:
        new_chat = ChatSession(title=question[:255])
        db.add(new_chat)
        db.commit()
        db.refresh(new_chat)

        chat_id = new_chat.chat_id

    result = get_answers(question)
    answer = result["answer"]
    sources = result["sources"]

    new_message = ChatMessage(
        chat_id=chat_id,
        question=question,
        answer=str(answer)
    )

    db.add(new_message)
    db.commit()
    db.refresh(new_message)

    return {
        "chat_id": chat_id,
        "message_id": new_message.message_id,
        "question": question,
        "answer": answer,
        "sources": sources,
        "message": "Success"
    }

@chat_router.post("/search")
def search_documents(question: str = Form(...)):
    results = retrieve_chunks(question)
    return {
            "question": question,
            "results": [
                {
                    "chunk_id": chunk.id,
                    "chunk_text": chunk.chunk_text,
                    "document_id": chunk.document_id,
                    "document_name": chunk.document_name,
                    "page_number": chunk.page_number,
                    "relevance_score": chunk.score
                }
                for chunk in results.matches
            ]
        }

@chat_router.get("/history")
def get_chat_history(db: Session = Depends(get_db)):
    history = db.query(ChatSession).all()
    return history

@chat_router.get("/history/{chat_id}")
def get_chat_history_by_id(chat_id: int, db: Session = Depends(get_db)):
    history = db.query(ChatMessage).filter(
        ChatMessage.chat_id == chat_id
    ).all()

    if not history:
        raise HTTPException(
            status_code=404,
            detail="Chat history not found"
        )

    return history

@chat_router.delete("/history/{chat_id}")
def delete_chat_history(chat_id: int, db: Session = Depends(get_db)):
    chat = db.query(ChatSession).filter(
        ChatSession.chat_id == chat_id
    ).first()

    if not chat:
        raise HTTPException(
            status_code=404,
            detail="Chat history not found"
        )
    
    db.query(ChatMessage).filter(
        ChatMessage.chat_id == chat_id
    ).delete()

    db.delete(chat)
    db.commit()

    return {
        "message": "Chat history deleted successfully"
    }