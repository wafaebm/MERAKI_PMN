"""
==============================================================================
PIPELINE ETL - MERAKI Group
Integration des marques ECLAT Beaute (Shopify) et LUMEN Maison (PrestaShop)
vers un modele de donnees en etoile consolide.

Approche : ETL en Python (cf. ADR-001)
Categories : table de reference externe (cf. ADR-002)
Perimetre : 3 marques sur 5 (cf. Charte de projet, Livrable 1)

Le script est reproductible : il se relance de bout en bout sans
intervention manuelle et produit les memes resultats.
==============================================================================
"""

import pandas as pd
import xml.etree.ElementTree as ET
import sqlite3
from pathlib import Path

# ---------------------------------------------------------------------------
# CONFIGURATION DES CHEMINS
# ---------------------------------------------------------------------------
DOSSIER_SOURCES = Path("sources")
DOSSIER_SORTIE = Path("outputs")
DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)

FICHIER_ECLAT = DOSSIER_SOURCES / "eclat_beaute_orders.csv"
FICHIER_LUMEN = DOSSIER_SOURCES / "lumen_maison_orders.csv"
FICHIER_FORME = DOSSIER_SOURCES / "forme_sport_orders.xml"
FICHIER_REFERENCE = Path("reference/table_reference_categories.csv")

# Journal des rejets : on garde la trace de chaque ligne ecartee
rejets = []
# Journal qualite : on accumule les indicateurs pour le rapport final
qualite = {}


# ---------------------------------------------------------------------------
# ETAPE 1 - EXTRACTION (lecture des sources)
# ---------------------------------------------------------------------------
def extraire():
    eclat = pd.read_csv(FICHIER_ECLAT)
    lumen = pd.read_csv(FICHIER_LUMEN)
    # FORME est au format XML : lecture avec ElementTree puis mise en DataFrame
    arbre = ET.parse(FICHIER_FORME)
    racine = arbre.getroot()
    lignes = [{champ.tag: champ.text for champ in commande}
              for commande in racine.findall("order")]
    forme = pd.DataFrame(lignes)
    reference = pd.read_csv(FICHIER_REFERENCE)
    qualite["eclat_lignes_brutes"] = len(eclat)
    qualite["lumen_lignes_brutes"] = len(lumen)
    qualite["forme_lignes_brutes"] = len(forme)
    return eclat, lumen, forme, reference


def unifier_forme(forme):
    df = forme.rename(columns={
        "increment_id": "commande_id",
        "order_date": "date_commande",
        "sku": "reference_produit",
        "product_name": "nom_produit",
        "category_path": "categorie_source",
        "qty_ordered": "quantite",
        "grand_total": "montant_ligne",
    })
    df["marque"] = "FORME"
    # Conversion des types (le XML fournit tout en texte)
    df["quantite"] = pd.to_numeric(df["quantite"], errors="coerce")
    df["montant_ligne"] = pd.to_numeric(df["montant_ligne"], errors="coerce")
    df["base_price"] = pd.to_numeric(df["base_price"], errors="coerce")
    # Dates FORME deja au format ISO
    df["date_commande"] = pd.to_datetime(df["date_commande"], format="%Y-%m-%d", errors="coerce")
    # Normalisation de la casse des categories (equipement/fitness -> Equipement/Fitness)
    df["categorie_source"] = (df["categorie_source"].str.split("/")
                              .apply(lambda parts: "/".join(p.capitalize() for p in parts)))
    # Recalcul des montants manquants a partir de prix unitaire x quantite
    masque_manquant = df["montant_ligne"].isnull()
    qualite["forme_montants_recalcules"] = int(masque_manquant.sum())
    df.loc[masque_manquant, "montant_ligne"] = (
        df.loc[masque_manquant, "base_price"] * df.loc[masque_manquant, "quantite"]).round(2)
    return df[["marque", "commande_id", "date_commande", "reference_produit",
               "nom_produit", "categorie_source", "quantite", "montant_ligne"]]


# ---------------------------------------------------------------------------
# ETAPE 2 - TRANSFORMATION : unification des schemas
# Chaque source a ses propres noms de colonnes -> on les ramene a un
# schema commun (cf. tableau de mapping, Livrable 3).
# ---------------------------------------------------------------------------
def unifier_eclat(eclat):
    df = eclat.rename(columns={
        "order_id": "commande_id",
        "created_at": "date_commande",
        "sku": "reference_produit",
        "product_name": "nom_produit",
        "product_category": "categorie_source",
        "quantity": "quantite",
        "total_price_eur": "montant_ligne",
    })
    df["marque"] = "ECLAT"
    # Les dates ECLAT sont deja au format ISO (YYYY-MM-DD)
    df["date_commande"] = pd.to_datetime(df["date_commande"], format="%Y-%m-%d", errors="coerce")
    return df[["marque", "commande_id", "date_commande", "reference_produit",
               "nom_produit", "categorie_source", "quantite", "montant_ligne"]]


