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
    ./modules/decky.nix
  ] ++ lib.optional (builtins.pathExists ./site/default.nix) ./site/default.nix;

  system.stateVersion = "26.05";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nixpkgs.config.allowUnfreePredicate = pkg:
    builtins.elem (lib.getName pkg) [
      "steam" "steam-unwrapped" "steam-original" "steam-runtime"
      "nvidia-x11" "nvidia-kernel-modules" "nvidia-settings" "nvidia-persistenced"
    ];
  boot.loader.systemd-boot = {
    enable = true;
    # Leave room for a pending boot before the settings service prunes to ten.
    configurationLimit = 11;
  };
  boot.loader.timeout = 5;
  boot.loader.efi.canTouchEfiVariables = true;
  hardware.enableRedistributableFirmware = true;
  security.polkit.enable = true;
}
