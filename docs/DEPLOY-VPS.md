# Déploiement sur VPS

## Prérequis

- Debian 12 / Ubuntu 22.04+ (systemd)
- Python 3.10+
- Accès SMTP (OVH, Gmail App Password, SendGrid, etc.)
- Optionnel : SMS Free Mobile ou Twilio

## Installation rapide

```bash
git clone https://github.com/scorpiomac/ummisco-monitoring-kit.git
cd ummisco-monitoring-kit
sudo bash scripts/install.sh
```

Puis :

```bash
sudo nano /opt/ummisco-monitoring/config.yaml
sudo nano /opt/ummisco-monitoring/.env
sudo -u monitor /opt/ummisco-monitoring/.venv/bin/python -m monitor --test-alert
sudo systemctl start ummisco-monitor.service
```

## Ce que le monitor vérifie (toutes les 5 min)

1. **Uptime** — HTTP 200, latence, seuil d’échecs consécutifs
2. **Contenu** — présence de `UMMISCO`, patterns interdits (hacked by, `<?php`, shells…)
3. **Empreinte SHA-256** — alerte si le HTML change (défacement)
4. **Title** — changement de `<title>`
5. **SSL** — expiration dans moins de 21 jours

## Après une mise à jour légitime du site

```bash
cd /opt/ummisco-monitoring
sudo -u monitor .venv/bin/python -m monitor --reset-baseline
```

## Cron alternatif (sans systemd)

```cron
*/5 * * * * cd /opt/ummisco-monitoring && .venv/bin/python -m monitor >> logs/cron.log 2>&1
```

## Sécurité

- Ne jamais committer `.env` ni `config.yaml` avec secrets
- Utilisateur système dédié `monitor`
- Le service tourne en `oneshot` via timer (pas de daemon long)
