# REQUETES SQL DE DEMONSTRATION

## 1. Chiffre d'affaires consolide total
Requete : SELECT ROUND(SUM(montant_ligne), 2) FROM fait_ventes;
Resultat : 238455.6 EUR

## 2. Chiffre d'affaires par marque
Requete :SELECT m.nom_marque, ROUND(SUM(f.montant_ligne), 2) AS ca
            FROM fait_ventes f
            JOIN dim_marque m ON f.marque_id = m.marque_id
            GROUP BY m.nom_marque
            ORDER BY ca DESC;
  - LUMEN Maison : 89501.0 EUR
  - FORME Sport : 83697.0 EUR
  - ECLAT Beaute : 65257.6 EUR

## 3. Top 5 des categories par chiffre d'affaires
Requete :SELECT p.categorie, ROUND(SUM(f.montant_ligne), 2) AS ca
            FROM fait_ventes f
            JOIN dim_produit p ON f.produit_id = p.produit_id
            GROUP BY p.categorie
            ORDER BY ca DESC
            LIMIT 5;
  - Equipement : 46797.4 EUR
  - Cuisine : 36278.9 EUR
  - Vetements : 23897.1 EUR
  - Maquillage : 17932.3 EUR
  - Soin du visage : 16605.7 EUR

## 4. Chiffre d'affaires par trimestre
Requete :SELECT d.trimestre, ROUND(SUM(f.montant_ligne), 2) AS ca
            FROM fait_ventes f
            JOIN dim_date d ON f.date_id = d.date_id
            GROUP BY d.trimestre
            ORDER BY d.trimestre;
  - T1 : 62132.4 EUR
  - T4 : 176323.2 EUR
