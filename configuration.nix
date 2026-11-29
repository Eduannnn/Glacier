{ lib, pkgs, ... }:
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
  boot.loader.timeout = 0;
  boot.plymouth = {
    enable = true;
    theme = "spinner";
    logo = pkgs.runCommand "glacier-plymouth-logo.png" {
      nativeBuildInputs = [ pkgs.librsvg ];
    } ''
      rsvg-convert --keep-aspect-ratio --width 128 --height 128 ${./modules/glacier-icon.svg} -o "$out"
    '';
  };
  boot.kernelParams = [ "quiet" "systemd.show_status=auto" "rd.systemd.show_status=auto" ];
  boot.initrd.verbose = false;
  boot.loader.efi.canTouchEfiVariables = true;
  hardware.enableRedistributableFirmware = true;
  security.polkit.enable = true;
}
