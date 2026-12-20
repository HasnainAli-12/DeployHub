import os
import re
import shutil
import subprocess
import tempfile
import time

from . import db
from .models import Deployment

DOCKERHUB_USER = os.environ.get("DOCKERHUB_USER", "yourname")
BASE_DOMAIN = os.environ.get("BASE_DOMAIN", "127.0.0.1.nip.io")
NAMESPACE = "user-apps"
REPO_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(\.git)?$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,28}[a-z0-9]$")

NGINX_DOCKERFILE = "FROM nginx:alpine\nCOPY . /usr/share/nginx/html\nEXPOSE 80\n"


def validate_repo_url(url):
    return bool(REPO_RE.match(url))


def validate_name(name):
    return bool(NAME_RE.match(name))


def sh(cmd, log, cwd=None, timeout=600):
    """Run a command without a shell (no command injection) and capture output."""
    log.append("$ " + " ".join(cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    log.append(r.stdout + r.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")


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
metadata: {{name: {name}, namespace: {NAMESPACE}}}
spec:
  rules:
  - host: {host}
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service: {{name: {name}, port: {{number: 80}}}}
"""



def run_deploy(app, dep_id):
    with app.app_context():
        d = db.session.get(Deployment, dep_id)
        if d is None:
            return

        log, workdir = [], tempfile.mkdtemp(prefix="dh-")
        yaml_path = None

        def set_stage(stage):
            d.stage = stage
            log.append(f"STAGE: {stage}")
            d.logs = "\n".join(log)
            db.session.commit()

        try:
            set_stage("Cloning Repository")
            sh(["git", "clone", "--depth", "1", d.repo_url, workdir], log, timeout=120)

            set_stage("Preparing Build")
            df = os.path.join(workdir, "Dockerfile")
            if not os.path.exists(df):
                if os.path.exists(os.path.join(workdir, "index.html")):
                    with open(df, "w") as f:
                        f.write(NGINX_DOCKERFILE)
                    d.port = 80
                    log.append("No Dockerfile found. Using nginx for static site.")
                else:
                    raise RuntimeError(
                        "Unsupported repo: no Dockerfile and no index.html"
                    )

            image = f"{DOCKERHUB_USER}/dh-{d.k8s_name}:{int(time.time())}"

            set_stage("Building Docker Image")
            sh(["docker", "build", "-t", image, workdir], log)

            set_stage("Pushing Docker Image")
            sh(["docker", "push", image], log)

            yaml_path = os.path.join(
                tempfile.gettempdir(), f"deploy-{d.name}.yaml"
            )
            with open(yaml_path, "w") as f:
                f.write(manifest(d.k8s_name, image, d.port))

            set_stage("Deploying to Kubernetes")
            sh(["kubectl", "apply", "-f", yaml_path], log)

            set_stage("Waiting for Rollout")
            sh(
                [
                    "kubectl", "rollout", "status",
                    f"deployment/{d.k8s_name}",
                    "-n", NAMESPACE, "--timeout=180s",
                ],
                log,
                timeout=240,
            )

            d.status = "Running"
            d.url = f"http://{d.k8s_name}.{BASE_DOMAIN}"
            set_stage("Completed")
            log.append("Deployed successfully.")

        except Exception as e:
            d.status = "Failed"
            d.url = None
            set_stage("Failed")
            log.append(f"ERROR: {e}")

        finally:
            if yaml_path and os.path.exists(yaml_path):
                os.remove(yaml_path)

            d.logs = "\n".join(log)
            db.session.commit()
            shutil.rmtree(workdir, ignore_errors=True)



def delete_deployment(name):
    for kind in ("ingress", "service", "deployment"):
        subprocess.run(
            ["kubectl", "delete", kind, name, "-n", NAMESPACE, "--ignore-not-found"]
        )
