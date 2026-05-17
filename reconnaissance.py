"""
reconnaissance.py — Reconnaissance faciale professionnelle via DeepFace
Modèle : ArcFace (le plus précis) + détecteur opencv (rapide sur CPU)
"""

import os
import cv2
import numpy as np
import threading
import time

# ── Config ─────────────────────────────────────────────────────────────────────
PHOTOS_DIR    = "photos_eleves"
MODELE = "Facenet"
DETECTEUR     = "mtcnn"        # rapide sur CPU sans GPU
                                # Alternatives si GPU : "retinaface", "mtcnn"
SEUIL_COSINE  = 0.45        # 0.40=strict | 0.50=équilibré | 0.60=permissif

DETECTOR_CV   = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

# ── État partagé entre threads ─────────────────────────────────────────────────
_stop_flag     = False
_frame_lock    = threading.Lock()
_current_frame = None


def stop_mode_entree():
    """Appelé depuis la route /api/mode_entree/stop pour forcer l'arrêt."""
    global _stop_flag
    _stop_flag = True


def run_display_loop():
    """
    Boucle d'affichage cv2 — DOIT tourner dans le thread principal Flask.
    Bloquante jusqu'à Q pressé ou fin naturelle de la détection.
    """
    global _stop_flag
    while not _stop_flag:
        with _frame_lock:
            frame = _current_frame.copy() if _current_frame is not None else None
        if frame is not None:
            cv2.imshow("Mode Entree — DeepFace ArcFace", frame)
        if cv2.waitKey(30) & 0xFF == ord("q"):
            _stop_flag = True
            break
    cv2.destroyAllWindows()


# ══════════════════════════════════════════════════════════════════════════════
#  CHARGEMENT DES EMBEDDINGS DE RÉFÉRENCE
# ══════════════════════════════════════════════════════════════════════════════

_cache_embeddings = None

def charger_embeddings(eleves_db, forcer=False):
    global _cache_embeddings
    if _cache_embeddings is not None and not forcer:
        return _cache_embeddings

    from deepface import DeepFace

    base = {}
    for eleve in eleves_db:
        if not eleve.get("photo_path"):
            continue
        dossier = os.path.join(PHOTOS_DIR, eleve["photo_path"])
        if not os.path.exists(dossier):
            print(f"[IA] ⚠ Dossier introuvable : {dossier}")
            continue

        embeddings = []
        for fichier in os.listdir(dossier):
            if not fichier.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            chemin = os.path.join(dossier, fichier)
            try:
                rep = DeepFace.represent(
                    img_path          = chemin,
                    model_name        = MODELE,
                    detector_backend  = DETECTEUR,
                    enforce_detection = False
                )
                if rep:
                    embeddings.append(np.array(rep[0]["embedding"]))
                    print(f"[IA] ✅ Embedding OK : {eleve['prenom']} {eleve['nom']} ({fichier})")
            except Exception as e:
                print(f"[IA] ⚠ Erreur embedding {fichier} : {e}")

        if embeddings:
            base[eleve["id"]] = {
                "nom":        f"{eleve['prenom']} {eleve['nom']}",
                "embeddings": embeddings
            }

    _cache_embeddings = base
    print(f"[IA] Base chargée : {len(base)} élève(s)")
    return base


# ══════════════════════════════════════════════════════════════════════════════
#  COMPARAISON : visage détecté → qui est-ce ?
# ══════════════════════════════════════════════════════════════════════════════

def cosine_distance(a, b):
    a, b = np.array(a), np.array(b)
    return 1 - np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9)


