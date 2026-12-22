# Flask and MongoDB on Kubernetes

A Flask API stores JSON documents in MongoDB on a single-node Minikube cluster. Kubernetes scales the API from **2 to 5 replicas** as traffic changes. A persistent volume keeps the data when the MongoDB pod is replaced.

[Quick start](#quick-start) · [Architecture](#architecture) · [API](#api) · [Autoscaling results](#autoscaling-results) · [Test results](#test-results) · [Docker Hub](#docker-hub) · [Troubleshooting](#troubleshooting-and-shutdown)

## Quick start

You need Git, a running Docker engine, kubectl, Python 3.9+, Bash and curl. The default cluster uses four CPUs and 3 GiB of memory. The first build requires internet access.

```bash
git clone https://github.com/Prithvi100x/flask-mongodb-k8s.git
cd flask-mongodb-k8s
bash Run.command
```

The [launcher](Run.command) builds the image inside Minikube, deploys the API and database, runs the checks and packages the results. No registry account is needed. If Minikube is missing, the launcher downloads [v1.38.1](https://github.com/kubernetes/minikube/releases/tag/v1.38.1) into `.tools/` on macOS or Linux (ARM64 or x86-64) and checks the published SHA-256 digest.

> **What the full run does**
> Allow 15–25 minutes plus image downloads. The test writes a sample document, replaces the database pod in the dedicated `flask-assignment` profile and sends five minutes of traffic to the Flask service. Expect a brief database outage. The cluster stays running for inspection.

On success, the launcher writes `Prithviraj-Flask-MongoDB-Submission.zip` and updates the files in [docs/results](docs/results/). For a deployment without the pod replacement or load test, use [deploy only](#deploy-only).

## Architecture

```mermaid
flowchart TD
    Client["Local client"] --> Service["flask-service · NodePort"]
    Service --> Flask["Flask Deployment · 2–5 pods"]
    Metrics["Metrics Server"] --> HPA["HPA · 70% CPU target"]
    HPA -. scales .-> Flask
    Flask --> DNS["mongo · headless Service"]
    DNS --> Mongo["MongoDB StatefulSet · mongo-0"]
    Mongo --> PVC["mongo-pvc · /data/db"]
    PVC --> PV["mongo-pv · 1 GiB"]
```

The `flask-mongo` namespace contains both workloads. Flask is reachable from the laptop. MongoDB accepts connections through an internal Service and requires authentication.

| Path | Contents |
| --- | --- |
| [app/](app/) | Flask routes, MongoDB access, dependencies, Dockerfile and route tests |
| [k8s/](k8s/) | Namespace, Secret template, database initialization, storage, workloads, Services and autoscaler |
| [k8s/test/](k8s/test/) | Fortio load generator |
| [scripts/](scripts/) | Image publishing, deployment, live verification and packaging |
| [tests/](tests/) | Offline configuration, document handling and reporting checks |
| [docs/results/](docs/results/) | Recorded HTTP checks, cluster events, CPU samples and load measurements |

## Deploy only

Install [Minikube](https://minikube.sigs.k8s.io/docs/start/) if needed. The deployment script also looks in `.tools/` for an existing copy.

```bash
bash scripts/deploy.sh
kubectl --context flask-assignment -n flask-mongo get pods,svc,pvc,hpa
kubectl --context flask-assignment get pv mongo-pv
```

The script performs these steps in order.

1. Start the named single-node profile with the Docker driver, preserving the current kubectl context. Enable the metrics-server addon for the HPA.
2. Build a uniquely tagged Flask image with `minikube -p flask-assignment image build`. The Dockerfile runs the Flask route tests before producing the runtime image. Supplying a registry image skips the local build.
3. Apply the namespace. If the Secret is absent, render `k8s/01-secret.yaml.in` in memory with two random passwords and create it. Reuse that Secret on subsequent runs.
4. Apply the initialization ConfigMap, PV, PVC, MongoDB Service and StatefulSet. Wait for MongoDB to become ready.
5. Set the Flask image in a local copy of the Deployment using `kubectl set image --local`. Apply it, the NodePort Service and the HPA. Wait for the rollout.

Use [deploy.sh](scripts/deploy.sh) to generate credentials and set the image tag. Applying the YAML directory alone skips those steps.

## API

Leave this command running in one terminal.

```bash
kubectl --context flask-assignment -n flask-mongo port-forward svc/flask-service 8080:5000
```

Run these requests in another terminal.

```bash
curl -i http://127.0.0.1:8080/
curl -i -H 'Content-Type: application/json' -d '{"sampleKey":"sampleValue"}' http://127.0.0.1:8080/data
curl -i http://127.0.0.1:8080/data
```

| Request | Expected response |
| --- | --- |
| GET / | 200 and “Welcome to the Flask app! The current time is: ” followed by a UTC timestamp |
| POST /data | 201 and `{"status":"Data inserted"}` for a JSON object |
| GET /data | 200 and an array of stored documents with MongoDB's internal ID omitted |
| POST /data with malformed JSON or an array | 400 and a validation error |
| GET /healthz | 200 while Flask can serve requests |
| GET /readyz | 200 on an authorized database read, 503 if the database is unavailable |

For direct NodePort access, use `minikube -p flask-assignment service flask-service -n flask-mongo --url`. With Docker Desktop on macOS, keep that process open while using its URL. The loopback port-forward above avoids relying on node IP routing.

## Autoscaling results

**Flask scaled from 2 to 5 ready pods, then returned to 2.** On 22 December 2026, 50 Fortio clients sent requests to `GET /` for five minutes on Minikube 1.38.1 with Kubernetes 1.35.1 (ARM64). Database reads and writes were tested separately.

| Requests | HTTP 200 | Average throughput | p99 latency | Peak CPU |
| ---: | ---: | ---: | ---: | ---: |
| 2,764,593 | 100% | 9,214.7 req/s | 76.56 ms | 240% of request |

### CPU and replica counts

![Autoscaling report showing CPU crossing the 70% target and peaking at 240%, with ready Flask replicas rising from two to five and returning to two.](docs/screenshots/autoscaling.png)

The shaded interval marks traffic from 07:06:18 to 07:11:18 UTC. The blue line tracks the desired replica count. Green dots show how many pods were ready at each of the [48 recorded samples](docs/results/hpa.csv). The [Horizontal Pod Autoscaler](k8s/09-flask-hpa.yaml) targets 70% of each pod’s 200m CPU request, so 240% represents about 480m per pod.

| Time (UTC) | Observation | CPU | Desired | Ready |
| --- | --- | ---: | ---: | ---: |
| 07:06:07 | Before traffic | 1% | 2 | 2 |
| 07:07:08 | First scale-up observed | 156% | 4 | 2 |
| 07:07:23 | All five pods ready | 156% | 5 | 5 |
| 07:08:08 | First sample at peak CPU | 240% | 5 | 5 |
| 07:13:12 | CPU back at baseline | 1% | 5 | 5 |
| 07:18:01 | Scale-down complete | 1% | 2 | 2 |

### Kubernetes scaling events

![Kubernetes report with three SuccessfulRescale events requesting four, five and two replicas, followed by two running Flask pods with zero restarts.](docs/screenshots/kubectl.png)

This report shows `kubectl` output captured after the run. The [controller events](docs/results/hpa-events.txt) record each change to the desired count. The runner first detected load completion at 07:11:26 UTC and observed two ready pods again **6 min 35 s later**. That interval includes metric collection, scale-down stabilization and polling.

[Fortio output](docs/results/fortio.txt) · [Load generator timing](docs/results/load-events.txt) · [Live test report](docs/results/live.md)

## Test results

| Check | Observed result |
| --- | --- |
| Automated tests | [22 offline checks](docs/results/offline.txt) and [6 Flask route tests](app/test_api.py) passed during the local run and image build. |
| HTTP and validation | GET / returned 200. POST /data returned 400 for an array and 201 for a valid object. GET /data returned the inserted object. |
| Authentication and DNS | An anonymous database read failed with MongoDB code 13. The name `mongo` resolved to the ready database pod's IP. |
| Persistence | The same unique document was readable after the StatefulSet created a replacement pod with a different UID. |

The [initial resource snapshot](docs/results/resources.txt) shows unknown CPU while the metrics server gathered its first samples. The runner waited for a valid reading before generating traffic.

### Reproduce the tests

Run the offline suite with Python and kubectl. It uses local manifest parsing, mock collections and synthetic inputs for the report parser. The [Dockerfile](app/Dockerfile) also runs six Flask test-client checks during the image build.

```bash
python3 -m unittest discover -s tests -v
```

For a running deployment, repeat the live checks and rebuild the archive.

```bash
bash scripts/collect_results.sh && python3 scripts/package.py
```

1. The [verification script](scripts/verify.py) checks the welcome message and malformed input, inserts a unique document and verifies that GET returns it without MongoDB's internal ID.
2. It resolves `mongo` from a Flask pod, checks that anonymous reads fail with code 13 and verifies the bound claim. It replaces `mongo-0`, checks the new pod UID and reads the original document.
3. [Fortio](k8s/test/load.yaml) sends GET requests to `/` at unrestricted throughput for five minutes. Its 50 clients recycle connections so new pods can receive requests. The runner samples CPU and desired and ready replicas approximately every 15 seconds.
4. The runner requires CPU above 70%, more than two ready replicas under load, zero failed calls and a return to two ready replicas within 12 minutes of load completion. Check [load generator events](docs/results/load-events.txt) and the final line of the [run report](docs/results/live.md) if a run stops early.

The test replaces the current result files. The figures above describe the recorded run on the original local cluster.

## Docker Hub

Create a Docker Hub repository named `flask-mongo-app` that the cluster can pull. These commands publish only the application image. Replace the example username and pick a new tag for each build.

```bash
export HUB_USER=your_dockerhub_username
docker login
bash scripts/build_and_push.sh "$HUB_USER" 1.0.0
IMAGE="$HUB_USER/flask-mongo-app:1.0.0" bash scripts/deploy.sh
```

The script uses Buildx to build and push Linux images for AMD64 and ARM64. For a single-platform local build, use `docker build -t flask-mongo-app:local ./app`. Publishing is optional. A private repository needs an image pull Secret.

## Configuration and design

### DNS and authentication

The Flask pods use the cluster DNS resolver and namespace search suffixes in `/etc/resolv.conf`. With the default cluster domain, the short name `mongo` resolves through CoreDNS as `mongo.flask-mongo.svc.cluster.local`. The headless Service selects the ready MongoDB pod and returns its address directly. The StatefulSet also gives the pod a stable DNS name, `mongo-0.mongo.flask-mongo.svc.cluster.local`. Pod IPs can change after replacement.

The official MongoDB image creates an administrator on first initialization. A ConfigMap mounts a JavaScript initialization file under `/docker-entrypoint-initdb.d` that creates a separate user with readWrite privileges on `flask_db`. Flask receives only the app credentials from Secret references. It URL-encodes them, connects to `mongo:27017`, authenticates against `flask_db` and uses the `data` collection. MongoDB has no NodePort or external load balancer. Other pods can still reach its port, so authentication matters.

### Resource sizing and scaling

| Workload | CPU request | CPU limit | Memory request | Memory limit |
| --- | ---: | ---: | ---: | ---: |
| Flask, per replica | 200m | 500m | 250M | 500M |
| MongoDB | 200m | 500m | 250M | 500M |

The scheduler accounts for requests when placing pods. A CPU request of 200m equals 0.2 core. The HPA targets 70% of that request, or 140m average per Flask pod. For example, two pods averaging 210m each use 105% of their requests. The basic calculation gives three replicas after rounding up (2 × 105 / 70). Metric availability, tolerance and stabilization affect the timing. The configured bounds are two and five.

A CPU limit of 500m allows half a core before throttling. The memory values use decimal megabytes. Exceeding the memory limit can lead to an out-of-memory kill. The 0.25 GB WiredTiger cache leaves part of the MongoDB memory budget for other work. Monitor actual usage with `kubectl --context flask-assignment -n flask-mongo top pods`.

### Design choices

| Decision | Reason and trade-off |
| --- | --- |
| Stateless Deployment for Flask | Gunicorn serves requests across replaceable pods. Shared state stays in MongoDB. The image runs as UID 10001. |
| One MongoDB StatefulSet replica | A stable identity and one volume suit the local exercise. High availability would require a replica set with separate storage for each member. |
| Static PV and PVC | The 1 Gi claim binds to a reserved hostPath volume. MongoDB mounts it at /data/db. The Minikube node stores files at /data/flask-mongo. Retain protects the files after claim release. This is single-node storage. |
| NodePort for Flask and headless DNS for MongoDB | Flask can be reached locally without an Ingress controller. MongoDB needs only an internal address. |
| Separate liveness and readiness checks | A database outage removes Flask pods from service while leaving their processes alive to recover. |
| Local image build by default | A reviewer can run the project without registry credentials. A multi-platform push remains available for distribution. |

The application uses Flask 3 and PyMongo 4 with Python 3.11 and MongoDB 7. It keeps the assignment's API contract and adds validation, a 1 MiB request limit and bounded database operations. For local Python development, a virtual environment isolates dependencies from other projects and system Python. The image build handles dependency installation for Kubernetes.

This is a local exercise. It has no TLS, API authentication, pagination, backups or NetworkPolicy. Kubernetes Secrets require appropriate access controls. Keep the API on a trusted local network and use sample data.

## Troubleshooting and shutdown

- **Docker unavailable.** Start Docker Desktop, finish setup, then check `docker info` from the same terminal. The image build requires access to the Docker registry and PyPI.
- **Insufficient capacity.** The first launch stopped because the original 4 GiB request exceeded the 3,904 MiB Docker reported. The default is now 3 GiB. Use `CPUS=2 bash scripts/deploy.sh` if CPU availability is limited. You can increase the node memory with `MEMORY=4g` on a larger Docker host.
- **Unknown CPU readings.** Check `kubectl --context flask-assignment -n kube-system get pods` for metrics-server. Allow several sampling intervals before expecting CPU values.
- **Database initialization.** Check `kubectl --context flask-assignment -n flask-mongo logs mongo-0`. Initialization scripts run only on an empty database directory. Preserve the original Secret when reusing the volume.
- **Failed rollout.** Inspect `kubectl --context flask-assignment -n flask-mongo get events --sort-by=.metadata.creationTimestamp` and check image pulls, scheduling and readiness failures.

To stop the cluster while retaining the database, run the following from the repository root.

```bash
PATH="$PWD/.tools:$PATH" minikube -p flask-assignment stop
```

Deleting the Minikube profile also removes the node-local database files.
