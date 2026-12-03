FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CV_MATCH_DATABASE_URL=sqlite:////app/data/app.db \
    CV_MATCH_UPLOAD_DIR=/app/data/uploads \
    CV_MATCH_AUTO_SEED=true

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src

RUN pip install --upgrade pip && pip install . \
    && mkdir -p /app/data/uploads

EXPOSE 8000

CMD ["uvicorn", "cv_match.main:app", "--host", "0.0.0.0", "--port", "8000"]
