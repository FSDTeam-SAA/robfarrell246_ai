# Architecture

```text
api/controllers -> src/services -> src/{rag,agents,chatbot} -> src/{llm,core}
       |                 |                    |                    |
    schemas          use case            components             interfaces
```

Chat: `chat_controller.py → chat_service.py → conversation_manager.py → llm/factory.py`.
RAG query: `rag_controller.py → rag_service.py → rag/pipelines/ → retriever + llm`.
Agent run: `agent_controller.py → agent_service.py → agents/graphs/ → tools + llm`.
Ingestion: `ingestion_controller.py → ingestion_service.py → loaders → chunkers → embeddings → vectorstores`.

Controllers only validate and translate contracts. Services orchestrate; lower components never import services or `api`.
