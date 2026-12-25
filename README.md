# FPL Widget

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
- **Différentiels** : joueurs sélectionnés par moins de 5 % des managers, mais avec de
  forts xPts.
- **Mise à jour automatique** toutes les 2 h : blessures, prix, résultats, classement.

<p align="center">
  <img src="docs/screenshots/liste.png" width="250" alt="Vue liste">
  <img src="docs/screenshots/differentiels.png" width="250" alt="Différentiels">
</p>

## Installation

Prérequis : Linux avec GNOME (testé sous Ubuntu 20.04, session X11), Python 3.8 ou plus
récent et systemd.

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

## Utilisation

| Action | Comment |
|---|---|
| Afficher le widget | Cliquer sur l'icône : il passe au premier plan, puis retourne au niveau du bureau quand la souris le quitte |
| Déplacer | Glisser-déposer (la position est mémorisée) |
| Détail d'un joueur | Survoler le joueur : xPts des prochaines journées, détail du calcul, news de blessure |
| Mise à jour immédiate | Bouton ⟳ en haut à droite |
| Nouvelle équipe | `python3 update.py --reset` |
| Équipe dans le terminal | `python3 update.py` |
| Logs du timer | `journalctl --user -u fpl-widget-update` |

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

## Limites

- **API non officielle** : l'API FPL n'est pas documentée et peut changer sans préavis.
  À réserver à un usage personnel et non commercial.
- **Pas de compositions officielles** : l'API ne les fournit pas. La probabilité de jouer
  vient du statut de blessure et du temps de jeu de la saison, donc un joueur devenu
  titulaire récemment est sous-estimé.
- **Wayland** : le widget fonctionne, mais sa position et son placement au niveau du
  bureau ne sont garantis que sous X11.
- Les xPts sont une estimation statistique, pas une prédiction.

## Structure

```
fpl_core.py     moteur : données FPL, xPts, optimisation, transferts, matchs, classement
update.py       mise à jour (lancée par le timer ou le bouton ⟳)
widget.py       interface GTK3
install.sh      installation pour l'utilisateur courant
uninstall.sh    désinstallation (--purge supprime aussi les données)
```

Données locales : `~/.local/share/fpl-widget/` (équipe, réglages) et
`~/.cache/fpl-widget/` (photos, logos).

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
