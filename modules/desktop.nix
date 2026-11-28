{ config, lib, pkgs, ... }:
{
  services.desktopManager.plasma6 = {
    enable = true;
    enableQt5Integration = false;
  };
  services.flatpak.enable = true;
  programs.kde-pim.enable = false;
  environment.plasma6.excludePackages = with pkgs.kdePackages; [
    elisa
    kate
    khelpcenter
    plasma-workspace-wallpapers
  ];
  environment.systemPackages = (with pkgs; [
    firefox
    kdePackages.dolphin
    kdePackages.konsole
    kdePackages.systemsettings
  ]) ++ lib.optional config.systemPreferences.resolved.lutris pkgs.lutris
     ++ lib.optional config.systemPreferences.resolved.vlc pkgs.vlc;
}
