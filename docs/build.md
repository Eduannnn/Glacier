# Build and verify the ISO

Use x86-64 Linux with Nix, flakes enabled and 40 GiB of free storage. A native PC or SSH Linux builder is the fastest choice. A standard GitHub-hosted x64 runner can perform evaluation and unit tests. Its advertised 14 GB SSD makes a native self-hosted runner the practical choice for the full ISO job. The workflow builds only when invoked. [GitHub-hosted runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) · [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage)

On Apple Silicon, use an existing native x86-64 Linux machine over SSH when you have access to one. A local UTM guest configured to **Emulate** x86-64 Linux can build the image without a remote service. Give it approximately 8 GiB of RAM and at least 40 GiB of virtual disk capacity. Use this guest as the build host and save the final ISO back to the Mac. An ARM Linux guest can evaluate x86-64 configurations with Nix. Building x86-64 Linux derivations there also requires a compatible Linux user-mode emulation setup or an x86-64 remote builder. macOS Nix can dispatch a Linux build to a remote builder with the correct system and features. [Nix distributed builds](https://nix.dev/manual/nix/latest/advanced-topics/distributed-builds.html) · [UTM emulation settings](https://docs.getutm.app/settings-qemu/system/)

Run the checks and build from a clone of this repository on the Linux builder.

```sh
export NIX_CONFIG='experimental-features = nix-command flakes'
python3 -m unittest discover -s tests -v

for config in installed nvidia legacy; do
  nix eval --raw ".#nixosConfigurations.$config.config.system.build.toplevel.drvPath"
  printf '\n'
done
nix eval --raw .#packages.x86_64-linux.iso.drvPath
nix build --out-link result-iso .#packages.x86_64-linux.iso
(cd result-iso/iso && ls -lh *.iso)
```

Copy the ISO to the delivery directory before writing its SHA-256 file. Run both commands from that directory.

```sh
sha256sum nixos-*.iso > SHA256SUMS
sha256sum -c SHA256SUMS
```

On macOS, use `shasum -a 256 -c SHA256SUMS`. Nix uses its official cache by default. Valve's Steam bootstrap and some NVIDIA driver inputs can require downloads from their upstream publishers. Keep `flake.lock` committed. For a release update, test the new lock with the full system build, ISO build and disposable UEFI installation before staging or signing it.

## Maintainer release channel

For a local deployment, a maintainer can put a tested same-series lock at `/etc/nixos/releases/flake.lock`, owned by root. Once staged, **Glacier Settings → Updates and Recovery** offers it to the user. With automatic updates enabled, the scheduled task skips the update while Steam or Gamescope is running.

An optional signed HTTPS channel lets the user check for new tested locks from the app. Provision root-owned `/etc/nixos/releases/channel.json` with `{"baseUrl":"https://updates.glacieros.org/stable/"}` and put the release signing public key in PEM format at `/etc/nixos/releases/public.pem`. Keep the Ed25519 private key on your release-signing host. Generate the raw detached signature, then publish it alongside the exact tested `flake.lock` at that base URL.

```sh
openssl pkeyutl -sign -rawin -inkey /secure/release-private.pem \
  -in flake.lock -out flake.lock.sig
```

The backend verifies the signatures before saving a release. A signed manifest can also specify the SHA-256 and sequence of a `source.json` bundle containing Glacier's configuration, modules and apps. A newer source sequence can be installed with the same nixpkgs pin. Site-specific modules belong in `/etc/nixos/site/default.nix` and can import additional files in that directory. The updater carries the site directory and installation choices into each generation. The generation records its own Glacier source for future builds and rollback. Changing the NixOS series and distributing an ISO remain separate release work.

When the channel sends an immutable location for `flake.lock`, update checks automatically fetch the remaining artifacts from that release. The signed manifest must match the release digest in the location. Servers that provide only the original channel URLs still work.

The initial OTA lockfile request sends `X-Glacier-OTA: 2`. HTTP 204 means the channel is empty or withdrawn. HTTP 404 is reported as a missing endpoint. Servers continue returning HTTP 404 for empty channels to older clients.

In Steam Gaming Mode, **Settings → System → Check for Updates** uses the same signed channel as Glacier Settings. **Apply** prepares a system generation for the next restart. To switch between Glacier Stable and Glacier Pre-release in Steam, enable Developer Mode, then enable **Show Advanced Update Channels** in Steam’s Developer settings. These Steam actions are available to an active local administrator account. For a private HTTPS server, configure its CA certificate through `security.pki.certificateFiles` on each client.

To track the newest stable kernel offered by the pinned nixpkgs revision, set `boot.kernelPackages = pkgs.linuxPackages_latest;` in the machine's NixOS configuration. When an approved OTA release advances the pin, the candidate generation uses the kernel and matching driver packages from the new pin. Test graphics and suspend before promoting a release for this configuration.

Glacier Settings → Apps and services includes **Update Nix packages independently**. It is off by default. Enable it, apply settings, and boot the staged settings generation before running `glss update`. When the selected signed channel offers no system update, GLSS checks the upstream `NixOS/nixpkgs` NixOS 26.05 branch. It stages a newer pin as a Glacier generation and keeps the previous generation available for rollback. This can change the kernel and graphics driver. A newer signed Glacier source release takes precedence and can restore its tested package pin.
