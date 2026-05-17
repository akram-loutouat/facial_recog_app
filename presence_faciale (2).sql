-- ============================================================
--  Système de gestion des présences — Reconnaissance faciale
--  Base de données MySQL — à importer dans phpMyAdmin
--  Auteur  : Projet étudiant
--  Version : 1.0
-- ============================================================

CREATE DATABASE IF NOT EXISTS `presence_faciale`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `presence_faciale`;

-- ============================================================
--  TABLE 1 : eleves
--  Stocke les informations de chaque élève de la classe
-- ============================================================
CREATE TABLE IF NOT EXISTS `eleves` (
  `id`          INT(11)      NOT NULL AUTO_INCREMENT,
  `nom`         VARCHAR(100) NOT NULL,
  `prenom`      VARCHAR(100) NOT NULL,
  `photo_path`  VARCHAR(255)     NULL COMMENT 'Chemin vers le dossier de photos ex: ahmed_b',
  `date_ajout`  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
--  TABLE 2 : cours
--  Chaque séance de cours créée par le professeur
-- ============================================================
CREATE TABLE IF NOT EXISTS `cours` (
  `id`          INT(11)      NOT NULL AUTO_INCREMENT,
  `matiere`     VARCHAR(150) NOT NULL,
  `professeur`  VARCHAR(150) NOT NULL,
  `salle`       VARCHAR(50)      NULL,
  `date_cours`  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- ============================================================
--  TABLE 3 : presences
--  Résultat du scan pour chaque élève et chaque cours
-- ============================================================
CREATE TABLE IF NOT EXISTS `presences` (
  `id`          INT(11)      NOT NULL AUTO_INCREMENT,
  `eleve_id`    INT(11)      NOT NULL,
  `cours_id`    INT(11)      NOT NULL,
  `statut`      ENUM('present','absent') NOT NULL,
  `confiance`   FLOAT            NULL COMMENT 'Score de confiance IA entre 0 et 100',
  `horodatage`  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_presence_eleve` FOREIGN KEY (`eleve_id`) REFERENCES `eleves`(`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_presence_cours` FOREIGN KEY (`cours_id`) REFERENCES `cours`(`id`)  ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;





-- ============================================================
--  DONNÉES DE TEST — 10 élèves fictifs
-- ============================================================
INSERT INTO `eleves` (`nom`, `prenom`, `photo_path`) VALUES
  ('Benali',    'Ahmed',   'ahmed_b'),
  ('Moussaoui', 'Sara',    'sara_m'),
  ('Kadiri',    'Youssef', 'youssef_k'),
  ('Zahraoui',  'Fatima',  'fatima_z'),
  ('Lahlou',    'Omar',    'omar_l'),
  ('Rami',      'Nadia',   'nadia_r'),
  ('Tazi',      'Karim',   'karim_t'),
  ('Hassani',   'Leila',   'leila_h'),
  ('Daoudi',    'Amine',   'amine_d'),
  ('Ouali',     'Rim',     'rim_o');


-- ============================================================
--  DONNÉES DE TEST — 3 cours fictifs
-- ============================================================
INSERT INTO `cours` (`matiere`, `professeur`, `salle`, `date_cours`) VALUES
  ('Mathématiques',      'Prof. Alaoui',   'B12', '2025-05-01 08:00:00'),
  ('Informatique',       'Prof. Benkirane', 'A04', '2025-05-01 10:00:00'),
  ('Physique-Chimie',    'Prof. Chraibi',  'C08', '2025-05-02 09:00:00');


-- ============================================================
--  DONNÉES DE TEST — présences pour le cours 1 (Maths)
-- ============================================================
INSERT INTO `presences` (`eleve_id`, `cours_id`, `statut`, `confiance`) VALUES
  (1,  1, 'present', 96.5),
  (2,  1, 'present', 91.2),
  (3,  1, 'absent',   0.0),
  (4,  1, 'present', 88.7),
  (5,  1, 'present', 94.1),
  (6,  1, 'present', 89.3),
  (7,  1, 'absent',   0.0),
  (8,  1, 'present', 92.8),
  (9,  1, 'present', 97.0),
  (10, 1, 'present', 85.4);


-- ============================================================
--  DONNÉES DE TEST — présences pour le cours 2 (Informatique)
-- ============================================================
INSERT INTO `presences` (`eleve_id`, `cours_id`, `statut`, `confiance`) VALUES
  (1,  2, 'present', 93.0),
  (2,  2, 'absent',   0.0),
  (3,  2, 'present', 90.5),
  (4,  2, 'present', 87.2),
  (5,  2, 'absent',   0.0),
  (6,  2, 'present', 95.1),
  (7,  2, 'present', 88.6),
  (8,  2, 'present', 91.4),
  (9,  2, 'absent',   0.0),
  (10, 2, 'present', 86.9);


-- ============================================================
--  VUES UTILES — pour les rapports phpMyAdmin
-- ============================================================

-- Vue 1 : Liste complète des présences avec noms
CREATE OR REPLACE VIEW `vue_presences_detail` AS
SELECT
  p.id                                  AS presence_id,
  e.prenom                              AS prenom_eleve,
  e.nom                                 AS nom_eleve,
  c.matiere,
  c.professeur,
  c.salle,
  p.statut,
  ROUND(p.confiance, 1)                 AS confiance_pct,
  DATE_FORMAT(c.date_cours, '%d/%m/%Y') AS date_cours,
  DATE_FORMAT(p.horodatage, '%H:%i:%s') AS heure_scan
FROM `presences` p
JOIN `eleves` e ON e.id = p.eleve_id
JOIN `cours`  c ON c.id = p.cours_id
ORDER BY c.date_cours DESC, e.nom, e.prenom;


-- Vue 2 : Taux de présence par élève
CREATE OR REPLACE VIEW `vue_stats_eleves` AS
SELECT
  e.id                                                          AS eleve_id,
  e.prenom,
  e.nom,
  COUNT(p.id)                                                   AS total_cours,
  SUM(p.statut = 'present')                                     AS nb_present,
  SUM(p.statut = 'absent')                                      AS nb_absent,
  ROUND(SUM(p.statut = 'present') / COUNT(p.id) * 100, 1)      AS taux_presence_pct
FROM `eleves` e
LEFT JOIN `presences` p ON p.eleve_id = e.id
GROUP BY e.id, e.prenom, e.nom
ORDER BY taux_presence_pct ASC;


-- Vue 3 : Résumé par cours
CREATE OR REPLACE VIEW `vue_resume_cours` AS
SELECT
  c.id                                                          AS cours_id,
  c.matiere,
  c.professeur,
  c.salle,
  DATE_FORMAT(c.date_cours, '%d/%m/%Y %H:%i')                  AS date_cours,
  COUNT(p.id)                                                   AS total_eleves,
  SUM(p.statut = 'present')                                     AS nb_presents,
  SUM(p.statut = 'absent')                                      AS nb_absents,
  ROUND(SUM(p.statut = 'present') / COUNT(p.id) * 100, 1)      AS taux_presence_pct
FROM `cours` c
LEFT JOIN `presences` p ON p.cours_id = c.id
GROUP BY c.id
ORDER BY c.date_cours DESC;
