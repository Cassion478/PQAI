# PaperQuery AI

**PaperQuery AI** is an AI/ML and Database engineering project designed to serve as a measurable, reproducible, and explainable AI research assistant. It integrates vector databases (pgvector), hybrid retrieval (keyword + vector), cross-encoder reranking, retrieval-augmented generation (RAG), and natural-language-to-SQL capabilities into a cohesive platform.

**Current Status:** Phase 0 — Foundation

## High-Level Purpose
The primary goal of PaperQuery AI is to build an educational yet production-ready AI research assistant. Unlike simple chatbots, this system is deeply rooted in measurable performance, featuring quantitative evaluations for retrieval, RAG generation, and secure NL-to-SQL execution.

## Architecture
*(Placeholder for future architecture diagrams and components)*

## Local Database Setup
To run the project locally, you must have Docker installed. We use a containerized PostgreSQL database with the `pgvector` extension.

1. **Configure Environment:** Copy `.env.example` to `.env` and adjust the credentials if necessary.
2. **Start Database:** Run `docker compose up -d` to start the PostgreSQL container in the background.
3. **Stop Database:** Run `docker compose down` to stop the database. Data will persist in a Docker volume.
4. **Verify pgvector:** The `docker-compose.yml` uses the official `pgvector/pgvector:pg16` image.

## Development Roadmap
*(Placeholder for the phase-by-phase development roadmap)*