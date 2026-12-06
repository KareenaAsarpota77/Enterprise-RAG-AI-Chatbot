from service.database import Base, engine
from models.document_model import Document

Base.metadata.create_all(bind=engine)

print("Database tables created successfully!")