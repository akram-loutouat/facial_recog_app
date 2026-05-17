"""
debug_seuil.py — Lance ce script AVANT tout pour trouver le bon seuil LBPH.

Usage :
  python debug_seuil.py

Il va :
  1. Charger tes photos de référence + augmentation
  2. Ouvrir la webcam en live
  3. Afficher EN TEMPS RÉEL la distance LBPH brute pour chaque visage détecté
  4. Tu notes les distances quand C'EST TOI vs quand c'est une mauvaise personne
  5. Tu règles SEUIL_LBPH dans reconnaissance.py en conséquence
"""

import cv2
import numpy as np
import os

PHOTOS_DIR = "photos_eleves"
DETECTOR   = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


def pretraiter(visage):
    return cv2.equalizeHist(visage)


def augmenter(visage):
    variants = [visage]
    h, w = visage.shape
    center = (w // 2, h // 2)

    variants.append(cv2.flip(visage, 1))

    for alpha in [0.75, 1.25, 1.5]:
        adj = np.clip(visage.astype(np.float32) * alpha, 0, 255).astype(np.uint8)
        variants.append(adj)
        variants.append(cv2.flip(adj, 1))

    for angle in [-15, -8, 8, 15]:
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(visage, M, (w, h))
        variants.append(rot)
        variants.append(cv2.flip(rot, 1))

    for scale in [0.85, 1.15]:
        M = cv2.getRotationMatrix2D(center, 0, scale)
        variants.append(cv2.warpAffine(visage, M, (w, h)))

    variants.append(cv2.GaussianBlur(visage, (3, 3), 0))

    for tx, ty in [(-10, 0), (10, 0), (0, -10), (0, 10)]:
        M = np.float32([[1, 0, tx], [0, 1, ty]])
        variants.append(cv2.warpAffine(visage, M, (w, h)))

    return variants


def charger_et_entrainer():
    images, labels, id_to_info = [], [], {}

    if not os.path.exists(PHOTOS_DIR):
        print(f"[ERR] Dossier '{PHOTOS_DIR}' introuvable. Lance depuis le dossier du projet.")
        return None, {}

    eleve_id = 0
    for nom_dossier in os.listdir(PHOTOS_DIR):
        dossier = os.path.join(PHOTOS_DIR, nom_dossier)
        if not os.path.isdir(dossier):
            continue
        eleve_id += 1
        nb = 0
        for fichier in os.listdir(dossier):
            if not fichier.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                continue
            img = cv2.imread(os.path.join(dossier, fichier))
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            visages = DETECTOR.detectMultiScale(gray, 1.1, 5, minSize=(50, 50))
            if len(visages) == 0:
                print(f"  ⚠ Aucun visage dans {fichier}")
                continue
            x, y, w, h = max(visages, key=lambda v: v[2]*v[3])
            v = cv2.resize(gray[y:y+h, x:x+w], (200, 200))
            v = pretraiter(v)
            for aug in augmenter(v):
                images.append(aug)
                labels.append(eleve_id)
            nb += len(augmenter(v))
            id_to_info[eleve_id] = nom_dossier
        if nb:
            print(f"[OK] {nom_dossier} → {nb} variante(s)")

    if not images:
        print("[ERR] Aucune image chargée.")
        return None, {}

    rec = cv2.face.LBPHFaceRecognizer_create(radius=2, neighbors=8, grid_x=8, grid_y=8)
    rec.train(images, np.array(labels))
    print(f"\n[OK] Modèle entraîné : {len(images)} images, {len(id_to_info)} personne(s)\n")
    return rec, id_to_info


def main():
    print("=" * 55)
    print("  OUTIL DE CALIBRATION DU SEUIL LBPH")
    print("  → Regarde les distances affichées à l'écran")
    print("  → Note ta distance quand C'EST TOI")
    print("  → Note la distance quand c'est UNE AUTRE PERSONNE")
    print("  → SEUIL idéal = (ta_distance + autre_distance) / 2")
    print("  → Appuie sur Q pour quitter")
    print("=" * 55)

    rec, id_to_info = charger_et_entrainer()
    if rec is None:
        return

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERR] Webcam non disponible.")
        return

    distances_historique = []

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray    = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        visages = DETECTOR.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))

        for (x, y, w, h) in visages:
            v = cv2.resize(gray[y:y+h, x:x+w], (200, 200))
            v = pretraiter(v)

            eleve_id, distance = rec.predict(v)
            distances_historique.append(round(distance, 1))
            nom = id_to_info.get(eleve_id, "?")

            # Couleur selon distance
            if distance < 80:
                couleur = (0, 255, 0)      # vert : très sûr
                label   = f"{nom}  dist={distance:.0f} [FIABLE]"
            elif distance < 110:
                couleur = (0, 200, 255)    # jaune : limite
                label   = f"{nom}  dist={distance:.0f} [LIMITE]"
            else:
                couleur = (0, 0, 255)      # rouge : inconnu probable
                label   = f"??? dist={distance:.0f} [INCONNU]"

            cv2.rectangle(frame, (x, y), (x+w, y+h), couleur, 2)
            cv2.putText(frame, label, (x, y-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, couleur, 2)

            # Affiche aussi dans le terminal
            print(f"  → {label}")

        # Légende
        cv2.putText(frame, "Vert < 80 | Jaune 80-110 | Rouge > 110",
                    (10, frame.shape[0] - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200,200,200), 1)
        cv2.putText(frame, "Q = quitter",
                    (10, frame.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200,200,200), 1)

        cv2.imshow("Calibration LBPH", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

    if distances_historique:
        print("\n" + "=" * 40)
        print(f"  Distances observées : {distances_historique[-20:]}")
        print(f"  Min : {min(distances_historique):.1f}")
        print(f"  Max : {max(distances_historique):.1f}")
        print(f"  Moyenne : {sum(distances_historique)/len(distances_historique):.1f}")
        print("\n  → Règle SEUIL_LBPH dans reconnaissance.py")
        print("    à mi-chemin entre ta distance (toi reconnu)")
        print("    et la distance d'un inconnu.")
        print("=" * 40)


if __name__ == "__main__":
    main()