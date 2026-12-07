"""Phase 0 verification tests for Movie Buddy setup."""

from pathlib import Path
import importlib

ROOT = Path(__file__).resolve().parent.parent


def test_required_directories_exist():
    for folder in ("src", "scripts", "tests", "app", "chroma_db", "docs", "data"):
        assert (ROOT / folder).is_dir(), f"Missing directory: {folder}"


def test_gitignore_hides_env_and_venv():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = {line.strip() for line in gitignore.splitlines()}
    assert ".env" in lines
    assert ".venv/" in lines


def test_env_example_documents_groq_key():
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "GROQ_API_KEY=" in env_example


def test_requirements_excludes_heavy_packages():
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "torch" not in reqs
    assert "sentence-transformers" not in reqs


def test_core_packages_importable():
    for mod in (
        "fastapi",
        "uvicorn",
        "openpyxl",
        "fastembed",
        "chromadb",
        "groq",
        "dotenv",
        "httpx",
    ):
        assert importlib.import_module(mod) is not None
