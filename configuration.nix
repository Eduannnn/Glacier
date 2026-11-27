{ lib, ... }:
{
  imports = [
    ./hardware-configuration.nix
    ./modules/user-settings.nix
    ./modules/graphics.nix
    ./modules/gaming.nix
    ./modules/desktop.nix
    ./modules/networking.nix
    ./modules/audio.nix
    ./modules/updates.nix
  ];

  system.stateVersion = "26.05";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nixpkgs.config.allowUnfreePredicate = pkg:
    builtins.elem (lib.getName pkg) [
      "steam" "steam-unwrapped" "steam-original" "steam-runtime"
      "nvidia-x11" "nvidia-kernel-modules" "nvidia-settings" "nvidia-persistenced"
    ];
  boot.loader.systemd-boot = {
    enable = true;
    configurationLimit = 12;
  };
  boot.loader.timeout = 5;
  boot.loader.efi.canTouchEfiVariables = true;
  hardware.enableRedistributableFirmware = true;
  security.polkit.enable = true;
}
