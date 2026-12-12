# UMMISCO Monitoring Kit

Kit autonome pour **ne plus dépendre d’une découverte humaine** sur [ummisco.fr](https://ummisco.fr/) :

1. **Wordfence** — alertes multi-destinataires + résumé quotidien (voir `docs/WORDFENCE.md`)
2. **Monitor VPS** — uptime + détection de défacement / contenu, alertes **e-mail** et **SMS**

Conçu pour être poussé sur GitHub puis installé sur un VPS personnel (systemd timer toutes les 5 minutes).

## Fonctionnalités monitor

| Check | Alerte |
|-------|--------|
| Site down / HTTP ≠ 200 | critical (après N échecs) |
| Latence élevée | warning |
| Chaîne attendue absente (`UMMISCO`) | critical |
| Patterns interdits (hacked by, webshell…) | critical |
| Hash HTML modifié | critical |
| `<title>` modifié | warning |
| Certificat SSL bientôt expiré | warning / critical |

Canaux : **SMTP**, **Free Mobile SMS**, **Twilio SMS**, **webhook** Slack/Discord.

## Démarrage rapide (local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
cp .env.example .env
# Éditer .env (SMTP_HOST, ALERT_TO, …)
python -m monitor
python -m monitor --test-alert
```

## Déploiement VPS

Voir **[docs/DEPLOY-VPS.md](docs/DEPLOY-VPS.md)** :

```bash
sudo bash scripts/install.sh
```

## Structure

```
monitor/           # code Python (uptime, contenu, alertes)
systemd/           # service + timer
scripts/install.sh # install Debian/Ubuntu
docs/              # Wordfence + déploiement
config.example.yaml
.env.example
```

## Après une refonte légitime du site

```bash
python -m monitor --reset-baseline
```

## Licence

Usage interne UMMISCO / IRD — adapter librement.
