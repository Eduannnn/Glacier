<p align="center">
  <img src="modules/glacier-icon.svg" alt="" width="108">
</p>

# Glacier

**NixOS for PC gaming.**

Glacier boots your PC straight into **Steam Game Mode** so you can browse your library and launch games with a controller. Switch to **KDE Plasma Desktop Mode** when you want a full desktop, then jump back into Steam when you’re ready to play.

[Visit glacieros.org](https://glacieros.org/) · [Get Glacier](https://glacieros.org/#get-glacier) · [Check hardware support](docs/verification.md)

## What you get

- **Steam Game Mode.** Play from the couch with Steam’s controller-friendly interface, powered by Gamescope.
- **A full KDE Plasma desktop.** Browse the web, manage files and install desktop apps with Discover and Flatpak.
- **Glacier Settings and GLSS.** Manage system preferences, optional features such as Decky Loader, and updates from the desktop or terminal.
- **Bootable system generations.** An update prepares a new generation for your next restart. If you run into trouble, you can start an earlier generation and keep your personal files and game saves.

## Get started

Glacier targets **x86-64 PCs with UEFI**. Check the hardware verification notes for graphics support, then visit the website for the installer options. Installing uses the entire drive you select, so back up any files you want to keep before starting.

| I want to… | Where to go |
| --- | --- |
| Install Glacier or switch between Steam and the desktop | [Installation and everyday use](docs/install.md) |
| Build and verify an installer image | [ISO build guide](docs/build.md) |
| Use GLSS, roll back or troubleshoot startup | [Recovery and troubleshooting](docs/recovery.md) |
| Learn how Glacier integrates with upstream projects | [Integrations and known limitations](docs/integrations.md) |
| See what has shipped | [GitHub releases](https://github.com/Eduannnn/Glacier/releases) |

## Built with

Glacier builds on [NixOS](https://nixos.org/), [KDE Plasma](https://kde.org/plasma-desktop/), and Valve’s [Steam](https://store.steampowered.com/) and [Gamescope](https://github.com/ValveSoftware/gamescope). This repository contains Glacier’s system configuration, installer, settings app, GLSS and tests. If you find a bug, include your hardware, the output of `glss status` and how to reproduce it. [Report an issue](https://github.com/Eduannnn/Glacier/issues)
