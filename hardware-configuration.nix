{ lib, pkgs, ... }:
let
  installation = if builtins.pathExists ./installation.json
    then builtins.fromJSON (builtins.readFile ./installation.json)
    else {
      username = "player";
      root = "/dev/disk/by-label/NIXOS";
      esp = "/dev/disk/by-label/EFI";
      graphics = "mesa";
      locale = "en_US.UTF-8";
      keyboard = "us";
      timezone = "Etc/UTC";
      hostname = "nixos";
      autoLogin = true;
    };
in {
  options.systemPreferences.installation = lib.mkOption {
    type = lib.types.attrs;
    readOnly = true;
  };

  config = {
    systemPreferences.installation = installation;
    systemPreferences.detectedGraphics = lib.mkDefault installation.graphics;
    boot.initrd.availableKernelModules = [
      "ahci" "sd_mod" "nvme" "xhci_pci" "usb_storage" "uas"
      "virtio_blk" "virtio_scsi" "vmd" "mmc_block"
    ];
    fileSystems."/" = { device = installation.root; fsType = "ext4"; };
    fileSystems."/boot" = {
      device = installation.esp;
      fsType = "vfat";
      options = [ "fmask=0077" "dmask=0077" ];
    };
    system.activationScripts.installationPassword = {
      deps = [ "users" ];
      text = ''
        if [ -f /var/lib/installation/password ]; then
          hash=$(cat /var/lib/installation/password)
          if printf '%s:%s\n' ${lib.escapeShellArg installation.username} "$hash" |
              ${pkgs.shadow}/bin/chpasswd -e; then
            rm -f /var/lib/installation/password
          fi
        fi
      '';
    };
    users.users.${installation.username} = {
      isNormalUser = true;
      extraGroups = [ "wheel" "networkmanager" ];
    };
  };
}
