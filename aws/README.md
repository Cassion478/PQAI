# AWS ECS/Fargate Deployment Guide

This directory contains the deployment configuration for hosting the PQAI backend on AWS ECS/Fargate. 
We use a Docker container orchestrated via ECS (Elastic Container Service) on Fargate serverless compute, alongside an Application Load Balancer (ALB).

## Core Architecture
- **Compute Layer**: ECS Fargate (starting at 2 vCPU / 4 GB memory)
- **Container Registry**: Amazon ECR
- **Routing**: Application Load Balancer (ALB) over HTTPS, pointing to port 8000
- **Logging**: Amazon CloudWatch Logs (`/ecs/pqai-api`)
- **Secrets Management**: AWS Systems Manager (SSM) Parameter Store

## Secrets & Configuration
**Never commit secrets to this repository.** The application requires the following parameters to be securely injected at runtime via SSM Parameter Store:
1. `DATABASE_URL` (Pointer to existing Supabase PostgreSQL instance)
2. `JWT_SECRET_KEY`
3. `OPENROUTER_API_KEY`
4. `OPENAI_API_KEY`

Non-secret environment variables (like `PORT=8000` and `RERANKER_ENABLED=true`) are embedded in the task definition template.

## Deployment Instructions

### 1. ECR Push
Authenticate and push the `Dockerfile.api` image to your Amazon ECR repository:
```bash
aws ecr get-login-password --region REGION | docker login --username AWS --password-stdin ACCOUNT_ID.dkr.ecr.REGION.amazonaws.com
docker build -t pqai-api -f Dockerfile.api .
docker tag pqai-api:latest ACCOUNT_ID.dkr.ecr.REGION.amazonaws.com/pqai-api:latest
docker push ACCOUNT_ID.dkr.ecr.REGION.amazonaws.com/pqai-api:latest
```

### 2. Configure SSM Parameters
Create the SecureString parameters in AWS Systems Manager:
```bash
aws ssm put-parameter --name "/pqai/DATABASE_URL" --value "postgres://..." --type "SecureString"
# Repeat for JWT_SECRET_KEY, OPENROUTER_API_KEY, and OPENAI_API_KEY
```

### 3. Task Definition
Create a new ECS Task Definition using `task-definition.json.template`. Ensure you substitute `ACCOUNT_ID` and `REGION`.

### 4. Application Load Balancer
Configure the ALB to forward traffic to the ECS Target Group on port 8000.
**Health Check Configuration:**
- **Path**: `/health`
- **Protocol**: HTTP
- **Port**: 8000
- **Healthy Threshold**: 2
- **Interval**: 30 seconds

The application also exposes `/ready` to verify database and LLM liveness, but ALB should strictly use `/health` to verify that the Uvicorn/FastAPI process is running and accepting connections.

## Notes
- **Scaling**: Concurrency is natively handled by the 4 GB container footprint. `FastEmbed` multi-threading and CrossEncoder reranking are strictly preserved.
- **Start-up behavior**: The container entrypoint executes `python -m db.migrate` to ensure the Supabase schema is up-to-date before launching Uvicorn.
