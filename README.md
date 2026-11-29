# Glacier

An x86-64 UEFI installer and NixOS 26.05 system that starts Valve's Steam Gamepad UI in a standalone Gamescope session. KDE Plasma provides Desktop Mode. Glacier Settings prepares native NixOS system generations, and the Linux account password authorises privileged changes.

- [Build and verify the ISO](docs/build.md)
- [Install and use the system](docs/install.md)
- [Recover a previous system or reset preferences](docs/recovery.md)
- [Upstream integrations and known limitations](docs/integrations.md)
- [Verification results](docs/verification.md)

The installer bundles the base Mesa and NVIDIA open-driver system closures. First Steam sign-in, Steam client updates, additional Flatpaks and some installation configurations need internet access. The update interface uses a maintainer-staged lock or a configured signed release channel.

## Release versions

Glacier uses [Semantic Versioning](https://semver.org/). Git tags have a leading
`v`. Glacier Settings and `glss status` display the release version.

| Change | Version rule |
| --- | --- |
| Bug fix, security fix, or packaging correction | Increment PATCH, for example `0.1.0 → 0.1.1`. |
| Backward-compatible feature | Increment MINOR and reset PATCH, for example `0.1.1 → 0.2.0`. |
| Breaking compatibility change | Before 1.0, increment MINOR and document the break. From 1.0 onward, increment MAJOR and reset MINOR and PATCH. |
| Beta build | Append `-beta.N` to the target release. Increment N for each signed Beta and start at 1 when the target version changes. |
| Stable release | Publish the approved, tested source under the target version without the Beta suffix. For example, `0.1.0-beta.14 → 0.1.0`. |

Keep each published tag immutable. The signed OTA sequence orders updates independently
of the version label. A Stable release needs a newer signed source sequence than the
Beta it replaces. NixOS generation numbers identify local boot entries for rollback.
Several generations can run the same Glacier release.

## Repository layout

| Location | Purpose |
| --- | --- |
| `flake.nix` and `flake.lock` | Pin nixpkgs and define the installed systems and ISO. |
| `configuration.nix`, `hardware-configuration.nix` and `modules/` | Define the operating system and translate supported preferences into NixOS options. |
| `schema/` | JSON schema and shared validation and migration logic. |
| `installer/` | NixOS live media configuration and an installer built around `nixos-install`. |
| `apps/` | Ordinary-user Qt application, Polkit-gated local service and boot transaction manager. |
| `tests/` | Settings and generation transaction tests. |

The installed configuration lives in `/etc/nixos`. The root-owned settings directory is `/var/lib/user-settings/`. Main Linux account, disk UUIDs and installer selections are stored in `/etc/nixos/installation.json`. A candidate build uses a private copy of the flake with a validated JSON snapshot. The NixOS generation embeds that snapshot and the release lock in its immutable store output.
