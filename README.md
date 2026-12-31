# FPL Widget

[![CI](https://github.com/hamzataougar/fpl_widget/actions/workflows/ci.yml/badge.svg)](https://github.com/hamzataougar/fpl_widget/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/hamzataougar/fpl_widget)](https://github.com/hamzataougar/fpl_widget/releases/latest)

🇬🇧 [English version](README.en.md)

Un widget de bureau Linux pour **Fantasy Premier League**. Il construit une équipe
d'inspiration, calcule les points attendus de chaque joueur avec le barème officiel FPL
et propose **un seul transfert par journée**, en tenant compte des journées suivantes.

<p align="center">
  <img src="docs/screenshots/equipe.png" width="250" alt="Vue terrain">
  <img src="docs/screenshots/matchs.png" width="250" alt="Matchs">
  <img src="docs/screenshots/classement.png" width="250" alt="Classement">
</p>

## Fonctionnalités

- **Équipe d'inspiration** : 15 joueurs dans les règles FPL (100 M de budget, 2 GK,
  5 DEF, 5 MID, 3 FWD, 3 joueurs max par club), choisis pour les 5 prochaines journées.
- **Vue terrain ou liste** : photo des joueurs, statut (vert = disponible, ambre =
  incertain, rouge = blessé ou suspendu), xPts, capitaine et vice-capitaine, adversaires.
- **Plan de transferts** : un transfert maximum par journée, planifié sur 4 journées.
  Seul le transfert de la journée en cours est validé à la deadline.
- **Matchs** : résultats de la dernière journée et calendrier de la suivante.
- **Classement** de Premier League avec la forme sur les 5 derniers matchs.
- **Différentiels** : joueurs sélectionnés par moins de 5 % des managers (seuil réglable),
  mais avec de forts xPts.
- **Fiche joueur** au clic : xPts des prochaines journées, détail du calcul, points réels
  des dernières journées, news de blessure, alerte de prix.
- **Suivi** : points réellement marqués par l'équipe virtuelle à chaque journée
  (remplacements automatiques et capitaine compris), comparés aux xPts prévus et à la
  moyenne FPL.
- **Managers** : l'équipe de n'importe quel manager à partir de son ID (ou du lien de
  son équipe) : composition et points réels de la journée, rangs, chip joué, puis le
  meilleur onze, le capitaine et le transfert que le modèle lui conseillerait. Jusqu'à
  8 équipes mémorisées, mises à jour avec le reste.
- **Notifications** : alerte avant la deadline avec le transfert conseillé et le
  capitaine, et alerte quand un joueur de l'équipe va probablement baisser de prix.
- **Réglages** (⚙) : journées anticipées, seuil des différentiels, fréquence de mise à
  jour, notifications.
- **Robuste** : une erreur de mise à jour s'affiche dans une bannière avec l'âge des
  données ; le contenu défile sur les petits écrans ; l'équipe est recréée
  automatiquement à chaque nouvelle saison.
- **Mise à jour automatique** toutes les 2 h par défaut : blessures, prix, résultats,
  classement.

<p align="center">
  <img src="docs/screenshots/fiche.png" width="250" alt="Fiche joueur">
  <img src="docs/screenshots/liste.png" width="250" alt="Vue liste">
  <img src="docs/screenshots/differentiels.png" width="250" alt="Différentiels">
</p>

## Installation

Prérequis : Linux avec GNOME (testé sous Ubuntu 20.04, session X11), Python 3.8 ou plus
récent et systemd.

### Paquet .deb (le plus simple)

Télécharge `fpl-widget_<version>_all.deb` depuis la
[dernière release](https://github.com/hamzataougar/fpl_widget/releases/latest), puis :

```bash
sudo apt install ./fpl-widget_*_all.deb
```

Le paquet installe ses dépendances, les polices, le raccourci du menu et le timer de mise
à jour (activé pour tous les utilisateurs à leur prochaine connexion, ou tout de suite
avec `systemctl --user start fpl-widget-update.timer`). Désinstallation :
`sudo apt remove fpl-widget`. Pour construire le paquet soi-même :
`packaging/build-deb.sh`.

### Depuis les sources

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-requests
git clone https://github.com/hamzataougar/fpl_widget.git
cd fpl_widget
./install.sh                  # ou ./install.sh --no-autostart
```

Ensuite, appuie sur la touche **Super**, tape **fpl** et lance **FPL Widget**. Clic droit
sur l'icône puis « Ajouter aux favoris » pour la garder dans le dock.

L'installeur ne demande pas de droits root. Il installe, pour ton utilisateur seulement :
les polices Barlow, un timer systemd de mise à jour, un raccourci dans le menu des
applications et, sauf avec `--no-autostart`, le lancement à l'ouverture de session.

## Avec Docker

Alternative à `install.sh` : rien n'est installé sur la machine à part Docker. L'image
(Debian slim, environ 270 Mo) tourne avec un utilisateur non root, sans capability, avec
un système de fichiers en lecture seule. Deux services partagent la même image :

| Service | Rôle |
|---|---|
| `updater` | Mise à jour toutes les `update_hours` heures (remplace le timer systemd), alertes, healthcheck |
| `widget` | Interface GTK, affichée sur l'écran X11 de l'hôte |

```bash
xhost +SI:localuser:$(whoami)      # seulement si l'affichage est refusé
FPL_UID=$(id -u) FPL_GID=$(id -g) docker compose up -d --build
```

**Notifications et instance unique** : elles passent par le bus D-Bus de ta session, que
le profil AppArmor par défaut de Docker bloque. Pour les activer, ajoute le fichier
d'option, qui lève AppArmor pour ces deux conteneurs (le reste de l'isolation est
conservé) :

```bash
FPL_UID=$(id -u) FPL_GID=$(id -g) \
  docker compose -f docker-compose.yml -f docker-compose.dbus.yml up -d --build
```

| Action | Commande |
|---|---|
| Logs | `docker compose logs -f updater` |
| Mise à jour immédiate | `docker compose exec updater python3 /app/update.py` |
| Arrêter / relancer | `docker compose stop` / `docker compose start` |
| Tout supprimer (données comprises) | `docker compose down -v` |

Les données sont dans les volumes `fpl-data`, `fpl-cache` et `fpl-config`. Le service
`widget` redémarre seul après un reboot (`restart: unless-stopped`) dès que la session
graphique est ouverte. N'utilise pas Docker et `install.sh` en même temps : chacun a sa
propre équipe et ses propres alertes.

## Utilisation

| Action | Comment |
|---|---|
| Afficher le widget | Cliquer sur l'icône : il passe au premier plan, puis retourne au niveau du bureau quand la souris le quitte |
| Déplacer | Glisser-déposer (la position est mémorisée) |
| Fiche d'un joueur | Cliquer sur le joueur (le survol affiche un résumé) |
| Mise à jour immédiate | Bouton ⟳ en haut à droite |
| Réglages | Bouton ⚙ en haut à droite |
| Nouvelle équipe | `python3 update.py --reset` |
| Équipe dans le terminal | `python3 update.py` |
| Équipe d'un autre manager | onglet MANAGERS, ou `python3 update.py --entry 1234567` |
| Précision du modèle | `python3 update.py --calibration` |
| Journal | `~/.local/share/fpl-widget/logs/update.log` et `widget.log` (ou `journalctl --user -u fpl-widget-update`) |

## Comment sont calculés les xPts

Les **xPts** sont les points FPL attendus d'un joueur sur une journée. Le barème est lu
directement dans l'API FPL (`game_config.scoring`), donc le calcul suit automatiquement
les changements de règles. Pour chaque match :

| Composante | Calcul |
|---|---|
| Apparition | 1 pt, 2 pts à partir de 60 min, selon le taux de titularisation et les minutes par match |
| Buts | xG/90 × minutes attendues × points du poste (GK 10, DEF 6, MID 5, FWD 4) |
| Passes décisives | xA/90 × minutes attendues × 3 |
| Clean sheet | P(0 but encaissé) selon la loi de Poisson × points du poste, si 60 min ou plus |
| Buts encaissés | −1 par tranche de 2 (GK et DEF) |
| Arrêts | 1 pt par tranche de 3 (GK) |
| Contributions défensives | 2 pts si le seuil est atteint (10 pour un DEF, 12 pour un MID ou un FWD) |
| Bonus et cartons | Moyennes historiques du joueur |

Buts et clean sheets sont ajustés selon la force de l'adversaire (xG marqués et concédés
par match) et le fait de jouer à domicile ou à l'extérieur. Le résultat combine 80 % de
modèle et 20 % de forme récente, puis il est multiplié par la probabilité de jouer
(statut de blessure).

Le taux de titularisation mélange la saison complète (40 %) et les 5 dernières journées
(60 %), pour ne pas sous-estimer un joueur devenu titulaire récemment.

### Précision du modèle

L'API ne fournit que l'état actuel des joueurs (blessures, forme, prix d'aujourd'hui) :
rejouer honnêtement les journées passées est impossible. À chaque mise à jour avant la
deadline, les xPts de **tous** les joueurs sont donc enregistrés avec leur forme FPL
(`~/.local/share/fpl-widget/predictions/`), puis comparés aux points réels une fois la
journée terminée. L'onglet SUIVI affiche l'écart moyen par joueur du modèle et de la
forme seule, et les points réels des 20 joueurs les mieux notés par chaque méthode.
Le détail, avec le biais par poste et le meilleur mélange xPts/forme (utile pour
régler les poids) :

```bash
python3 update.py --calibration
```

## Réglages

Bouton ⚙ ou fichier `~/.config/fpl-widget/config.json` :

| Réglage | Défaut | Effet |
|---|---|---|
| `horizon` | 5 | Journées anticipées (3 à 8) pour l'équipe et les transferts |
| `diff_max_ownership` | 5.0 | Seuil des différentiels, en % de managers |
| `update_hours` | 2 | Fréquence de mise à jour (1, 2, 3, 4, 6, 8 ou 12 h) |
| `notifications` | true | Alerte avant la deadline |
| `notify_hours` | 2 | Combien d'heures avant la deadline |
| `price_alerts` | true | Alerte de baisse de prix probable cette nuit |
| `text_scale` | 100 | Taille du texte en % (100, 115 ou 130) ; le widget s'élargit en proportion |
| `high_contrast` | false | Textes secondaires plus clairs |

### Accessibilité

- Tous les textes atteignent un contraste d'au moins 4,5:1 (niveau WCAG AA) sur le fond
  du widget ; un test le vérifie à chaque modification de la feuille de style.
- Clavier : **Alt+1…6** change d'onglet, **Échap** ferme la fiche ou les réglages,
  **F5** (ou Ctrl+R) lance une mise à jour, **Ctrl+,** ouvre les réglages,
  **Tab / Maj+Tab** parcourent les boutons (focus visible).

## Limites

- **API non officielle** : l'API FPL n'est pas documentée et peut changer sans préavis.
  Les champs utilisés sont vérifiés à chaque réception : si FPL en renomme un, la
  bannière l'indique clairement (« L'API FPL a changé de format… ») au lieu d'une erreur
  obscure, et les dernières données restent affichées. À réserver à un usage personnel
  et non commercial.
- **Pas de compositions officielles** : l'API ne les fournit pas. La probabilité de jouer
  vient du statut de blessure et du temps de jeu (saison et 5 dernières journées).
- **Prix** : les alertes s'appuient sur les projections de variation fournies par l'API ;
  elles restent des probabilités.
- **Wayland** : le widget fonctionne, mais sa position et son placement au niveau du
  bureau ne sont garantis que sous X11.
- Les xPts sont une estimation statistique, pas une prédiction.

## Structure

```
fpl_core.py     moteur : données FPL, xPts, optimisation, transferts, matchs, classement
update.py       mise à jour (lancée par le timer ou le bouton ⟳)
widget.py       point d'entrée de l'interface GTK3
fplw/           interface : window.py (fenêtre), drawing.py (avatars, graphiques,
                terrain), common.py, theme.py + style.css, views/ (un module par onglet)
install.sh      installation pour l'utilisateur courant
packaging/      construction du paquet .deb (build-deb.sh)
CHANGELOG.md    historique des versions
Dockerfile      image Docker (multi-étapes, utilisateur non root)
docker-compose.yml       services updater + widget, volumes nommés
docker-compose.dbus.yml  option : notifications et instance unique
docker/updater.py        boucle de mise à jour pour Docker (remplace le timer)
uninstall.sh    désinstallation (--purge supprime aussi les données)
tests/          tests hors ligne (moteur, API enregistrée, interface, thème)
.github/        CI (ci.yml) et publication des releases (release.yml)
```

Données locales : `~/.local/share/fpl-widget/` (équipe, suivi, position),
`~/.config/fpl-widget/` (réglages) et `~/.cache/fpl-widget/` (photos, logos, journées
passées). Au changement de saison, l'ancienne équipe est archivée dans
`state-<saison>.json`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Aucun accès réseau : les tests s'appuient sur de vraies réponses de l'API enregistrées
dans `tests/fixtures/api.json.gz` (environ 200 joueurs, 5 journées, une équipe
anonymisée).

- `test_core.py` : changement de saison, points réels avec remplacements automatiques,
  erreurs, réglages, notifications, alertes de prix ;
- `test_api.py` : calcul des xPts, équipe conforme aux règles FPL, transferts, onglet
  Managers (les points recalculés doivent égaler le total officiel), mise à jour complète ;
- `test_widget.py` : chaque onglet de l'interface se construit sans erreur, raccourcis
  clavier (ignoré sans affichage ; `xvfb-run` le permet sur un serveur) ;
- `test_theme.py` : contraste des couleurs de texte (WCAG AA), taille du texte.

Publier une version : mettre à jour `__version__` (fpl_core.py) et `CHANGELOG.md`, puis
pousser l'étiquette `vX.Y.Z` ; `release.yml` lance les tests, construit le `.deb` et crée
la release GitHub avec les notes du CHANGELOG.

Chaque push sur `main` et chaque pull request passent par GitHub Actions
(`.github/workflows/ci.yml`) : flake8, les tests sous Ubuntu avec un affichage virtuel
(Xvfb) et la construction de l'image Docker. En local : `flake8` puis la commande
ci-dessus.

Pour renouveler les réponses enregistrées (nouvelle saison, API modifiée) :
`python3 tests/make_fixtures.py`.

## Désinstallation

```bash
./uninstall.sh            # garde ton équipe
./uninstall.sh --purge    # supprime tout
```

## Mentions

- Données : API publique de [Fantasy Premier League](https://fantasy.premierleague.com).
  Projet non affilié à la Premier League.
- Les photos des joueurs et les logos des clubs appartiennent à leurs propriétaires. Ils
  ne sont pas inclus dans ce dépôt : le widget les télécharge sur ta machine.
- Polices [Barlow](https://github.com/jpt/barlow), licence SIL Open Font License.
- Code sous licence [MIT](LICENSE).
