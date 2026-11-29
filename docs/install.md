# Install NixOS

You need an x86-64 PC with UEFI, a target disk of at least 24 GiB with a serial number or WWN, and a USB drive large enough for the ISO. Use a blank virtual disk for a first trial. Back up the physical target before using it. The installer uses the whole selected disk and erases every partition on it.

1. Verify the ISO with its SHA-256 file. Write the ISO to a removable USB drive with a disk image writer that supports raw images. Check the selected USB device before writing.
2. Boot the target PC from the USB in UEFI mode. Use a non-Secure-Boot VM configuration for a trial. The live Plasma desktop opens **Install NixOS** automatically. The same app is available in the launcher.
3. Select the target by model, size and serial or WWN. Mounted disks, disks with active device mappings, read-only devices and disks without a hardware identifier are excluded. A usable target remains unselected until you choose it.
4. Enter a username, Linux password, hostname, time zone, keyboard, and language. Automatic graphics selection covers common Mesa devices and NVIDIA GPUs, including the GTX 1660 Ti profile. An explicit graphics choice is also available.
5. Choose whether to sign in automatically. With automatic login disabled, use the **Gaming / Desktop** session at the login screen. Type the displayed confirmation for the selected disk and confirm the final erase dialog. Keep the installer open while it creates the EFI and system partitions and installs NixOS.
6. When the installer reports completion, restart and remove the USB. Leave Ethernet connected for Steam's first sign-in and normal client downloads.

## Everyday use

Open Steam’s power menu and choose **Switch to Desktop** when available. To return, open **Return to Gaming Mode** in Plasma. With automatic login disabled, authenticate again at the login screen; keep the **Gaming / Desktop** session selected while switching.

Plasma keeps Wi-Fi, audio, Bluetooth pairing, display, and desktop preferences in their existing tools. Open Discover and select or add a Flatpak source to install apps graphically. Use Steam's settings for Steam Input, games and your Steam account.

Use **Glacier Settings** for the hostname, time zone, language, keyboard, the Bluetooth service, Sunshine, graphics, startup and system generations. Review your changes and choose **Apply changes**. Authenticate with your Linux administrator password. The app reports build and activation progress. Compatible changes to optional apps and services take effect during the current session. Decky may need Steam Gaming Mode to be reopened. For a staged update or other change that needs a reboot, save your work and choose **Restart now** in Glacier Settings or run `glss restart`. Use **Cancel pending restart change** to discard a staged change.

Sunshine is optional. When enabled it starts with the Plasma graphical session. Open **Sunshine Setup** locally, create Sunshine credentials before pairing a client, and use a private IPv4 network. The web administration port is kept local and UPnP is disabled. See the capture and graphics limitations before using it. [Sunshine configuration](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2configuration.html)

Glacier enables a 4 GiB swap file by default. Choose a different size in the installer or in **Glacier Settings → System**. Set the size to **Disabled** to turn it off. Changes after installation take effect on restart.

Glacier includes a short startup movie for Steam Game Mode. Choose **glacier-startup** under **Steam → Settings → Customization** if you want to use it. Plymouth shows the separate system boot splash.
