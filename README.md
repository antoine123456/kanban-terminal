# kanban-terminal

**[Essayer en ligne →](https://antoine123456.github.io/kanban-terminal/)** — le tableau dans le navigateur, sans rien installer : mêmes touches, et le fichier Markdown à côté.

Un fichier Markdown d'idées affiché en **tableau Kanban interactif dans le terminal**, assez compact pour le panneau du bas de VS Code.

Le fichier reste la source : chaque action modifie la ligne de la carte (et rien d'autre), et le tableau se recharge tout seul quand le fichier change, par exemple quand tu l'édites dans VS Code en même temps.

![Le tableau dans un terminal : déplacer une carte, ranger une idée, le menu des tags, le Gantt (G), les tests (U)](docs/demo.gif)

## Installation

Il faut Python 3.10 ou plus.

```sh
git clone https://github.com/antoine123456/kanban-terminal.git
pipx install -e kanban-terminal          # les commandes kanban, gantt, tests, kanban-snippets et kanban-tidy partout
# ou, sans pipx :
cd kanban-terminal && python3 -m venv .venv && .venv/bin/pip install -e .
```

Pour les issues GitHub (touches **o i c g**), installer aussi [`gh`](https://cli.github.com) et lancer `gh auth login` une fois.

## Utilisation

```sh
kanban                 # cherche idee.md, ideas.md, TODO.md… dans le dossier courant (aucun : crée idee.md)
kanban chemin/idees.md
kanban --repo propriétaire/nom   # si le dépôt GitHub n'est pas celui du git du fichier
kanban --theme light             # ou dark ; auto par défaut (aussi : KANBAN_THEME=light)
kanban --no-splash               # sans l'animation d'accueil (aussi : KANBAN_NO_SPLASH=1)
```

**Accueil** : au lancement, par-dessus le tableau déjà affiché et utilisable, « KANBAN » se forme en pur ASCII — des caractères au hasard (lettres, ponctuation) qui clignotent dans les couleurs du tableau (celles de ses sections), puis se fixent d'une couleur unie —, « terminal » se décode dessous, six caractères quittent le titre pour devenir « by coda », y retournent, puis le titre explose : les caractères s'envolent dans tous les sens, au-dessus des cartes. Entre les caractères, le tableau reste visible. Environ 2,5 secondes ; la première touche ou le premier clic l'arrête et fait son travail habituel. Le titre prend la taille qui tient dans le terminal, sinon une ligne.

**Versions** : en haut à droite, celle du projet du fichier — une ligne `- version: 1.2` dans les Règles, sinon celle de `pyproject.toml`, `package.json` ou `Cargo.toml` du dossier, sinon le dernier tag git ; en bas à droite, celle de kanban-terminal (`KT v0.2.0`).

**Sans fichier d'idées** : `kanban` dans un dossier qui n'en a pas crée `idee.md`, avec les sections habituelles (Règles, Tags, Idées, Correction, Plan, Pending).

**Clair ou sombre** : comme le terminal autour. Au démarrage, le tableau demande au terminal sa couleur de fond ; sinon il lit le thème de VS Code (`workbench.colorTheme`, ou le thème jour / nuit si `window.autoDetectColorScheme` est activé), sinon l'apparence du système. Il suit ensuite les changements (VS Code ou macOS qui passent en mode nuit) toutes les 3 s. **T** bascule à la main.

Dans VS Code, ouvre un terminal dans le panneau du bas (⌃`), lance `kanban`, puis déplace le terminal où tu veux (clic droit sur l'onglet → « Déplacer dans la zone d'éditeur » pour l'avoir à côté du code).

### Touches

| | |
|---|---|
| ← → ↑ ↓ (ou h j k l), clic | se déplacer, un clic sélectionne ; **Entrée** (seulement) : détail de la carte (notes, issues). Dedans, les flèches passent d'une carte à l'autre, les touches du tableau marchent (**e**, **⇧←→**, **1-4**, **o**, **x**…) et le détail suit la carte ; un clic sur une autre carte montre la sienne, ailleurs le ferme |
| **⇧← ⇧→** (ou **⌥← ⌥→**, `<` `>`), **1 2 3 4** | déplacer la carte : À trier / À faire / En cours / Fait (colonnes libres : **1** à **9**, la n-ième) |
| **⌥↑ ⌥↓** (ou **⇧↑ ⇧↓**) | monter / descendre la carte dans sa liste (et dans le fichier, dans sa section) : en haut, la plus prioritaire |
| champ d'ajout / modification | sous le texte, **@ un tag…** : le menu des tags (les plus utilisés d'abord, avec leur description), le choisi s'ajoute à la fin ; **auto tag** (ou **⌃T**) ajoute les tags des cartes du fichier qui ressemblent à celle-ci (mêmes mots) ; **Tab** passe de l'un à l'autre quand il n'y a pas de tag à compléter ; un clic en dehors ferme le champ en gardant le texte (comme **Entrée**) |
| **@** | ajouter une carte en commençant par ses tags : comme **a**, le champ s'ouvre avec `@` déjà tapé (Tab complète le tag) |
| **a** | ajouter une carte dans la colonne où l'on est : « À trier », ou « À faire » / « En cours » / « Fait » dans la section de la carte choisie (la première si la colonne est vide) |
| **e** / **E** | modifier le texte (dans le champ, ↑↓ vont au début / à la fin ; un texte long s'affiche en entier dessous, sur plusieurs lignes) / ouvrir le fichier à la ligne dans VS Code (`code -g`) ou `$EDITOR` |
| **o** · **i** · **c** · **g** | GitHub : ouvrir l'issue · créer l'issue de la carte (milestone d'après son tag) · fermer / rouvrir · actualiser |
| **/** · **t** · **s** · **f** · **w** | chercher · filtrer par tag (@v1…) · par section · cacher « Fait » · texte complet sur plusieurs lignes |
| double clic | sur une carte : la modifier (comme **e**) ; ailleurs dans une colonne : ajouter une carte dans cette colonne (comme **a**) |
| triple clic sur une colonne, **z** | la colonne seule, en plein écran ; ←→ passent à la voisine ; **Échap** (ou un autre triple clic) revient aux quatre |
| **x** · **X** | Claude Code : traiter la carte choisie · traiter toute la boîte « À trier » (voir plus bas) |
| **Échap** · **r** · **T** · **?** · **q** | effacer les filtres (dans le Gantt ou les tests : retour au tableau) · recharger · clair / sombre · aide · quitter |

En sortant une carte de « À trier », rien n'est demandé : elle va dans la section de son jalon (`@v1` → « ## v1 », créée au besoin, sous le groupe de son tag, comme `*v1`), un `@bug` dans « Correction », sinon dans la première section (Idées). Une carte passée dans « Fait » qui a une issue encore ouverte propose de la fermer sur GitHub. La colonne « Fait » montre en haut les tâches faites le plus récemment : par numéro d'issue (#N), une carte sans issue prenant celui de la carte au-dessus d'elle dans le fichier.

### Lancer Claude depuis le tableau

**x** lance [Claude Code](https://claude.com/claude-code) sur la carte choisie : le tableau s'efface, `claude` s'ouvre dans le même terminal, dans le dossier du fichier, avec le texte de la carte (et ses notes) comme première demande. **X** lui demande de traiter toute la boîte « À trier » (« exécute Pending »). Quand tu quittes Claude (`/exit` ou ⌃D deux fois), le tableau revient, rechargé avec ce que Claude a changé dans le fichier. Autre commande : `KANBAN_CLAUDE="claude --model opus" kanban`.

**Pour que Claude s'en serve** : [docs/pour-claude.md](docs/pour-claude.md) dit à Claude comment tenir le fichier (modifications ciblées seulement, Pending → Idées, issues) et y écrire le plan de chaque demande pour le Gantt. Dans le `CLAUDE.md` d'un projet : `@~/Documents/kanban-terminal/docs/pour-claude.md`.

**Le skill Claude Code** : [skills/kanban-terminal/SKILL.md](skills/kanban-terminal/SKILL.md) apprend à Claude, dans n'importe quel projet, à se servir de kanban-terminal : traiter le Pending (« continue with the pending »), écrire le plan sur le Gantt et le faire avancer, une issue par changement, installer kanban-tidy. Pour l'installer (une fois) : `ln -s ~/Documents/kanban-terminal/skills/kanban-terminal ~/.claude/skills/kanban-terminal`.

### Vue Gantt (G)

**G** passe du tableau au Gantt du même fichier, par tâche ; dans le Gantt, **v** le montre par agent (et revient par tâche) ; **G** ou **Échap** ramènent au tableau. Aussi en ligne de commande : `gantt fichier.md` (`--by task`, `--play` rejoue le plan, `--watch` reste ouvert et suit le fichier). Dans la vue, **↑↓** (ou **j k**) ou **un clic** éclairent une ligne d'un bout à l'autre, pour la suivre de son nom jusqu'à ses barres ; un clic sur la ligne éclairée l'éteint. Avec une horloge (`start:`), l'en-tête donne aussi la **fin prévue au rythme réel** : ce qui reste du plan, étiré comme ce qui est fait (« end ≈ 11:17 at this pace (×0.28) » = presque quatre fois plus vite que prévu).

Une carte apparaît sur le Gantt si elle a une note `gantt: début-fin` (en créneaux). Son tag `@volet1`… donne la couleur, son tag d'agent donne la ligne. Dans la section Règles :

```markdown
- agents: lead, scan, you          l'ordre des lignes (you = tes relectures, ◆)
- unit: 5 min                      la durée d'un créneau
- start: 2026-11-18 15:00          optionnel : le début réel du travail
```

Les barres n'ont pas de texte : trois teintes de la couleur de la phase, █ fait, ▒ en cours, ░ à faire.

La **ligne rouge ┃** montre l'avancement, et seuls des **marqueurs** la font bouger : une carte cochée `[_]` ou `[X]`, ou une note `at: 60%` sous une carte en cours (la barre se remplit jusque-là). Elle se place sur la première carte pas finie, à son début ou à son marqueur : tout ce qui est à gauche est fait. Avec `start:` dans Règles, une ligne grise **┊** montre l'horloge, et l'en-tête dit l'avance ou le retard.

### Vue Tests (U)

**U** affiche les tests du projet comme l'ancien lanceur JUnit : une barre **verte** si tout passe, **rouge** dès qu'un test échoue, puis `Runs · Errors · Failures · Skipped`. En dessous, les échecs d'abord, puis les autres en gris. Les tests ne se lancent pas tout seuls : **r** les lance (et les relance). ↑↓ sur un test montre sa trace ; **Entrée** ou **un clic** sur un échec ouvre son fichier à la ligne dans VS Code (`code -g`, sinon `$EDITOR`) — la dernière ligne de la trace qui est un fichier du projet, pas des bibliothèques (Python, pytest, Java / Kotlin, Jest…). **U** ou **Échap** : retour au tableau. En ligne de commande : `tests [dossier]`, qui renvoie le code 1 si c'est rouge.

Les résultats sont lus dans des rapports **JUnit XML**, le format que savent écrire tous les outils de test. Le projet est trouvé en remontant à la racine git, puis :

| Projet | Commande lancée |
|---|---|
| `pom.xml` | `mvn test` → `target/surefire-reports/` |
| `build.gradle(.kts)` | `gradle test` → `build/test-results/test/` |
| Python avec pytest | `pytest --junitxml` |
| Python avec `tests/` | unittest, via `unittest_xml.py` (unittest n'écrit pas de JUnit XML) |
| autre (Jest, cargo…) | `tests --cmd "…" --report "chemin/*.xml"` |

Python : le `.venv` du projet est utilisé s'il existe.

## Format du fichier

```markdown
## Idées                          une section = une catégorie de cartes
- [ ] à faire                     [ ] À faire · [_] En cours · [x] ou [X] Fait
- [_] à moitié fait (#12) @v1     #12 = issue GitHub · @v1 = tag (le milestone de l'issue)
- [ ] mise de côté @v1 @plus-tard @plus-tard l'emporte : carte grisée, hors du filtre @v1
  - une note                      les lignes indentées sont les notes de la carte
conjugaison:                      une ligne finie par « : » = groupe des cartes qui suivent
## Correction
- [X] corrigé (#20) @v1
## Pending                        la boîte de réception (Pending, Inbox, À trier) : chaque « - » est une carte
- [ui] une idée à classer         une marque inconnue devient un tag ([ui] → @ui une fois rangée)
- une autre
- la couleur qui aide *v1 @ui     *v1 = le jalon : la carte part dans « ## v1 », groupe « ui: »
```

**Ranger par jalon : `*v1`.** Une carte qui contient `*v1` (en l'écrivant avec **a** / **e**, ou dans le fichier) part dans la section « ## v1 », créée au besoin (avant Correction, Plan, Pending), sous le groupe de son premier autre tag (« ui: », créé aussi) — en haut de la section si elle n'en a pas. Elle garde `@v1` (couleur, filtre **t**, milestone de l'issue), ses notes et sa coche ; une carte du Pending devient « [ ] ». Le tableau range à chacune de ses écritures, `kanban-tidy --watch` à chaque enregistrement. `#` reste l'issue (#12). Dans le champ, `*v` puis Tab complète le jalon.

Une section « Règles » (ou « Rules ») n'a pas de cartes, ni « Tags », ni « Réponses détaillées ». Elle peut décrire les tags, une ligne par tag :

```markdown
## Règles
- @idée: une idée pas encore planifiée
- @volet1: préparer
```

**Couleurs des tags** : un jalon (`@v1`, `@volet2`…) colore la barre à gauche de la carte, avec la même couleur que sa phase dans le Gantt. Les autres tags s'écrivent avant le texte, en gras et en couleur (toujours la même pour un tag) : `[idée]` dans la boîte « À trier » et `@idée` une fois la carte rangée s'affichent pareil. Le menu **t** et le détail (**Entrée**) montrent la description de chaque tag. Un jalon sans description prend le nom de la section où sont ses cartes.

**Choisir la couleur d'un tag** : une troisième case dans le tableau « ## Tags », un nom de couleur (anglais ou français : `magenta`, `vert`, `bright_red`, `orange`…) ou un code `#hex`. Sans couleur, ou avec un nom inconnu, le tag garde sa couleur automatique. Pour un jalon, la couleur vaut pour la barre de ses cartes et pour sa section « ## v1 » (`*v1` s'écrit dans une carte pour la ranger ; la carte garde ensuite `@v1`, c'est ce tag que la ligne colore — `| *v1 | … |` marche aussi). Le Gantt garde ses couleurs de phase.

```markdown
## Tags
| tag | description | couleur |
|---|---|---|
| @ui | l'interface | magenta |
| @v1 | version 1 | #2e9e6a |
| @bug | un bug | rouge |
```

**Colonnes libres (prise de notes)** : une ligne `- columns: Lire, En cours, Archivé` (ou `- colonnes: …`) dans les Règles remplace les quatre colonnes par celles-là, dans cet ordre. La colonne d'une carte est alors sa marque, `- [Lire] Dune` (majuscules ignorées, jusqu'à 40 caractères) ; `[X]` va dans la dernière, une ligne sans marque (ou avec une autre) dans la première. **⇧←→** et **1**-**9** changent la marque ; **a** ajoute dans la colonne où l'on est, dans la section de la carte choisie (sinon la première, ou « ## Notes » créée) ; **f** cache la dernière colonne. Les sections restent des catégories (la couleur de la barre, le filtre **s**), le Pending est une section comme les autres et une ligne `- ` est toujours une carte (pas une note de celle du dessus). Enlever la ligne rend les quatre colonnes ; le tableau suit le fichier sans redémarrer.

```markdown
## Règles
- columns: Lire, En cours, Archivé

## Livres
- [Lire] Dune @roman
- [En cours] Le Horla
- [Archivé] Germinal
```

**Les tags proposés en tapant, dans VS Code** : `kanban-snippets` lit les tags et leurs descriptions (lignes `- @tag: …` des Règles, ou tableau `| @tag | description |` sous une section « ## Tags ») et écrit `.vscode/markdown.code-snippets` à côté du fichier. Taper `@v` dans un fichier Markdown propose alors `@v1` avec sa description. La commande signale aussi les tags utilisés sans description.

```sh
kanban-snippets                # idee.md, ideas.md, TODO.md… du dossier courant
kanban-snippets chemin/idees.md
```

Pour la lancer depuis VS Code (F1 → « Tasks: Run Task »), et à chaque ouverture du dossier, ajoute une tâche dans `.vscode/tasks.json` :

```json
{ "version": "2.0.0", "tasks": [
  { "label": "Tags → snippets", "type": "shell", "command": "kanban-snippets",
    "problemMatcher": [], "runOptions": { "runOn": "folderOpen" } } ] }
```

Les suggestions apparaissent en tapant si `"[markdown]": { "editor.quickSuggestions": { "other": "on" } }` est dans les réglages.

**Ranger le fichier à chaque enregistrement** : `kanban-tidy` range le fichier d'idées, sans IA :

- **Pending numéroté** : chaque point devient une carte du tableau (`- `) et reçoit un numéro dans l'ordre du fichier, `- P1 @tag …`, `- P2 …` (P plutôt que #, qui désigne une issue). Un point commence par `- `, ou par `@…` après une ligne vide ; le reste (un log collé, une réponse `→ …`) reste dans le point du dessus.
- **Jalons** : une carte avec `*v1` part dans « ## v1 », sous le groupe de son tag (voir « Ranger par jalon »).
- **Tags manquants** : un tag utilisé dans le Pending mais décrit nulle part reçoit une ligne `| @tag | à décrire |` dans le tableau « ## Tags ».
- **Snippets** : `.vscode/markdown.code-snippets` est réécrit (comme `kanban-snippets`).

Le fichier n'est réécrit que si quelque chose change, et pas s'il a été réenregistré entre-temps.

```sh
kanban-tidy                    # une fois
kanban-tidy idee.md --watch    # à chaque enregistrement
```

Dans VS Code, une tâche de fond le lance à l'ouverture du dossier, puis il range à chaque enregistrement :

```json
{ "label": "idee.md → rangé à chaque enregistrement", "type": "shell",
  "command": "kanban-tidy idee.md --watch", "isBackground": true, "problemMatcher": [],
  "presentation": { "reveal": "never", "panel": "dedicated" }, "runOptions": { "runOn": "folderOpen" } }
```

Les issues GitHub passent par la commande `gh`, si elle est installée et connectée. Sans elle, le tableau marche quand même et affiche juste les numéros.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests
```
