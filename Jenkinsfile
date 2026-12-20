pipeline {
    agent any

    environment {
        IMAGE      = "hasnainalixd/deployhub"
        TAG        = "${env.BUILD_NUMBER}"
        DOCKERHUB  = credentials('dockerhub')
        KUBECONFIG = '/var/lib/jenkins/.kube/config'
    }

    stages {
        stage('Checkout') {
            steps { checkout scm }
        }

        stage('Test') {
            steps {
                sh '''
                  docker run --rm -v "$PWD":/src -w /src python:3.11-slim \
                    sh -c "pip install -q -r requirements.txt && pytest -v"
                '''
            }
        }

        stage('Build Image') {
            steps {
                sh 'docker build -t $IMAGE:$TAG -t $IMAGE:latest .'
            }
        }

        stage('Push Image') {
            steps {
                sh '''
                  echo "$DOCKERHUB_PSW" | docker login -u "$DOCKERHUB_USR" --password-stdin
                  docker push $IMAGE:$TAG
                  docker push $IMAGE:latest
                '''
            }
        }

        stage('Install cert-manager') {
            steps {
                sh '''
                  if ! kubectl get crd clusterissuers.cert-manager.io >/dev/null 2>&1; then
                    echo "cert-manager is not installed. Installing cert-manager..."
                    kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.22.0/cert-manager.yaml
                  else
                    echo "cert-manager is already installed."
                  fi

                  kubectl wait --for=condition=Established \
                    crd/clusterissuers.cert-manager.io --timeout=180s
                  kubectl wait --for=condition=Available \
                    deployment/cert-manager -n cert-manager --timeout=300s
                  kubectl wait --for=condition=Available \
                    deployment/cert-manager-webhook -n cert-manager --timeout=300s
                  kubectl wait --for=condition=Available \
                    deployment/cert-manager-cainjector -n cert-manager --timeout=300s
                '''
            }
        }

        stage('Deploy to Kubernetes') {
            steps {
                sh '''
                  kubectl apply -f k8s/
                  kubectl set image deployment/deployhub deployhub=$IMAGE:$TAG -n deployhub
                  kubectl rollout status deployment/deployhub -n deployhub --timeout=180s
                '''
            }
        }
    }

    post {
        success { echo 'Pipeline succeeded' }
        failure { echo 'Pipeline failed' }
        always  { sh 'docker logout || true' }
    }
}
