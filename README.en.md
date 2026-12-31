# FPL Widget

[![CI](https://github.com/hamzataougar/fpl_widget/actions/workflows/ci.yml/badge.svg)](https://github.com/hamzataougar/fpl_widget/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/hamzataougar/fpl_widget)](https://github.com/hamzataougar/fpl_widget/releases/latest)

🇫🇷 [Version française](README.md)

A Linux desktop widget for **Fantasy Premier League**. It builds an inspiration team,
computes each player's expected points with the official FPL scoring rules and suggests
**a single transfer per gameweek**, taking the following gameweeks into account.

> The interface is in French (team codes, positions and numbers read the same in any
> language).

<p align="center">
  <img src="docs/screenshots/equipe.png" width="250" alt="Pitch view">
  <img src="docs/screenshots/matchs.png" width="250" alt="Fixtures">
  <img src="docs/screenshots/classement.png" width="250" alt="Table">
</p>

## Features

- **Inspiration team**: 15 players within FPL rules (£100m, 2 GK, 5 DEF, 5 MID, 3 FWD,
  max 3 per club), picked for the next 5 gameweeks.
- **Pitch or list view**: player photos, status (green available, amber doubtful, red
  injured/suspended), xPts, captain and vice-captain, opponents.
- **Transfer plan**: at most one transfer per gameweek, planned 4 gameweeks ahead; only
  the current gameweek's transfer is locked in at the deadline.
- **Fixtures** (last results, next gameweek) and the **Premier League table** with form.
- **Differentials**: players owned by under 5 % of managers (configurable) with high xPts.
- **Player card** on click: upcoming xPts, breakdown of the calculation, recent real
  points, injury news, price alert.
- **Tracking**: real points scored by the virtual team each gameweek (auto-subs and
  captain included) versus predicted xPts and the FPL average, plus the **model's
  accuracy** measured on every player.
- **Managers**: any manager's team from their ID or team link: real points, ranks, chip,
  plus the best XI, captain and transfer the model would suggest. Up to 8 saved teams.
- **Notifications** before the deadline (suggested transfer and captain) and when a squad
  player is likely to drop in price.
- **Settings** (⚙): look-ahead gameweeks, differential threshold, update frequency,
  notifications, text size, high contrast.
- **Robust**: update errors are shown in a banner with the data's age, the API format is
  checked on every response, the team is rebuilt automatically each new season.
- **Accessible**: WCAG AA text contrast, 100/115/130 % text size, keyboard shortcuts
  (Alt+1…6 tabs, Esc back, F5 refresh, Ctrl+, settings).

## Installation

Requirements: Linux with GNOME (tested on Ubuntu 20.04, X11 session), Python 3.8+ and
systemd.

### .deb package (easiest)

Download `fpl-widget_<version>_all.deb` from the
[latest release](https://github.com/hamzataougar/fpl_widget/releases/latest), then:

```bash
sudo apt install ./fpl-widget_*_all.deb
```

It installs the dependencies, fonts, menu entry and the update timer (enabled for every
user at their next login, or right away with
`systemctl --user start fpl-widget-update.timer`). Remove with
`sudo apt remove fpl-widget`.

### From source

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-requests
git clone https://github.com/hamzataougar/fpl_widget.git
cd fpl_widget
./install.sh                  # or ./install.sh --no-autostart
```

No root needed: fonts, a systemd user timer, a menu entry and (unless `--no-autostart`)
autostart are installed for your user only. Press **Super**, type **fpl**, launch
**FPL Widget**.

### Docker

```bash
FPL_UID=$(id -u) FPL_GID=$(id -g) docker compose up -d --build
```

Two services share one non-root, read-only image: `updater` (replaces the timer) and
`widget` (GTK UI on the host's X11 display). Notifications need the session D-Bus, which
Docker's default AppArmor profile blocks: add `-f docker-compose.dbus.yml` to enable them.

## Usage

| Action | How |
|---|---|
| Show the widget | Click its icon: it comes to the front, then back to desktop level |
| Move | Drag and drop (position is remembered) |
| Player card | Click the player |
| Update now | ⟳ button or F5 |
| Another manager's team | MANAGERS tab, or `python3 update.py --entry 1234567` |
| Model accuracy | `python3 update.py --calibration` |
| New team | `python3 update.py --reset` |
| Logs | `~/.local/share/fpl-widget/logs/update.log` and `widget.log` |

## How xPts are computed

The scoring rules are read from the FPL API (`game_config.scoring`). For each fixture:
appearance points from start rate and minutes per game; goals and assists from xG/90 and
xA/90 scaled by the opponent's defence and home/away; clean sheets and goals conceded
from a Poisson model of the opponent's attack; saves (GK), defensive contributions
(10 for DEF, 12 for MID/FWD), bonus and cards from the player's averages. The result is
80 % model + 20 % recent form, multiplied by the probability of playing. The start rate
mixes the whole season (40 %) with the last 5 gameweeks (60 %).

Replaying past gameweeks honestly is impossible (the API only exposes the players'
current state), so the widget records every player's xPts at each deadline and compares
them with real points once the gameweek is over.

## Development

```bash
python3 -m unittest discover -s tests -v     # 58 offline tests (recorded API responses)
flake8                                        # style (setup.cfg)
packaging/build-deb.sh                        # build dist/fpl-widget_<version>_all.deb
```

The UI test needs a display (`xvfb-run` on a server). GitHub Actions runs flake8, the
tests under Xvfb and the Docker build on every push; pushing a `vX.Y.Z` tag publishes a
release with the `.deb` and the CHANGELOG notes.

## Limits

- **Unofficial API**: undocumented and may change without notice; personal,
  non-commercial use only.
- **No official line-ups**: playing chances come from injury status and minutes.
- **Wayland**: works, but positioning at desktop level is only guaranteed on X11.
- xPts are a statistical estimate, not a prediction.

## Credits

- Data: public [Fantasy Premier League](https://fantasy.premierleague.com) API. Not
  affiliated with the Premier League.
- Player photos and club badges belong to their owners; they are not in this repository,
  the widget downloads them on your machine.
- [Barlow](https://github.com/jpt/barlow) fonts, SIL Open Font License.
- Code under the [MIT](LICENSE) licence.
