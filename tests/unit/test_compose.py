"""`docker compose` builds the runtime image, not the Dockerfile's last stage (the dev image)."""

import re
from pathlib import Path

from solum.yamlio import load_yaml

ROOT = Path(__file__).resolve().parents[2]


def test_compose_builds_the_runtime_stage() -> None:
    service = load_yaml(ROOT / "compose.yaml")["services"]["solum-builder"]
    assert service["build"]["target"] == "runtime"
    assert "FROM ${BASE} AS runtime" in (ROOT / "Dockerfile").read_text()


def test_compose_runs_without_an_env_file_and_names_the_host_folders() -> None:
    """D-313: every variable has a default, and Settings is told the two host folders by
    the same expressions the mounts use."""
    text = (ROOT / "compose.yaml").read_text()
    service = load_yaml(ROOT / "compose.yaml")["services"]["solum-builder"]
    assert service["volumes"] == [
        "${DATA_DIR:-./data}:/data:z",
        "${CACHE_DIR:-./cache}:/cache:z",
    ]
    assert service["environment"]["HOST_DATA_DIR"] == "${DATA_DIR:-./data}"
    assert service["environment"]["HOST_CACHE_DIR"] == "${CACHE_DIR:-./cache}"
    assert all(":-" in use for use in re.findall(r"\$\{[^}]*\}", text))


def test_compose_pulls_the_image_the_release_publishes() -> None:
    """D-473: compose names the image the release's `image` job tags, and keeps `build:` so
    `docker compose up --build` (or a failed pull) builds the same thing from source."""
    service = load_yaml(ROOT / "compose.yaml")["services"]["solum-builder"]
    assert service["image"] == "ghcr.io/pbexiga/solum-builder:latest"
    assert "build" in service
    jobs = load_yaml(ROOT / ".github/workflows/release.yml")["jobs"]
    image = jobs["image"]
    assert set(image["needs"]) == {"linux", "mac-app"}
    assert "github.ref_type == 'tag'" in image["if"]
    script = "\n".join(step.get("run", "") for step in image["steps"])
    assert 'image="ghcr.io/${GITHUB_REPOSITORY,,}"' in script
    assert '-t "$image:$VERSION" -t "$image:latest"' in script
