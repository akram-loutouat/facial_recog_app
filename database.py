import mysql.connector

# ── Configuration MySQL ───────────────────────────────────────────
DB_CONFIG = {
    "host":               "localhost",
    "user":               "root",       # ton utilisateur phpMyAdmin
    "password":           "",           # ton mot de passe (vide par défaut sur XAMPP)
    "database":           "presence_faciale",
    "charset":            "utf8mb4",
    "connection_timeout": 10,           # timeout en secondes
}

def get_connection():
    conn = mysql.connector.connect(**DB_CONFIG)
    conn.ping(reconnect=True, attempts=3, delay=1)   # reconnexion automatique
    return conn

def init_database():
    print("[DB] Connexion MySQL OK — tables déjà créées via phpMyAdmin.")


# ── Fonctions élèves ──────────────────────────────────────────────

def ajouter_eleve(nom, prenom, photo_path=None):
    conn   = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO eleves (nom, prenom, photo_path) VALUES (%s, %s, %s)",
        (nom, prenom, photo_path)
    )
    conn.commit()
    eleve_id = cursor.lastrowid
    cursor.close()
    conn.close()
    print(f"[DB] Élève ajouté : {prenom} {nom} (ID={eleve_id})")
    return eleve_id

def get_tous_eleves():
    conn   = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM eleves ORDER BY nom, prenom")
    eleves = cursor.fetchall()
    cursor.close()
    conn.close()
    return eleves

def get_eleve_par_id(eleve_id):
    conn   = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM eleves WHERE id = %s", (eleve_id,))
    eleve  = cursor.fetchone()
    cursor.close()
    conn.close()
    return eleve


# ── Fonctions cours ───────────────────────────────────────────────

def creer_cours(matiere, professeur, salle=None):
    conn   = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO cours (matiere, professeur, salle) VALUES (%s, %s, %s)",
        (matiere, professeur, salle)
    )
    conn.commit()
    cours_id = cursor.lastrowid
    cursor.close()
    conn.close()
    print(f"[DB] Cours créé : {matiere} (ID={cours_id})")
    return cours_id


# ── Fonctions présences ───────────────────────────────────────────

def enregistrer_presence(eleve_id, cours_id, statut, confiance=None):
    conn   = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO presences (eleve_id, cours_id, statut, confiance) VALUES (%s, %s, %s, %s)",
        (eleve_id, cours_id, statut, confiance)
    )
    conn.commit()
    cursor.close()
    conn.close()

def get_presences_par_cours(cours_id):
    conn   = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT e.nom, e.prenom, p.statut, p.confiance, p.horodatage
        FROM presences p
        JOIN eleves e ON e.id = p.eleve_id
        WHERE p.cours_id = %s
        ORDER BY e.nom, e.prenom
    """, (cours_id,))
    resultats = cursor.fetchall()
    cursor.close()
    conn.close()
    return resultats

def get_statistiques_eleve(eleve_id):
    conn   = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT
            COUNT(*)                AS total,
            SUM(statut = 'present') AS nb_present,
            SUM(statut = 'absent')  AS nb_absent
        FROM presences
        WHERE eleve_id = %s
    """, (eleve_id,))
    stats = cursor.fetchone()
    cursor.close()
    conn.close()
    if stats and stats['total'] and stats['total'] > 0:
        stats['taux_presence'] = round(stats['nb_present'] / stats['total'] * 100, 1)
    else:
        stats['taux_presence'] = 0
    return stats