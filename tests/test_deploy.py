"""The headless host's container (deploy/): the hardening the threat model
counts on stays in the files, the listener takes its saga from the
container's setting, and help's commands run the image it pulls."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from types import ModuleType

import pytest

from ars_magica_manager import ROOT
from ars_magica_manager.help_text import HELP_DIR
from ars_magica_manager.remote import serve
from ars_magica_manager.remote.plan import SAGA_VARIABLE

DEPLOY = ROOT / "deploy"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_image_runs_as_its_own_user_with_the_file_key_store() -> None:
    dockerfile = _text(DEPLOY / "Dockerfile")
    for line in (
        "USER 10001:10001",
        "ARMARIUS_KEYSTORE=file",
        "ARMARIUS_KEYS=/keys",
        "ARMARIUS_DATA=/data",
        "uv sync --frozen --no-dev",
        'ENTRYPOINT ["python", "main.py"]',
        'CMD ["seats"]',
    ):
        assert line in dockerfile, line
    assert ":latest" not in dockerfile


def test_only_the_app_reaches_the_image() -> None:
    """An allow-list: nothing but the app's own files is sent to the builder,
    so no virtual environment, notes, key or saga can slip in."""
    lines = [
        line
        for line in _text(DEPLOY / "Dockerfile.dockerignore").splitlines()
        if line and not line.startswith("#")
    ]
    assert lines[0] == "*"
    allowed = {
        line.removeprefix("!").rstrip("/") for line in lines if line.startswith("!")
    }
    assert allowed == {
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "LICENSE",
        "NOTICE.md",
        "CHANGELOG.md",
        "main.py",
        "ars_magica_manager",
        "data",
    }


def test_compose_keeps_the_listener_locked_down_and_unpublished() -> None:
    compose = _text(DEPLOY / "compose.yaml")
    for line in (
        "read_only: true",
        "cap_drop: [ALL]",
        'security_opt: ["no-new-privileges:true"]',
        "mem_limit: 512m",
        'network_mode: "service:armarius"',
        "env_file: [tunnel.env]",
        "${KEYS_DIR:-./keys}:/keys",
    ):
        assert line in compose, line
    assert "ports:" not in compose
    assert "TUNNEL_TOKEN=" not in compose


def test_the_backup_service_never_sees_the_keys_or_the_network() -> None:
    compose = _text(DEPLOY / "compose.yaml")
    backup = compose.split("\n  backup:\n", 1)[1]
    assert "admin backup" in backup
    assert "network_mode: none" in backup
    assert "disable: true" in backup  # the listener's health check isn't its own
    assert "read_only: true" in backup and "cap_drop: [ALL]" in backup
    assert "/keys" not in backup
    assert "${BACKUPS_DIR:-./backups}:/backups" in backup


def test_the_tunnel_token_and_settings_are_never_committed() -> None:
    ignored = _text(ROOT / ".gitignore").splitlines()
    for path in ("deploy/.env", "deploy/tunnel.env", "deploy/keys/", "deploy/data/"):
        assert path in ignored, path
    assert _text(DEPLOY / "tunnel.env.example").strip().endswith("TUNNEL_TOKEN=")


def test_the_image_is_published_with_its_floating_tags_and_signed() -> None:
    workflow = _text(ROOT / ".github" / "workflows" / "image.yml")
    assert "linux/amd64,linux/arm64" in workflow
    assert "IMAGE: ghcr.io/apoapsis138/armarius" in workflow
    # The tags come from tools/image_tags.py, fed only the release tags on
    # main (one whose run failed off main never holds latest back).
    assert (
        "git tag --merged origin/main -l 'v*' | "
        'python3 tools/image_tags.py "$VERSION" "$IMAGE"' in workflow
    )
    assert "tags: ${{ env.IMAGE_TAGS }}" in workflow
    # One run at a time, never cancelled, so a later release's run sees the
    # earlier one's tag and the last to push is the newest.
    assert re.search(
        r"^concurrency:\n  group: image\n  cancel-in-progress: false$",
        workflow,
        re.MULTILINE,
    )
    # Signed keylessly, by the digest that was pushed, not a tag that moves.
    assert "id-token: write" in workflow
    assert "sigstore/cosign-installer@" in workflow
    assert 'cosign sign --yes "$IMAGE@${{ steps.push.outputs.digest }}"' in workflow
    for action in re.findall(r"uses: (\S+)", workflow):
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action), action


def test_both_services_name_latest_in_the_compose_file() -> None:
    """Written out, not taken from .env: a UGREEN NAS's Docker app checks
    a project's image for updates only when its tag is in the compose
    file itself (checked on a DXP2800, UGOS Pro, 2026-12)."""
    compose = _text(DEPLOY / "compose.yaml")
    images = re.findall(r"^\s+image: (ghcr\.io/\S+)$", compose, re.MULTILINE)
    assert images == ["ghcr.io/apoapsis138/armarius:latest"] * 2
    assert "ARMARIUS_VERSION" not in compose
    assert "ARMARIUS_VERSION" not in _text(DEPLOY / "example.env")


def test_help_holds_a_version_in_the_compose_file() -> None:
    guide = " ".join(_text(HELP_DIR / "guides-4.md").split())
    hold = guide.split("**Holding it on one version.**", 1)[1].split("**", 1)[0]
    assert "both `image:` lines" in hold
    assert "`:5`" in hold and "`:5.4.0`" in hold
    assert "ARMARIUS_VERSION" not in guide


def test_help_checks_a_signature_against_the_workflow_that_signs() -> None:
    """The identity `cosign verify` asks for is the image workflow's own
    file, from a release tag, and help never tells a host to pin a number
    as the only way."""
    guide = _text(HELP_DIR / "guides-4.md")
    verify = re.search(r"cosign verify .+", guide)
    assert verify is not None
    command = verify.group(0)
    assert "ghcr.io/apoapsis138/armarius:" in command
    assert (
        "--certificate-oidc-issuer https://token.actions.githubusercontent.com"
        in command
    )
    identity = re.search(r"--certificate-identity-regexp '([^']+)'", command)
    assert identity is not None
    signer = "https://github.com/apoapsis138/armarius/.github/workflows/image.yml@refs/tags/v5.4.0"
    assert re.match(identity.group(1), signer)
    assert not re.match(identity.group(1), signer.replace("image.yml", "other.yml"))
    assert not re.match(identity.group(1), signer.replace("refs/tags", "refs/heads"))
    assert (ROOT / ".github" / "workflows" / "image.yml").exists()
    assert 'never "latest"' not in guide
    assert "It never shows" not in guide  # the Docker app's Updatable


def test_a_pinned_host_is_told_to_take_the_new_compose_file() -> None:
    """A server set up before names its version through .env, which the
    Docker app can't follow, so the one-off change is the compose file."""
    guide = " ".join(_text(HELP_DIR / "guides-4.md").split())
    pinned = guide.split("**A server set up with a version.**", 1)[1].split("###", 1)[0]
    assert "`compose.yaml`" in pinned and "Compose configuration" in pinned
    changelog = _text(ROOT / "CHANGELOG.md")
    entry = changelog.split("**Self-hosted updates in one click.**", 1)[1]
    entry = entry.split("\n", 1)[0]
    assert "`compose.yaml`" in entry
    assert "ARMARIUS_VERSION" not in entry


