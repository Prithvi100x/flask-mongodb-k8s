# Live Minikube results

Started 2026-12-23T10:16:15.140582+00:00

- Flask image: `prithvi100x/flask-mongo-app:git-e7b3238`.
- Running image ID: `docker-pullable://prithvi100x/flask-mongo-app@sha256:02216f2930b0bd6a705b76327f44e7f6f27e0192cb106ea59d6890943a583a15`.
- HTTP 200 on /, 400 for an array, 201 on insert, 200 on read. Found sampleKey 2ca58b41ea2a48d0bbb584d01ccf0019.
- DNS lookup from Flask resolved mongo to 10.244.0.2, matching mongo-0.
- MongoDB rejected an unauthenticated read with error code 13.
- Same document retrieved from mongo-pvc after mongo-0 changed UID from 16b80af8-ba5d-4f71-88b6-b6b21f087a55 to 4c007934-8aab-4263-8573-96f24afbeaa3.
- Before load, two pods were ready and CPU utilization averaged 1% of requests.
- Five minutes, 50 clients. 2019597 calls, 6730.6 requests/s, p99 79.11 ms, 0 non-200 responses or transport errors.
- Peak CPU 240% of requests. Peak ready Flask replicas 5.
- Two replicas ready again 393 s after observing load completion.
- All live checks passed.
