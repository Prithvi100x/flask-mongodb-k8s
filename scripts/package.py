"""Create a source archive with only the assignment files and measured results."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def package(destination, live=True):
    names = ["README.md", "Run.command", ".gitignore", ".gitattributes", "docs/results/offline.txt"]
    for pattern in ("app/*.py", "app/Dockerfile", "app/.dockerignore", "app/requirements.txt",
                    "scripts/*.py", "scripts/*.sh", "tests/*.py", "k8s/*.yaml", "k8s/*.yaml.in",
                    "k8s/test/*.yaml", "docs/screenshots/*.png"):
        names.extend(sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern)))
    if live:
        report = ROOT / "docs/results/live.md"
        if not report.exists() or not report.read_text().rstrip().endswith("- All live checks passed."):
            raise SystemExit("Live checks have not passed.")
        names.extend("docs/results/" + name for name in
                     ("live.md", "resources.txt", "hpa.csv", "fortio.txt", "hpa-events.txt", "load-events.txt"))
    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(ROOT / name, "flask-mongodb-k8s/" + name)
    with ZipFile(destination) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP integrity check failed")
    print("Created", destination)


if __name__ == "__main__":
    package(ROOT / "Prithviraj-Flask-MongoDB-Submission.zip")
