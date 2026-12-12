from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey
from sqlalchemy.sql import func

from service.database import Base


class Document(Base):
    __tablename__ = "documents"

    document_id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    filename = Column(
        String(255),
        nullable=False
    )

    file_type = Column(
        String(50),
        nullable=False
    )

    status = Column(
        String(50),
        default="uploaded"
    )

    upload_date = Column(
        DateTime,
        server_default=func.now()
    )

    file_size = Column(
        Integer,
        nullable=True
    )

    file_path = Column(
        String(500),
        nullable=True
    )

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    message_id = Column(
        Integer, 
        primary_key=True, 
        index=True
    )
        
    chat_id = Column(Integer, 
        ForeignKey("chat_sessions.chat_id"), 
        nullable=True
    )

    question = Column(
        Text, 
        nullable=False
    )

    answer = Column(
        Text, 
        nullable=False
    )

    created_at = Column(
        DateTime, 
        server_default=func.now()
    )

class ChatSession(Base):
    __tablename__ = "chat_sessions"
        
    chat_id = Column(
        Integer, 
        primary_key=True, 
        index=True
    )
        
    title = Column(
        String(255), 
        nullable=True
    )
    
    created_at = Column(
        DateTime, 
        server_default=func.now()
    )

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, 
        primary_key=True, 
        index=True)
    
    chunk_id = Column(String(255), 
        unique=True, 
        nullable=False
    )

    document_id = Column(Integer, 
        ForeignKey("documents.document_id"), 
        nullable=False
    )

    chunk_text = Column(Text, 
        nullable=False
    )

    parent_id = Column(String(255), 
        nullable=True
    )

    page_number = Column(Integer, 
        nullable=True
    )

    created_at = Column(DateTime, 
        server_default=func.now()
    )