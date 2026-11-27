{ config, lib, ... }:
let
  cfg = config.systemPreferences;
  driver = if cfg.resolved.graphicsDriver == "auto" then cfg.detectedGraphics else cfg.resolved.graphicsDriver;
in {
  config = lib.mkMerge [
    {
      hardware.graphics = {
        enable = lib.mkDefault true;
        enable32Bit = lib.mkDefault true;
      };
    }
    (lib.mkIf (driver != "mesa") {
      services.xserver.videoDrivers = [ "nvidia" ];
      hardware.nvidia = {
        open = driver == "nvidia-open";
        branch = if driver == "nvidia-proprietary" then "legacy_580" else "stable";
        modesetting.enable = true;
        nvidiaSettings = false;
      };
    })
  ];
}
