# Build on x86_64 Linux with a Glacier source tree containing candidate-settings.json
# for the mode under test.
{ source }:
let
  glacier = builtins.getFlake ("path:" + toString source);
  system = glacier.nixosConfigurations.installed.extendModules {
    modules = [
      ({ config, lib, modulesPath, pkgs, ... }:
        let
          expected = config.systemPreferences.resolved.selinuxMode;
          kernelMode = { permissive = "0"; enforcing = "1"; };
          displayMode = { disabled = "Disabled"; permissive = "Permissive"; enforcing = "Enforcing"; };
        in {
          imports = [ "${modulesPath}/virtualisation/qemu-vm.nix" ];
          virtualisation = {
            useBootLoader = true;
            useEFIBoot = true;
            mountHostNixStore = false;
            sharedDirectories = lib.mkForce { };
            cores = 3;
            memorySize = 3072;
            diskSize = 65536;
            graphics = false;
          };
          systemPreferences.detectedGraphics = lib.mkForce "mesa";
          boot.initrd.availableKernelModules = [ "virtio_pci" "virtio_blk" ];
          boot.kernelParams = [ "console=ttyS0" ];
          systemd.services.glacier-selinux-vm-check = {
            wantedBy = [ "graphical.target" ];
            requires = [ "glacier-boot-recovery.service" "nixos-user-settings.service" "dbus.service" "systemd-logind.service" ];
            after = [ "glacier-boot-recovery.service" "nixos-user-settings.service" "dbus.service" "systemd-logind.service" ];
            serviceConfig = {
              Type = "oneshot";
              StandardOutput = "journal+console";
              StandardError = "journal+console";
            };
            script = ''
              set -eu
              test -d /sys/firmware/efi/efivars
              ${if expected != "disabled" then ''
                test "$(cat /sys/fs/selinux/enforce)" = ${kernelMode.${expected}}
                test "$(head -c 1 /sys/fs/selinux/policy | wc -c)" = 1
                # The Flatpak helper is outside SENix's early systemd and kernel
                # module relabel paths and needs its policy-specific store label.
                helperContext=$(
                  ${lib.getExe' pkgs.attr "getfattr"} --only-values -n security.selinux \
                    ${pkgs.flatpak}/libexec/flatpak-system-helper | tr -d '\000'
                )
                test "$helperContext" = system_u:object_r:flatpak_helper_exec_t:s0
                attributes=$(${lib.getExe' pkgs.e2fsprogs "lsattr"} -d -- /var/empty)
                case "''${attributes%% *}" in
                  *i*) ;;
                  *)
                    echo "/var/empty lost its immutable flag" >&2
                    exit 1
                    ;;
                esac
              '' else ''
                test ! -e /sys/fs/selinux/enforce
              ''}
              /run/current-system/sw/bin/glss status | grep -Fx 'SELinux: ${displayMode.${expected}}'
              test -x /run/current-system/sw/bin/system-preferences
              echo GLACIER_FULL_SELINUX_VM_PASS ${expected}
            '';
          };
        })
    ];
  };
in system.config.system.build.vm
