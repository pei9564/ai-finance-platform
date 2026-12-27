"""Choose image build contexts from the PR diff or the entire pushed range."""
import json
import os
import subprocess

SERVICES = {
    "scraper": "ai-finance-platform/scraper",
    "stt-worker": "ai-finance-platform/stt-worker",
}


def plan(paths, full=False):
    shared = full or any(p.startswith(("shared/", ".github/workflows/build-image.yml",
                                       ".github/workflows/ci.yml", "scripts/ci_changes.py",
                                       "scripts/promote_homelab.py"))
                         for p in paths)
    images = [
        {"service": service, "image": image}
        for service, image in SERVICES.items()
        if shared or any(p.startswith(f"services/{service}/") and not p.endswith(".md")
                         for p in paths)
    ]
    if images or any(p.startswith("database/") and not p.endswith(".md") for p in paths):
        images.append({"service": "database", "image": "ai-finance-platform/database"})
    e2e = bool(images) or any(p.startswith(("e2e/", ".github/workflows/e2e.yml")) for p in paths)
    return images, e2e


def main():
    base = os.getenv("BASE_SHA", "")
    full = not base.strip("0") or os.getenv("GITHUB_REF_TYPE") == "tag"
    paths = []
    if not full:
        # HEAD is the tested merge result on PRs. Include both sides of moves.
        diff = subprocess.check_output(["git", "diff", "--name-only", "--no-renames",
                                        "-z", base, "HEAD", "--"])
        paths = os.fsdecode(diff).split("\0")
    images, e2e = plan(paths, full)
    print("images=" + json.dumps(images))
    print("e2e=" + json.dumps(e2e))


if __name__ == "__main__":
    main()
