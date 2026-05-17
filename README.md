# Système de Reconnaissance Faciale — Gestion des Présences

## Structure du projet

```
projet_presence/
├── app.py                  ← Serveur principal Flask
├── database.py             ← Gestion base de données
├── reconnaissance.py       ← Module IA (OpenCV + DeepFace)
├── requirements.txt        ← Bibliothèques à installer
├── presences.db            ← Base de données SQLite (auto-créée)
├── photos_eleves/          ← Dossier photos
│   ├── ahmed_b/
│   │   └── photo1.jpg
│   └── sara_m/
│       └── photo1.jpg
└── templates/
    └── index.html          ← Interface web
```
