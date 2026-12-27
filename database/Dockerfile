FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /migration
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini .
COPY migrations/ migrations/
USER 65532:65532
RUN alembic heads
ENTRYPOINT ["alembic", "upgrade", "head"]
