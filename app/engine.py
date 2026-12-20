
import os
import re
import shutil
import subprocess
import tempfile
import time

from . import db
from .models import Deployment

DOCKERHUB_USER = os.environ.get("DOCKERHUB_USER", "yourname")
DOCKERHUB_TOKEN = os.environ.get("DOCKERHUB_TOKEN", "")
BASE_DOMAIN = os.environ.get("BASE_DOMAIN", "127.0.0.1.nip.io")
NAMESPACE = "user-apps"
CLUSTER_ISSUER = "letsencrypt-prod"
REDIRECT_MIDDLEWARE = "user-apps-redirect-https@kubernetescrd"
REPO_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(\.git)?$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,28}[a-z0-9]$")

NGINX_DOCKERFILE = "FROM nginx:alpine\nCOPY . /usr/share/nginx/html\nEXPOSE 80\n"


def validate_repo_url(url):
    m = REPO_RE.match(url)
    if not m:
        return False
    owner, repo = m.group(1), m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not repo:
        return False
    return not any(".." in part or part == "." for part in (owner, repo))


def validate_name(name):
    return bool(NAME_RE.match(name))


def sh(cmd, log, cwd=None, timeout=600):
    """Run a command without a shell and capture output."""
    log.append("$ " + " ".join(cmd))
    r = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout
    )
    log.append(r.stdout + r.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")


def docker_login(log):
    """Authenticate Docker CLI using the Docker Hub PAT."""
    if not DOCKERHUB_USER or DOCKERHUB_USER == "yourname":
        raise RuntimeError("DOCKERHUB_USER is not configured.")

    if not DOCKERHUB_TOKEN:
        raise RuntimeError("DOCKERHUB_TOKEN is not configured.")

    cmd = ["docker", "login", "--username", DOCKERHUB_USER, "--password-stdin"]
    log.append("$ docker login --username " + DOCKERHUB_USER + " --password-stdin")

    result = subprocess.run(
        cmd,
        input=DOCKERHUB_TOKEN + "\n",
        capture_output=True,
        text=True,
        timeout=120,
    )

    log.append(result.stdout + result.stderr)

    if result.returncode != 0:
        raise RuntimeError(
            "Docker Hub login failed. Check your username and PAT permissions "
            "(Repo Read & Write)."
        )


def manifest(name, image, port):
    host = f"{name}.{BASE_DOMAIN}"
    return f"""apiVersion: apps/v1
kind: Deployment
metadata: {{name: {name}, namespace: {NAMESPACE}}}
spec:
  replicas: 1
  selector: {{matchLabels: {{app: {name}}}}}
  template:
    metadata: {{labels: {{app: {name}}}}}
    spec:
      containers:
      - name: {name}
        image: {image}
        imagePullPolicy: Always
        ports: [{{containerPort: {port}}}]
        resources:
          requests: {{cpu: 50m, memory: 64Mi}}
          limits: {{cpu: 250m, memory: 256Mi}}
---
apiVersion: v1
kind: Service
metadata: {{name: {name}, namespace: {NAMESPACE}}}
spec:
  selector: {{app: {name}}}
  ports: [{{port: 80, targetPort: {port}}}]
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: {name}
  namespace: {NAMESPACE}
  annotations:
    cert-manager.io/cluster-issuer: {CLUSTER_ISSUER}
    traefik.ingress.kubernetes.io/router.middlewares: {REDIRECT_MIDDLEWARE}
spec:
  ingressClassName: traefik
  tls:
  - hosts: [{host}]
    secretName: {name}-tls
  rules:
  - host: {host}
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: {name}
            port:
              number: 80
"""


def _refresh_deployment(dep_id):
    """End the current transaction and load the deployment row fresh."""
    db.session.rollback()
    return db.session.get(Deployment, dep_id)


def _remove_deleted_app(k8s_name, log):
    log.append("Deployment was deleted. Removing the Kubernetes objects.")
    try:
        delete_deployment(k8s_name)
    except Exception as e:
        log.append(f"ERROR during cleanup: {e}")


def run_deploy(app, dep_id):
    with app.app_context():
        d = _refresh_deployment(dep_id)
        if d is None:
            return

        name = d.name
        k8s_name = d.k8s_name
        repo_url = d.repo_url
        port = d.port

        log, workdir = [], tempfile.mkdtemp(prefix="dh-")
        yaml_path = None
        applied = False
        outcome = None

        try:
            set_stage = lambda stage: _set_stage(dep_id, stage, log)

            set_stage("Cloning Repository")
            sh(
                ["git", "clone", "--depth", "1", repo_url, workdir],
                log,
                timeout=120,
            )

            set_stage("Preparing Build")
            df = os.path.join(workdir, "Dockerfile")

            if not os.path.exists(df):
                if os.path.exists(os.path.join(workdir, "index.html")):
                    with open(df, "w") as f:
                        f.write(NGINX_DOCKERFILE)
                    port = 80
                    log.append("No Dockerfile found. Using nginx for static site.")
                else:
                    raise RuntimeError(
                        "Unsupported repo: no Dockerfile and no index.html"
                    )

            image = f"{DOCKERHUB_USER}/dh-{k8s_name}:{int(time.time())}"

            set_stage("Building Docker Image")
            sh(["docker", "build", "-t", image, workdir], log)

            set_stage("Pushing Docker Image")

            # Use a temporary writable Docker config.
            # The host Docker config is mounted read-only in this container.
            if not app.config.get("TESTING"):
                docker_config_dir = tempfile.mkdtemp(prefix="dh-docker-config-")
                previous_config = os.environ.get("DOCKER_CONFIG")

                try:
                    os.environ["DOCKER_CONFIG"] = docker_config_dir

                    docker_login(log)
                    sh(["docker", "push", image], log)

                finally:
                    if previous_config is None:
                        os.environ.pop("DOCKER_CONFIG", None)
                    else:
                        os.environ["DOCKER_CONFIG"] = previous_config

                    shutil.rmtree(docker_config_dir, ignore_errors=True)
            else:
                sh(["docker", "push", image], log)

            if _refresh_deployment(dep_id) is None:
                log.append(
                    "Deployment was deleted during the build. "
                    "Skipped Kubernetes apply."
                )
                return

            yaml_path = os.path.join(
                tempfile.gettempdir(), f"deploy-{name}.yaml"
            )

            with open(yaml_path, "w") as f:
                f.write(manifest(k8s_name, image, port))

            set_stage("Deploying to Kubernetes")
            applied = True
            sh(["kubectl", "apply", "-f", yaml_path], log)

            set_stage("Waiting for Rollout")
            sh(
                [
                    "kubectl",
                    "rollout",
                    "status",
                    f"deployment/{k8s_name}",
                    "-n",
                    NAMESPACE,
                    "--timeout=180s",
                ],
                log,
                timeout=240,
            )

            outcome = "Running"

        except Exception as e:
            outcome = "Failed"
            log.append(f"ERROR: {e}")

        finally:
            if yaml_path and os.path.exists(yaml_path):
                os.remove(yaml_path)

            try:
                current = _refresh_deployment(dep_id)

                if current is not None:
                    if outcome == "Running":
                        current.port = port
                        current.status = "Running"
                        current.url = f"https://{k8s_name}.{BASE_DOMAIN}"
                        current.stage = "Completed"
                        log.append("STAGE: Completed")
                        log.append("Deployed successfully.")
                    else:
                        current.status = "Failed"
                        current.url = None
                        current.stage = "Failed"
                        log.append("STAGE: Failed")

                    current.logs = "\n".join(log)
                    db.session.commit()

                elif applied:
                    _remove_deleted_app(k8s_name, log)

            except Exception as e:
                db.session.rollback()
                log.append(f"ERROR saving result: {e}")

            shutil.rmtree(workdir, ignore_errors=True)


def _set_stage(dep_id, stage, log):
    current = _refresh_deployment(dep_id)
    if current is None:
        raise RuntimeError("Deployment was deleted during the build.")

    current.stage = stage
    log.append(f"STAGE: {stage}")
    current.logs = "\n".join(log)
    db.session.commit()


def delete_deployment(name):
    for kind in ("ingress", "service", "deployment"):
        subprocess.run(
            ["kubectl", "delete", kind, name, "-n", NAMESPACE, "--ignore-not-found"]
        )
