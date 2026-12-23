"""Live checks for the dedicated, single-node Minikube assignment profile."""
import json
import re
import subprocess
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

K = ["kubectl", "--context", "flask-assignment", "-n", "flask-mongo"]
OUT = Path("runs/latest")
REPORT = OUT / "live.md"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def kubectl(*args):
    p = subprocess.run(K + list(args), capture_output=True, text=True, timeout=150)
    check(p.returncode == 0, p.stderr.strip() or "kubectl failed")
    return p.stdout.strip()


def get(resource):
    return json.loads(kubectl("get", resource, "-o", "json"))


def record(message):
    print(message)
    with REPORT.open("a") as report:
        report.write("- " + message + "\n")


def wait_for(read, seconds, message):
    end = time.monotonic() + seconds
    while True:
        value = read()
        if value:
            return value
        if time.monotonic() >= end:
            raise RuntimeError(message)
        time.sleep(5)


@contextmanager
def forward():
    # Use a dynamically allocated loopback port so an unrelated app cannot answer.
    log = OUT / "forward.txt"
    with log.open("w") as stream:
        p = subprocess.Popen(K + ["port-forward", "--address=127.0.0.1", "svc/flask-service", ":5000"],
                             stdout=stream, stderr=subprocess.STDOUT)
        try:
            def bound():
                check(p.poll() is None, "Port forwarding failed. See forward.txt")
                return re.search(r"127\.0\.0\.1:(\d+) ->", log.read_text())
            match = wait_for(bound, 70, "Port forwarding timed out")
            yield "http://127.0.0.1:" + match.group(1)
        finally:
            p.terminate()
            p.wait(timeout=10)


