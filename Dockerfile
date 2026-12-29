# Same Python minor as the one that compiled requirements.txt (see its header).
FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies come from the lockfile only, so builds are reproducible. This layer is rebuilt
# just when requirements.txt changes. The app itself runs from ./src and is not pip-installed.
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY src ./src

# Usuário sem privilégios: um comprometimento do processo não vira root no container.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin ocean \
    && chown -R ocean:ocean /app
USER ocean

CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
