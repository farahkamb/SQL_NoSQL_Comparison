
SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS audit_prix;
DROP TABLE IF EXISTS paiements;
DROP TABLE IF EXISTS lignes_commande;
DROP TABLE IF EXISTS commandes;
DROP TABLE IF EXISTS stocks;
DROP TABLE IF EXISTS produits;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS clients;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE clients (
  id_client BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  nom VARCHAR(80) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  ville VARCHAR(80) NOT NULL,
  region VARCHAR(80) NOT NULL,
  date_inscription DATE NOT NULL,
  statut ENUM('ACTIF','INACTIF') NOT NULL DEFAULT 'ACTIF'
) ENGINE=InnoDB;

CREATE TABLE categories (
  id_categorie INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  libelle VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE produits (
  id_produit INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  id_categorie INT UNSIGNED NOT NULL,
  nom VARCHAR(150) NOT NULL,
  prix DECIMAL(10,2) NOT NULL,
  actif BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT fk_produit_categorie FOREIGN KEY (id_categorie)
    REFERENCES categories(id_categorie)
) ENGINE=InnoDB;

CREATE TABLE stocks (
  id_produit INT UNSIGNED PRIMARY KEY,
  quantite INT NOT NULL DEFAULT 0,
  seuil_alerte INT NOT NULL DEFAULT 10,
  CONSTRAINT fk_stock_produit FOREIGN KEY (id_produit)
    REFERENCES produits(id_produit)
) ENGINE=InnoDB;

CREATE TABLE commandes (
  id_commande BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  id_client BIGINT UNSIGNED NOT NULL,
  date_commande DATETIME NOT NULL,
  statut ENUM('EN_ATTENTE','PAYEE','EXPEDIEE','LIVREE','ANNULEE') NOT NULL,
  montant_total DECIMAL(12,2) NOT NULL DEFAULT 0,
  ville_livraison VARCHAR(80) NOT NULL,
  CONSTRAINT fk_commande_client FOREIGN KEY (id_client)
    REFERENCES clients(id_client),
  INDEX idx_commandes_client (id_client)
) ENGINE=InnoDB;

CREATE TABLE lignes_commande (
  id_ligne BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  id_commande BIGINT UNSIGNED NOT NULL,
  id_produit INT UNSIGNED NOT NULL,
  quantite SMALLINT UNSIGNED NOT NULL,
  prix_unitaire DECIMAL(10,2) NOT NULL,
  CONSTRAINT fk_ligne_commande FOREIGN KEY (id_commande)
    REFERENCES commandes(id_commande),
  CONSTRAINT fk_ligne_produit FOREIGN KEY (id_produit)
    REFERENCES produits(id_produit),
  INDEX idx_lignes_produit (id_produit)
) ENGINE=InnoDB;

CREATE TABLE paiements (
  id_paiement BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  id_commande BIGINT UNSIGNED NOT NULL,
  date_paiement DATETIME NOT NULL,
  mode_paiement ENUM('CARTE','VIREMENT','ESPECES','WALLET') NOT NULL,
  montant DECIMAL(12,2) NOT NULL,
  statut ENUM('ACCEPTE','REFUSE','REMBOURSE') NOT NULL,
  CONSTRAINT fk_paiement_commande FOREIGN KEY (id_commande)
    REFERENCES commandes(id_commande),
  UNIQUE KEY uq_paiement_commande (id_commande)
) ENGINE=InnoDB;

CREATE TABLE audit_prix (
  id_audit BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  id_produit INT UNSIGNED NOT NULL,
  ancien_prix DECIMAL(10,2) NOT NULL,
  nouveau_prix DECIMAL(10,2) NOT NULL,
  date_modification DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  utilisateur VARCHAR(150) NOT NULL
) ENGINE=InnoDB;
