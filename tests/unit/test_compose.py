"""`docker compose` builds the runtime image, not the Dockerfile's last stage (the dev image)."""

import re
from pathlib import Path
from typing import Any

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
    """D-473: compose names the image Publish tags, and keeps `build:` so
    `docker compose up --build` (or a failed pull) builds the same thing from source."""
    service = load_yaml(ROOT / "compose.yaml")["services"]["solum-builder"]
    assert service["image"] == "ghcr.io/pbexiga/solum-builder:latest"
    assert "build" in service


def _script(job: dict[str, Any]) -> str:
    return "\n".join(step.get("run", "") for step in job["steps"])


def test_the_tag_names_no_image_and_publish_names_it() -> None:
    """D-476: the tag's run pushes both processors' images by digest, with no provenance
    attestation, and names nothing; Publish (a draft that's never published puts nothing
    out) joins them under `<version>` and `latest`."""
    release = load_yaml(ROOT / ".github/workflows/release.yml")["jobs"]
    push = next(s for s in release["linux"]["steps"] if s.get("id") == "push")
    assert push["with"]["provenance"] is False
    assert "push-by-digest=true" in push["with"]["outputs"]
    image = release["image"]
    assert set(image["needs"]) == {"linux", "mac-app"}
    assert "github.ref_type == 'tag'" in image["if"]
    assert ":latest" not in _script(image)
    upload = next(s for s in image["steps"] if "upload-artifact" in s.get("uses", ""))
    assert upload["with"]["name"] == "image"

    publish = load_yaml(ROOT / ".github/workflows/publish.yml")
    assert publish[True]["release"]["types"] == ["published"]  # YAML 1.1 reads `on` as True
    script = _script(publish["jobs"]["image"])
    assert 'image="ghcr.io/${GITHUB_REPOSITORY,,}"' in script
    assert '-t "$image:$VERSION" -t "$image:latest"' in script
