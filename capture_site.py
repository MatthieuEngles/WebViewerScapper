#!/usr/bin/env python3
"""
Point d'entrée principal de l'outil de capture de screenshots.

Usage:
    python capture_site.py -i              # Mode interactif
    python capture_site.py                 # Capture avec config par défaut
    python capture_site.py --dry-run       # Voir les URLs sans capturer
    python capture_site.py --help          # Aide
"""

import sys
from pathlib import Path

# Ajouter le dossier src au path
sys.path.insert(0, str(Path(__file__).parent))

from src.cli import main

if __name__ == "__main__":
    main()
