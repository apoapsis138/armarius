# Security

## Reporting a problem

Please report a security problem privately, through GitHub: on this
repository's **Security** tab, choose **Report a vulnerability**. Don't
open a public issue for it.

Say what you found, which version it affects (on the desktop app,
the title page and Help's About page; on a headless host, the image's
`org.opencontainers.image.version` label), and how to reproduce it. You'll get an answer when the report has been
read; Armarius is a one-person project, so a fix may take a while, and
you'll be told what is planned.

## Supported versions

Only the latest release gets security fixes.

## What is worth reporting

Most of Armarius runs on your own computer and reads your own files. The
parts that face other people are the ones that matter most:

- **Remote seats**: players and storyguides joining a saga from their own
  copy of Armarius over the internet (on a headless host, the storyguide
  too plays through one). Its threat model is
  [docs/threat-model-remote-seats.md](docs/threat-model-remote-seats.md).
- **Files coming in**: saga files, exports, content packs, supplements
  and Mystery Cult files from someone else, which are shape-checked as
  they load, and a saga is checked again before it is saved. Every record
  and wire id in them must be a plain name (lowercase letters, digits, `_`
  and `-`), and homebrew pack catalog ids carry their pack's name as a
  prefix (`<pack>:<name>`), so none can name a file outside its folder.
  They are read within size and depth limits (50 MB for a file or pack,
  unpacked or not; 10 MB per pack JSON file; for a picture, 5 MB for a
  portrait, 10 MB for a Handout's picture and 25 MB for a map). The
  homebrew pack loader's threat model is
  [docs/threat-model-homebrew-packs.md](docs/threat-model-homebrew-packs.md).
- **The App update check**: the desktop app asks GitHub's API,
  read-only, for the latest Release (at most once a day, or on Check now),
  sending only the app's version; the release notes it reads are shown as
  plain text. It downloads and installs nothing. `ARMARIUS_UPDATES=off`
  turns it off. A threat model will come with downloading and installing
  updates.
- **The headless host's image**: `ghcr.io/apoapsis138/armarius`,
  published by the image workflow from a release tag on `main`.
  Its `latest`, `X` and `X.Y` tags move to each newer release, and a host
  following one runs whatever it points at; each image is signed with
  cosign by that workflow (keyless, through GitHub's identity), and Help's
  "Checking an image is ours" has the command to check it. Nothing checks
  the signature for you, and the server itself never checks for updates.
  Its threat model is
  [docs/threat-model-headless-host.md](docs/threat-model-headless-host.md).

A problem that needs an attacker who already controls your computer or
your account is out of scope.
