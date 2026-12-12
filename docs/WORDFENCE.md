# Wordfence — alertes multi-destinataires + revue quotidienne

## Objectif

Ne plus dépendre d’une découverte humaine : chaque scan, fichier suspect, blocage
ou connexion admin critique doit arriver dans les boîtes mail de l’équipe.

## Configuration appliquée sur ummisco.fr (2026-03)

| Paramètre | Valeur |
|-----------|--------|
| Destinataires (`alertEmails`) | aboubacarsawadogo15@gmail.com, alexis.drogoul@ird.fr, agrignard@gmail.com, elisabeth.pereira@ird.fr, kathy.baumont@ird.fr |
| Résumé email | **quotidien** (`email_summary_interval=daily`) |
| Alertes scan | ON |
| Connexion admin | ON |
| Lockout / breach login | ON |
| Blocage WAF | ON |
| Désactivation WAF / Wordfence | ON |
| Max alertes / heure | 15 |

## Vérifier / modifier dans l’admin WP

1. WordPress → **Wordfence → All Options** (ou *Email Alert Preferences*).
2. Champ **Email address(es)** : une adresse par ligne ou séparées par des virgules.
3. **Activity Report** → fréquence **Daily**.
4. Cocher au minimum :
   - Scan results with critical / high / medium issues
   - Admin login
   - User locked out
   - Blocked IP / WAF events utiles
   - Wordfence / WAF deactivated
5. Lancer un **Scan** manuel une fois pour valider la réception.

## Revue quotidienne (processus équipe)

- Le digest Wordfence arrive chaque matin → **une personne de permanence**
  confirme « vu / rien à signaler » sur le canal équipe (mail ou Mattermost).
- Si alerte critique (fichier modifié, malware, login admin hors équipe) →
  procédure incident (isoler, scanner, restaurer backup propre).
- Ce kit VPS (`ummisco-monitoring`) complète Wordfence : il détecte
  **indisponibilité** et **défacement HTML** même si WordPress / WP-Cron est down.

## Ajouter / retirer un destinataire

Via admin Wordfence, ou SQL (préfixe `wor9110_`) :

```sql
UPDATE wor9110_wfconfig
SET val = 'email1@example.com,email2@example.com'
WHERE name = 'alertEmails';
```
