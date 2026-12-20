<div align="center">

# 🚀 DeployHub

<img src="app/static/banner.png" alt="DeployHub banner: Build, Deploy, Scale" width="100%" />

### From GitHub repository to a live Kubernetes app — with just a few clicks.

DeployHub builds and deploys your project, then gives it a public HTTPS URL.

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-k3s-326CE5?logo=kubernetes&logoColor=white)](https://k3s.io/)
[![Jenkins](https://img.shields.io/badge/CI%2FCD-Jenkins-D24939?logo=jenkins&logoColor=white)](https://www.jenkins.io/)
![Course project](https://img.shields.io/badge/CSC418-DevOps%20Project-7c3aed)

**📦 Build · ☸️ Deploy · 🔒 Secure · 🌐 Share**

</div>

> [!NOTE]
> **About this project:** DeployHub is a course project for CSC418 — DevOps for
> Cloud Computing (Lab Final).

## 🧭 Contents

- [Features](#features)
- [How It Works](#how-it-works)
- [Supported Repositories](#supported-repositories)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Local Development](#local-development)
- [Docker Compose](#docker-compose)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Environment Variables](#environment-variables)
- [Jenkins CI/CD](#jenkins-cicd)
- [Using DeployHub](#using-deployhub)
- [Testing](#testing)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## ✨ Features

| | Capability | What it does |
|:--:|---|---|
| 🐙 | **GitHub deployments** | Start a deployment from a public repository URL. |
| 📦 | **Automatic image builds** | Build and push tagged images to Docker Hub. |
| ☸️ | **Kubernetes rollout** | Create a Deployment, Service, and Ingress in `user-apps`. |
| 🔒 | **HTTPS by default** | Issue app certificates with cert-manager and Let's Encrypt. |
| ↗️ | **HTTP-to-HTTPS redirects** | Redirect traffic using Traefik Middleware. |
| 📊 | **Deployment dashboard** | View status, live URLs, repository details, and logs. |
| 🔁 | **Redeploy and delete** | Rebuild an app or remove its Kubernetes resources. |
| 👤 | **User-aware naming** | Keep app names unique per user (for example, `u1-my-app`). |
| 💾 | **Persistent data** | Store platform records in SQLite on a persistent volume. |
| 🛡️ | **Account protections** | Use password hashing, CSRF protection, and auth rate limits. |
| 🩺 | **Health checks** | Expose `/health` for Kubernetes readiness and liveness probes. |
| 🖥️ | **Static-site support** | Serve root-level `index.html` through a generated nginx image. |

## 🔄 How It Works

```text
  🐙 GitHub repo
       │
       ▼
  🖥️ DeployHub dashboard
       │
       ├── Clone source
       ├── Detect Dockerfile or static site
       ├── Build image ──► Push to Docker Hub
       └── Apply Kubernetes resources
                    │
                    ▼
       ☸️ Deployment + Service + Ingress
                    │
                    ▼
       🔒 Public HTTPS URL via Traefik
```

The deployment engine runs in a background thread. It updates the deployment
status and logs in SQLite, then waits for the Kubernetes rollout to complete.

For a static site, DeployHub creates:

```dockerfile
FROM nginx:alpine
COPY . /usr/share/nginx/html
EXPOSE 80
```

For any repository with its own `Dockerfile`, DeployHub uses that file directly.

## 📁 Supported Repositories

DeployHub accepts public GitHub URLs in this format:

```text
https://github.com/owner/repository
https://github.com/owner/repository.git
```

The repository must:

- be publicly accessible;
- contain a valid `Dockerfile`, **or**
- contain an `index.html` file at its repository root for the static-site fallback.

The application name must:

- contain 3–30 characters;
- use lowercase letters, numbers, and hyphens;
- begin and end with a letter or number.

The container port must be between `1` and `65535`. It defaults to `80`.

## 🧰 Technology Stack

| Area | Tools |
|---|---|
| 🌐 Web application | Flask 3, Flask-SQLAlchemy, Flask-Login |
| 💾 Data storage | SQLite |
| 📦 Containers and registry | Docker, Docker Hub |
| ☸️ Orchestration | k3s / Kubernetes |
| 🚦 Ingress and TLS | Traefik, cert-manager, Let's Encrypt |
| 🔁 CI/CD | Jenkins |
| 🧪 Testing and serving | pytest, Gunicorn |

## 🗂️ Project Structure

```text
DeployHub/
├── app/
│   ├── __init__.py       # Flask application factory
│   ├── engine.py         # Git, Docker, and Kubernetes deployment logic
│   ├── migrations.py     # SQLite migration helpers
│   ├── models.py         # User and Deployment models
│   ├── ratelimit.py      # Authentication rate limiter
│   ├── routes.py         # Authentication and deployment routes
│   ├── static/           # CSS assets
│   └── templates/        # Flask HTML templates
├── k8s/                  # Kubernetes platform manifests
├── tests/                # pytest test suite
├── Dockerfile            # DeployHub application image
├── docker-compose.yml    # Local container setup
├── Jenkinsfile           # Jenkins build and deployment pipeline
├── requirements.txt      # Python dependencies
├── .env.example          # Example environment configuration
└── run.py                # Application entry point
```

## 💻 Local Development

### ✅ Prerequisites

- Python 3.11+
- `pip` and `venv`
- Docker and Docker CLI (needed only for deployment features)
- Access to a Kubernetes cluster and Docker Hub for full deployment testing

### ⚡ Setup

> [!TIP]
> For app-only local development, Python is enough. Docker, Docker Hub, and
> Kubernetes are needed when you want to run the full deployment workflow.

Linux/macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DOCKERHUB_USER="your-dockerhub-username"
export BASE_DOMAIN="127.0.0.1.nip.io"
export SESSION_COOKIE_SECURE=false
python run.py
```

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
$env:SECRET_KEY = "replace-with-a-long-random-value"
$env:DOCKERHUB_USER = "your-dockerhub-username"
$env:BASE_DOMAIN = "127.0.0.1.nip.io"
$env:SESSION_COOKIE_SECURE = "false"
python run.py
```

Open <http://localhost:5000>.

SQLite data is stored in `instance/deployhub.db` by default. Set `DATA_DIR` to
use another directory.

## 🐳 Docker Compose

Docker Compose is intended for local testing. Copy the example environment
file and update the values:

```bash
cp .env.example .env
docker compose up --build
```

Open <http://localhost:5000>.

Stop the application:

```bash
docker compose down
```

The Compose setup:

- maps port `5000`;
- stores platform data in `./data`;
- disables the secure session-cookie flag because local traffic uses HTTP;
- passes Docker Hub and base-domain settings through environment variables.

> Full deployments require Docker and Kubernetes access inside the container.

## ☸️ Kubernetes Deployment

The `k8s/` directory contains manifests for the DeployHub platform:

| Manifest | Purpose |
| --- | --- |
| `namespace.yaml` | Creates `deployhub` and `user-apps` namespaces |
| `pvc.yaml` | Stores SQLite data on a `local-path` persistent volume |
| `rbac.yaml` | Grants DeployHub permission to manage user-app resources |
| `deployment.yaml` | Runs DeployHub with Docker socket and Docker config access |
| `service.yaml` | Exposes DeployHub internally on port `80` |
| `ingress.yaml` | Routes and secures the public DeployHub hostname |
| `middleware.yaml` | Adds HTTP-to-HTTPS redirects |
| `cluster-issuer.yaml` | Configures Let's Encrypt HTTP-01 certificates |

### 1️⃣ Install prerequisites

The deployment instructions assume k3s and Traefik are already available.
The Jenkins pipeline installs cert-manager when the cluster does not have it.
For a manual deploy, install cert-manager first:

```bash
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.22.0/cert-manager.yaml
kubectl wait --for=condition=Available deployment --all \
  -n cert-manager --timeout=300s
```

### 2️⃣ Configure DNS

Replace `52.184.34.58.nip.io` in `k8s/ingress.yaml`,
`k8s/deployment.yaml`, and `app/engine.py` with a domain that points to the
server public IP.

nip.io is an option for quick deployments. The hostname must resolve publicly
and ports `80` and `443` must reach the cluster for HTTPS and certificate
validation.

### 3️⃣ Create platform secrets

```bash
kubectl create namespace deployhub --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace user-apps --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic deployhub-secret \
  --namespace deployhub \
  --from-literal=SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic dockerhub-cred \
  --namespace deployhub \
  --from-literal=DOCKERHUB_USER="your-dockerhub-username" \
  --dry-run=client -o yaml | kubectl apply -f -
```

Log in to Docker Hub on the k3s node so `/home/azureuser/.docker` contains the
Docker credentials required by the pod:

```bash
docker login
```

### 4️⃣ Apply the manifests

```bash
kubectl apply -f k8s/
kubectl rollout status deployment/deployhub -n deployhub --timeout=180s
kubectl get certificate -n deployhub
```

Wait until the DeployHub certificate reports `READY=True`, then open:

```text
https://deployhub.52.184.34.58.nip.io
```

### 🔐 Generated application certificates

Every deployed application receives a certificate and a secret named
`<kubernetes-name>-tls` in `user-apps`.

```bash
kubectl get certificate -n user-apps
kubectl get deployment,service,ingress -n user-apps
```

A live URL may briefly show a certificate warning while cert-manager completes
HTTP-01 validation.

## ⚙️ Environment Variables

| Variable | Required? | Default | Description |
|---|:---:|---|---|
| `SECRET_KEY` | ✅ Yes | — | Flask signing key. Use a long random value in production. |
| `DOCKERHUB_USER` | For deployments | `yourname` | Docker Hub username used in generated image names. |
| `BASE_DOMAIN` | For Kubernetes | `127.0.0.1.nip.io` | Domain suffix used to create public app URLs. |
| `SESSION_COOKIE_SECURE` | No | `true` | HTTPS-only session cookies; use `false` for local HTTP. |
| `DATA_DIR` | No | `instance` | Directory containing `deployhub.db`. |

In Kubernetes, the app reads these values from Secrets:

- `deployhub-secret/SECRET_KEY`
- `dockerhub-cred/DOCKERHUB_USER`

## 🔁 Jenkins CI/CD

The included `Jenkinsfile` runs this pipeline:

| Stage | Action |
|:---:|---|
| 1 | 📥 Check out the repository |
| 2 | 🧪 Run pytest in a Python container |
| 3 | 📦 Build images tagged with the Jenkins build number and `latest` |
| 4 | ⬆️ Push both tags to Docker Hub |
| 5 | 🔐 Install cert-manager if it is missing, then wait for it |
| 6 | ☸️ Apply `k8s/` manifests and update the DeployHub image |
| 7 | ✅ Wait for the Kubernetes rollout |

Before running it, configure:

- a Docker Hub credentials entry named `dockerhub`;
- Docker access on the Jenkins agent;
- `kubectl` access to the cluster;
- kubeconfig at `/var/lib/jenkins/.kube/config`;
- the Docker Hub image `hasnainalixd/deployhub` or your own image repository.

Create a Jenkins pipeline from this repository and trigger it with a GitHub
push webhook.

## 🚀 Using DeployHub

| Step | What to do |
|:---:|---|
| 1 | 👤 Register an account or log in. |
| 2 | 🐙 Enter a public GitHub repository URL. |
| 3 | ✏️ Choose a lowercase application name. |
| 4 | 🔌 Set the container port, or leave the default `80`. |
| 5 | 🚀 Select **Deploy Application**. |
| 6 | 📋 Monitor status and inspect deployment logs from the dashboard. |
| 7 | 🔁 Select **Redeploy** to rebuild and update your app. |
| 8 | 🗑️ Select **Delete** to remove the resources and deployment record. |

### Deployment status guide

| Status | Meaning |
|---|---|
| 🟡 `Building` | The image build or Kubernetes deployment is in progress. |
| 🟢 `Running` | The Kubernetes rollout has completed. |
| 🔴 `Failed` | An error occurred; open **Logs** for details. |

## 🧪 Testing

Run the complete test suite:

```bash
pytest -v
```

The tests cover repository and application-name validation, TLS manifest
generation, redirect middleware, deployment uniqueness, rollout behavior, and
failure cleanup.

Run one test module:

```bash
pytest -v tests/test_engine.py
```

## 🔐 Security

### ⚠️ Trust and isolation

DeployHub executes arbitrary repository Dockerfiles on the host through the
Docker socket. A malicious Dockerfile can compromise the server and all
containers that share Docker access.

Only deploy repositories you trust, and restrict public access to the platform.
For production, replace Docker socket access with a safer isolated builder such
as Rootless Docker, Kaniko, or BuildKit.

### ☸️ Kubernetes protections

The DeployHub pod:

- drops Linux capabilities;
- disables privilege escalation;
- uses the default `RuntimeDefault` seccomp profile;
- is restricted to the `user-apps` namespace by Role-Based Access Control.

The pod still runs as root for Docker socket access. It should not be considered
a sandbox for untrusted workloads.

### 👤 Authentication and sessions

- passwords are hashed with Werkzeug;
- sessions use `HttpOnly` and `SameSite=Lax`;
- login and registration are limited to five attempts per minute;
- CSRF protection is enabled on forms;
- `SECRET_KEY` is mandatory outside test mode;
- production session cookies require HTTPS by default.

### 🔑 Secret handling

> [!CAUTION]
> Never commit `.env` files, Docker credentials, Kubernetes secrets, private
> keys, or random secret values to source control.

## 🧯 Troubleshooting

### 🚫 DeployHub does not start

Confirm that `SECRET_KEY` is set. The application intentionally refuses to start
without it outside test mode.

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
```

### 🔐 ClusterIssuer is not found

The pipeline stops at `kubectl apply -f k8s/` with an error like
`no matches for kind "ClusterIssuer" in version "cert-manager.io/v1"` when
cert-manager is not installed on the cluster.

The Jenkins pipeline installs cert-manager automatically when the
`clusterissuers.cert-manager.io` CRD is missing, then waits for the cert-manager
Deployments to be ready. If the Jenkins kubeconfig cannot create cluster-wide
resources, run this on the server once:

```bash
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.22.0/cert-manager.yaml
kubectl wait --for=condition=Available deployment --all -n cert-manager --timeout=300s
```

Then run the Jenkins job again.

### 🐳 Docker build or push fails

- verify Docker is running;
- confirm `docker login`;
- confirm `DOCKERHUB_USER` is correct;
- ensure the repository's Dockerfile builds independently.

### 🐙 Repository is rejected

Only public GitHub repositories matching
`https://github.com/owner/repository` or its `.git` variant are accepted.

### ⏳ Deployment remains at `Building`

Refresh the dashboard or open **Logs**. The process also stops only after
Git clone, Docker build/push, manifest apply, or Kubernetes rollout timeout
completes.

### 🔒 No live HTTPS URL

Check:

- the base domain matches the cluster public IP or DNS name;
- ports `80` and `443` are reachable from the Internet;
- cert-manager is running;
- the Ingress uses `letsencrypt-prod`;
- the DNS host resolves to the server.

Useful commands:

```bash
kubectl get pods -n cert-manager
kubectl get ingress -A
kubectl get certificate -A
kubectl describe certificate <certificate-name> -n <namespace>
kubectl describe ingress <app-name> -n user-apps
kubectl logs -n cert-manager deployment/cert-manager
```

### ☸️ Rollout fails

Inspect the generated resources and pod events:

```bash
kubectl get pods -n user-apps
kubectl describe deployment <kubernetes-name> -n user-apps
kubectl describe pod -l app=<kubernetes-name> -n user-apps
kubectl logs -l app=<kubernetes-name> -n user-apps
```

### ↪️ HTTP redirects but the app is unavailable

Confirm that Traefik is running and that the k3s node exposes port `80/443`.
Confirm the `redirect-https` Middleware exists in both `deployhub` and
`user-apps` namespaces.

## 📄 License

This repository is a course project for CSC418 DevOps for Cloud Computing.
License terms should be set by the course owner or project maintainers.
