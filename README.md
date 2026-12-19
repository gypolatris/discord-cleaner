# discord-cleaner

Liste, sauvegarde et supprime **tes propres** messages Discord, depuis le terminal.

> [!WARNING]
> **Lis ceci avant de l'utiliser.** Automatiser un compte utilisateur (« self-bot ») est contraire aux règles de Discord et **peut entraîner la suppression de ton compte**. Ce projet n'est pas lié à Discord et tu l'utilises à tes risques. Pour une méthode officielle, passe par les paramètres de confidentialité de Discord ou par une demande d'effacement de tes données.

## Ce que fait l'outil

- **Compter** tes messages dans un DM, un groupe ou un serveur, sans toucher à rien
- **Sauvegarder** chaque conversation dans un fichier `.txt`, sans jamais écraser une sauvegarde existante
- **Supprimer** tes messages, après confirmation, en respectant les limites de débit de Discord
- **Filtrer** par type (image, vidéo, fichier, lien, texte) ou par mot
- **Reprendre** après une interruption : les salons déjà vidés sont sautés

Il ne supprime que tes messages, jamais ceux des autres.

## Installation

Il faut Python 3 et `git`.

```bash
git clone https://github.com/gypolatris/discord-cleaner.git
cd discord-cleaner
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Ton token

L'outil a besoin du token de ton compte. Dans Discord ouvert dans un navigateur : `F12`, onglet **Réseau**, une requête vers `discord.com/api`, puis l'en-tête `Authorization`.

**Ce token donne un accès complet à ton compte, sans mot de passe.**

- Colle-le seulement quand le script le demande : il ne s'affiche pas.
- Ne l'écris ni dans le code, ni dans un fichier, ni dans une issue GitHub.
- S'il a fuité, change ton mot de passe Discord pour le désactiver.

La variable d'environnement `DISCORD_TOKEN` est aussi acceptée.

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

L'aide complète est dans `--help`.

## Limites

- **C'est lent :** compte environ un message par seconde, car Discord limite le débit.
- **Gros serveurs :** la recherche s'arrête à 5000 messages. Relance la commande après la suppression pour traiter la suite.
- **Les images ne sont pas téléchargées :** la sauvegarde contient seulement leurs liens, qui peuvent cesser de marcher.
- **Les sauvegardes sont en clair.** Elles peuvent contenir les messages d'autres personnes : ne les publie pas.

## Licence

[MIT](LICENSE)
