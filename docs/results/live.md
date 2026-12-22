# Live Minikube results

Started 2026-12-22T07:04:08.311490+00:00

- HTTP 200 on /, 400 for an array, 201 on insert, 200 on read. Found sampleKey 2827da084645478bbbd6b103fe4f1fa8.
- DNS lookup from Flask resolved mongo to 10.244.0.4, matching mongo-0.
- MongoDB rejected an unauthenticated read with error code 13.
- Same document retrieved from mongo-pvc after mongo-0 changed UID from 721bf122-134d-4a09-be8f-98b84af7a614 to 325d821e-a81c-4078-a777-670d2eb06448.
- Before load, two pods were ready and CPU utilization averaged 1% of requests.
- Five minutes, 50 clients. 2764593 calls, 9214.7 requests/s, p99 76.56 ms, 0 non-200 responses or transport errors.
- Peak CPU 240% of requests. Peak ready Flask replicas 5.
- Two replicas ready again 395 s after observing load completion.
- All live checks passed.
