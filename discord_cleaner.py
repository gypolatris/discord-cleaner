#!/usr/bin/env python3
"""
discord_cleaner.py — liste, sauvegarde et supprime TES propres messages Discord.

⚠️  Automatiser un compte utilisateur (« self-bot ») est contraire aux règles de
    Discord et peut entraîner la suppression de ton compte.

Ton token donne un accès complet à ton compte : ne le partage jamais et ne
l'écris pas dans ce fichier. Le script le demande au lancement, sans l'afficher.
Avec --remember, il le garde dans le trousseau chiffré du système.

Aide complète : python discord_cleaner.py --help
"""

import argparse
import getpass
import json
import os
import re
import signal
import sys
import time

try:
    import requests
except ImportError:
    sys.exit("Il faut installer 'requests' :  pip install requests")

try:  # facultatif : seulement pour --remember et --forget
    import keyring
    from keyring.errors import KeyringError, PasswordDeleteError
except ImportError:
    keyring = None

API = "https://discord.com/api/v9"
UA = "discord-cleaner/1.2 (+https://github.com/gypolatris/discord-cleaner)"
KEYRING = ("discord-cleaner", "token")  # service et nom dans le trousseau
TIMEOUT = 30          # secondes avant d'abandonner une requête sans réponse
SEARCH_LIMIT = 5000   # Discord refuse d'aller plus loin dans une recherche

# Messages système que Discord ne laisse pas supprimer : membre ajouté ou retiré
# d'un groupe, appel, changement de nom ou d'icône, début de fil.
SYSTEM_TYPES = {1, 2, 3, 4, 5, 21}
MAX_DELAY = 3.0       # pause maximale entre deux suppressions (s)

SNOWFLAKE = re.compile(r"\b(\d{17,20})\b")
IMG_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")
VID_EXT = (".mp4", ".mov", ".webm", ".mkv", ".avi")

_INTERRUPT = False


def _on_sigint(sig, frame):
    global _INTERRUPT
    _INTERRUPT = True
    print("\n[Interruption demandée : arrêt propre après le message en cours...]")



