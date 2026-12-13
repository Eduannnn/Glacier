{ config, lib, pkgs, ... }:
let
  state = "/var/lib/decky-loader";
  steamState = "${state}/steam-user";
  user = config.systemPreferences.installation.username;
  prepareState = pkgs.writeShellApplication {
    name = "glacier-decky-prepare-state";
    runtimeInputs = with pkgs; [ coreutils findutils ];
    text = ''
      set -- ${lib.escapeShellArgs [ state steamState user ]}
    '' + builtins.readFile ./decky-migrate.sh;
  };
  version = "3.3.1";
  loader = pkgs.stdenvNoCC.mkDerivation {
    pname = "decky-loader";
    inherit version;
    src = pkgs.fetchurl {
      url = "https://github.com/SteamDeckHomebrew/decky-loader/releases/download/v${version}/PluginLoader";
      hash = "sha256-e7c7BQLEnnGU80+c5N22d3dk6Sd9el5UZl9mRg1QwxU=";
    };
    dontUnpack = true;
    nativeBuildInputs = [ pkgs.autoPatchelfHook ];
    buildInputs = [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
    installPhase = ''
      install -Dm755 "$src" "$out/bin/PluginLoader"
      printf '%s\n' 'v${version}' > "$out/bin/.loader.version"
    '';
    meta = {
      homepage = "https://github.com/SteamDeckHomebrew/decky-loader";
      license = lib.licenses.gpl2Only;
      platforms = [ "x86_64-linux" ];
    };
  };
in lib.mkIf config.systemPreferences.resolved.decky {
  # Keep the previous service account and state available for system rollback.
  users.users.glacier-decky = {
    isSystemUser = true;
    group = "glacier-decky";
    home = "${state}/homebrew";
  };
  users.groups.glacier-decky = { };
  systemd.tmpfiles.rules = [
    "d ${state} 0755 root root -"
    "d ${state}/homebrew 0750 glacier-decky glacier-decky -"
  ];

  systemd.services.decky-loader = {
    description = "Decky Loader";
    wantedBy = [ "multi-user.target" ];
    after = [ "network.target" "systemd-tmpfiles-setup.service" ];
    path = with pkgs; [ coreutils psmisc python3 systemd ];
    environment = {
      PRIVILEGED_PATH = steamState;
      UNPRIVILEGED_PATH = "${steamState}/homebrew";
      UNPRIVILEGED_USER = user;
      SERVER_HOST = "127.0.0.1";
      KEEP_SYSTEMD_SERVICE = "1";
      USE_CEF_CLOSE_WORKAROUND = "0";
      LINUX_SERVICE_MANAGER = "systemd";
    };
    serviceConfig = {
      ExecStartPre = lib.getExe prepareState;
      ExecStart = "${loader}/bin/PluginLoader";
      WorkingDirectory = "${loader}/bin";
      Restart = "on-failure";
      RestartSec = 5;
      # The bundled supervisor forwards SIGTERM. Signalling every process at
      # once interrupts its asynchronous plugin cleanup with a second signal.
      ExecStop = pkgs.writeShellScript "glacier-stop-decky" ''
        if [ -n "''${MAINPID:-}" ]; then
          kill -TERM "$MAINPID" || exit 0
          exec ${pkgs.coreutils}/bin/tail --pid="$MAINPID" -s 0.1 -f /dev/null
        fi
      '';
      TimeoutStopSec = 15;
    };
  };
}
