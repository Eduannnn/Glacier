{ config, lib, pkgs, ... }:
{
  systemd.services.glacier-performance-epp = lib.mkIf config.systemPreferences.resolved.performanceEpp {
    description = "Apply Glacier's opt-in Intel performance energy preference";
    wantedBy = [ "multi-user.target" ];
    wants = [ "power-profiles-daemon.service" ];
    after = [ "power-profiles-daemon.service" ];
    path = [ pkgs.coreutils pkgs.gnugrep pkgs.power-profiles-daemon ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      RuntimeDirectory = "glacier-performance-epp";
    };
    script = ''
      if [ "$(powerprofilesctl get)" != balanced ]; then
        exit 0
      fi
      for policy in /sys/devices/system/cpu/cpufreq/policy*; do
        epp="$policy/energy_performance_preference"
        if [ ! -w "$epp" ] || [ "$(cat "$policy/scaling_driver")" != intel_pstate ]; then
          continue
        fi
        if ! grep -qw performance "$policy/energy_performance_available_preferences"; then
          continue
        fi
        cat "$epp" > "$RUNTIME_DIRECTORY/$(basename "$policy")"
        printf '%s\n' performance > "$epp"
      done
    '';
    postStop = ''
      if [ "$(powerprofilesctl get 2>/dev/null)" != balanced ]; then
        exit 0
      fi
      for saved in "$RUNTIME_DIRECTORY"/policy*; do
        [ -f "$saved" ] || continue
        epp="/sys/devices/system/cpu/cpufreq/$(basename "$saved")/energy_performance_preference"
        if [ -w "$epp" ] && [ "$(cat "$epp")" = performance ]; then
          cat "$saved" > "$epp"
        fi
      done
    '';
  };
}
