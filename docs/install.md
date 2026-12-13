# Install Glacier

Use an x86-64 UEFI machine and a target of at least 24 GiB with a hardware serial or WWN. Start with a disposable virtual drive. A fresh installation erases the entire selected drive. Back up your data before using physical hardware.

1. Verify the image against its SHA-256 file. To try it in a VM, attach the ISO read-only, enable UEFI, disable Secure Boot, and provide a separate virtual drive with a serial number.
2. Boot the live image. **Install Glacier** starts in full screen over Plasma. **Exit to KDE** closes the installer. Reopen it using the desktop shortcut or application launcher.
3. Choose **Install/Repair Glacier** and then **Install Glacier**. Select a drive by model, capacity, and device name. Refresh after connecting or disconnecting a drive. The installer locks live media, mounted or mapped drives, read-only devices and drives that lack a hardware ID.
4. Enter your local username and password. The installer uses automatic graphics selection, a US keyboard, US English, UTC, automatic sign-in, a 4 GiB swap file and no Decky. Adjust supported settings after startup.
5. Review the drive ID and partition list. Type the exact erase phrase shown. The final dialog is the last point where you can cancel. Leave the installer open until it finishes. If it stops, read the installation log before trying again.
6. Once installation finishes, choose **Restart** and remove the installation media when the machine restarts. Internet access may be needed for installation and Steam’s initial downloads.

## Live utilities

**Parted** shows the real drive list. Choose an eligible drive and select **Edit in GParted** to manage partitions. GParted handles queuing and applying edits. Closing it returns to the main menu. A fresh Glacier installation replaces any custom partition layout on the destination.

**Terminal** opens Konsole in its own window. Close it to return to the menu. **Repair Glacier** explains the recovery options available from an installed system. It cannot perform an offline repair.

## Everyday use

Open Steam’s power menu and choose **Switch to Desktop** when available. To return, open **Return to Gaming Mode** in Plasma. With automatic login disabled, authenticate again at the login screen; keep the **Gaming / Desktop** session selected while switching.

Plasma keeps Wi-Fi, audio, Bluetooth pairing, display, and desktop preferences in their existing tools. Open Discover and select or add a Flatpak source to install apps graphically. Use Steam's settings for Steam Input, games and your Steam account.

Use **Glacier Settings** for the hostname, time zone, language, keyboard, the Bluetooth service, Sunshine, graphics, startup and system generations. Review your changes and choose **Apply changes**. Authenticate with your Linux administrator password. The app reports build and activation progress. Compatible changes to optional apps and services take effect during the current session. Decky may need Steam Gaming Mode to be reopened. For a staged update or other change that needs a reboot, save your work and choose **Restart now** in Glacier Settings or run `glss restart`. Use **Cancel pending restart change** to discard a staged change.

Sunshine is optional. When enabled it starts with the Plasma graphical session. Open **Sunshine Setup** locally, create Sunshine credentials before pairing a client, and use a private IPv4 network. The web administration port is kept local and UPnP is disabled. See the capture and graphics limitations before using it. [Sunshine configuration](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2configuration.html)

Glacier enables a 4 GiB swap file by default. Choose a different size in **Glacier Settings → System**. Set the size to **Disabled** to turn it off. Changes after installation take effect on restart.

Glacier includes a short startup movie for Steam Game Mode. Choose **glacier-startup** under **Steam → Settings → Customization** if you want to use it. Plymouth shows the separate system boot splash.