class Cleaner:
    def __init__(self, token, floor_delay=1.0, search_delay=1.0):
        self.floor = floor_delay
        self.search_delay = search_delay
        self.complete = True  # la dernière recherche est-elle allée au bout ?
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": token,
            "User-Agent": UA,
            "Content-Type": "application/json",
        })
        me = self.request("GET", "/users/@me")
        if not me:
            sys.exit("Token invalide ou requête refusée. S'il vient du trousseau, "
                     "relance avec --remember pour le remplacer.")
        self.me = me["id"]
        print(f"Connecté en tant que {me.get('username')} (id {self.me})\n")

    def request(self, method, path, **kw):
        """Requête avec pacing par en-têtes + gestion du 429."""
        while True:
            r = self.s.request(method, API + path, timeout=TIMEOUT, **kw)

            # Rate-limit dépassé : on lit retry_after et on réessaie.
            if r.status_code == 429:
                try:
                    retry = float(r.json().get("retry_after", 1))
                except Exception:
                    retry = 1.0
                if method == "DELETE" and self.floor < MAX_DELAY:
                    # Mieux vaut ralentir une fois que se faire refuser à chaque message.
                    self.floor = min(self.floor + 0.1, MAX_DELAY)
                    print(f"    (Discord demande de ralentir : pause de {self.floor:.1f}s)")
                else:
                    print(f"    (limite de débit, pause {retry:.1f}s)")
                time.sleep(retry + 0.3)
                continue

            # 202 : l'index de recherche du serveur n'est pas encore prêt.
            # Sans cette attente, le serveur semblerait vide.
            if r.status_code == 202:
                try:
                    retry = float(r.json().get("retry_after", 1))
                except Exception:
                    retry = 1.0
                print(f"    (index pas encore prêt, pause {retry:.1f}s)")
                time.sleep(retry + 0.3)
                continue

            # Pacing intelligent : si le bucket est vide, on attend juste ce
            # qu'il faut (via l'en-tête) au lieu d'un délai fixe conservateur.
            try:
                remaining = int(r.headers.get("X-RateLimit-Remaining", "1"))
                reset_after = float(r.headers.get("X-RateLimit-Reset-After", "0"))
                if remaining <= 0 and reset_after > 0:
                    time.sleep(reset_after + 0.1)
            except (ValueError, TypeError):
                pass

            if r.status_code == 204:
                return True
            if r.status_code == 200:
                return r.json() if r.text else True
            if r.status_code in (403, 404):
                return None
            print(f"    ! HTTP {r.status_code} sur {method} {path}: {r.text[:180]}")
            return None

    # ---------- listing ----------

    def list_guilds(self):
        for g in (self.request("GET", "/users/@me/guilds") or []):
            print(f"  {g['id']}  {g['name']}")

    def list_dms(self):
        for c in (self.request("GET", "/users/@me/channels") or []):
            if c.get("type") == 1:
                who = (c.get("recipients") or [{}])[0].get("username", "?")
                print(f"  {c['id']}  DM avec {who}")
            elif c.get("type") == 3:
                names = ", ".join(r.get("username", "?") for r in c.get("recipients", []))
                print(f"  {c['id']}  Groupe: {names or c.get('name')}")

    def all_dm_ids(self):
        out = []
        for c in (self.request("GET", "/users/@me/channels") or []):
            if c.get("type") in (1, 3):
                out.append(c["id"])
        return out

    def channel_label(self, channel_id, kind="dm"):
        """Nom lisible pour nommer les fichiers d'export."""
        if kind == "guild":
            g = self.request("GET", f"/guilds/{channel_id}")
            return g.get("name", channel_id) if g else channel_id
        c = self.request("GET", f"/channels/{channel_id}")
        if not c:
            return channel_id
        if c.get("type") == 1 and c.get("recipients"):
            return c["recipients"][0].get("username", channel_id)
        if c.get("type") == 3:
            names = "_".join(r.get("username", "") for r in c.get("recipients", []))
            return (c.get("name") or names or channel_id)
        return c.get("name", channel_id)

    # ---------- filtres ----------

    @staticmethod
    def _content_type(m):
        atts = m.get("attachments", [])
        if atts:
            for a in atts:
                fn = (a.get("filename") or "").lower()
                ct = (a.get("content_type") or "").lower()
                if ct.startswith("image/") or fn.endswith(IMG_EXT):
                    return "image"
                if ct.startswith("video/") or fn.endswith(VID_EXT):
                    return "video"
            return "file"
        if "http" in (m.get("content") or ""):
            return "link"
        return "text"

    def _match(self, m, contains, ctype):
        if contains and contains.lower() not in (m.get("content") or "").lower():
            return False
        if ctype and self._content_type(m) != ctype:
            return False
        return True

    # ---------- collecte ----------

    def find_in_guild(self, guild_id, contains=None, ctype=None):
        found, offset, total = [], 0, None
        self.complete = False
        while True:
            data = self.request("GET", f"/guilds/{guild_id}/messages/search",
                                 params={"author_id": self.me, "offset": offset})
            if data is None:
                return found
            if total is None:
                total = data.get("total_results", 0)
                print(f"  ~{total} messages dans ce serveur")
            groups = data.get("messages", [])
            if not groups:
                break
            for group in groups:
                for m in group:
                    if m.get("hit") and self._match(m, contains, ctype):
                        found.append(m)
            offset += 25
            if offset >= total:
                break
            if offset >= SEARCH_LIMIT:
                print(f"  (Discord limite la recherche à {SEARCH_LIMIT} messages : "
                      "relance après suppression pour traiter la suite)")
                return found
            if _INTERRUPT:
                return found
            # La recherche a une limite stricte : une pause évite les 429.
            time.sleep(self.search_delay)
        self.complete = True
        return found

    def find_in_dm(self, channel_id, contains=None, ctype=None, include_others=False):
        """include_others=True : garde AUSSI les messages de l'interlocuteur
        (pour archiver la conversation complète ; DM et groupes DM)."""
        found, before = [], None
        self.complete = False
        while True:
            params = {"limit": 100}
            if before:
                params["before"] = before
            batch = self.request("GET", f"/channels/{channel_id}/messages", params=params)
            if batch is None:
                return found
            if not batch:
                break
            for m in batch:
                mine = m["author"]["id"] == self.me
                if (mine or include_others) and self._match(m, contains, ctype):
                    found.append(m)
            before = batch[-1]["id"]
            if len(batch) < 100:
                break
            if _INTERRUPT:
                return found
        self.complete = True
        return found

    # ---------- export ----------

    @staticmethod
    def export_txt(messages, path):
        with open(path, "w", encoding="utf-8") as f:
            for m in reversed(messages):  # ordre chronologique
                ts = m.get("timestamp", "")[:19].replace("T", " ")
                author = (m.get("author") or {}).get("username", "?")
                line = f"[{ts}] {author}: {m.get('content', '')}"
                for a in m.get("attachments", []):
                    line += f"  <fichier: {a.get('url')}>"
                f.write(line + "\n")

    # ---------- suppression ----------

    def delete_all(self, messages, limit=None):
        """Supprime les messages. limit : nombre maximum de suppressions."""
        n = len(messages)
        goal = n if limit is None else min(n, limit)
        print(f"\nSuppression de {goal} messages... (Ctrl+C pour arrêter proprement)")
        done, tried, start = 0, 0, time.time()
        for i, m in enumerate(messages, 1):
            if _INTERRUPT or done >= goal:
                break
            ok = self.request("DELETE", f"/channels/{m['channel_id']}/messages/{m['id']}")
            done += 1 if ok else 0
            if i % 25 == 0 or i == n or done == goal:
                rate = i / max(time.time() - start, 0.001)
                eta = min(n - i, goal - done) / rate / 60
                print(f"  [{i}/{n}] {done} supprimés | {rate:.1f}/s | reste ~{eta:.0f} min")
            tried = i
            time.sleep(self.floor)
        print(f"Fini : {done}/{n} supprimés dans ce salon.")
        if tried > done:
            print(f"  {tried - done} refusés par Discord.")
        return done