def unifier_lumen(lumen):
    df = lumen.rename(columns={
        "id_commande": "commande_id",
        "date_commande": "date_commande",
        "reference_produit": "reference_produit",
        "nom_produit": "nom_produit",
        "categorie": "categorie_source",
        "quantite": "quantite",
        "total_ttc": "montant_ligne",
    })
    df["marque"] = "LUMEN"
    # Les dates LUMEN sont au format DD/MM/YYYY -> conversion en ISO (cf. ADR dates)
    df["date_commande"] = pd.to_datetime(df["date_commande"], format="%d/%m/%Y", errors="coerce")
    return df[["marque", "commande_id", "date_commande", "reference_produit",
               "nom_produit", "categorie_source", "quantite", "montant_ligne"]]


# ---------------------------------------------------------------------------
# ETAPE 3 - QUALITE : traitement des anomalies
# Strategie (cf. rapport de qualite) :
#  - Doublons          -> suppression (artefact technique)
#  - Quantites <= 0    -> mise en quarantaine + tracage (rejet justifie)
#  - Valeurs manquantes-> conservation (n'invalide pas la vente)
# ---------------------------------------------------------------------------
def traiter_qualite(df, marque):
    n_depart = len(df)

    # 3a. Doublons (lignes entieres identiques)
    n_doublons = df.duplicated().sum()
    df = df.drop_duplicates().copy()

    # 3b. Quantites <= 0 -> on isole dans le journal des rejets
    masque_qte = df["quantite"] <= 0
    n_qte = int(masque_qte.sum())
    if n_qte:
        lignes_rejetees = df[masque_qte].copy()
        lignes_rejetees["motif_rejet"] = "quantite <= 0"
        rejets.append(lignes_rejetees)
    df = df[~masque_qte].copy()

    # 3c. Dates non parsables -> rejet (coherence temporelle)
    masque_date = df["date_commande"].isnull()
    n_date = int(masque_date.sum())
    if n_date:
        lignes_rejetees = df[masque_date].copy()
        lignes_rejetees["motif_rejet"] = "date non parsable"
        rejets.append(lignes_rejetees)
    df = df[~masque_date].copy()

    qualite[f"{marque}_doublons_supprimes"] = int(n_doublons)
    qualite[f"{marque}_quantites_rejetees"] = n_qte
    qualite[f"{marque}_dates_rejetees"] = n_date
    qualite[f"{marque}_lignes_retenues"] = len(df)
    qualite[f"{marque}_taux_rejet_pct"] = round(100 * (n_depart - len(df)) / n_depart, 2)
    return df


# ---------------------------------------------------------------------------
# ETAPE 4 - MAPPING DES CATEGORIES (via table de reference externe, ADR-002)
# Une categorie source non referencee est SIGNALEE, pas ignoree.
# ---------------------------------------------------------------------------
def mapper_categories(df, reference):
    df = df.merge(
        reference,
        on=["marque", "categorie_source"],
        how="left",
    )
    # Detection des categories non couvertes par la table de reference
    non_mappees = df["categorie_unifiee"].isnull().sum()
    qualite["categories_non_mappees"] = int(non_mappees)
    if non_mappees:
        manquantes = df[df["categorie_unifiee"].isnull()]["categorie_source"].unique()
        qualite["categories_manquantes_liste"] = list(manquantes)
    return df


