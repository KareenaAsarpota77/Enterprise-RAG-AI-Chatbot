from fastapi import FastAPI
from dotenv import load_dotenv

load_dotenv()

from router.chatbot import chat_router

app = FastAPI(
    title="Enterprise RAG AI Chatbot",
    description="Chatbot for answering questions from uploaded documents",
    version="1.0.0"
)

app.include_router(chat_router)


@app.get("/")
def home():
    return {
        "message": "Enterprise RAG AI Chatbot API",
        "status": "Running",
        "documentation": "/docs"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "message": "API is working properly"
    }