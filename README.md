# Glacier

An x86-64 UEFI installer and NixOS 26.05 system that starts Valve's Steam Gamepad UI in a standalone Gamescope session. KDE Plasma provides Desktop Mode. System Preferences prepares native NixOS system generations, and the Linux account password authorises privileged changes.

- [Build and verify the ISO](docs/build.md)
- [Install and use the system](docs/install.md)
- [Recover a previous system or reset preferences](docs/recovery.md)
- [Upstream integrations and known limitations](docs/integrations.md)
- [Verification results](docs/verification.md)

The installer bundles the base Mesa and NVIDIA open-driver system closures. First Steam sign-in, Steam client updates, additional Flatpaks and some installation configurations need internet access. The update interface uses a maintainer-staged lock or a configured signed release channel.

## Release versions

Glacier's signed OTA releases use [Semantic Versioning](https://semver.org/), starting with
`0.1.0-beta.1` on Glacier Beta. System Preferences and `glss status` show the Glacier
release version. NixOS generation numbers identify boot entries for recovery. Changing
a preference can create another generation of the same Glacier release.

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