# ---------------------------------------------------------------------------
# ETAPE 5 - CHARGEMENT : construction du modele en etoile
# 1 table de faits + 3 dimensions (marque, produit, date)
# ---------------------------------------------------------------------------
def construire_modele_etoile(df):
    # --- DIM_MARQUE ---
    secteurs = {"ECLAT": "Beaute", "LUMEN": "Maison", "FORME": "Sport"}
    plateformes = {"ECLAT": "Shopify", "LUMEN": "PrestaShop", "FORME": "Magento"}
    noms = {"ECLAT": "ECLAT Beaute", "LUMEN": "LUMEN Maison", "FORME": "FORME Sport"}
    dim_marque = pd.DataFrame({"nom_marque_code": ["ECLAT", "LUMEN", "FORME"]})
    dim_marque["marque_id"] = range(1, len(dim_marque) + 1)
    dim_marque["nom_marque"] = dim_marque["nom_marque_code"].map(noms)
    dim_marque["secteur"] = dim_marque["nom_marque_code"].map(secteurs)
    dim_marque["plateforme_source"] = dim_marque["nom_marque_code"].map(plateformes)

    # --- DIM_PRODUIT (cle naturelle = reference produit / SKU) ---
    dim_produit = (df[["reference_produit", "nom_produit",
                       "categorie_unifiee", "categorie_source"]]
                   .drop_duplicates(subset=["reference_produit"])
                   .reset_index(drop=True))
    dim_produit["produit_id"] = range(1, len(dim_produit) + 1)
    dim_produit = dim_produit.rename(columns={"categorie_unifiee": "categorie"})

    # --- DIM_DATE ---
    dates = pd.to_datetime(df["date_commande"].dropna().unique())
    dim_date = pd.DataFrame({"date_complete": sorted(dates)})
    dim_date["date_id"] = dim_date["date_complete"].dt.strftime("%Y%m%d").astype(int)
    dim_date["jour"] = dim_date["date_complete"].dt.day
    dim_date["mois"] = dim_date["date_complete"].dt.month
    dim_date["annee"] = dim_date["date_complete"].dt.year
    dim_date["trimestre"] = "T" + dim_date["date_complete"].dt.quarter.astype(str)
    dim_date["date_complete"] = dim_date["date_complete"].dt.strftime("%Y-%m-%d")

    # --- FAIT_VENTES (jointures pour recuperer les cles etrangeres) ---
    fait = df.merge(dim_marque[["nom_marque_code", "marque_id"]],
                    left_on="marque", right_on="nom_marque_code", how="left")
    fait = fait.merge(dim_produit[["reference_produit", "produit_id"]],
                      on="reference_produit", how="left")
    fait["date_id"] = pd.to_datetime(fait["date_commande"]).dt.strftime("%Y%m%d").astype(int)
    fait = fait.reset_index(drop=True)
    fait["vente_id"] = range(1, len(fait) + 1)
    fait_ventes = fait[["vente_id", "commande_id", "marque_id", "produit_id",
                        "date_id", "quantite", "montant_ligne"]]

    dim_marque = dim_marque[["marque_id", "nom_marque", "secteur", "plateforme_source"]]
    dim_produit = dim_produit[["produit_id", "nom_produit", "categorie",
                               "categorie_source", "reference_produit"]]
    dim_date = dim_date[["date_id", "date_complete", "jour", "mois", "annee", "trimestre"]]
    return fait_ventes, dim_marque, dim_produit, dim_date


