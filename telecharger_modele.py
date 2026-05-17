"""
telecharger_modele.py
Lance ce script UNE SEULE FOIS avant de démarrer app.py.
Il télécharge le modèle ArcFace (~500MB) et le met en cache.
Après ça, app.py démarre instantanément.
"""

print("=" * 55)
print("  Téléchargement du modèle ArcFace...")
print("  (environ 500MB — une seule fois)")
print("=" * 55)

import numpy as np
from deepface import DeepFace

# Image noire factice pour forcer le téléchargement du modèle
img_test = np.zeros((224, 224, 3), dtype=np.uint8)

try:
    DeepFace.represent(
        img_path         = img_test,
        model_name       = "ArcFace",
        detector_backend = "skip",
        enforce_detection = False
    )
    print("\n✅ Modèle ArcFace prêt !")
    print("   Tu peux maintenant lancer : python app.py")
except Exception as e:
    print(f"\n⚠ Erreur : {e}")
    print("   Vérifie ta connexion internet et relance.")
