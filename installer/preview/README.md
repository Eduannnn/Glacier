# Glacier 1.1.0 installer design preview

Run the preview from this directory. It uses Python 3.9 or newer and PyQt6 with Qt Quick Controls and SVG support. Inter and IBM Plex Mono are included under the SIL Open Font License. The background and official logo are local to the preview.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install PyQt6==6.8.1 PyQt6-Qt6==6.8.2
.venv/bin/python preview.py --windowed --size 1280x800
```

Omit `--windowed` for fullscreen. Use the arrow keys and Enter or click a choice and press Continue. Tab moves between controls. Escape goes back. F10 opens power options. Use the window close control or the system quit shortcut to leave the preview.

Choose **Install/Repair Glacier**, **Install Glacier**, and a sample drive. Use a sample username and matching dummy passwords of at least eight characters. Type the phrase shown for the sample drive, then confirm to run the simulation. Use `--fail` to preview an interrupted installation. The indeterminate bar and log follow the simulated stages.

The preview never opens real disks, launches a shell or changes power state. In **Parted**, select a drive in the sidebar, then select a partition in the map or table. Choose the empty Crucial drive to try **New**. You can queue, undo, and apply edits to sample drives. The installer USB stays read-only. Closing Parted resets the samples. Small partitions have a minimum visible width. Use the listed sizes for exact values.

**Terminal** opens in a separate window. Drag the title bar to move it or the lower-right corner to resize it. It handles `help`, `lsblk`, `whoami`, `clear` and `exit` internally. Press Escape or close the window to return to the menu.

Exit to KDE shows a sample desktop shortcut. Restart and Shut Down return to the menu after confirmation. Repair explains the installed system's recovery paths.

The installed-system backend currently supports whole-drive installation, a local account, graphics and regional settings, automatic login, Decky and swap. The temporary Account component is the only configuration step. When integrating with the current installer, use its existing defaults for hostname, regional fields, graphics, automatic sign-in, swap and Decky. A future Setup Assistant will take over configuration. The live backend needs additional support for identifying the live device explicitly, listing partitions and installed operating systems, offline repairs and detailed progress. The existing recovery tools operate from the boot menu or an installed system. Live utility launching, production actions, controller hardware and first boot are outside this preview.

To regenerate all screenshots in a folder, run `.venv/bin/python preview.py --capture screenshots --size 1920x1080`. For headless captures set `QT_QPA_PLATFORM=offscreen` and `QT_QUICK_BACKEND=software`.

The full-colour Plasma logo is from the [KDE press kit](https://kde.org/stuff/clipart/). It identifies the KDE desktop.
