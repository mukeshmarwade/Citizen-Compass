from pathlib import Path

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma


VECTOR_DB_PATH = Path("chroma")
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"


def initialize_vector_db(schemes, persist_directory=VECTOR_DB_PATH):
    """Initialize or load the persistent schemes vector database."""
    embedding_model = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)
    persist_path = str(persist_directory)

    db = Chroma(
        persist_directory=persist_path,
        embedding_function=embedding_model,
    )

    ids = [f"scheme-{index}" for index, _ in enumerate(schemes)]
    existing_ids = set(db.get(ids=ids).get("ids", []))
    missing_items = [
        (scheme_id, scheme)
        for scheme_id, scheme in zip(ids, schemes)
        if scheme_id not in existing_ids
    ]

    if missing_items:
        db.add_texts(
            texts=[
                f"{scheme['description']} {scheme['eligibility']}"
                for _, scheme in missing_items
            ],
            metadatas=[
                {
                    "name": scheme["name"],
                    "state": scheme["state"],
                    "type": scheme["type"],
                    "eligibility": scheme["eligibility"],
                    "description": scheme["description"],
                }
                for _, scheme in missing_items
            ],
            ids=[scheme_id for scheme_id, _ in missing_items],
        )

    return db
