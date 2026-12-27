"""Choose image build contexts from the PR diff or the entire pushed range."""
from collections.abc import Sequence
import json
import os
import subprocess

SERVICES = {
    "scraper": "ai-finance-platform/scraper",
    "stt-worker": "ai-finance-platform/stt-worker",
}


BUILD_ALL_PREFIXES = ("shared/", ".github/workflows/build-image.yml")
E2E_PREFIXES = ("e2e/", ".github/workflows/e2e.yml")


def plan(paths: Sequence[str], full: bool = False) -> tuple[list[dict[str, str]], bool]:
    code_paths = [path for path in paths if not path.endswith(".md")]
    build_all = full or any(path.startswith(BUILD_ALL_PREFIXES) for path in code_paths)
    images = [
        {"service": service, "image": image}
        for service, image in SERVICES.items()
        if build_all or any(path.startswith(f"services/{service}/") for path in code_paths)
    ]
    # Every application release must include a compatible schema image.
    if images or any(path.startswith("database/") for path in code_paths):
        images.append({"service": "database", "image": "ai-finance-platform/database"})
    return images, bool(images) or any(path.startswith(E2E_PREFIXES) for path in code_paths)


def _changed_paths(base: str) -> list[str]:
    # Include both sides of moves, even when a filename contains a newline.
    diff = subprocess.check_output([
        "git", "diff", "--name-only", "--no-renames", "-z", base, "HEAD", "--",
    ])
    return os.fsdecode(diff).split("\0")


def main() -> None:
    base = os.getenv("BASE_SHA", "")
    full = not base.strip("0") or os.getenv("GITHUB_REF_TYPE") == "tag"
    images, e2e = plan([] if full else _changed_paths(base), full)
    print("images=" + json.dumps(images))
    print("e2e=" + json.dumps(e2e))


if __name__ == "__main__":
    main()