def identifier_visage(img_crop_bgr, base):
    from deepface import DeepFace

    meilleur_id    = None
    meilleur_nom   = "Inconnu"
    meilleure_dist = 999.0

    try:
        rep = DeepFace.represent(
            img_path          = img_crop_bgr,
            model_name        = MODELE,
            detector_backend  = "skip",
            enforce_detection = False
        )
        if not rep:
            return None, "Inconnu", 0

        emb_scan = np.array(rep[0]["embedding"])

        for eleve_id, info in base.items():
            for emb_ref in info["embeddings"]:
                dist = cosine_distance(emb_scan, emb_ref)
                if dist < meilleure_dist:
                    meilleure_dist = dist
                    meilleur_id    = eleve_id
                    meilleur_nom   = info["nom"]

        print(f"[DEBUG] Meilleur match : {meilleur_nom} | distance={meilleure_dist:.3f} | seuil={SEUIL_COSINE}")

        if meilleure_dist < SEUIL_COSINE:
            confiance = round((1 - meilleure_dist) * 100, 1)
            return meilleur_id, meilleur_nom, confiance
        else:
            print(f"[IA] ❌ Rejeté ({meilleure_dist:.3f} > {SEUIL_COSINE})")
            return None, "Inconnu", 0

    except Exception as e:
        print(f"[IA] ⚠ Erreur identification : {e}")
        return None, "Inconnu", 0


# ══════════════════════════════════════════════════════════════════════════════
#  DÉTECTION DES VISAGES
# ══════════════════════════════════════════════════════════════════════════════

def detecter_visages(img_bgr):
    try:
        from deepface import DeepFace
        faces = DeepFace.extract_faces(
            img_path          = img_bgr,
            detector_backend  = DETECTEUR,
            enforce_detection = False
        )
        crops = []
        for face in faces:
            region = face.get("facial_area", {})
            x, y, w, h = region.get("x",0), region.get("y",0), region.get("w",0), region.get("h",0)
            if w > 30 and h > 30:
                crop = img_bgr[y:y+h, x:x+w]
                if crop.size > 0:
                    crops.append((crop, (x, y, w, h)))
        return crops
    except Exception:
        gray    = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        visages = DETECTOR_CV.detectMultiScale(gray, 1.1, 5, minSize=(80, 80))
        return [(img_bgr[y:y+h, x:x+w], (x,y,w,h)) for (x,y,w,h) in visages]


# ══════════════════════════════════════════════════════════════════════════════
#  SCANNER WEBCAM (scan rapide 5s)
# ══════════════════════════════════════════════════════════════════════════════

def scanner_image(image_path, eleves_db):
    base         = charger_embeddings(eleves_db)
    resultats    = []
    reconnus_ids = set()

    img = cv2.imread(image_path)
    if img is None or not base:
        for eleve in eleves_db:
            resultats.append({"eleve_id": eleve["id"], "nom": f"{eleve['prenom']} {eleve['nom']}", "statut": "absent", "confiance": 0})
        return resultats

    crops = detecter_visages(img)
    print(f"[IA] {len(crops)} visage(s) détecté(s)")

    for crop, _ in crops:
        eleve_id, nom, confiance = identifier_visage(crop, base)
        if eleve_id is not None:
            reconnus_ids.add(eleve_id)
            resultats.append({"eleve_id": eleve_id, "nom": nom, "statut": "present", "confiance": confiance})
            print(f"[IA] ✅ Présent : {nom} ({confiance}%)")

    for eleve in eleves_db:
        if eleve["id"] not in reconnus_ids:
            resultats.append({"eleve_id": eleve["id"], "nom": f"{eleve['prenom']} {eleve['nom']}", "statut": "absent", "confiance": 0})

    return resultats


def scanner_webcam(eleves_db, duree_secondes=5):
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERR] Webcam non disponible")
        return []

    start = time.time()
    while time.time() - start < duree_secondes:
        ret, frame = cap.read()
        if not ret:
            break
        restant = int(duree_secondes - (time.time() - start))
        cv2.putText(frame, f"Scan dans {restant}s — ne bougez plus",
                    (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 200, 255), 2)
        cv2.imshow("Reconnaissance en cours...", frame)
        cv2.waitKey(1)

    ret, frame = cap.read()
    cap.release()
    cv2.destroyAllWindows()

    if not ret or frame is None:
        return []

    temp_path = "temp_scan.jpg"
    cv2.imwrite(temp_path, frame)
    resultats = scanner_image(temp_path, eleves_db)
    if os.path.exists(temp_path):
        os.remove(temp_path)
    return resultats


# ══════════════════════════════════════════════════════════════════════════════
#  MODE ENTRÉE
#  - La détection tourne dans un thread secondaire
#  - L'affichage (cv2.imshow) se fait via run_display_loop() dans le thread principal
# ══════════════════════════════════════════════════════════════════════════════

