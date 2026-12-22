FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/pyproject.toml ./backend/pyproject.toml
RUN pip install --no-cache-dir fastapi uvicorn[standard] pydantic>=2.7 pydantic-settings>=2.4 httpx>=0.27 python-dotenv>=1.0 rank-bm25>=0.2.2 numpy>=1.26

COPY backend/app ./backend/app
COPY data/knowledge_base ./data/knowledge_base
COPY training/configs/system_prompt.txt ./training/configs/system_prompt.txt
COPY widget ./widget

EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
