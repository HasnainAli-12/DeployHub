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
set SECRET_KEY=dev             # Linux/Mac: export SECRET_KEY=dev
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

## Security notes
- **Deploy only repos you trust.** DeployHub runs each repo's `Dockerfile`
  through the Docker socket of the server (`/var/run/docker.sock`). A harmful
  `Dockerfile` can take control of the whole server as root.
- The app container needs the Docker socket for `docker build` and
  `docker push`. It also reads `/home/azureuser/.docker` (read only) for the
  Docker Hub login.
- The pod drops all Linux capabilities, cannot gain new privileges, and uses
  the default seccomp profile. It still runs as root, because it needs root to
  use the Docker socket.
- For public use, replace the Docker socket with a rootless builder (for
  example Rootless Docker, Kaniko or BuildKit) and run the app as a non-root
  user.
- `SECRET_KEY` is required. The app stops at startup when it is not set. Use
  a long random value in production.
- Session cookies use `HttpOnly` and `SameSite=Lax`. `SESSION_COOKIE_SECURE`
  is on by default, so cookies go only over HTTPS. Set
  `SESSION_COOKIE_SECURE=false` only for plain HTTP. Docker Compose does this
  for local use, and `k8s/deployment.yaml` does it until the Ingress has TLS.