def read_ids_from_file(path):
    ids = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            match = SNOWFLAKE.search(s)
            if match:
                ids.append(match.group(1))
    return ids


def safe_name(label):
    return re.sub(r"[^\w.\-]+", "_", str(label))[:60]


def unused_path(path):
    """Ne jamais écraser une sauvegarde : elle peut contenir des messages déjà
    supprimés de Discord. Ajoute _2, _3… si le fichier existe."""
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path = f"{base}_{n}{ext}"
        n += 1
    return path


def stored_token():
    """Token gardé dans le trousseau, ou None."""
    if keyring is None:
        return None
    try:
        return keyring.get_password(*KEYRING)
    except KeyringError:
        return None


def ask_token():
    try:
        return getpass.getpass("Token Discord : ").strip()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nAnnulé.")


def remember_token(token):
    try:
        keyring.set_password(*KEYRING, token)
        print("Token gardé dans le trousseau : il ne sera plus demandé "
              "(--forget pour l'effacer).\n")
    except KeyringError as e:
        print(f"Trousseau indisponible, token non gardé ({type(e).__name__}).\n")


def forget_token():
    try:
        keyring.delete_password(*KEYRING)
        print("Token effacé du trousseau.")
    except PasswordDeleteError:
        print("Aucun token dans le trousseau.")
    except KeyringError as e:
        sys.exit(f"Trousseau indisponible ({type(e).__name__}).")


def load_state(path):
    state = {"done": [], "deleted_total": 0}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                state.update(json.load(f))
        except (ValueError, OSError):
            print(f"(fichier de reprise illisible, ignoré : {path})")
    return state


def save_state(path, state):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f)


_EPILOG = """
DANS QUEL ORDRE COMBINER LES OPTIONS
------------------------------------
1) Trouver les IDs :
       --list-dms  ou  --list-guilds

2) Choisir une cible (obligatoire pour toute action) :
       --dm ID            un DM ou un groupe DM
       --guild ID         un serveur
       --all-dms          tous tes DM
       --from-file f.txt  une liste d'IDs (le 1er nombre de 17 chiffres ou plus
                          de chaque ligne est pris comme ID)

3) Choisir quoi faire :
       --dm ID --list                          compter, sans toucher à rien
       --dm ID --save ./backup --export-only   sauvegarder sans supprimer
       --dm ID --save ./backup                 sauvegarder puis supprimer
       --dm ID                                 supprimer sans sauvegarder (dangereux)
   Sans --list ni --export-only, le script propose de supprimer. Il demande
   une confirmation, sauf avec --yes.

4) Filtrer, si besoin :
       --type image|video|file|link|text
       --contains "un mot"

SAUVEGARDER TOUTE UNE CONVERSATION
----------------------------------
       --dm ID --save ./backup --export-only --include-others
   Le fichier porte le suffixe "_full". La suppression ne touche que tes
   messages, jamais ceux des autres.

NE PLUS RETAPER LE TOKEN
------------------------
       --list-dms --remember   le demande une fois, puis le garde dans le
                               trousseau chiffré du système
       --forget                l'efface du trousseau

GROS VOLUMES
------------
       --max 2000   s'arrêter après 2000 suppressions, relancer pour continuer
   Un salon vidé entièrement est noté dans le fichier de reprise (--state) et
   sauté au lancement suivant. Supprime ce fichier pour tout reprendre.
"""


