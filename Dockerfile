FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 INDEX_PATH=/var/lib/triage/index.json
WORKDIR /srv/triage
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 triage \
    && install -d -o triage -g triage /var/lib/triage
COPY app/ app/
COPY llm/ llm/
COPY retrieval/ retrieval/
COPY db/ db/
COPY static/ static/
COPY ollama_client.py ./
COPY --chown=triage:triage retrieval/index.json /var/lib/triage/index.json
USER triage
EXPOSE 8000
CMD ["sh", "-c", "python -m app.bootstrap && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
