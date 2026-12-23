# Flask and MongoDB on Minikube

The API stores JSON documents in MongoDB. Flask starts with two pods. Kubernetes can add three more when CPU demand rises. MongoDB keeps its data on a separate volume.

[Docker Hub](https://hub.docker.com/r/prithvi100x/flask-mongo-app/tags) · [Image build](https://github.com/Prithvi100x/flask-mongodb-k8s/actions/runs/51303688686) · [Minikube run](https://github.com/Prithvi100x/flask-mongodb-k8s/actions/runs/51310523582) · [Terminal screenshots](#macos-terminal) · [Autoscaling graph](#autoscaling-graph)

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

### Flask and MongoDB test results

In the [Minikube test on GitHub Actions](docs/results/live.md), `POST /data` returned 201 and `GET /data` returned 200 with the inserted document. After Kubernetes replaced `mongo-0`, Flask retrieved the same document from the persistent volume. MongoDB rejected an unauthenticated read with error code 13.

## Autoscaling results

### macOS Terminal

On 23 December 2026, the Flask deployment on my Mac scaled from **2 to 4 to 5 pods, then back to 2**. The Horizontal Pod Autoscaler (HPA) targeted 70% of each pod’s CPU request. The [five running pods](docs/macos/images.txt) all used the same [Docker Hub image](#docker-hub-image).

The [Fortio pod](docs/macos/load-events.txt) ran 50 clients against `GET /` for five minutes. It recorded **1,303,119 HTTP 200 responses** at 4,342.7 requests/s, with a p99 latency of 88.77 ms. The [raw log](docs/macos/fortio.txt) includes three socket read timeouts. Fortio reported zero failed requests in its final histogram.

| Time (IST) and evidence | Ready Flask pods | CPU vs. target |
| --- | ---: | ---: |
| [16:47:40 · before load](docs/macos/before.txt) | 2/2 | 10% / 70% |
| [16:56:20 · under load](docs/macos/during.txt) | 5/5 | 239% / 70% |
| [17:06:27 · after recovery](docs/macos/after.txt) | 2/2 | 1% / 70% |
| [17:12:24 · rescaling history](docs/macos/after.png) | 2/2 | 2% / 70% |

**Before load.** The two new replicas were ready. The pod marked `Terminating` belonged to the previous rollout. CPU fell to 1% by the time Fortio started at 16:54.

![Mac Terminal showing two ready Flask replicas before load and a bound MongoDB volume](docs/macos/before.webp)

**Under load.** The HPA raised the replica count to four at 16:55:04 IST and to five a minute later. The screenshot below shows [saved kubectl output](docs/macos/during.txt) reopened in Mac Terminal. At 16:56:20 IST (11:26:20 UTC), all five Flask pods were ready and CPU usage averaged 239% of the 200m request per pod.

![Saved kubectl output in Mac Terminal showing five ready Flask pods, 239% CPU against a 70% target and the running load generator](docs/macos/during.png)

**After load.** Fortio stopped at 16:59:29. The [HPA events](docs/macos/after.txt) show the decision to return to two pods at 17:05:50, **6 min 21 s** later. Both were ready at 17:06:01. The screenshot below shows the same three scaling events in a later check at 17:12:24.

![Mac Terminal showing rescaling to four, five and two replicas, two ready Flask pods and the completed Fortio pod](docs/macos/after.png)

The [original samples](docs/macos/hpa.csv) end at 17:01:24 IST. A [separate check of the same cluster](docs/macos/recovery.txt) resumed at 17:02:14. Its columns are UTC time, CPU percentage, desired replicas and ready replicas.

### Autoscaling graph

In the **22 December 2026** Minikube run, the number of ready Flask pods rose from **2 to 5** under load and returned to **2** after traffic stopped. CPU usage peaked at 240% of the request. The shaded area marks the five minutes when 50 Fortio clients sent requests to `GET /`.

![Flask autoscaling on 22 December. The HPA requested four pods and then five. Five pods stayed ready after CPU dropped below the 70% target, then the deployment returned to two.](docs/screenshots/autoscaling.png)

The blue line shows how many pods the HPA requested. The green dots show how many were ready at each of the [48 recorded samples](docs/results/hpa-2026-12-22.csv).

### Docker Hub image

The deployment used [`prithvi100x/flask-mongo-app:git-e7b3238`](https://hub.docker.com/r/prithvi100x/flask-mongo-app/tags). The [registry record](docs/results/registry.txt) lists the image index and both platform manifests. The index digest matches the [image ID reported by Kubernetes](docs/macos/images.txt) on all five Flask pods.

| Platform | Manifest digest prefix |
| --- | --- |
| `linux/amd64` | `6a84b253b99f` |
| `linux/arm64` | `7c09f0e33e2c` |

![Docker Hub showing the latest and git-e7b3238 tags for prithvi100x/flask-mongo-app, each with Linux AMD64 and ARM64 images](docs/screenshots/docker-hub.webp)

### Independent Linux load test

[Download the continuous terminal recording](https://raw.githubusercontent.com/Prithvi100x/flask-mongodb-k8s/main/docs/screenshots/minikube.mp4) (MP4, 13 min 49 s) · [GitHub Actions job](https://github.com/Prithvi100x/flask-mongodb-k8s/actions/runs/51310523582/job/158508211355) · [Checksums](docs/screenshots/SHA256SUMS)

On 23 December 2026, the Flask deployment went from **2 ready pods to 5 and back to 2**. The [HPA events](docs/results/hpa-events.txt) show the intermediate step to four replicas. The test ran on a GitHub-hosted Linux AMD64 runner using Minikube 1.38.1 and Kubernetes 1.35.1. The [running image ID](docs/results/live.md) matches the [Docker Hub digest](docs/results/registry.txt).

Fortio sent **1,387,760 requests** to `GET /` in five minutes. All returned HTTP 200. Throughput averaged 4,624.9 requests/s and p99 latency was 84.81 ms. This measures the welcome route. The database tests ran separately.

| Video position | Terminal time (UTC) | Ready Flask pods | CPU vs. 70% target |
| --- | --- | ---: | ---: |
| 01:41 | 10:37:23 · before traffic | 2 | 1% |
| 04:34 | 10:40:16 · under load | 5 | 234% |
| 13:41 | 10:49:24 · after recovery | 2 | 1% |

The [CPU samples](docs/results/hpa.csv) peaked at **248%** at 10:39:19 UTC. The verifier first saw Fortio finish at 10:42:52 UTC and confirmed two ready pods at 10:49:26 UTC, **6 min 34 s** later. The terminal refreshes every three seconds, independently of the verifier.

<details>
<summary>Linux terminal screenshots and verification commands</summary>

#### Before load

![Two ready Flask pods, CPU at 1% and a bound MongoDB claim](docs/screenshots/before.png)

#### During load

![Five ready Flask pods and the running Fortio pod with CPU at 234% of the request](docs/screenshots/during.png)

#### After load

![Two ready Flask pods, the completed Fortio pod and CPU back at 1%](docs/screenshots/after.png)

#### Verify the captures

The [workflow](.github/workflows/minikube.yml) opens one Xfce Terminal on a virtual display. The [capture script](.github/live.sh) records it at one frame per second while `watch` refreshes the deployment, HPA, pods, PVC and CPU readings. The PNGs are direct screenshots from that session. The matching terminal text is available for [before](docs/results/terminal-before.txt), [during](docs/results/terminal-during.txt) and [after](docs/results/terminal-after.txt) load.

To verify the files, compare their SHA-256 values with the ones printed in the GitHub Actions job under **Test storage, authentication and scaling in a fresh cluster**.

```bash
(cd docs/screenshots && shasum -a 256 -c SHA256SUMS)
```

[Fortio output](docs/results/fortio.txt) · [Load pod](docs/results/load-events.txt) · [Final state](docs/results/after.txt)

</details>

## Reproduce the checks

The [25 offline tests](docs/results/offline.txt) check input handling, Kubernetes configuration and the load-test parser. The [eight route tests](docs/results/routes.txt) run during the image build. To check a running deployment, use the repository root in a second terminal.

```bash
python3 -m unittest discover -s tests -v
bash scripts/collect_results.sh
```

The [live test](scripts/verify.py) writes a unique document, checks DNS and verifies that MongoDB refuses an anonymous read. It then replaces `mongo-0` and retrieves the document through Flask after the pod UID changes. Expect a brief database outage. The PVC stays bound. [Read the database results](docs/results/live.md).

Once both Flask pods are ready and CPU metrics are available, [Fortio](k8s/test/load.yaml) sends traffic to `GET /` for five minutes with 50 clients. This isolates Flask scaling from database performance. The test samples the deployment approximately every 15 seconds and waits up to 12 minutes for recovery. Local runs write to `runs/latest/` so they leave the committed measurements intact.

To watch from another terminal, run `kubectl --context flask-assignment -n flask-mongo get hpa -w`. The HPA can show `<unknown>` while metrics-server collects its first samples. After the test, check the scaling decisions and the current pod count together.

```bash
kubectl --context flask-assignment -n flask-mongo get events --field-selector reason=SuccessfulRescale --sort-by=.lastTimestamp
kubectl --context flask-assignment -n flask-mongo get deploy,hpa,pods
```

To preview the Deployment without applying it, run `bash scripts/deploy.sh --render prithvi100x/flask-mongo-app:git-e7b3238`.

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
