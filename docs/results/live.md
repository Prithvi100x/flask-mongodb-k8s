# Live Minikube results

Started 2026-12-23T10:37:24.907043+00:00

- Flask image: `prithvi100x/flask-mongo-app:git-e7b3238`.
- Running image ID: `docker-pullable://prithvi100x/flask-mongo-app@sha256:02216f2930b0bd6a705b76327f44e7f6f27e0192cb106ea59d6890943a583a15`.
- HTTP 200 on /, 400 for an array, 201 on insert, 200 on read. Found sampleKey 6b80665e7c1a4492a47428573c39ae70.
- DNS lookup from Flask resolved mongo to 10.244.0.2, matching mongo-0.
- MongoDB rejected an unauthenticated read with error code 13.
- Same document retrieved from mongo-pvc after mongo-0 changed UID from 2ba8aa86-d207-470e-b77b-2143ca1674aa to 9c838a01-1929-452e-b0d7-7ea745041a6e.
- Before load, two pods were ready and CPU utilization averaged 1% of requests.
- Five minutes, 50 clients. 1387760 calls, 4624.9 requests/s, p99 84.81 ms, 0 non-200 responses or transport errors.
- Peak CPU 248% of requests. Peak ready Flask replicas 5.
- Two replicas ready again 394 s after observing load completion.
- All live checks passed.
