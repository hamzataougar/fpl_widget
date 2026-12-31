# syntax=docker/dockerfile:1
# FPL Widget : image unique utilisée par deux services (voir docker-compose.yml)
#   - updater : mises à jour périodiques + alertes (remplace le timer systemd)
#   - widget  : interface GTK3 affichée sur l'écran X11 de l'hôte

# ---------------------------------------------------------------- polices
FROM debian:bookworm-slim AS fonts
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /fonts
# Barlow / Barlow Condensed (SIL Open Font License)
RUN set -eux; \
    for f in barlowcondensed/BarlowCondensed-Medium barlowcondensed/BarlowCondensed-SemiBold \
             barlowcondensed/BarlowCondensed-Bold barlowcondensed/BarlowCondensed-ExtraBold \
             barlow/Barlow-Regular barlow/Barlow-Medium barlow/Barlow-SemiBold barlow/Barlow-Bold; do \
      curl -fsSL -o "$(basename "$f").ttf" "https://github.com/google/fonts/raw/main/ofl/$f.ttf"; \
    done

# ---------------------------------------------------------------- runtime
FROM debian:bookworm-slim AS runtime
# L'UID/GID doivent être ceux de l'utilisateur de l'hôte : accès à son écran X11
# et à son bus D-Bus de session (notifications).
ARG UID=1000
ARG GID=1000
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANG=C.UTF-8 \
    NO_AT_BRIDGE=1 \
    HOME=/home/fpl

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-requests python3-gi python3-gi-cairo gir1.2-gtk-3.0 \
      librsvg2-common libnotify-bin fontconfig fonts-dejavu-core ca-certificates \
 && rm -rf /var/lib/apt/lists/*

COPY --from=fonts /fonts /usr/share/fonts/truetype/barlow
RUN fc-cache -f

# Utilisateur non privilégié + dossiers de données (montés en volumes nommés)
RUN groupadd -g "${GID}" fpl \
 && useradd -m -u "${UID}" -g "${GID}" -s /usr/sbin/nologin fpl \
 && mkdir -p /home/fpl/.local/share/fpl-widget /home/fpl/.cache /home/fpl/.config/fpl-widget \
 && chown -R fpl:fpl /home/fpl

WORKDIR /app
COPY fpl_core.py update.py widget.py icon.svg ./
COPY fplw/ ./fplw/
COPY docker/updater.py ./docker/updater.py

USER fpl
CMD ["python3", "/app/widget.py"]
