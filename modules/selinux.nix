{ config, lib, pkgs, ... }:
let
  # Keep the release's 26.05 nixpkgs lock format compatible with older OTA clients.
  senix = builtins.getFlake (
    "github:Naxdy/SENix/1f046a451e5fa3e2fb963dc1ad97c7954c25f4a8"
    + "?narHash=sha256-VOBdueyyD5CkutzgSjhlLTSKK06LGX8H1tcyU8Az1kQ%3D"
  );
in {
  imports = [ senix.nixosModules.senix ];

  nixpkgs.overlays = lib.mkMerge [
    # The 26.05 PAM and OpenSSH recipes predate their SELinux build flags. Use the pinned
    # upstream recipes with Glacier's package set rather than changing the OS pin.
    (lib.mkBefore [
      (final: _: {
        openssh = (final.callPackage "${senix.inputs.nixpkgs}/pkgs/tools/networking/openssh" { }).openssh;
        linux-pam = final.callPackage "${senix.inputs.nixpkgs}/pkgs/by-name/li/linux-pam/package.nix" { };
        restorecond = senix.inputs.nixpkgs.legacyPackages.${final.stdenv.hostPlatform.system}.restorecond;
      })
    ])

    (lib.mkAfter [
      (final: prev:
        let
          policy = final.selinux-refpolicy.overrideAttrs (old: {
            src = config.security.selinux.refpolicy.src;
            buildPhase = "true";
            installTargets = "install-headers";
            postPatch = "patchShebangs support";
            makeFlags = old.makeFlags ++ [
              "SHELL=${final.bash}/bin/bash"
              "NAME=targeted"
              "TYPE=mcs"
            ];
          });
        in {
          flatpak = prev.flatpak.overrideAttrs (old: {
            nativeBuildInputs = old.nativeBuildInputs ++ [
              final.gnum4
              final.checkpolicy
              final.semodule-utils
            ];
            postPatch = (old.postPatch or "") + ''
              policyMakefile=(${policy}/share/selinux/*/include/Makefile)
              test "${"$"}{#policyMakefile[@]}" -eq 1
              test -f "$policyMakefile"
              cp ${./flatpak-selinux.te} selinux/flatpak.te
              substituteInPlace meson.build selinux/build-selinux.sh \
                --replace-fail /usr/share/selinux/devel/Makefile "$policyMakefile"
            '';
            preBuild = (old.preBuild or "") + ''
              export MAKEFLAGS="${"$"}{MAKEFLAGS-} HEADERDIR=$(dirname ${policy}/share/selinux/*/include/Makefile) CHECKMODULE=${final.checkpolicy}/bin/checkmodule SEMOD_PKG=${final.semodule-utils}/bin/semodule_package"
            '';
          });
        })
    ])
  ];

  security.selinux = {
    enable = true;
    mode = if config.systemPreferences.resolved.selinuxMode == "enforcing"
      then "enforcing" else "permissive";
    modules.glacier_enforcing_startup = {
      interface.summary = "Label NixOS D-Bus snippets and permit confined startup operations.";
      typeEnforcement = ''
        policy_module(glacier_enforcing_startup, 1.0.0)

        gen_require(`
          type systemd_tmpfiles_t, usr_t, plymouthd_runtime_t;
          type xdm_t, chkpwd_t;
          class lnk_file { read create };
          class process2 nosuid_transition;
        ')

        # NixOS tmpfiles follows the generation's sw symlink and generates
        # Plymouth's runtime links.
        allow systemd_tmpfiles_t usr_t:lnk_file read;
        allow systemd_tmpfiles_t plymouthd_runtime_t:lnk_file create;

        # The password helper's existing domain transition must work from the
        # nosuid MetaFS store. This does not grant setuid execution.
        allow xdm_t chkpwd_t:process2 nosuid_transition;
      '';
      fileContext.rules = {
        # D-Bus watches package configuration directories. The generic store
        # rule would otherwise label package etc subtrees etc_t.
        "/nix/store/[^/]+/(etc|share)/dbus-1/system\\.d(/.*)?" =
          "gen_context(system_u:object_r:dbusd_etc_t,s0)";
      };
    };

    modules.flatpak = {
      interface.summary = "Flatpak system helper and user installation file types.";
      typeEnforcement = builtins.readFile ./flatpak-selinux.te;
      fileContext = {
        storePaths.flatpak = [ pkgs.flatpak ];
        rules = {
          "@flatpak@/libexec/flatpak-system-helper" = "-- gen_context(system_u:object_r:flatpak_helper_exec_t,s0)";
          "HOME_DIR/\\.local/share/flatpak(/.*)?" = "gen_context(system_u:object_r:flatpak_home_t,s0)";
        };
      };
    };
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
    path = [ pkgs.e2fsprogs ];
    script = lib.mkBefore ''
      # NixOS marks this directory immutable, which also blocks security xattrs.
      # Preserve the flag after SENix relabels the root, including on failure.
      emptyDir=/sysroot/var/empty
      if [ -d "$emptyDir" ] && [ ! -L "$emptyDir" ] &&
        attributes=$(lsattr -d -- "$emptyDir" 2>/dev/null); then
        case "''${attributes%% *}" in
          *i*)
            chattr -i -- "$emptyDir"
            trap 'status=$?; chattr +i -- "$emptyDir" || exit 1; exit "$status"' EXIT
            ;;
        esac
      fi
    '';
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
