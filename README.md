# DeployHub Lite

Paste a GitHub repository link and DeployHub builds a Docker image, deploys it
to Kubernetes (k3s on an Azure VM) and returns a live public URL.

Course project: CSC418 DevOps for Cloud Computing (Lab Final)

## Stack
Flask, SQLite, Docker, Jenkins, k3s, Docker Hub, pytest

## Run locally
```bash
python -m venv venv
venv\Scripts\activate          # Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
python run.py                  # http://localhost:5000
pytest -v
```

## Run with Docker
```bash
docker compose up --build
```

## Pipeline
GitHub push -> Jenkins webhook -> test -> build image -> push to Docker Hub -> deploy to k3s.

## Team workflow
- Never commit to `main` directly. Use `feature/<name>` branches and pull requests.
- Never commit passwords, tokens, keys or `.env` files.