def mode_entree(eleves_db, cours_id, enregistrer_fn, duree_minutes=10):
    global _stop_flag, _current_frame

    _stop_flag     = False
    _current_frame = None

    base = charger_embeddings(eleves_db)
    if not base:
        print("[ERR] Aucune référence chargée.")
        _stop_flag = True
        return {}

    presents           = {}
    derniere_detection = {}
    COOLDOWN           = 8
    frame_count        = 0

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[ERR] Webcam non disponible")
        _stop_flag = True
        return {}

    print("[CAM] Mode entrée démarré — appuyez sur Q pour terminer.")
    fin = time.time() + duree_minutes * 60

    def detection_loop():
        nonlocal frame_count
        global _stop_flag, _current_frame

        while not _stop_flag and time.time() < fin:
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1

            if frame_count % 10 == 0:
                crops      = detecter_visages(frame)
                maintenant = time.time()

                for crop, (x, y, w, h) in crops:
                    eleve_id, nom, confiance = identifier_visage(crop, base)

                    if eleve_id is not None and (maintenant - derniere_detection.get(eleve_id, 0)) > COOLDOWN:
                        couleur = (0, 255, 0)
                        if eleve_id not in presents:
                            presents[eleve_id] = nom
                            enregistrer_fn(eleve_id, cours_id, "present", confiance)
                            print(f"[IA] ✅ Présent : {nom} ({confiance}%)")
                        derniere_detection[eleve_id] = maintenant
                        cv2.putText(frame, f"{nom} ✓ {confiance}%", (x, y-10),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0,255,0), 2)
                    else:
                        couleur = (0, 0, 255)
                        cv2.putText(frame, "Inconnu", (x, y-10),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, couleur, 2)

                    cv2.rectangle(frame, (x, y), (x+w, y+h), couleur, 2)

            cv2.putText(frame, f"Presents: {len(presents)}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255,255,255), 2)
            cv2.putText(frame, "Q = terminer", (10, frame.shape[0]-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200,200,200), 1)

            with _frame_lock:
                _current_frame = frame.copy()

        cap.release()

        # Enregistrer les absents
        for eleve in eleves_db:
            if eleve["id"] not in presents:
                enregistrer_fn(eleve["id"], cours_id, "absent", 0)
                print(f"[IA] ❌ Absent : {eleve['prenom']} {eleve['nom']}")

        print(f"[IA] Détection terminée — {len(presents)} présent(s)")
        _stop_flag = True   # signal à run_display_loop() de s'arrêter

    t = threading.Thread(target=detection_loop, daemon=True)
    t.start()

    # Retourne immédiatement — app.py appellera run_display_loop() ensuite
    return presents


# ══════════════════════════════════════════════════════════════════════════════
#  ENREGISTRER UN VISAGE
# ══════════════════════════════════════════════════════════════════════════════

def enregistrer_visage(eleve_id, nom_dossier, source="webcam"):
    global _cache_embeddings
    _cache_embeddings = None

    dossier      = os.path.join(PHOTOS_DIR, nom_dossier)
    os.makedirs(dossier, exist_ok=True)
    chemin_photo = os.path.join(dossier, "photo1.jpg")

    if source == "webcam":
        cap = cv2.VideoCapture(0)
        print("[CAM] Centrez votre visage — ESPACE pour capturer, Q pour annuler.")
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            h, w   = frame.shape[:2]
            cx, cy = w//2, h//2
            cv2.rectangle(frame, (cx-100, cy-130), (cx+100, cy+130), (0,255,0), 2)
            cv2.putText(frame, "Centrez votre visage — ESPACE pour capturer",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)
            cv2.imshow("Enregistrement", frame)
            key = cv2.waitKey(1)
            if key == 32:
                cv2.imwrite(chemin_photo, frame)
                print(f"[CAM] ✅ Photo sauvegardée : {chemin_photo}")
                break
            elif key == ord("q"):
                break
        cap.release()
        cv2.destroyAllWindows()
    else:
        import shutil
        shutil.copy(source, chemin_photo)
        print(f"[CAM] ✅ Photo copiée : {chemin_photo}")

    return chemin_photo