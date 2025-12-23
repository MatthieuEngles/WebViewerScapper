# Screenshot Capture Tool

Outil CLI de capture automatique de screenshots de sites web avec support de l'authentification et du crawling intelligent.

## Fonctionnalités

- **Crawling intelligent** : Découvre automatiquement toutes les pages du site
- **Support des ancres** : Capture les onglets/tabs (`#section`)
- **Authentification** : Formulaire Django, HTTP Basic Auth, Token
- **Multi-viewports** : Desktop, tablet, mobile
- **CLI interactive** : Menu avec Rich pour une utilisation simplifiée
- **Exclusions regex** : Ignore admin, API, static, etc.
- **Rapport JSON** : Détails de chaque capture

## Installation

```bash
# Cloner le projet
git clone <repo-url>
cd WebViewerScapper

# Installer les dépendances
pip install -r requirements.txt

# Installer le navigateur Playwright
playwright install chromium
```

## Configuration

1. Copier le fichier d'exemple :
```bash
cp screenshot_config.example.yaml screenshot_config.yaml
```

2. Éditer `screenshot_config.yaml` :
```yaml
site:
  base_url: "http://localhost:8000"  # URL de votre site
  max_pages: 100

viewports:
  desktop:
    width: 1920
    height: 1080
    enabled: true
  mobile:
    width: 375
    height: 812
    enabled: false

auth:
  enabled: true  # Activer si authentification requise
  login_url: "/accounts/login/"
  username_field: "username"
  password_field: "password"
```

3. Configurer les credentials (optionnel) :
```bash
# Créer un fichier .env
echo "SCREENSHOT_USERNAME=votre_user" >> .env
echo "SCREENSHOT_PASSWORD=votre_password" >> .env

# Activer direnv
direnv allow
```

## Utilisation

### Mode interactif (recommandé)
```bash
python capture_site.py -i
```

### Commandes directes

```bash
# Capture complète du site
python capture_site.py

# Voir les URLs sans capturer (dry-run)
python capture_site.py --dry-run

# Capturer uniquement certaines pages
python capture_site.py --include /,/about/,/contact/

# Changer de viewport
python capture_site.py --viewport mobile
python capture_site.py --viewport all

# Forcer l'authentification
python capture_site.py --auth

# Mode debug (voir le navigateur)
python capture_site.py --no-headless

# Spécifier un autre fichier de config
python capture_site.py -c ma_config.yaml

# Changer l'URL de base
python capture_site.py --url https://monsite.com
```

### Options disponibles

| Option | Description |
|--------|-------------|
| `-i, --interactive` | Mode interactif avec menu |
| `-c, --config PATH` | Fichier de configuration YAML |
| `--url TEXT` | URL de base (override config) |
| `-o, --output TEXT` | Dossier de sortie |
| `--viewport TEXT` | Viewport (desktop/tablet/mobile/all) |
| `--dry-run` | Liste les URLs sans capturer |
| `--auth` | Forcer l'authentification |
| `--no-auth` | Désactiver l'authentification |
| `--include TEXT` | URLs spécifiques (séparées par virgules) |
| `--exclude TEXT` | Patterns à exclure (séparés par virgules) |
| `-v, --verbose` | Mode verbeux |
| `--report PATH` | Chemin du rapport JSON |
| `--no-headless` | Afficher le navigateur |

## Structure des fichiers

```
WebViewerScapper/
├── capture_site.py          # Point d'entrée CLI
├── screenshot_config.yaml   # Configuration
├── requirements.txt         # Dépendances
├── pyproject.toml          # Config projet Python
├── .env                    # Credentials (non versionné)
├── .envrc                  # Config direnv (non versionné)
├── src/
│   ├── __init__.py
│   ├── config.py           # Gestion configuration YAML
│   ├── auth.py             # Authentification
│   ├── capture.py          # Crawler + capture Playwright
│   └── cli.py              # CLI interactive Rich + Click
└── screenshots/            # Dossier de sortie (non versionné)
    ├── desktop/
    │   ├── index.png
    │   ├── accounts_profile.png
    │   └── ...
    └── report.json
```

## Rapport JSON

Après chaque capture, un rapport est généré dans `screenshots/report.json` :

```json
{
  "start_time": "2025-12-23T15:11:00",
  "end_time": "2025-12-23T15:11:18",
  "total_duration_seconds": 18.27,
  "summary": {
    "total_captures": 11,
    "successful": 11,
    "failed": 0
  },
  "successful_captures": [
    {
      "url": "/accounts/profile/#pitch",
      "viewport": "desktop",
      "file_path": "screenshots/desktop/accounts_profile__pitch.png",
      "file_size_bytes": 129409,
      "duration_seconds": 1.16
    }
  ]
}
```

## Exclusions par défaut

Le fichier de config exclut par défaut :
- `/admin/*` - Admin Django
- `/api/*` - Endpoints API
- `/static/*`, `/media/*` - Fichiers statiques
- `*?*` - URLs avec query strings
- `*/logout/` - Pages de déconnexion

## Stack technique

- **Python 3.10+**
- **Playwright** - Automatisation navigateur
- **Rich** - Interface CLI colorée
- **Click** - Parsing arguments CLI
- **PyYAML** - Configuration

## Licence

MIT
