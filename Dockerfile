FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY documents ./documents
COPY migrations ./migrations
COPY alembic.ini streamlit_app.py ./

RUN useradd --create-home --uid 10001 agentforge \
    && chown -R agentforge:agentforge /app

USER agentforge

EXPOSE 8000 8501
