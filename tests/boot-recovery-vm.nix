# Run on x86-64 Linux: nix build --impure --expr 'import ./tests/boot-recovery-vm.nix { source = ./.; }'
{ source }:
let
  glacier = builtins.getFlake ("path:" + toString source);
  pkgs = glacier.inputs.nixpkgs.legacyPackages.x86_64-linux;
  backend = import (source + "/apps/package.nix") {
    inherit pkgs;
    name = "nixos-user-settings";
    entry = source + "/apps/backend.py";
    files = map (name: source + "/apps/${name}") [ "transactions.py" "release_source.py" ];
    tools = with pkgs; [ coreutils nix systemd ];
  };
in pkgs.testers.runNixOSTest {
  name = "glacier-boot-recovery";
  nodes.machine = { config, lib, ... }: {
    system.stateVersion = "26.05";
    virtualisation.useBootLoader = true;
    services.journald.storage = "persistent";
    virtualisation.useEFIBoot = true;
    boot.loader.systemd-boot.enable = true;
    boot.loader.efi.canTouchEfiVariables = true;
    boot.loader.timeout = 0;
    environment.systemPackages = [ backend pkgs.python3 ];
    system.systemBuilderCommands = ''
      ln -s ${source}/flake.lock "$out/release-lock.json"
      ln -s ${pkgs.writeText "fixture-settings.json" (builtins.toJSON ({
        schemaVersion = 1;
        bluetooth = config.networking.hostName != "failed-trial";
      } // lib.optionalAttrs config.systemd.services.decky-loader.enable {
        lutris = true;
        decky = true;
      }))} "$out/user-settings.json"
    '';
    systemd.services.decky-loader = {
      enable = lib.mkDefault false;
      wantedBy = [ "multi-user.target" ];
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = "${pkgs.coreutils}/bin/touch /run/glacier-live-feature";
      };
    };
    specialisation.live.configuration.systemd.services.decky-loader.enable = lib.mkForce true;
    specialisation.failed.configuration.networking.hostName = lib.mkForce "failed-trial";
    systemd.services.glacier-boot-recovery = lib.mkIf (config.networking.hostName != "failed-trial") {
      wantedBy = [ "multi-user.target" ];
      after = [ "local-fs.target" ];
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = "${lib.getExe backend} reconcile";
        StateDirectory = "user-settings";
        StateDirectoryMode = "0700";
        LogsDirectory = "glacier";
      };
    };
  };
  testScript = ''
    machine.start(allow_reboot=True)
    machine.wait_for_unit("glacier-boot-recovery.service")
    base = machine.succeed("readlink -f /run/booted-system").strip()
    assert machine.succeed("cat /proc/sys/kernel/hostname").strip() != "failed-trial"

    machine.succeed("""
      export PYTHONPATH=${backend}/libexec
      python3 - <<'PY'
    from pathlib import Path
    from transactions import Store
    store = Store()
    failed = (Path("/run/booted-system") / "specialisation/failed").resolve()
    store.build = lambda settings, lock: failed
    store.apply("patch", {"bluetooth": False})
    PY
    """)
    machine.succeed("bootctl list | grep 'nixos-generation-2.conf'")
    machine.reboot()
    machine.wait_for_unit("multi-user.target")
    machine.succeed("test $(cat /proc/sys/kernel/hostname) = failed-trial")
    machine.succeed("test ! -e /run/glacier-boot-recovery")
    machine.succeed("test -e /var/lib/user-settings/transaction.json")
    machine.succeed("echo glacier-test-unconfirmed-boot | systemd-cat")
    machine.succeed("journalctl --sync")

    machine.reboot()
    machine.wait_for_unit("glacier-boot-recovery.service")
    assert machine.succeed("readlink -f /run/booted-system").strip() == base
    machine.succeed("test ! -e /var/lib/user-settings/transaction.json")
    machine.succeed("test -s /var/log/glacier/boot-recovery.log")
    machine.succeed("journalctl -b -1 | grep glacier-test-unconfirmed-boot")
    machine.succeed("""
      export PYTHONPATH=${backend}/libexec
      python3 - <<'PY'
    import json
    from transactions import Store
    store = Store()
    marker = json.loads(store.recovery_marker.read_text())
    assert marker["generation"] == 1 and marker["attemptedGeneration"] == 2, marker
    try:
        store.verify_recovery("stale-boot")
    except ValueError:
        pass
    else:
        raise AssertionError("A stale request was accepted")
    store.verify_recovery(marker["bootId"])
    assert store.view()["latestVerifiedGeneration"] == 1
    assert 2 not in store.generations()
    assert json.loads(store.recovery_marker.read_text())["verified"]
    PY
    """)
    boot_entries = machine.succeed("ls -1 $(bootctl --print-boot-path)/loader/entries")
    assert "nixos-generation-2.conf" not in boot_entries.splitlines(), boot_entries

    machine.reboot()
    machine.wait_for_unit("glacier-boot-recovery.service")
    assert machine.succeed("readlink -f /run/booted-system").strip() == base
    machine.succeed("test ! -e /run/glacier-boot-recovery")
    machine.succeed("test -s /var/log/glacier/boot-recovery.log")
    machine.succeed("test -s /var/lib/user-settings/latest-verified-generation.json")

    machine.succeed("""
      export PYTHONPATH=${backend}/libexec
      python3 - <<'PY'
    from pathlib import Path
    from transactions import Store
    store = Store()
    target = (Path("/run/booted-system") / "specialisation/live").resolve()
    assert store.can_activate_live(store.active(), target)
    boot_id = store.boot_session()
    store.build = lambda settings, lock: target
    store.apply("patch", {"lutris": True, "decky": True})
    assert store.boot_session() == boot_id
    assert store.active() == target
    assert store.booted.resolve() != target
    assert store.profile.resolve() == target
    assert not store.view()["pending"]
    assert store.view()["settings"]["lutris"]
    PY
    """)
    machine.wait_for_unit("decky-loader.service")
    machine.succeed("test -f /run/glacier-live-feature")
    machine.succeed("test ! -e /var/lib/user-settings/transaction.json")
    live_path = machine.succeed("readlink -f /run/current-system").strip()

    machine.reboot()
    machine.wait_for_unit("glacier-boot-recovery.service")
    assert machine.succeed("readlink -f /run/booted-system").strip() == live_path
  '';
}
