---
status: superseded
---

# A headless host follows the newest release

Status: Superseded by [ADR 0048](0048-remote-seats-are-hosted-in-the-storyguides-app-through-one-writer.md):
there is no headless host or server image.

A self-hosted saga's server was pinned to an exact version in `.env`, and compose refused to start without one. Updating meant reading the notes, editing `ARMARIUS_VERSION`, and running `docker compose pull` and `up -d` over SSH with `sudo`; a NAS's Docker app never offered the update, and a pinned server never learned of a security fix.

So the server follows the newest release by default, and updating it is one click in the NAS's Docker app:

- **Tags.** The image workflow publishes `X.Y.Z`, and moves `X.Y`, `X` and `latest` to a release only when it is the newest of that line (`tools/image_tags.py`), so a patch to an older line never moves a following host backwards. Once hosts follow `latest` and `X`, those tags keep meaning that.
- **Compose.** Both services' image is `:latest`, written in `compose.yaml` itself. A host holds a major by changing it to `:5` (with its patches), or pins one version with `:5.4.0`. The tag isn't taken from `.env` (`${ARMARIUS_VERSION:-latest}`), because a UGREEN NAS's Docker app checks a project for updates only when the tag is written in the file: tried on a DXP2800, a tag from `.env` never showed Updatable, and the same tag written out did within the hour, and its update pulled the newer image.
- **Never unattended.** The host moves only when its storyguide clicks Update or pulls. Nothing in the compose file holds the Docker socket, and the server still never asks GitHub (`ARMARIUS_UPDATES=off` in the image); the storyguide's desktop does the noticing.
- **Guards.** A GitHub tag ruleset limits `v*` tags to the maintainer, so only they start the workflow; the workflow signs each pushed digest with cosign's keyless signing (its own GitHub identity, no key to keep), and Help's "Checking an image is ours" gives the `cosign verify` command. The Docker app and `docker pull` don't check signatures, so the ruleset is the guard every host gets and the signature protects a host who checks. The threat model's section 12 has the rest.

A seat already refuses a host of another major and says which side should update, and the app tells each player on opening that a newer version is out, so following majors needs only each player's normal app update.

## Considered options

- **Keep the exact pin:** full control, but an evening's chore per update over SSH, and a server that never learns of a security fix. Still available by setting the version.
- **Follow minors only (`X` as the default):** no surprise major, but a major then needs the same SSH edit, and a major is the update that most needs every seat to move together. Holding a major stays one edit to the image lines.
- **Watchtower or a scheduled pull:** unattended, but it needs the Docker socket (root on the box) inside a container, and an update would land mid-session with nobody watching. A host may add one knowingly; the compose file doesn't.
