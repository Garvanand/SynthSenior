FROM python:3.11-slim

# Install system dependencies for git, tree-sitter, and building python packages
RUN apt-get update && apt-get install -y \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application code
COPY . .

# Expose the internal API port
EXPOSE 8002

# Run the FastAPI server by default
CMD ["uvicorn", "synthsenior.server.app:app", "--host", "0.0.0.0", "--port", "8002"]
