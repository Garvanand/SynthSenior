# SynthSenior - AgentOS Day 03

SynthSenior is the codebase archaeology and architectural intelligence module for AgentOS. It acts as a synthetic 5-year senior engineer inside any codebase, understanding what code WAS, WHY it changed, and what it WILL break if touched carelessly.

## Core Capabilities
- **Codebase Archaeology:** Mines up to 50K Git commits to map "Failure Zones" (files that break repeatedly) and Change Hotspots using time-decay functions.
- **AST Semantic Parsing:** Uses `tree-sitter` (Python, TS, JS, Go) to extract functions and classes natively, generating zero-cost local embeddings via `sentence-transformers` and ChromaDB.
- **PR Webhook Pipeline:** Analyzes every incoming GitHub Pull Request in <60 seconds, warning authors if they touch volatile failure zones or repeat previously reverted patterns.
- **AgentOS Integration:** Writes codebase health scores ("hotspots") to the shared Redis namespace for Sprint Planning (NexusOps) and Incident Responder agents.

## Getting Started

1. Set your `ANTHROPIC_API_KEY` in the `.env` file. (SynthSenior uses Claude Opus for extended thinking / archaeology reasoning).
2. Set your `GITHUB_TOKEN` to clone private repositories.
3. Run the AgentOS stack:
```bash
docker-compose up --build synthsenior
```
4. SynthSenior runs on port `8002`.

## Architecture Note
Most code tools simply RAG over the *current* state of the code. SynthSenior treats the Git commit history as a first-class knowledge graph, merging AST chunking with commit sentiment analysis.
