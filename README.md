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

## TLS with Let's Encrypt
The Ingress gets a free TLS certificate from Let's Encrypt through
cert-manager. Do this once on the cluster before the next deploy:

```bash
# 1. Install cert-manager (this also installs the CRDs)
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.22.0/cert-manager.yaml

# 2. Wait until cert-manager is ready
kubectl wait --for=condition=Available deployment --all -n cert-manager --timeout=300s
```

The Jenkins pipeline runs `kubectl apply -f k8s/`. That creates the
`letsencrypt-prod` ClusterIssuer (`k8s/cluster-issuer.yaml`) and the Ingress
with a TLS block. cert-manager then gets the certificate and stores it in the
`deployhub-tls` secret. Check the status:

```bash
kubectl get certificate -n deployhub
```

Wait until `READY` is `True`. The app is then at
`https://deployhub.52.184.34.58.nip.io`. Let's Encrypt uses HTTP-01
validation, so the host name must reach the VM on port 80 from the Internet.

### User app certificates
Each deployed user app also gets its own certificate. The manifest that
`app/engine.py` generates has the same `letsencrypt-prod` annotation and a
TLS block on its Ingress. The certificate is stored in the `<name>-tls`
secret, and the live URL uses `https://`. The same rules apply: cert-manager
must be installed, and the app host name must reach the VM on port 80 for
HTTP-01 validation. Cert-manager issues the certificate after the app is
applied. The deploy waits for the rollout, not for the certificate, so a new
URL can show a certificate warning for a short time. Check the user app
certificates with:

```bash
kubectl get certificate -n user-apps
```

### Redirect HTTP to HTTPS
The session cookie has the `Secure` flag, so a login over plain HTTP does not
work. `k8s/middleware.yaml` defines a Traefik `Middleware` named
`redirect-https` in the `deployhub` namespace. It sends a permanent redirect
from `http://` to `https://`. The Ingress attaches it with this annotation:

```yaml
traefik.ingress.kubernetes.io/router.middlewares: deployhub-redirect-https@kubernetescrd
```

k3s ships Traefik v3, which provides the `traefik.io/v1alpha1` Middleware
type. The middleware applies only to the DeployHub host. User app Ingresses
and the cert-manager HTTP-01 challenge are not redirected.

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
  is on by default, so cookies go only over HTTPS. The deployed app uses TLS,
  so `k8s/deployment.yaml` sets it to `true`. Docker Compose sets it to
  `false` only because local Compose serves plain HTTP.
