# Image Similarity — backend image (docs/project-plan.md Day 2)
# Base install excludes AI deps; workers build with INSTALL_AI=true so the
# HTTP container stays light (no torch in the django service).

FROM python:3.12-slim

# libmagic1: python-magic MIME sniffing (magic-byte upload validation).
# libgl1/libglib2.0-0: OpenCV runtime libs for opencv-python-headless.
ARG INSTALL_AI=false
RUN apt-get update \
    && apt-get install -y --no-install-recommends libmagic1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements/ requirements/

RUN pip install --no-cache-dir -r requirements/base.txt
# AI dependencies only for worker builds (~2 GB: torch, transformers, faiss).
RUN if [ "$INSTALL_AI" = "true" ]; then pip install --no-cache-dir -r requirements/ai.txt; fi

COPY . .

EXPOSE 8000

# Development uses runserver (overridden by docker-compose command);
# production default is Gunicorn.
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60"]
