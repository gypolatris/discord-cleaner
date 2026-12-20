# discord-cleaner

Liste, sauvegarde et supprime **tes propres** messages Discord, depuis le terminal.

> [!WARNING]
> **Lis ceci avant de l'utiliser.** Automatiser un compte utilisateur (« self-bot ») est contraire aux règles de Discord et **peut entraîner la suppression de ton compte**. Ce projet n'est pas lié à Discord et tu l'utilises à tes risques : voir [Légalité et risques](#légalité-et-risques). Pour une méthode officielle, passe par les paramètres de confidentialité de Discord ou par une demande d'effacement de tes données.

## Ce que fait l'outil

- **Compter** tes messages dans un DM, un groupe ou un serveur, sans toucher à rien
- **Sauvegarder** chaque conversation dans un fichier `.txt`, sans jamais écraser une sauvegarde existante
- **Supprimer** tes messages, après confirmation, en respectant les limites de débit de Discord
- **Filtrer** par type (image, vidéo, fichier, lien, texte) ou par mot
- **Reprendre** après une interruption : les salons déjà vidés sont sautés

Il ne supprime que tes messages, jamais ceux des autres.

## Légalité et risques

### Ce que dit Discord

Discord interdit d'automatiser un compte utilisateur ou d'utiliser son token dans une application. La sanction possible est la suspension ou la suppression du compte : voir [les règles de Discord](https://discord.com/safety/360044104071-Tips-against-spam-and-hacking).

**Cela vaut pour tout l'outil**, même pour compter ou sauvegarder. Il n'existe pas de réglage sans risque.

### Ce que dit la loi

Enfreindre les conditions d'un service n'est pas forcément illégal, mais cela dépend de ton pays et de ce que tu fais des données. Avec `--include-others`, tu sauvegardes les messages d'autres personnes : garde-les pour un usage privé et ne les publie pas sans leur accord. Dans l'Union européenne, le RGPD peut s'appliquer dès que tu sors de cet usage.

Cette section n'est pas un avis juridique.

### Sauvegarder ou supprimer : ce n'est pas pareil

| | Sauvegarde | Suppression |
|---|---|---|
| **Fiabilité** | fonctionne bien, testée sur des conversations de plus de 10 000 messages | fonctionne, mais certains messages sont refusés |
| **Vitesse** | rapide : 100 messages par requête | lente : un message par requête, environ 40 par minute |
| **Limites de débit** | rares | fréquentes (`rate limit`) |
| **Réversible** | oui, rien n'est modifié | **non, c'est définitif** |

Quand Discord demande de ralentir, le script attend, réessaie et allonge sa pause. Ce n'est pas une erreur. Mais des milliers de suppressions d'affilée sont une activité automatique facile à repérer : plus tu en fais, plus le risque augmente. `--max` permet de répartir sur plusieurs jours, sans supprimer ce risque.

**Si tu tiens à ton compte, n'utilise pas la suppression en masse.**

## Installation

Il faut Python 3 et `git`.

```bash
git clone https://github.com/gypolatris/discord-cleaner.git
cd discord-cleaner
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Ton token

Le token est la clé qui permet à l'outil d'agir avec ton compte.

> [!CAUTION]
> **Il donne un accès complet à ton compte, sans mot de passe.** Ne l'envoie à personne et ne l'écris ni dans le code, ni dans un fichier en clair, ni dans une issue GitHub. S'il a fuité, change ton mot de passe Discord pour le désactiver.

### Le trouver

1. Ouvre [discord.com/app](https://discord.com/app) dans ton navigateur et connecte-toi.
2. Appuie sur `F12`, puis ouvre l'onglet **Réseau** (**Network**).
3. Tape `messages` dans le champ de filtre.
4. Clique sur une conversation dans Discord : des requêtes apparaissent.
5. Clique sur une requête qui commence par `messages?limit=`.
6. Dans **En-têtes** (**Headers**), sous les en-têtes de la requête, copie la valeur de `Authorization`.

Ne colle jamais de code dans la console du navigateur pour obtenir ton token : c'est une arnaque courante.

### L'utiliser

Lance une commande, puis colle le token quand le script affiche `Token Discord :`. **Rien ne s'affiche pendant que tu colles, c'est normal.** Appuie sur Entrée.

Pour ne pas le recoller à chaque commande, ajoute `--remember` une fois :

```bash
.venv/bin/python discord_cleaner.py --list-dms --remember
```

Le token est alors gardé dans le trousseau chiffré de ton système (GNOME, KDE, macOS ou Windows), jamais dans un fichier du projet. Pour l'effacer :

```bash
.venv/bin/python discord_cleaner.py --forget
```

La variable d'environnement `DISCORD_TOKEN` est aussi acceptée et passe avant le trousseau.

## Utilisation

Commence toujours par compter, puis sauvegarder, et supprime en dernier.

```bash
# 1. Trouver l'identifiant d'une conversation ou d'un serveur
.venv/bin/python discord_cleaner.py --list-dms
.venv/bin/python discord_cleaner.py --list-guilds

# 2. Compter, sans rien supprimer
.venv/bin/python discord_cleaner.py --dm ID --list

# 3. Sauvegarder, sans rien supprimer
.venv/bin/python discord_cleaner.py --dm ID --save ./backup --export-only

# 4. Sauvegarder, puis supprimer après confirmation
.venv/bin/python discord_cleaner.py --dm ID --save ./backup
```

**La suppression est définitive.** `Ctrl+C` arrête proprement après le message en cours.

### Choisir une cible

| Option | Cible |
|---|---|
| `--dm ID` | un DM ou un groupe |
| `--guild ID` | un serveur |
| `--all-dms` | tous tes DM et groupes |
| `--from-file FICHIER` | une liste d'identifiants, un par ligne (`--as guild` pour des serveurs) |

### Autres options

| Option | Effet |
|---|---|
| `--type image\|video\|file\|link\|text` | garde seulement ce type de message |
| `--contains "texte"` | garde seulement les messages qui contiennent ce texte |
| `--include-others` | sauvegarde aussi les messages des autres (DM et groupes) |
| `--max N` | s'arrête après N suppressions |
| `--state FICHIER` | change le fichier de reprise |
| `--delay`, `--search-delay` | pauses entre les suppressions et entre les pages de recherche |
| `--yes` | ne demande pas de confirmation |
| `--remember`, `--forget` | garde le token dans le trousseau du système, ou l'efface |

L'aide complète est dans `--help`.

## Limites

- **Supprimer est lent :** compte environ 2 h 30 pour 6 000 messages.
- **Certains messages restent :** Discord ne laisse pas supprimer les messages système, comme les appels.
- **Gros serveurs :** la recherche s'arrête à 5000 messages. Relance la commande après la suppression pour traiter la suite.
- **Les images ne sont pas téléchargées :** la sauvegarde contient seulement leurs liens, qui peuvent cesser de marcher.
- **Les sauvegardes sont en clair.** Elles peuvent contenir les messages d'autres personnes : ne les publie pas.

## Licence

[MIT](LICENSE)
