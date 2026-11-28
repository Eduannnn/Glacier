{ config, lib, ... }:
{
  services.openssh = {
    enable = if config.systemPreferences.requested ? ssh
      then lib.mkOverride 90 config.systemPreferences.resolved.ssh
      else lib.mkDefault false;
    settings = {
      PermitRootLogin = lib.mkDefault "no";
      PasswordAuthentication = lib.mkDefault false;
    };
  };
  networking.networkmanager.enable = lib.mkDefault true;
  networking.firewall.enable = lib.mkDefault true;
}
