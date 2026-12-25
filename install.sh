#!/usr/bin/env bash
# Installe FPL Widget pour l'utilisateur courant (aucun droit root nécessaire).
#   ./install.sh                 installation complète
#   ./install.sh --no-autostart  sans lancement automatique à l'ouverture de session
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3 || true)"
AUTOSTART=1
[[ "${1:-}" == "--no-autostart" ]] && AUTOSTART=0

APP_ID="net.fplwidget.Widget"
UNIT_DIR="$HOME/.config/systemd/user"
APPS_DIR="$HOME/.local/share/applications"
AUTO_DIR="$HOME/.config/autostart"
FONT_DIR="$HOME/.local/share/fonts/fpl-widget"

say() { printf '\033[1;32m▸\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m✗\033[0m %s\n' "$*"; exit 1; }

# 1. Dépendances --------------------------------------------------------------
say "Vérification des dépendances"
[[ -n "$PY" ]] || die "python3 introuvable"
missing=()
"$PY" -c "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" 2>/dev/null \
  || missing+=(python3-gi gir1.2-gtk-3.0)
"$PY" -c "import gi; gi.require_foreign('cairo')" 2>/dev/null || missing+=(python3-gi-cairo)
"$PY" -c "import requests" 2>/dev/null || missing+=(python3-requests)
if (( ${#missing[@]} )); then
  die "Paquets manquants. Installe-les puis relance :  sudo apt install ${missing[*]}"
fi
command -v systemctl >/dev/null || die "systemd est requis pour la mise à jour automatique"
if [[ "${XDG_SESSION_TYPE:-}" == "wayland" ]]; then
  warn "Session Wayland détectée : le widget fonctionne, mais sa position et le placement"
  warn "au niveau du bureau ne sont garantis que sous X11 (« Ubuntu sur Xorg » à la connexion)."
fi

# 2. Polices (Barlow, licence SIL OFL) ---------------------------------------
say "Installation des polices Barlow"
mkdir -p "$FONT_DIR"
for f in barlowcondensed/BarlowCondensed-Medium barlowcondensed/BarlowCondensed-SemiBold \
         barlowcondensed/BarlowCondensed-Bold barlowcondensed/BarlowCondensed-ExtraBold \
         barlow/Barlow-Regular barlow/Barlow-Medium barlow/Barlow-SemiBold barlow/Barlow-Bold; do
  out="$FONT_DIR/$(basename "$f").ttf"
  [[ -s "$out" ]] && continue
  curl -sfL -o "$out" "https://github.com/google/fonts/raw/main/ofl/$f.ttf" \
    || warn "Police non téléchargée : $(basename "$f") (le widget utilisera une police de secours)"
done
fc-cache -f "$FONT_DIR" >/dev/null 2>&1 || true

# 3. Mise à jour automatique (timer systemd, toutes les 2 h) ------------------
say "Installation du timer de mise à jour"
mkdir -p "$UNIT_DIR"
cat > "$UNIT_DIR/fpl-widget-update.service" <<UNIT
[Unit]
Description=Mise à jour de l'équipe FPL virtuelle
After=network-online.target

[Service]
Type=oneshot
ExecStart=$PY $DIR/update.py
UNIT

cat > "$UNIT_DIR/fpl-widget-update.timer" <<UNIT
[Unit]
Description=Mise à jour FPL toutes les 2 heures

[Timer]
OnBootSec=2min
OnCalendar=*-*-* 00/2:00:00
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now fpl-widget-update.timer >/dev/null

# 4. Raccourci dans le menu des applications et le dock -----------------------
say "Ajout au menu des applications"
mkdir -p "$APPS_DIR"
cat > "$APPS_DIR/$APP_ID.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=FPL Widget
Comment=Équipe Fantasy Premier League d'inspiration
Exec=$PY $DIR/widget.py
Icon=$DIR/icon.svg
Terminal=false
Categories=Utility;
Keywords=fpl;football;fantasy;premier;league;
StartupWMClass=fpl-widget
StartupNotify=true
DESK
update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true

# 5. Lancement automatique à l'ouverture de session ---------------------------
if (( AUTOSTART )); then
  say "Activation du lancement automatique"
  mkdir -p "$AUTO_DIR"
  cat > "$AUTO_DIR/fpl-widget.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=FPL Widget
Exec=$PY $DIR/widget.py
Icon=$DIR/icon.svg
X-GNOME-Autostart-enabled=true
NoDisplay=true
DESK
else
  rm -f "$AUTO_DIR/fpl-widget.desktop"
fi

# 6. Première équipe -----------------------------------------------------------
say "Création de la première équipe (quelques secondes)"
"$PY" "$DIR/update.py" >/dev/null || warn "Première mise à jour échouée (connexion ?) : le timer réessaiera."

echo
say "Installé. Lance « FPL Widget » depuis le menu des applications (touche Super, tape fpl)."
