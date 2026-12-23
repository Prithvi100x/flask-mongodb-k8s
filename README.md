# Flask and MongoDB on Minikube

The API stores JSON documents in MongoDB. Flask starts with two pods. Kubernetes can add three more when CPU demand rises. MongoDB keeps its data on a separate volume.

[Docker Hub](https://hub.docker.com/r/prithvi100x/flask-mongo-app/tags) · [Image build](https://github.com/Prithvi100x/flask-mongodb-k8s/actions/runs/51303688686) · [Minikube run](https://github.com/Prithvi100x/flask-mongodb-k8s/actions/runs/51306469095) · [Terminal screenshots](#autoscaling-results)

## Run the submitted image

Use Docker, [Minikube](https://minikube.sigs.k8s.io/docs/start/), kubectl, Python 3.9+ and Bash. The `flask-assignment` profile uses four CPUs and 3 GiB of RAM.

```bash
git clone https://github.com/Prithvi100x/flask-mongodb-k8s.git
cd flask-mongodb-k8s
docker pull prithvi100x/flask-mongo-app:git-e7b3238
IMAGE=prithvi100x/flask-mongo-app:git-e7b3238 bash scripts/deploy.sh
kubectl --context flask-assignment -n flask-mongo get pods,svc,pvc,hpa
kubectl --context flask-assignment -n flask-mongo port-forward svc/flask-service 8080:5000
```

Keep the port forward running. In a second terminal, write one document and read it back.

```bash
curl -i http://127.0.0.1:8080/
curl -i -H 'Content-Type: application/json' -d '{"sampleKey":"sampleValue"}' http://127.0.0.1:8080/data
curl -i http://127.0.0.1:8080/data
```

| Request | Expected result |
| --- | --- |
| `GET /` | 200, a welcome message and the current UTC time |
| `POST /data` | 201 and `{"status":"Data inserted"}` for a JSON object |
| `GET /data` | 200, stored objects without MongoDB's internal `_id` |
| `GET /healthz` | 200 when the Flask process responds |
| `GET /readyz` | 200 after a successful authenticated read, 503 if MongoDB is unavailable |

The API rejects malformed JSON and arrays with 400, duplicate keys with 409 and bodies over 1 MiB with 413. Use sample data only. This local API has no client authentication or pagination.

## Autoscaling results

On 23 December 2026, Flask scaled from **2 to 5 ready pods and back to 2** on Minikube 1.38.1 with Kubernetes 1.35.1 (Linux AMD64). The HPA first requested three pods, then five. The [deployed image ID](docs/results/live.md) matches the [Docker Hub digest](docs/results/registry.txt).

Fortio sent **2,019,597 requests** to `GET /` in five minutes. All returned HTTP 200. Throughput averaged 6,730.6 requests/s and p99 latency was 79.11 ms. These figures apply to the welcome route on this runner. The database checks ran separately.

| Terminal capture (UTC) | Ready Flask pods | CPU as % of request | Target |
| --- | ---: | ---: | ---: |
| 10:16:13 · before traffic | 2 | 1% | 70% |
| 10:19:04 · under load | 5 | 238% | 70% |
| 10:28:15 · after recovery | 2 | 1% | 70% |

The highest sampled CPU was **240%** at 10:19:10 UTC, six seconds after the middle screenshot. The test first observed traffic completion at 10:21:42 UTC and confirmed recovery **6 min 33 s** later. The delay includes metric collection, HPA stabilization and polling.

### Before load

![Two ready Flask pods at 1% CPU in xterm](docs/screenshots/before.png)

### During load

![Five ready Flask pods and the running Fortio pod in xterm](docs/screenshots/during.png)

### After load

![Two remaining Flask pods and the HPA events requesting three, five, then two pods in xterm](docs/screenshots/after.png)

The [capture script](.github/terminal.sh) runs `kubectl` in xterm on a GitHub-hosted Linux runner. Each screenshot shows that terminal on its own virtual display. The terminal text is also available for [before](docs/results/terminal-before.txt), [during](docs/results/terminal-during.txt) and [after](docs/results/terminal-after.txt) load. CPU samples from `kubectl top` and the HPA can differ because they refresh independently.

[CPU samples](docs/results/hpa.csv) · [HPA events](docs/results/hpa-events.txt) · [Fortio output](docs/results/fortio.txt) · [Load pod](docs/results/load-events.txt) · [Final state](docs/results/after.txt)

## Reproduce the checks

The [25 offline tests](docs/results/offline.txt) check input handling, Kubernetes configuration and the load-test parser. The [eight route tests](docs/results/routes.txt) run during the image build. To check a running deployment, use the repository root in a second terminal.

```bash
python3 -m unittest discover -s tests -v
bash scripts/collect_results.sh
```

The [live test](scripts/verify.py) writes a unique document, checks DNS and verifies that MongoDB refuses an anonymous read. It then replaces `mongo-0` and retrieves the document through Flask after the pod UID changes. Expect a brief database outage. The PVC stays bound. [Read the database results](docs/results/live.md).

Once both Flask pods are ready and CPU metrics are available, [Fortio](k8s/test/load.yaml) sends traffic to `GET /` for five minutes with 50 clients. This isolates Flask scaling from database performance. The test samples the deployment approximately every 15 seconds and waits up to 12 minutes for recovery. Local runs write to `runs/latest/` so they leave the committed measurements intact.

To watch from another terminal, run `kubectl --context flask-assignment -n flask-mongo get hpa -w`. To preview the Deployment without applying it, run `bash scripts/deploy.sh --render prithvi100x/flask-mongo-app:git-e7b3238`. The HPA can show `<unknown>` while metrics-server collects its first samples.

## Deployment choices

- **Flask.** A [Deployment](k8s/07-flask-deployment.yaml) runs Gunicorn as a non-root user. No request state lives in a pod. Readiness checks MongoDB, while liveness checks only Flask so a database outage doesn't restart every API pod. A NodePort exposes Flask without an Ingress controller. Port forwarding also works on macOS with the Docker driver.
- **MongoDB.** A [StatefulSet](k8s/06-mongo-statefulset.yaml) keeps the stable name `mongo-0`. Its [1 GiB claim](k8s/04-mongo-pvc.yaml) binds to a [hostPath volume](k8s/03-mongo-pv.yaml) mounted at `/data/db`. This survives pod replacement. Deleting the Minikube node can destroy the files. High availability would require a replica set with independent volumes.
- **DNS and credentials.** In the `flask-mongo` namespace, CoreDNS resolves `mongo` to `mongo.flask-mongo.svc.cluster.local`. The [headless Service](k8s/05-mongo-service.yaml) returns the ready MongoDB pod IP. Flask connects on port 27017 with a user restricted to `readWrite` on `flask_db`. The database has no external Service. Other pods can still reach its port, so authentication matters.
- **Resources.** Each Flask and MongoDB pod requests 200m CPU and 250M memory. The scheduler uses those requests for placement. Each container has a 500m CPU limit and a 500M memory limit. CPU can be throttled and excess memory can lead to termination. The [HPA](k8s/09-flask-hpa.yaml) targets 70% of the Flask CPU request, or 140m per pod on average. Utilization can exceed 100% because the request is below the limit.

[deploy.sh](scripts/deploy.sh) starts the `flask-assignment` profile, enables metrics-server and applies the [manifests](k8s/). It generates random passwords from a [template](k8s/01-secret.yaml.in) only if the Secret is missing. Keep that Secret with the volume. The MongoDB initialization script creates the application user only on the first start with empty storage.

## Build and push your own image

The [Dockerfile](app/Dockerfile) runs [eight Flask tests](app/test_api.py) and copies the tested application files into the runtime image. The published [image index](docs/results/registry.txt) covers Linux AMD64 and ARM64. To publish a separate build, use a Docker Hub repository you control and a new tag.

```bash
docker login
HUB_USER=your_dockerhub_username
bash scripts/build_and_push.sh "$HUB_USER" v1
IMAGE="$HUB_USER/flask-mongo-app:v1" bash scripts/deploy.sh
```

For a local build without pushing, run `unset IMAGE` and then `bash scripts/deploy.sh`. For the full local build, deployment, live tests and ZIP, run `bash Run.command` instead. The launcher can download a checksum-verified Minikube binary into `.tools/`. For Python development outside Docker, use a virtual environment to isolate the dependencies in `app/requirements.txt`.

## Issues encountered

The [first Linux run](https://github.com/Prithvi100x/flask-mongodb-k8s/actions/runs/51304315172) reached five ready pods. A Fortio status line landed inside the JSON report when Kubernetes merged the output streams. The parser stopped before it could verify recovery. It now ignores that specific line during parsing and keeps the raw log unchanged.

The [earlier Mac run](https://github.com/Prithvi100x/flask-mongodb-k8s/tree/ff101cd4b93078a8cb03b5c3d4d57acd52fe1397/docs/results) used a locally built image. Its original configuration requested more RAM than Docker had available. The default is now 3 GiB. If startup fails, check `docker info` and `kubectl --context flask-assignment -n flask-mongo get events --sort-by=.metadata.creationTimestamp`.

Stop the cluster without deleting its data using `PATH="$PWD/.tools:$PATH" minikube -p flask-assignment stop`.
