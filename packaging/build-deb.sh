#!/usr/bin/env bash
# Construit dist/fpl-widget_<version>_all.deb (Debian / Ubuntu 20.04 et plus récents).
#   packaging/build-deb.sh
# Nécessite dpkg-deb et curl (polices Barlow téléchargées depuis google/fonts, licence OFL).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^__version__ = "\([^"]*\)".*/\1/p' "$ROOT/fpl_core.py")"
[[ -n "$VERSION" ]] || { echo "version introuvable dans fpl_core.py" >&2; exit 1; }
PKG="$ROOT/dist/build/fpl-widget_${VERSION}_all"
OUT="$ROOT/dist/fpl-widget_${VERSION}_all.deb"
rm -rf "$PKG" && mkdir -p "$PKG"

# Application ------------------------------------------------------------------
APP="$PKG/usr/lib/fpl-widget"
mkdir -p "$APP"
cp "$ROOT"/{fpl_core.py,update.py,widget.py,icon.svg} "$APP/"
cp -r "$ROOT/fplw" "$APP/"
find "$APP" -name __pycache__ -prune -exec rm -rf {} +

mkdir -p "$PKG/usr/bin"
cat > "$PKG/usr/bin/fpl-widget" <<'SH'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/fpl-widget/widget.py "$@"
SH
cat > "$PKG/usr/bin/fpl-widget-update" <<'SH'
#!/bin/sh
exec /usr/bin/python3 /usr/lib/fpl-widget/update.py "$@"
SH
chmod 755 "$PKG"/usr/bin/*

# Menu des applications et icône -------------------------------------------------
mkdir -p "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/scalable/apps"
cp "$ROOT/icon.svg" "$PKG/usr/share/icons/hicolor/scalable/apps/fpl-widget.svg"
cat > "$PKG/usr/share/applications/net.fplwidget.Widget.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=FPL Widget
Comment=Équipe Fantasy Premier League d'inspiration
Comment[en]=Fantasy Premier League inspiration team
Exec=fpl-widget
Icon=fpl-widget
Terminal=false
Categories=Utility;
Keywords=fpl;football;fantasy;premier;league;
StartupWMClass=fpl-widget
StartupNotify=true
DESK

# Mise à jour automatique : unités systemd utilisateur (activées pour tous) -------
UNITS="$PKG/usr/lib/systemd/user"
mkdir -p "$UNITS"
cat > "$UNITS/fpl-widget-update.service" <<'UNIT'
[Unit]
Description=Mise à jour de l'équipe FPL virtuelle
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/fpl-widget-update
UNIT
cat > "$UNITS/fpl-widget-update.timer" <<'UNIT'
[Unit]
Description=Mise à jour FPL toutes les 2 heures

[Timer]
OnBootSec=2min
OnCalendar=*-*-* 00/2:00:00
Persistent=true

[Install]
WantedBy=timers.target
UNIT

# Polices Barlow (SIL Open Font License) ---------------------------------------------
FONTS="$PKG/usr/share/fonts/truetype/fpl-widget"
mkdir -p "$FONTS"
for f in barlowcondensed/BarlowCondensed-Medium barlowcondensed/BarlowCondensed-SemiBold \
         barlowcondensed/BarlowCondensed-Bold barlowcondensed/BarlowCondensed-ExtraBold \
         barlow/Barlow-Regular barlow/Barlow-Medium barlow/Barlow-SemiBold barlow/Barlow-Bold; do
  curl -sfL -o "$FONTS/$(basename "$f").ttf" "https://github.com/google/fonts/raw/main/ofl/$f.ttf"
done

# Documentation et licences --------------------------------------------------------
DOC="$PKG/usr/share/doc/fpl-widget"
mkdir -p "$DOC"
cp "$ROOT/README.md" "$DOC/"
gzip -9n -c "$ROOT/CHANGELOG.md" > "$DOC/changelog.gz"
curl -sfL -o "$DOC/OFL-Barlow.txt" "https://github.com/google/fonts/raw/main/ofl/barlow/OFL.txt"
{
  echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
  echo "Upstream-Name: fpl-widget"
  echo "Source: https://github.com/hamzataougar/fpl_widget"
  echo
  echo "Files: *"
  echo "License: MIT"
  sed 's/^$/./; s/^/ /' "$ROOT/LICENSE"
  echo
  echo "Files: usr/share/fonts/truetype/fpl-widget/*"
  echo "Copyright: The Barlow Project Authors"
  echo "License: OFL-1.1"
  echo " Voir /usr/share/doc/fpl-widget/OFL-Barlow.txt"
} > "$DOC/copyright"

# Métadonnées Debian ---------------------------------------------------------------
mkdir -p "$PKG/DEBIAN"
SIZE="$(du -sk --exclude=DEBIAN "$PKG" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<CTRL
Package: fpl-widget
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Installed-Size: $SIZE
Depends: python3 (>= 3.8), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, python3-requests, librsvg2-common
Recommends: libnotify-bin
Maintainer: hamzataougar <hamzataougar@users.noreply.github.com>
Homepage: https://github.com/hamzataougar/fpl_widget
Description: Widget de bureau Fantasy Premier League
 Construit une équipe FPL d'inspiration, calcule les points attendus (xPts) avec
 le barème officiel et propose un transfert par journée. Onglets matchs,
 classement, différentiels, suivi et équipes d'autres managers.
CTRL
cat > "$PKG/DEBIAN/postinst" <<'SH'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
  systemctl --global enable fpl-widget-update.timer >/dev/null 2>&1 || true
  command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
  command -v update-desktop-database >/dev/null && update-desktop-database -q || true
  command -v fc-cache >/dev/null && fc-cache -f /usr/share/fonts/truetype/fpl-widget || true
fi
exit 0
SH
cat > "$PKG/DEBIAN/prerm" <<'SH'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
  systemctl --global disable fpl-widget-update.timer >/dev/null 2>&1 || true
fi
exit 0
SH
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm"
find "$PKG" -type d -exec chmod 755 {} +
find "$PKG/usr" -type f ! -path "*/usr/bin/*" -exec chmod 644 {} +

dpkg-deb --root-owner-group --build "$PKG" "$OUT" >/dev/null
rm -rf "$ROOT/dist/build"
echo "$OUT"
