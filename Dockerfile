# SynthSenior Dockerfile

FROM python:3.11-slim-bookworm

# System dependencies for Git, PostgreSQL client, and C compiler (for tree-sitter bindings)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create storage dirs
RUN mkdir -p /tmp/synthsenior_repos /tmp/synthsenior_chroma

# Copy source code
COPY synthsenior/ /app/synthsenior/
COPY prompts/ /app/prompts/

EXPOSE 8002

CMD ["python", "-m", "uvicorn", "synthsenior.server.app:app", "--host", "0.0.0.0", "--port", "8002"]
