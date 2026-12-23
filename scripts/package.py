"""Package source and reviewed evidence. Exclude local credentials and build logs."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ("live.md", "resources.txt", "hpa.csv", "fortio.txt", "hpa-events.txt", "load-events.txt")
SOURCE = (
    "README.md", "Run.command", ".gitignore", ".gitattributes",
    ".github/workflows/*.yml", ".github/*.sh",
    "app/*.py", "app/Dockerfile", "app/.dockerignore", "app/requirements.txt",
    "scripts/*.py", "scripts/*.sh", "tests/*.py",
    "k8s/00-namespace.yaml", "k8s/0[2-9]-*.yaml", "k8s/test/load.yaml",
    "k8s/01-secret.yaml.in", "docs/screenshots/*.png", "docs/results/offline.txt",
    "docs/screenshots/minikube.mp4", "docs/screenshots/SHA256SUMS", "docs/results/terminal-*.txt",
    "docs/screenshots/docker-hub.webp", "docs/results/hpa-2026-12-22.csv",
    "docs/macos/before.webp", "docs/macos/during.png", "docs/macos/after.png",
    "docs/macos/before.txt", "docs/macos/during.txt", "docs/macos/after.txt",
    "docs/macos/hpa.csv", "docs/macos/recovery.txt",
    "docs/macos/images.txt", "docs/macos/fortio.txt", "docs/macos/load-events.txt",
    "docs/results/routes.txt", "docs/results/registry.txt", "docs/results/after.txt",
)


def package(destination, include_run=False):
    files = [p for pattern in SOURCE for p in sorted(ROOT.glob(pattern))
             if not p.is_symlink()]
    files.extend(ROOT / "docs/results" / name for name in RESULTS)
    if include_run:
        run = ROOT / "runs/latest"
        report = run / "live.md"
        if not report.exists() or not report.read_text().rstrip().endswith("- All live checks passed."):
            raise SystemExit("No successful local run to package.")
        files.extend(run / name for name in (*RESULTS, "after.txt"))
    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, Path("flask-mongodb-k8s") / path.relative_to(ROOT))
    with ZipFile(destination) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP integrity check failed")
    print("Created", destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-run", action="store_true", help="Append a successful local rerun")
    args = parser.parse_args()
    package(ROOT / "Prithviraj-Flask-MongoDB-Submission.zip", args.include_run)
