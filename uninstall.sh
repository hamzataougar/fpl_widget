#!/usr/bin/env bash
# Désinstalle FPL Widget.
#   ./uninstall.sh          retire le widget, le timer et les raccourcis (garde ton équipe)
#   ./uninstall.sh --purge  supprime aussi l'équipe, les réglages, le cache et les polices
set -uo pipefail

say() { printf '\033[1;32m▸\033[0m %s\n' "$*"; }

say "Arrêt du widget et du timer"
pkill -f "fpl-widget/widget[.]py" 2>/dev/null
systemctl --user disable --now fpl-widget-update.timer >/dev/null 2>&1
rm -f "$HOME/.config/systemd/user/fpl-widget-update.timer" \
      "$HOME/.config/systemd/user/fpl-widget-update.service"
systemctl --user daemon-reload

say "Suppression des raccourcis"
rm -f "$HOME/.local/share/applications/net.fplwidget.Widget.desktop" \
      "$HOME/.config/autostart/fpl-widget.desktop"
update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true

if [[ "${1:-}" == "--purge" ]]; then
  say "Suppression des données, du cache et des polices"
  rm -rf "$HOME/.local/share/fpl-widget" "$HOME/.cache/fpl-widget" "$HOME/.config/fpl-widget" \
         "$HOME/.local/share/fonts/fpl-widget"
  fc-cache -f >/dev/null 2>&1 || true
fi

say "Désinstallé."
