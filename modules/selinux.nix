{ config, lib, pkgs, ... }:
let
  # Keep the release's 26.05 nixpkgs lock format compatible with older OTA clients.
  senix = builtins.getFlake (
    "github:Naxdy/SENix/1f046a451e5fa3e2fb963dc1ad97c7954c25f4a8"
    + "?narHash=sha256-VOBdueyyD5CkutzgSjhlLTSKK06LGX8H1tcyU8Az1kQ%3D"
  );
in {
  imports = [ senix.nixosModules.senix ];

  # The 26.05 PAM and OpenSSH recipes predate their SELinux build flags. Use the pinned
  # upstream recipes with Glacier's package set rather than changing the OS pin.
  nixpkgs.overlays = lib.mkBefore [
    (final: _: {
      openssh = (final.callPackage "${senix.inputs.nixpkgs}/pkgs/tools/networking/openssh" { }).openssh;
      linux-pam = final.callPackage "${senix.inputs.nixpkgs}/pkgs/by-name/li/linux-pam/package.nix" { };
      restorecond = senix.inputs.nixpkgs.legacyPackages.${final.stdenv.hostPlatform.system}.restorecond;
    })
  ];

  security.selinux = {
    enable = true;
    mode = "permissive";
  };

  # A failed policy load must prevent switch-root and leave the pending
  # generation unconfirmed. EFI has already consumed the candidate's one-shot
  # entry, and the previous generation remains the default during the trial.
  boot.initrd.systemd.services.selinux-init = {
    requiredBy = [ "initrd-switch-root.target" ];
    before = [ "initrd-switch-root.target" ];
    after = [ "selinux-metafs.service" ];
    requires = [ "selinux-metafs.service" ];
    onFailure = [ "glacier-selinux-trial-recovery.service" ];
    # Transient mounts and the early policy need time on an existing system
    # with a large home directory. Fail the trial if setup actually hangs.
    serviceConfig.TimeoutStartSec = "10min";
  };

  boot.initrd.systemd.services.glacier-selinux-trial-recovery = {
    unitConfig = {
      DefaultDependencies = false;
      ConditionPathExists = [
        "/sys/firmware/efi/efivars"
        "/sysroot/var/lib/user-settings/transaction.json"
      ];
    };
    path = [ pkgs.jq ];
    serviceConfig.Type = "oneshot";
    script = ''
      set -eu
      read -ra params < /proc/cmdline
      target=
      for param in "''${params[@]}"; do
        case "$param" in
          init=/nix/store/*/init)
            target="''${param#init=}"
            target="''${target%/init}"
            ;;
        esac
      done
      test -n "$target"
      if jq -e --arg target "$target" \
          '.trial == true and .phase == "scheduled" and .target == $target and .base != $target' \
          /sysroot/var/lib/user-settings/transaction.json >/dev/null; then
        exec ${config.boot.initrd.systemd.package}/bin/systemctl --no-block reboot
      fi
    '';
  };
}