# ---------------------------------------------------------------------------
# ETAPE 6 - RAPPORT DE QUALITE
# ---------------------------------------------------------------------------
def ecrire_rapport(fait_ventes, dim_produit, dim_date):
    total_brut = (qualite["eclat_lignes_brutes"] + qualite["lumen_lignes_brutes"]
                  + qualite["forme_lignes_brutes"])
    total_retenu = len(fait_ventes)
    taux_global = round(100 * (total_brut - total_retenu) / total_brut, 2)

    lignes = []
    lignes.append("# RAPPORT DE QUALITE DES DONNEES - MERAKI Group\n")
    lignes.append("## 1. Volumetrie\n")
    lignes.append(f"- ECLAT Beaute : {qualite['eclat_lignes_brutes']} lignes brutes")
    lignes.append(f"- LUMEN Maison : {qualite['lumen_lignes_brutes']} lignes brutes")
    lignes.append(f"- FORME Sport  : {qualite['forme_lignes_brutes']} lignes brutes")
    lignes.append(f"- Total brut : {total_brut} lignes")
    lignes.append(f"- Total charge dans le modele : {total_retenu} lignes")
    lignes.append(f"- Taux de rejet global : {taux_global} %\n")

    lignes.append("## 2. Anomalies traitees par source\n")
    for m, nom in [("ECLAT", "ECLAT Beaute"), ("LUMEN", "LUMEN Maison"), ("FORME", "FORME Sport")]:
        lignes.append(f"### {nom}")
        lignes.append(f"- Doublons supprimes : {qualite[f'{m}_doublons_supprimes']}")
        lignes.append(f"- Lignes rejetees (quantite <= 0) : {qualite[f'{m}_quantites_rejetees']}")
        lignes.append(f"- Lignes rejetees (date invalide) : {qualite[f'{m}_dates_rejetees']}")
        if m == "FORME":
            lignes.append(f"- Montants manquants recalcules (prix x quantite) : "
                          f"{qualite.get('forme_montants_recalcules', 0)}")
        lignes.append(f"- Lignes retenues : {qualite[f'{m}_lignes_retenues']}")
        lignes.append(f"- Taux de rejet : {qualite[f'{m}_taux_rejet_pct']} %\n")

    lignes.append("## 3. Strategie de traitement\n")
    lignes.append("- **Doublons** : suppression (artefact technique d'export, fausserait le CA).")
    lignes.append("- **Quantites <= 0** : mise en quarantaine et tracage dans rejets.csv "
                  "(rejet justifie, aucune donnee perdue en silence).")
    lignes.append("- **Valeurs manquantes (email, id_client)** : lignes conservees. "
                  "Ces champs n'appartiennent pas au modele en etoile et n'invalident "
                  "pas la vente ; seul le taux de completude est signale.")
    lignes.append("- **Montants manquants (FORME)** : recalcules a partir du prix unitaire "
                  "x quantite (donnee reconstituable de facon fiable, non rejetee).")
    lignes.append("- **Casse des categories (FORME)** : normalisation avant mapping "
                  "(ex : 'equipement/fitness' et 'Equipement/Fitness' fusionnes).\n")

    lignes.append("## 4. Categories produit\n")
    lignes.append(f"- Categories non mappees par la table de reference : "
                  f"{qualite['categories_non_mappees']}")
    if qualite["categories_non_mappees"]:
        lignes.append(f"  Liste : {qualite['categories_manquantes_liste']}")
    else:
        lignes.append("  Toutes les categories source ont une correspondance unifiee.\n")

    lignes.append("\n## 5. Limites connues du pipeline\n")
    lignes.append("- Perimetre limite a 3 marques (ECLAT, LUMEN, FORME) ; "
                  "2 marques (TENUE, VOLT) en feuille de route.")
    lignes.append("- Pas de date de livraison dans les sources : le controle "
                  "'livraison anterieure a la commande' n'est pas applicable a ce stade.")
    lignes.append("- Dimension client non integree (choix de modelisation, RGPD).")
    lignes.append("- Approche ETL Python adaptee a cette volumetrie ; migration ELT "
                  "a prevoir pour le passage aux 5 marques (cf. ADR-001).")

    rapport = "\n".join(lignes)
    (DOSSIER_SORTIE / "rapport_qualite.md").write_text(rapport, encoding="utf-8")
    return rapport


# ---------------------------------------------------------------------------
# ETAPE 7 - CHARGEMENT DANS UNE BASE SQL (SQLite)
# Le modele en etoile est materialise dans une vraie base de donnees
# relationnelle, avec types de colonnes et cles (primaires / etrangeres).
# ---------------------------------------------------------------------------
def charger_base_sql(fait_ventes, dim_marque, dim_produit, dim_date):
    chemin_base = DOSSIER_SORTIE / "meraki.db"
    if chemin_base.exists():
        chemin_base.unlink()  # on repart d'une base propre a chaque execution
    conn = sqlite3.connect(chemin_base)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = ON;")

    # --- Definition du schema en etoile (DDL) : types + cles ---
    cur.executescript("""
    CREATE TABLE dim_marque (
        marque_id         INTEGER PRIMARY KEY,
        nom_marque        TEXT NOT NULL,
        secteur           TEXT,
        plateforme_source TEXT
    );

    CREATE TABLE dim_produit (
        produit_id        INTEGER PRIMARY KEY,
        nom_produit       TEXT NOT NULL,
        categorie         TEXT,
        categorie_source  TEXT,
        reference_produit TEXT
    );

    CREATE TABLE dim_date (
        date_id       INTEGER PRIMARY KEY,
        date_complete TEXT NOT NULL,
        jour          INTEGER,
        mois          INTEGER,
        annee         INTEGER,
        trimestre     TEXT
    );

    CREATE TABLE fait_ventes (
        vente_id      INTEGER PRIMARY KEY,
        commande_id   TEXT,
        marque_id     INTEGER,
        produit_id    INTEGER,
        date_id       INTEGER,
        quantite      INTEGER,
        montant_ligne REAL,
        FOREIGN KEY (marque_id)  REFERENCES dim_marque(marque_id),
        FOREIGN KEY (produit_id) REFERENCES dim_produit(produit_id),
        FOREIGN KEY (date_id)    REFERENCES dim_date(date_id)
    );
    """)

    # --- Insertion des donnees (les dimensions d'abord, le fait ensuite) ---
    dim_marque.to_sql("dim_marque", conn, if_exists="append", index=False)
    dim_produit.to_sql("dim_produit", conn, if_exists="append", index=False)
    dim_date.to_sql("dim_date", conn, if_exists="append", index=False)
    fait_ventes.to_sql("fait_ventes", conn, if_exists="append", index=False)

    conn.commit()
    return conn