def request(url, status, body=None):
    req = Request(url, data=None if body is None else json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        check(response.status == status, f"Expected HTTP {status}, received {response.status}")
        return response.read().decode()


def database_tests():
    mongo = get("pod/mongo-0")
    old = mongo["metadata"]["uid"]
    claim = get("pvc/mongo-pvc")
    check(claim["status"]["phase"] == "Bound" and claim["spec"]["volumeName"] == "mongo-pv",
          "MongoDB claim is not bound to mongo-pv")
    marker = {"sampleKey": uuid.uuid4().hex}
    with forward() as url:
        check(request(url + "/", 200).startswith("Welcome to the Flask app! The current time is: "),
              "Incorrect welcome message")
        request(url + "/data", 400, [])
        answer = json.loads(request(url + "/data", 201, marker))
        check(answer == {"status": "Data inserted"}, "Unexpected POST response")
        check(marker in json.loads(request(url + "/data", 200)), "Inserted document missing or includes _id")
    record(f"HTTP 200 on /, 400 for an array, 201 on insert, 200 on read. Found sampleKey {marker['sampleKey']}.")

    run = ("exec", "deploy/flask-app", "--", "python", "-c")
    ip = kubectl(*run, "import socket; print(socket.gethostbyname('mongo'))")
    check(ip == mongo["status"]["podIP"], "Service DNS did not return mongo-0's IP")
    record(f"DNS lookup from Flask resolved mongo to {ip}, matching mongo-0.")
    kubectl(*run, """
from pymongo import MongoClient
from pymongo.errors import OperationFailure
with MongoClient("mongodb://mongo:27017/", timeoutMS=5000) as db:
    try:
        db.flask_db.data.find_one()
    except OperationFailure as exc:
        if exc.code != 13:
            raise
    else:
        raise SystemExit("Anonymous read unexpectedly succeeded")
""")
    record("MongoDB rejected an unauthenticated read with error code 13.")
    print("Recreating the assignment database pod. The volume stays attached to its claim.")
    kubectl("delete", "pod/mongo-0", "--timeout=90s")

    def replacement():
        raw = kubectl("get", "pod/mongo-0", "--ignore-not-found", "-o", "json")
        if raw:
            pod = json.loads(raw)
            if pod["metadata"]["uid"] != old and any(
                c["type"] == "Ready" and c["status"] == "True" for c in pod["status"].get("conditions", [])
            ):
                return pod["metadata"]["uid"]

    new = wait_for(replacement, 300, "MongoDB did not return with a new pod UID")
    kubectl("wait", "--for=condition=Ready", "pod", "-l", "app=flask-app", "--timeout=120s")
    with forward() as url:
        check(marker in json.loads(request(url + "/data", 200)), "Data missing after replacement")
    record(f"Same document retrieved from mongo-pvc after mongo-0 changed UID from {old} to {new}.")


def parse_fortio(log):
    # kubectl logs can interleave Fortio's stderr receipt with the JSON on stdout.
    log = re.sub(r"Successfully wrote \d+ bytes of Json data to stdout\r?\n", "", log)
    for match in re.finditer(r"\{", log):
        try:
            result, _ = json.JSONDecoder().raw_decode(log[match.start():])
        except ValueError:
            continue
        if isinstance(result, dict) and "ActualQPS" in result and "RetCodes" in result:
            histogram = result["DurationHistogram"]
            p99 = next(p["Value"] for p in histogram["Percentiles"] if p["Percentile"] == 99)
            total = sum(result["RetCodes"].values())
            check(total > 0 and result["ActualDuration"] >= 295e9, "Incomplete load test")
            return total, total - result["RetCodes"].get("200", 0), result["ActualQPS"], p99 * 1000
    raise RuntimeError("Missing Fortio JSON report. See fortio.txt")


def settled():
    # Ready replicas can drop before terminating pods disappear or HPA catches up.
    hpa = get("hpa/flask-app")["status"]
    if hpa.get("currentReplicas") != 2 or hpa.get("desiredReplicas") != 2:
        return False
    pods = json.loads(kubectl("get", "pods", "-l", "app=flask-app", "-o", "json"))["items"]
    return len(pods) == 2 and all("deletionTimestamp" not in p["metadata"] for p in pods)


def sample():
    status = get("hpa/flask-app").get("status", {})
    cpu = next((m["resource"]["current"].get("averageUtilization")
                for m in status.get("currentMetrics", [])
                if m.get("resource", {}).get("name") == "cpu"), None)
    deployment = get("deployment/flask-app")
    desired = deployment["spec"]["replicas"]
    ready = deployment["status"].get("readyReplicas", 0)
    check(2 <= desired <= 5, "Replica target outside 2 to 5")
    return cpu, desired, ready


def load_test():
    print("Waiting for CPU metrics and two ready replicas...")

    def baseline():
        cpu, desired, ready = sample()
        return (cpu, desired, ready) if cpu is not None and desired == ready == 2 else None

    initial = wait_for(baseline, 480, "No two-pod baseline with CPU data. Check metrics-server.")
    record(f"Before load, two pods were ready and CPU utilization averaged {initial[0]}% of requests.")
    peak_ready = peak_cpu = 0
    timeline = OUT / "hpa.csv"
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    timeline.write_text("utc,load_phase,cpu_percent,desired,ready\n"
                        f"{stamp},Baseline,{initial[0]},2,2\n")
    load = kubectl("create", "-f", "k8s/test/load.yaml", "-o", "name")
    try:
        start = time.monotonic()
        stopped = None
        while True:
            phase = get(load)["status"]["phase"]
            cpu, desired, ready = sample()
            now = time.monotonic()
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            row = f"{stamp},{phase},{cpu if cpu is not None else ''},{desired},{ready}"
            print(row)
            with timeline.open("a") as output:
                output.write(row + "\n")
            if phase == "Running":
                peak_ready = max(peak_ready, ready)
                peak_cpu = max(peak_cpu, cpu or 0)
            if phase == "Failed":
                raise RuntimeError("Fortio failed. Inspect fortio.txt and the pod events.")
            if phase == "Succeeded":
                if stopped is None:
                    stopped = now
                    logs = kubectl("logs", load)
                    (OUT / "fortio.txt").write_text(logs)
                if desired == ready == 2 and cpu is not None and settled():
                    total, errors, qps, p99 = parse_fortio(logs)
                    record(f"Five minutes, 50 clients. {total} calls, {qps:.1f} requests/s, "
                           f"p99 {p99:.2f} ms, {errors} non-200 responses or transport errors.")
                    record(f"Peak CPU {peak_cpu}% of requests. Peak ready Flask replicas {peak_ready}.")
                    check(peak_ready == 5 and peak_cpu > 70, "Full scale-out to five ready pods was not observed")
                    record(f"Two replicas ready again {round(now - stopped)} s after observing load completion.")
                    check(errors == 0, "Load test included failed calls. Review fortio.txt.")
                    return
                check(now - stopped < 720, "No return to two ready replicas within 12 minutes")
            else:
                check(now - start < 600, "Load pod did not complete within 10 minutes")
            time.sleep(15)
    finally:
        try:
            (OUT / "hpa-events.txt").write_text(kubectl("describe", "hpa/flask-app"))
            (OUT / "load-events.txt").write_text(kubectl("describe", load))
            (OUT / "fortio.txt").write_text(kubectl("logs", load))
        finally:
            kubectl("delete", load, "--ignore-not-found", "--wait=false")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("# Live Minikube results\n\nStarted " + datetime.now(timezone.utc).isoformat() + "\n\n")
    for filename in ("after.txt", "hpa.csv", "hpa-events.txt", "load-events.txt", "fortio.txt", "forward.txt"):
        (OUT / filename).unlink(missing_ok=True)
    try:
        resources = kubectl("get", "pods,svc,pvc,deploy,sts,hpa", "-o", "wide")
        (OUT / "resources.txt").write_text(resources + "\n" + kubectl("get", "pv/mongo-pv"))
        image = get("deployment/flask-app")["spec"]["template"]["spec"]["containers"][0]["image"]
        record(f"Flask image: `{image}`.")
        pods = json.loads(kubectl("get", "pods", "-l", "app=flask-app", "-o", "json"))["items"]
        images = {c["imageID"] for pod in pods for c in pod["status"].get("containerStatuses", [])
                  if c["name"] == "flask-app" and c.get("ready")}
        check(len(images) == 1, "Expected the same image on all ready Flask pods")
        record(f"Running image ID: `{images.pop()}`.")
        database_tests()
        load_test()
        (OUT / "after.txt").write_text(kubectl("get", "pods,deploy,hpa,pvc") + "\n")
    except Exception as error:
        record(f"Stopped before all checks passed. {error}")
        raise
    record("All live checks passed.")


if __name__ == "__main__":
    main()
