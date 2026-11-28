// Update Kickoff on existing panels and on the Glacier default layout.
for (const panel of panels()) {
    for (const widget of panel.widgets("org.kde.plasma.kickoff")) {
        widget.currentConfigGroup = ["General"];
        const icon = widget.readConfig("icon", "start-here-kde");
        if (icon === "" || icon === "start-here-kde" || icon.endsWith("/glacier-launcher.svg")) {
            widget.writeConfig("icon", "/run/current-system/sw/share/icons/hicolor/scalable/apps/glacier-kickoff.svg");
        }
    }
}
