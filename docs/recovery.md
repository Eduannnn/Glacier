# Recovery and troubleshooting

## Start a previous system generation

Restart and choose a known-good NixOS generation in the systemd-boot menu. The menu is hidden during normal startup. Hold **Space** just after powering on to open it. **Home** or **Shift** may also work if your firmware reports the key to systemd-boot. From a running system, `systemctl reboot --boot-loader-menu=10` requests the menu for the next boot. Starting a known generation restores the embedded preferences snapshot and makes that generation the default again. You can also choose a previously booted generation in **Glacier Settings → Updates and Recovery**.

After the system records a boot, it retains up to ten system generations, including the running one. It removes older generations and their settings snapshots. A pending update can temporarily add an eleventh entry so the previous system is still available if the update fails. Deleting old generations makes their unused packages eligible for Nix garbage collection.

If only the graphical session failed, press **Ctrl+Alt+F2** and sign in with the Linux user and password. These commands show generations and service logs.

```sh
sudo nixos-user-settings status
sudo journalctl -b -u nixos-user-settings
journalctl -b -t steam-gaming-mode
sudo journalctl -b -u display-manager
```

To schedule recovery from the console, substitute the desired generation number in the first command.

```sh
sudo nixos-user-settings rollback 1
sudo systemctl reboot
```

If a restart change is still pending while the working system is running, use `sudo nixos-user-settings cancel` first. When `/var/lib/user-settings/settings.json` is missing or invalid, restart the service with `sudo systemctl restart nixos-user-settings` to reconstruct it from the running system's immutable snapshot.

## Reset system preferences

Run `glss --choose` to browse actions in GLSS (Glacier Linux System Setup), or `glss --help` for commands. `glsr`, `gslr`, `gclr`, and `glacier` are aliases for `glss`. For example, `glss set decky=on sunshine=on` prepares both changes in one generation. Use `glss status` or `glss pending` to see what is running and what will change after restart. `glss power performance` uses the machine's native power profile where supported. CLI system changes use the active local administrator's Polkit authentication.

Use **Restore default preferences** in Glacier Settings, or run `sudo nixos-user-settings reset` from the console. The system builds a default configuration with the original install selections and schedules it for your next restart. Rollback and reset preserve home directories, Steam libraries and credentials, saves and caches, Sunshine pairing, Bluetooth pairings, and NetworkManager profiles.

If an update loses power before the new generation runs, choose the running or previous working system at startup. The settings service uses the booted store path and the transaction journal to reconcile the system profile. A kernel or disk fault that prevents the selected system from reaching the settings service requires the boot menu or the installer USB.

## Gaming Mode and graphics

Glacier restores the **Return to Gaming Mode** shortcut when Plasma starts. If you delete it during a session, run `glss restore-gamemode-shortcut` or select **Restore Gaming Mode shortcut** in `glss --choose`.

If Gamescope exits unexpectedly, the session opens Plasma. Use **Return to Gaming Mode** to retry. When Plasma also fails, use the console or the boot menu. On NVIDIA, try a booted known-good generation first. For display instability, turn off Gamescope adaptive sync and try a fixed display refresh rate. Switch the driver profile only after saving work and confirming you can reach the boot menu. Do not remove Steam's configuration directory to troubleshoot a graphics failure. [Valve Gamescope](https://github.com/ValveSoftware/gamescope) · [NVIDIA DRM modifier issue](https://github.com/ValveSoftware/gamescope/issues/2081)

On systemd-boot, a staged generation gets one boot attempt. If it hangs before Glacier can record a successful boot, restart the PC and systemd-boot returns to the previous generation. Once both generations include Glacier boot recovery, that fallback opens Desktop Mode and shows **Glacier Safe Mode**. Use **Verify safe generation** and then **Confirm verification?** to label the running generation as the latest verified one and remove the failed boot entry after administrator confirmation. The label also appears in Glacier Settings. This removes the failed system generation and its preferences snapshot while keeping diagnostic logs and personal files. See `/var/log/glacier/boot-recovery.log` and `journalctl -b -1` for details on the previous boot.
