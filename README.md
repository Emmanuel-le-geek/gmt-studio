# GMT Studio — Suite de Production Gabon Media Time

Application desktop Windows modulaire développée en Python (**PyQt6 + Pillow**) et compilable en exécutable autonome (`GMT_Studio.exe`) via **PyInstaller**.

## Structure modulaire

```text
.
├── main.py                     # Point d'entrée de l'application Qt
├── build.bat                   # Script PyInstaller + Inno Setup (exe + installeur)
├── build_setup.bat             # Script dédié à la génération de l'installeur Inno Setup
├── installer.iss               # Configuration Inno Setup -> output\Setup_GMT_Studio.exe
├── requirements.txt            # Dépendances Python (PyQt6, Pillow, PyInstaller)
├── assets/
│   ├── gmt_studio.ico          # Icône Windows de l'exécutable
│   ├── gmt_studio.png          # Icône applicative haute résolution
│   ├── micro_trottoir_logo.png # Logo officiel Micro Trottoir
│   └── cadres/                 # Cadres PNG transparents pour Module 2 (Habillage VôVô...)
├── core/
│   ├── config.py               # Sauvegarde des préférences utilisateur (%APPDATA%\GMTStudio)
│   ├── modules_registry.py     # Registre central des modules affichés sur l'accueil
│   ├── photo_frame_renderer.py # Moteur d'habillage photo pleine résolution (Module 2)
│   ├── synthe_renderer.py      # Moteur de rendu RGBA haute précision (Module 1)
│   └── theme.py                # Palette GMT (#121212, #1E1E1E, #0E8A68) & QSS
└── ui/
    ├── main_window.py          # Fenêtre principale, barre supérieure et navigation
    ├── home_view.py            # Hub d'accueil avec cartes de sélection
    ├── synthe_view.py          # Module 1 : Générateur de Synthés TV
    ├── photo_frame_view.py     # Module 2 : Habillage Photo Invités (VôVô)
    └── widgets/
        ├── frame_canvas.py     # Aperçu interactif (glisser + molette zoom)
        ├── module_card.py      # Composant carte module (actif / prochainement)
        └── preview_canvas.py   # Aperçu 16:9 temps réel sur damier transparent
```

## Lancer en mode développement

```powershell
pip install -r requirements.txt
python main.py
```

## Compiler en `.exe` autonome et créer l'installeur Windows

Double-cliquez sur `build.bat` ou exécutez-le depuis un terminal :

```bat
build.bat
```

1. L'exécutable autonome est généré dans `dist\GMT_Studio.exe`.
2. L'installeur Windows est généré dans `output\Setup_GMT_Studio.exe` (via `build_setup.bat` et `installer.iss`).
3. Pour recompiler uniquement l'installeur sans relancer PyInstaller :

```bat
build_setup.bat
```

## Ajouter un nouveau module (Module 2, Module 3, …)

1. Créez votre vue dans `ui/mon_module_view.py` (en héritant de `QWidget`).
2. Ouvrez `core/modules_registry.py` et remplacez l'entrée `module_2` (ou ajoutez une `ModuleDefinition`) avec `status="active"`, `badge="ACTIF"` et `factory=_create_mon_module_view`.
3. Le hub d'accueil et la barre de navigation `"← Accueil"` prendront automatiquement en charge la nouvelle vue.