def main():
    p = argparse.ArgumentParser(
        prog="discord_cleaner.py",
        description="Liste, sauvegarde et supprime TES propres messages Discord.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--guild", metavar="ID", help="ID d'un serveur à traiter")
    p.add_argument("--dm", metavar="ID", help="ID d'un DM ou groupe DM à traiter")
    p.add_argument("--all-dms", action="store_true", help="traiter tous tes DM")
    p.add_argument("--from-file", metavar="F", help="fichier d'IDs (1 par ligne)")
    p.add_argument("--as", dest="kind", choices=["dm", "guild"], default="dm",
                   help="type des IDs de --from-file (défaut dm ; groupe DM = dm)")
    p.add_argument("--list-guilds", action="store_true", help="lister tes serveurs et leurs IDs")
    p.add_argument("--list-dms", action="store_true", help="lister tes DM et leurs IDs")
    p.add_argument("--list", action="store_true", help="dry-run : compte sans rien supprimer")
    p.add_argument("--save", metavar="DIR", help="sauvegarder chaque salon en .txt dans DIR")
    p.add_argument("--export-only", action="store_true", help="sauvegarder sans supprimer")
    p.add_argument("--include-others", action="store_true",
                   help="DM seulement : sauvegarder AUSSI les messages de l'autre "
                        "(export uniquement ; non supprimables)")
    p.add_argument("--type", choices=["image", "video", "file", "link", "text"],
                   help="ne garder que ce type de contenu")
    p.add_argument("--contains", metavar="TEXTE", help="ne garder que les messages contenant TEXTE")
    p.add_argument("--delay", type=float, default=1.0,
                   help="pause (s) entre suppressions, augmentée si Discord le demande (défaut 1.0)")
    p.add_argument("--search-delay", type=float, default=1.0,
                   help="plancher (s) entre deux pages de recherche serveur (défaut 1.0)")
    p.add_argument("--max", dest="max_del", metavar="N", type=int,
                   help="s'arrêter après N suppressions")
    p.add_argument("--state", metavar="F", default=".discord_cleaner_state.json",
                   help="fichier de reprise : salons déjà vidés (défaut %(default)s)")
    p.add_argument("--yes", action="store_true", help="ne pas demander confirmation avant suppression")
    p.add_argument("--remember", action="store_true",
                   help="garder le token dans le trousseau chiffré du système")
    p.add_argument("--forget", action="store_true", help="effacer le token du trousseau")
    args = p.parse_args()

    if (args.remember or args.forget) and keyring is None:
        p.error("il faut installer 'keyring' :  pip install keyring")
    if args.forget:
        forget_token()
        return

    if not (args.guild or args.dm or args.all_dms or args.from_file
            or args.list_guilds or args.list_dms):
        p.error("Précise une cible : --guild / --dm / --all-dms / --from-file "
                "(ou --list-guilds / --list-dms)")
    if args.export_only and not args.save:
        p.error("--export-only demande aussi --save DIR")
    if args.max_del is not None and args.max_del < 1:
        p.error("--max doit être au moins 1")
    if args.delay < 0 or args.search_delay < 0:
        p.error("les délais ne peuvent pas être négatifs")
    if args.from_file and not os.path.isfile(args.from_file):
        p.error(f"fichier introuvable : {args.from_file}")

    token = os.environ.get("DISCORD_TOKEN")
    if not token and not args.remember:  # --remember : en demander un nouveau
        token = stored_token()
    token = token or ask_token()
    signal.signal(signal.SIGINT, _on_sigint)
    c = Cleaner(token, floor_delay=args.delay, search_delay=args.search_delay)
    if args.remember:  # seulement après une connexion réussie
        remember_token(token)

    if args.list_guilds:
        print("Tes serveurs :"); c.list_guilds(); return
    if args.list_dms:
        print("Tes DM :"); c.list_dms(); return

    # Construire la liste de cibles : (channel_or_guild_id, kind)
    jobs = []
    if args.guild:
        jobs.append((args.guild, "guild"))
    if args.dm:
        jobs.append((args.dm, "dm"))
    if args.all_dms:
        jobs += [(cid, "dm") for cid in c.all_dm_ids()]
    if args.from_file:
        jobs += [(i, args.kind) for i in read_ids_from_file(args.from_file)]

    jobs = list(dict.fromkeys(jobs))
    if not jobs:
        sys.exit("Aucune cible trouvée.")

    if args.save:
        os.makedirs(args.save, exist_ok=True)

    filt = dict(contains=args.contains, ctype=args.type)
    deleting = not (args.list or args.export_only)
    state = load_state(args.state)
    found_total = deleted = 0

    for idx, (target, kind) in enumerate(jobs, 1):
        if _INTERRUPT:
            break
        print(f"\n=== [{idx}/{len(jobs)}] {kind} {target} ===")
        if deleting and target in state["done"]:
            print(f"  déjà vidé, sauté (supprime {args.state} pour le reprendre)")
            continue

        inc = args.include_others and kind == "dm"
        msgs = (c.find_in_guild(target, **filt) if kind == "guild"
                else c.find_in_dm(target, include_others=inc, **filt))
        # find_in_guild renvoie déjà channel_id ; pour les DM on l'ajoute :
        for m in msgs:
            m.setdefault("channel_id", target)
        if inc:
            print(f"  {len(msgs)} messages dans la conversation (toi + les autres).")
        else:
            print(f"  {len(msgs)} messages t'appartenant.")
        if not c.complete:
            print("  attention : la recherche n'est pas allée au bout.")
        system = sum(m["author"]["id"] == c.me and m.get("type") in SYSTEM_TYPES for m in msgs)
        if system:
            print(f"  dont {system} messages système (appels…), impossibles à supprimer.")
        found_total += len(msgs)

        if args.save and msgs:
            label = safe_name(c.channel_label(target, kind))
            suffix = "_full" if inc else ""
            path = unused_path(os.path.join(args.save, f"{kind}_{label}_{target}{suffix}.txt"))
            c.export_txt(msgs, path)
            print(f"  sauvegardé -> {path}")

        if not deleting:
            continue
        if _INTERRUPT:
            print("  interrompu : rien n'a été supprimé dans ce salon.")
            break

        # On ne supprime que ses propres messages, hors messages système.
        to_delete = [m for m in msgs
                     if m["author"]["id"] == c.me and m.get("type") not in SYSTEM_TYPES]
        # Un salon n'est « vidé » que si on a tout vu, sans filtre.
        everything = c.complete and not (args.contains or args.type)
        n_del = 0
        if to_delete:
            limit = None if args.max_del is None else args.max_del - deleted
            if not args.yes:
                n = len(to_delete) if limit is None else min(len(to_delete), limit)
                ans = input(f"  Supprimer {n} messages ? IRRÉVERSIBLE [oui/non] ")
                if _INTERRUPT or ans.strip().lower() not in ("oui", "o", "yes", "y"):
                    print("  ignoré.")
                    continue
            n_del = c.delete_all(to_delete, limit=limit)
            deleted += n_del
            state["deleted_total"] += n_del
        if everything and n_del == len(to_delete):
            state["done"].append(target)
        save_state(args.state, state)

        if args.max_del is not None and deleted >= args.max_del:
            print(f"\n[--max {args.max_del} atteint : relance la même commande pour continuer]")
            break

    print(f"\n>>> Messages trouvés : {found_total}")
    if deleting:
        print(f">>> Supprimés : {deleted} (au total : {state['deleted_total']})")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as e:
        sys.exit(f"\nConnexion à Discord perdue ({type(e).__name__}). Relance la même commande.")