def test_no_deploy_file_still_says_never_latest() -> None:
    for path in (
        DEPLOY / "compose.yaml",
        DEPLOY / "example.env",
        ROOT / ".github" / "workflows" / "image.yml",
    ):
        text = " ".join(_text(path).split())
        assert "never latest" not in text.replace('"', ""), path.name
        assert "ADR 0022" not in text, path.name  # 0022 is the key file only


def _image_tags_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "image_tags", ROOT / "tools" / "image_tags.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("version", "released", "expected"),
    [
        # The newest release moves every floating tag.
        ("5.4.0", ["v4.16.0", "v5.3.0", "v5.4.0"], ["5.4.0", "5.4", "5", "latest"]),
        # A patch on an older line moves only its own minor.
        ("5.3.2", ["v5.3.1", "v5.3.2", "v5.4.0"], ["5.3.2", "5.3"]),
        # A patch on an older major moves that major, never latest.
        ("4.16.1", ["v4.16.0", "v4.16.1", "v5.0.0"], ["4.16.1", "4.16", "4"]),
        # Numbers, not text: 5.10 is newer than 5.9.
        ("5.10.0", ["v5.9.3", "v5.10.0"], ["5.10.0", "5.10", "5", "latest"]),
        # Only plain vX.Y.Z tags are releases.
        ("5.4.0", ["v5.4.0", "v6.0.0-rc1", "nightly"], ["5.4.0", "5.4", "5", "latest"]),
        # A pre-release is published under its own version only.
        ("6.0.0rc1", ["v5.4.0", "v6.0.0rc1"], ["6.0.0rc1"]),
    ],
)
def test_a_floating_tag_moves_only_to_the_newest_of_its_line(
    version: str, released: list[str], expected: list[str]
) -> None:
    assert _image_tags_tool().image_tags(version, released) == expected


def test_help_never_names_a_bare_image_tag() -> None:
    """A command in help runs the image the compose file pulled: a bare
    `armarius:TAG` exists on no host, so Docker would go looking on Docker
    Hub instead."""
    # The lookbehind lets `ghcr.io/apoapsis138/armarius:TAG` through.
    bare = re.compile(r"(?<![\w./-])armarius:[\w.${}-]+")
    for page in sorted(HELP_DIR.glob("*.md")):
        assert bare.findall(_text(page)) == [], page.name


def test_testing_as_the_apps_user_tries_the_folder_given() -> None:
    """The troubleshooting command runs through the compose file, and takes
    the folder to try in KEYS_DIR: compose's own `/keys` mount wins over a
    `-v` given to `docker compose run`."""
    guide = " ".join(_text(HELP_DIR / "guides-4.md").split())
    testing = guide.split("**Testing as the app's user.**", 1)[1].split(" - **", 1)[0]
    assert (
        "sudo KEYS_DIR=PATH docker compose run --rm --entrypoint sh armarius" in testing
    )


def test_the_listener_takes_its_saga_from_the_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []

    def build(saga_id: str, tunnel: str) -> tuple[object, object]:
        seen.append(saga_id)
        raise SystemExit(0)

    monkeypatch.setattr(serve, "build", build)
    monkeypatch.setenv(SAGA_VARIABLE, "dammerstein")
    with pytest.raises(SystemExit):
        serve.main([])
    assert seen == ["dammerstein"]
    monkeypatch.delenv(SAGA_VARIABLE)
    with pytest.raises(SystemExit) as refused:
        serve.main([])  # no saga named anywhere: argparse refuses
    assert refused.value.code == 2
