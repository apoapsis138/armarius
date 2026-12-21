---
status: superseded
---

# A headless host keeps its key in a file on its own volume

Status: Superseded by [ADR 0048](0048-remote-seats-are-hosted-in-the-storyguides-app-through-one-writer.md):
there is no headless host, and the host's key stays in the keychain.

This amends the keychain-only rule of `remote/identity.py` (and ADR 0009) for a host with no keychain, such as a container on a NAS or a small server. With `ARMARIUS_KEYSTORE=file`, and only then, the host's private key is kept in a file through the existing `KeyStore` protocol: mode 0600, owned by the app's non-root user, on a `/keys` volume apart from the saga's data, meant to sit in an encrypted shared folder on the NAS. Without that setting the keychain-only rule stands unchanged, and a desktop never uses a file.

The Cloudflare tunnel token is as sensitive as the key: whoever holds it can stand in for the host's address. Both are kept and backed up the same way, apart from the saga's backups.

**Note, 2026-11-15:** an encrypted shared folder proved not always usable. UGOS Pro's (`fuse.uggocryptfs`, checked on 1.21) answer the app's user (uid 10001, unknown to the NAS) with "Input/output error" and report every mode as 777, so the key store refuses them. The rule is now: a private folder of its own, outside the data folder, owned by the app's user, mode 0700, with NAS access lists stripped (required, and checked by the app); encrypted where the box can, by a disk or volume, or by a NAS's encrypted shared folder the app's user can use; otherwise a plain private folder, which does not protect the key from someone who steals the drives. See [Threat model: A headless host](../threat-model-headless-host.md), section 6.

**Note, 2026-12-10:** "as sensitive as the key" overstated the tunnel token. Whoever holds the token can serve the saga's address, but players' pins refuse any host without the key, so a stolen token gives denial of service and metadata, never the saga (the threat model rates it Low; the key is its first asset). The advice on keeping them stands: both are backed up apart from the saga's backups, encrypted, or not at all.

## Considered options

- **Docker secrets:** mounted read-only, so rotating the key would need a write the container cannot make.
- **A passphrase-wrapped key opened with `admin unlock`:** stronger at rest, but the host could not restart on its own after a power cut. Deferred.

## Consequences

- Rotation runbook: `admin rotate-key`, issue a new tunnel token, and re-invite every seat, since their pins name the old key.
- A headless host has a threat model of its own, [Threat model: A headless host](../threat-model-headless-host.md): the NAS's admins and root, a compromised listener, theft of the disk, and backups kept separate and encrypted. The Remote seats threat model points to it.
