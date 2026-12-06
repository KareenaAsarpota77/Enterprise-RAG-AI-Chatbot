from fastapi import APIRouter, UploadFile, File, Form, Depends
from sqlalchemy.orm import Session

from service.document import get_answers
from service.vector_store import store_document
from service.database import get_db

from PyPDF2 import PdfReader
from io import BytesIO
from docx import Document as DocxDocument

from models.document_model import Document as DocumentModel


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

    except Exception as e:
        print(f"Error extracting text: {e}")

        return ""

@chat_router.post("/upload")
def upload_document(
    file: UploadFile = File(...),

    db: Session = Depends(get_db)
):

    file_content = file.file.read()

    document = extract_text(
        file_content,
        file.filename
    )

    result = store_document(document)

    new_document = DocumentModel(
        filename=file.filename,
        file_type=file.filename.split(".")[-1].lower(),
        status="processed",
        file_size=len(file_content)
    )

    db.add(new_document)

    db.commit()

    db.refresh(new_document)

    return {
        "message": "Success",
        "document_id": new_document.document_id,
        "filename": new_document.filename,
        "status": new_document.status,
        "result": result
    }

@chat_router.post("/ask")
def ask_document(question: str = Form(...)):

    answer = get_answers(question)

    return {
        "question": question,
        "answer": answer,
        "message": "Success"
    }