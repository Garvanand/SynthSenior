# 🏛️ SynthSenior: AgentOS Codebase Archaeology Module

SynthSenior is the Codebase Archaeology and Architectural Intelligence module for the 30-agent AI operating system, **AgentOS**. 

Unlike standard static analysis tools that focus entirely on the current state of a codebase, SynthSenior mines the Git history to understand what breaks, why it breaks, and what the original architectural intent was. It acts as a synthetic 5-year senior engineer.

## 🚀 Features

- **Semantic Code Intelligence Layer**: Intelligent AST Chunking (Python, JS, TS, Go) mapped into local ChromaDB embeddings.
- **Git History Mining**: Detects A → B → revert(B) patterns, extracts Technical Debt, and calculates file `hotspot_scores`.
- **LLM Reasoning (Multi-Provider)**: Routes tasks automatically between Claude Opus, Groq (Llama-3.3-70b), and OpenRouter (Gemini) based on complexity to optimize API costs.
- **Real-Time PR Archaeology**: Intercepts GitHub webhooks to post a strict 3-sentence historical context review within 60 seconds.
- **Onboarding Generator**: Automatically generates "New Engineer Briefs" outlining danger zones and implicit contracts.
- **Slack Bot Integration**: Rich `/synthsenior` slash commands for instant team intelligence.

## 🛠️ Architecture

SynthSenior exposes a secure internal **Technical Knowledge Graph API** used by other AgentOS modules (NexusOps, Hiring Agent, Incident Response Agent) to query the technical health and failure zones of any synced repository.

## 🐳 Quickstart (Docker Compose)

The AgentOS shared infrastructure is deployed via `docker-compose.yml` in the root of the project.

```bash
# 1. Add your API keys to .env
cp Day03_SynthSenior/.env.example Day03_SynthSenior/.env

# 2. Start the shared infrastructure and SynthSenior
docker-compose up -d postgres redis chromadb synthsenior synthsenior_worker
```

## 🧪 Evaluation Harness

SynthSenior includes a deterministic test suite to evaluate its reasoning hallucination rate and Git mining accuracy.

```bash
python -m synthsenior.eval.harness
```
