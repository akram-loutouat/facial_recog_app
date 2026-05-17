from flask import Flask, request, jsonify, render_template
import os
import time
import threading

from database import (
    init_database, ajouter_eleve, get_tous_eleves,
    creer_cours, enregistrer_presence,
    get_presences_par_cours, get_statistiques_eleve
)
from reconnaissance import (
    scanner_webcam, enregistrer_visage, mode_entree,
    run_display_loop, stop_mode_entree
)

app = Flask(__name__)

# ── État global du mode entrée ────────────────────────────────────
_entree_lock  = threading.Lock()
_entree_state = {
    "actif":    False,
    "presents": {},
    "absents":  0,
    "termine":  False,
    "erreur":   None
}

# ── Initialisation ────────────────────────────────────────────────
init_database()

# ── Page principale ───────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

# ── Route : liste des élèves ──────────────────────────────────────
@app.route("/api/eleves", methods=["GET"])
def api_eleves():
    eleves = get_tous_eleves()
    return jsonify({"eleves": eleves, "total": len(eleves)})

# ── Route : ajouter un élève ──────────────────────────────────────
@app.route("/api/eleves", methods=["POST"])
def api_ajouter_eleve():
    data = request.json
    nom    = data.get("nom", "").strip()
    prenom = data.get("prenom", "").strip()
    if not nom or not prenom:
        return jsonify({"erreur": "nom et prenom sont requis"}), 400
    nom_dossier = f"{prenom.lower()}_{nom.lower()}".replace(" ", "_")
    eleve_id = ajouter_eleve(nom, prenom, nom_dossier)
    return jsonify({"message": "Élève ajouté", "id": eleve_id}), 201

# ── Route : créer un cours ────────────────────────────────────────
@app.route("/api/cours", methods=["POST"])
def api_creer_cours():
    data = request.json
    matiere    = data.get("matiere", "").strip()
    professeur = data.get("professeur", "").strip()
    salle      = data.get("salle", "").strip()
    if not matiere or not professeur:
        return jsonify({"erreur": "matiere et professeur requis"}), 400
    cours_id = creer_cours(matiere, professeur, salle)
    return jsonify({"message": "Cours créé", "cours_id": cours_id}), 201

# ── Route : scan rapide ───────────────────────────────────────────
@app.route("/api/scan", methods=["POST"])
def api_scan():
    data     = request.json
    cours_id = data.get("cours_id")
    if not cours_id:
        return jsonify({"erreur": "cours_id requis"}), 400
    eleves = get_tous_eleves()
    if not eleves:
        return jsonify({"erreur": "Aucun élève enregistré"}), 400

    debut = time.time()
    resultats = scanner_webcam(eleves, duree_secondes=5)
    duree = round(time.time() - debut, 1)

    for r in resultats:
        enregistrer_presence(r["eleve_id"], cours_id, r["statut"], r["confiance"])

    nb_presents = sum(1 for r in resultats if r["statut"] == "present")
    nb_absents  = sum(1 for r in resultats if r["statut"] == "absent")

    return jsonify({
        "message":   f"Scan terminé en {duree}s",
        "duree_sec": duree,
        "presents":  nb_presents,
        "absents":   nb_absents,
        "resultats": resultats
    })

# ── Route : mode entrée ───────────────────────────────────────────
# ARCHITECTURE CORRIGÉE :
#   1. Cette route démarre le thread de détection (mode_entree)
#   2. Puis appelle run_display_loop() dans le thread Flask principal
#      → cv2.imshow() s'exécute dans le thread principal ✅
#   3. run_display_loop() est BLOQUANT jusqu'à Q ou fin du timer
#   4. La route répond APRÈS la fermeture de la fenêtre
#
# IMPORTANT : Flask doit tourner en mode NON-threadé pour cette route
# (threaded=False dans app.run, ou on isole via un thread dédié)
# ─────────────────────────────────────────────────────────────────
@app.route("/api/mode_entree", methods=["POST"])
def api_mode_entree():
    global _entree_state

    data     = request.json
    cours_id = data.get("cours_id")
    duree    = data.get("duree_minutes", 10)

    if not cours_id:
        return jsonify({"erreur": "cours_id requis"}), 400
    eleves = get_tous_eleves()
    if not eleves:
        return jsonify({"erreur": "Aucun élève enregistré"}), 400

    with _entree_lock:
        if _entree_state["actif"]:
            return jsonify({"erreur": "Mode entrée déjà actif"}), 400
        _entree_state = {
            "actif":    True,
            "presents": {},
            "absents":  0,
            "termine":  False,
            "erreur":   None
        }

    try:
        # Lance le thread de détection, récupère le dict partagé
        presents = mode_entree(
            eleves, cours_id, enregistrer_presence,
            duree_minutes=duree
        )

        # ✅ Boucle d'affichage dans le thread principal (ici = thread Flask)
        # Bloquant jusqu'à Q ou fin du timer
        run_display_loop()

        with _entree_lock:
            _entree_state["presents"] = presents
            _entree_state["absents"]  = len(eleves) - len(presents)
            _entree_state["actif"]    = False
            _entree_state["termine"]  = True

        return jsonify({
            "message":  "Mode entrée terminé",
            "presents": len(presents),
            "absents":  len(eleves) - len(presents),
            "noms":     list(presents.values())
        })

    except Exception as e:
        print(f"[ERR] mode_entree : {e}")
        with _entree_lock:
            _entree_state["erreur"]  = str(e)
            _entree_state["actif"]   = False
            _entree_state["termine"] = True
        return jsonify({"erreur": str(e)}), 500

# ── Route : statut mode entrée ────────────────────────────────────
@app.route("/api/mode_entree/statut", methods=["GET"])
def api_mode_entree_statut():
    with _entree_lock:
        state = dict(_entree_state)
    return jsonify({
        "actif":    state["actif"],
        "termine":  state["termine"],
        "presents": len(state["presents"]),
        "absents":  state["absents"],
        "noms":     list(state["presents"].values()),
        "erreur":   state["erreur"]
    })

# ── Route : arrêt forcé du mode entrée ───────────────────────────
@app.route("/api/mode_entree/stop", methods=["POST"])
def api_mode_entree_stop():
    stop_mode_entree()
    return jsonify({"message": "Arrêt demandé"})

# ── Route : rapport d'un cours ────────────────────────────────────
@app.route("/api/rapport/<int:cours_id>", methods=["GET"])
def api_rapport(cours_id):
    presences = get_presences_par_cours(cours_id)
    return jsonify({"cours_id": cours_id, "presences": presences})

# ── Route : statistiques d'un élève ──────────────────────────────
@app.route("/api/stats/<int:eleve_id>", methods=["GET"])
def api_stats(eleve_id):
    stats = get_statistiques_eleve(eleve_id)
    return jsonify(stats)

# ── Lancement ─────────────────────────────────────────────────────
if __name__ == "__main__":
    os.makedirs("photos_eleves", exist_ok=True)
    print("=" * 50)
    print("  Système de présences — démarrage")
    print("  Ouvrir : http://localhost:5000")
    print("=" * 50)
    # threaded=False OBLIGATOIRE pour que cv2.imshow
    # s'exécute dans le thread principal de Flask
    app.run(debug=True, port=5000, use_reloader=False, threaded=False)
