# Changelog

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ;
numérotation [SemVer](https://semver.org/lang/fr/).

## [1.0.0] - 2026-12-31

### Ajouté
- Onglet **Managers** : l'équipe de n'importe quel manager par son ID ou son lien
  (points réels, rangs, chip, transfert et capitaine conseillés), 8 équipes mémorisées.
- **Précision du modèle** : xPts de tous les joueurs notés à chaque deadline puis comparés
  aux points réels (onglet Suivi, `update.py --calibration`).
- **Journal** tournant : `~/.local/share/fpl-widget/logs/update.log` et `widget.log`.
- **Accessibilité** : contraste WCAG AA, taille du texte (100/115/130 %), contraste
  renforcé, raccourcis clavier (Alt+1…6, Échap, F5, Ctrl+,).
- Vérification du format de l'API : un champ renommé par FPL donne un message clair.
- Paquet **.deb** et publication automatique des releases GitHub.
- README en anglais.
- `update.py --version`.

### Modifié
- `widget.py` découpé en paquet `fplw/` (un module par onglet, feuille de style à part).
- Chargement d'une équipe 2 × plus rapide (réutilise les données de moins de 2 h).
- Gris secondaires plus clairs (contraste 4,5:1 minimum).

### Corrigé
- Une erreur 404 (ID inconnu) n'est plus retentée trois fois : 0,7 s au lieu de 6 s.
- Avertissements PyGI à l'import de l'interface hors de `widget.py`.

### Qualité
- 58 tests hors ligne sur de vraies réponses de l'API enregistrées, test de l'interface
  sous Xvfb ; CI GitHub Actions (flake8, tests, image Docker).

## [0.3.0] - 2026-12-28

### Ajouté
- Image Docker multi-étapes (utilisateur non root) et `docker-compose.yml` : service de
  mise à jour et widget, volumes nommés, D-Bus en option.

## [0.2.0] - 2026-12-25

### Ajouté
- Fiche joueur au clic, onglet Suivi (points réels contre prévus), notification avant la
  deadline, alertes de prix, titularisations récentes, réglages (⚙), tests.

### Corrigé
- Changement de saison (archivage de l'ancienne équipe), hauteur sur petits écrans,
  erreurs de mise à jour affichées dans une bannière.

## [0.1.0] - 2026-12-25

### Ajouté
- Première version : équipe d'inspiration, xPts selon le barème FPL, un transfert par
  journée planifié sur plusieurs journées, vues terrain et liste, onglets Matchs,
  Classement et Différentiels, mise à jour par timer systemd.

[1.0.0]: https://github.com/hamzataougar/fpl_widget/releases/tag/v1.0.0
[0.3.0]: https://github.com/hamzataougar/fpl_widget/commit/662d849
[0.2.0]: https://github.com/hamzataougar/fpl_widget/commit/93d779b
[0.1.0]: https://github.com/hamzataougar/fpl_widget/commit/180a08c
