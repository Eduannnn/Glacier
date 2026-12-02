{ config, lib, pkgs, ... }:
{
  config = lib.mkIf config.systemPreferences.resolved.performanceEpp {
    # Let Power Profiles Daemon apply the same Intel EPP policy at boot, on
    # profile and power-source changes, and after resume.
    services.power-profiles-daemon.package = pkgs.power-profiles-daemon.overrideAttrs (old: {
      postPatch = (old.postPatch or "") + ''
        substituteInPlace src/ppd-driver-intel-pstate.c \
          --replace-fail 'return battery ? "balance_power" : "balance_performance";' \
            'return g_strcmp0 (g_getenv ("GLACIER_INTEL_PERFORMANCE_EPP"), "1") == 0
              ? "performance" : battery ? "balance_power" : "balance_performance";'
      '';
    });
    systemd.services.power-profiles-daemon.environment.GLACIER_INTEL_PERFORMANCE_EPP = "1";
  };
}
