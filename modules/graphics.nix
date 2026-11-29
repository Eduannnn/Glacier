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
        package = lib.mkIf (driver == "nvidia-open") (config.boot.kernelPackages.nvidiaPackages.mkDriver {
          version = "620.73.04";
          sha256_64bit = "sha256-tfLi1dqENbMlOTBAFbib9+si/grsjNaQW3puip+bjxs=";
          # NVIDIA open-gpu-kernel-modules PR #1542.
          patchesOpen = [ ./nvidia-dma-mapping.patch ];
          openSha256 = "sha256-+GPU2bXC/QWZTt0eH3dTvI0bMAta1GCdU2WFI4E4LWE=";
          settingsSha256 = "sha256-Wrv0F7Eo9X/0Xv5DclI9aIe3FcRtbu9okQJuWBjL8es=";
          persistencedSha256 = "sha256-QOndl1q7veD5aB6AfEe0/K2QHR8+ftLsei/aQrUCN3Q=";
        });
        modesetting.enable = true;
        nvidiaSettings = false;
      };
    })
  ];
}