def requetes_demonstration(conn):
    """Quelques requetes SQL d'exemple sur le modele en etoile."""
    resultats = []
    resultats.append("# REQUETES SQL DE DEMONSTRATION\n")

    # 1. CA consolide total
    q1 = "SELECT ROUND(SUM(montant_ligne), 2) FROM fait_ventes;"
    ca = conn.execute(q1).fetchone()[0]
    resultats.append("## 1. Chiffre d'affaires consolide total")
    resultats.append(f"Requete : {q1}")
    resultats.append(f"Resultat : {ca} EUR\n")

    # 2. CA par marque
    q2 = """SELECT m.nom_marque, ROUND(SUM(f.montant_ligne), 2) AS ca
            FROM fait_ventes f
            JOIN dim_marque m ON f.marque_id = m.marque_id
            GROUP BY m.nom_marque
            ORDER BY ca DESC;"""
    resultats.append("## 2. Chiffre d'affaires par marque")
    resultats.append(f"Requete :{q2}")
    for nom, ca in conn.execute(q2).fetchall():
        resultats.append(f"  - {nom} : {ca} EUR")
    resultats.append("")

    # 3. CA par categorie unifiee
    q3 = """SELECT p.categorie, ROUND(SUM(f.montant_ligne), 2) AS ca
            FROM fait_ventes f
            JOIN dim_produit p ON f.produit_id = p.produit_id
            GROUP BY p.categorie
            ORDER BY ca DESC
            LIMIT 5;"""
    resultats.append("## 3. Top 5 des categories par chiffre d'affaires")
    resultats.append(f"Requete :{q3}")
    for cat, ca in conn.execute(q3).fetchall():
        resultats.append(f"  - {cat} : {ca} EUR")
    resultats.append("")

    # 4. CA par trimestre
    q4 = """SELECT d.trimestre, ROUND(SUM(f.montant_ligne), 2) AS ca
            FROM fait_ventes f
            JOIN dim_date d ON f.date_id = d.date_id
            GROUP BY d.trimestre
            ORDER BY d.trimestre;"""
    resultats.append("## 4. Chiffre d'affaires par trimestre")
    resultats.append(f"Requete :{q4}")
    for trim, ca in conn.execute(q4).fetchall():
        resultats.append(f"  - {trim} : {ca} EUR")
    resultats.append("")

    rapport_sql = "\n".join(resultats)
    (DOSSIER_SORTIE / "requetes_demonstration.md").write_text(rapport_sql, encoding="utf-8")
    return rapport_sql


# ---------------------------------------------------------------------------
# ORCHESTRATION
# ---------------------------------------------------------------------------
def main():
    eclat, lumen, forme, reference = extraire()

    eclat = unifier_eclat(eclat)
    lumen = unifier_lumen(lumen)
    forme = unifier_forme(forme)

    eclat = traiter_qualite(eclat, "ECLAT")
    lumen = traiter_qualite(lumen, "LUMEN")
    forme = traiter_qualite(forme, "FORME")

    df = pd.concat([eclat, lumen, forme], ignore_index=True)
    df = mapper_categories(df, reference)

    fait_ventes, dim_marque, dim_produit, dim_date = construire_modele_etoile(df)

    # Sauvegarde du modele en etoile
    fait_ventes.to_csv(DOSSIER_SORTIE / "fait_ventes.csv", index=False)
    dim_marque.to_csv(DOSSIER_SORTIE / "dim_marque.csv", index=False)
    dim_produit.to_csv(DOSSIER_SORTIE / "dim_produit.csv", index=False)
    dim_date.to_csv(DOSSIER_SORTIE / "dim_date.csv", index=False)

    # Sauvegarde des rejets traces
    if rejets:
        pd.concat(rejets, ignore_index=True).to_csv(
            DOSSIER_SORTIE / "rejets.csv", index=False)

    rapport = ecrire_rapport(fait_ventes, dim_produit, dim_date)
    print(rapport)

    # Chargement dans la base SQL + requetes de demonstration
    conn = charger_base_sql(fait_ventes, dim_marque, dim_produit, dim_date)
    rapport_sql = requetes_demonstration(conn)
    conn.close()
    print("\n" + rapport_sql)

    print("\n=== Fichiers generes dans le dossier de sortie ===")
    print("- fait_ventes.csv, dim_marque.csv, dim_produit.csv, dim_date.csv")
    print("- rejets.csv (lignes ecartees, tracees)")
    print("- rapport_qualite.md")
    print("- meraki.db (base SQLite : modele en etoile)")
    print("- requetes_demonstration.md (exemples de requetes SQL)")


if __name__ == "__main__":
    main()