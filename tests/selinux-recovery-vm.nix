# A disposable EFI machine stages real full Glacier closures. The policy
# corruption exists only in the test initrd, never in a release source bundle.
{ source }:
let
  glacier = builtins.getFlake ("path:" + toString source);
  pkgs = glacier.inputs.nixpkgs.legacyPackages.x86_64-linux;
  permissive = { lib, ... }: {
    imports = [ (source + "/modules/selinux.nix") ];
    system.systemBuilderCommands = lib.mkAfter ''
      rm "$out/user-settings.json"
      ln -s ${pkgs.writeText "selinux-test-settings.json" (builtins.toJSON { schemaVersion = 1; selinuxMode = "permissive"; })} "$out/user-settings.json"
    '';
  };
  backend = import ../apps/package.nix {
    inherit pkgs;
    name = "glacier-recovery-test";
    entry = ../apps/backend.py;
    files = [ ../apps/transactions.py ../apps/release_source.py ../apps/flatpak_updates.py ];
    tools = with pkgs; [ coreutils nix systemd ];
  };
in pkgs.testers.runNixOSTest {
  name = "glacier-selinux-recovery";
  node.pkgsReadOnly = false;
  nodes.machine = { lib, ... }: {
    imports = [ (source + "/configuration.nix") ];
    virtualisation = {
      useBootLoader = true;
      useEFIBoot = true;
      mountHostNixStore = false;
      cores = 3;
      memorySize = 3072;
      diskSize = 65536;
    };
    environment.systemPackages = [ pkgs.python3 pkgs.attr pkgs.jq ];
    boot.initrd.availableKernelModules = [ "virtio_pci" "virtio_blk" ];
    systemPreferences.detectedGraphics = lib.mkForce "mesa";
    networking.hostName = lib.mkForce "machine";
    specialisation.permissive.configuration.imports = [ permissive ];
    specialisation.failed.configuration = {
      imports = [ permissive ];
      boot.initrd.systemd.contents."/etc/selinux/targeted".source =
        lib.mkForce (builtins.toFile "invalid-selinux-policy" "Invalid SELinux policy fixture");
    };
  };

  testScript = ''
    import json

    machine.start(allow_reboot=True)
    machine.wait_for_unit("graphical.target")
    base = machine.succeed("readlink -f /run/booted-system").strip()
    machine.succeed("test ! -e /sys/fs/selinux/enforce")
    machine.succeed("mkdir -p /home/player/.local/share/Steam/steamapps /var/lib/flatpak")
    machine.succeed("echo personal > /home/player/.local/share/Steam/steamapps/fixture")
    machine.succeed("echo runtime > /var/lib/flatpak/fixture")
    machine.succeed("sha256sum /home/player/.local/share/Steam/steamapps/fixture /var/lib/flatpak/fixture > /var/lib/fixture.sha256")
    machine.succeed("cp /run/current-system/user-settings.json /var/lib/fixture-settings.json")

    def stage(target):
        # Reuse the built closure. Exercise the actual profile and EFI staging
        # commands, rather than rebuilding it inside this VM.
        machine.succeed(f"""
          export PYTHONPATH=${backend}/libexec
          python3 - <<'PY'
        from pathlib import Path
        from transactions import Store
        store = Store()
        store.build = lambda settings, lock: Path("{target}")
        store.apply("patch", {{"selinuxMode": "permissive"}})
        assert store.view()["pending"]
        PY
        """)

    failed = machine.succeed(f"readlink -f {base}/specialisation/failed").strip()
    candidate = machine.succeed(f"readlink -f {base}/specialisation/permissive").strip()
    stage(failed)
    machine.reboot()
    machine.wait_for_unit("graphical.target")
    assert machine.succeed("readlink -f /run/booted-system").strip() == base
    machine.succeed("test ! -e /sys/fs/selinux/enforce")
    machine.succeed("test ! -e /var/lib/user-settings/transaction.json")
    report = machine.succeed("cat /run/glacier-boot-recovery")
    assert json.loads(report)["attemptedSystem"] == failed, report
    machine.succeed("cmp /run/current-system/user-settings.json /var/lib/fixture-settings.json")
    machine.succeed("sha256sum --check /var/lib/fixture.sha256")

    stage(candidate)
    machine.reboot()
    machine.wait_for_unit("graphical.target")
    assert machine.succeed("readlink -f /run/booted-system").strip() == candidate
    machine.succeed("test $(cat /sys/fs/selinux/enforce) = 0")
    machine.succeed("glss status | grep -Fx 'SELinux: Permissive'")
    machine.succeed("getfattr -n security.selinux /home/player/.local/share/Steam/steamapps/fixture /var/lib/flatpak/fixture")
    machine.succeed("sha256sum --check /var/lib/fixture.sha256")

    machine.succeed("glss rollback 1")
    machine.reboot()
    machine.wait_for_unit("graphical.target")
    assert machine.succeed("readlink -f /run/booted-system").strip() == base
    machine.succeed("glss status | grep -Fx 'SELinux: Disabled'")
    machine.succeed("cmp /run/current-system/user-settings.json /var/lib/fixture-settings.json")
    machine.succeed("sha256sum --check /var/lib/fixture.sha256")
  '';
}
