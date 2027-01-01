"""kanban-terminal: a Markdown idea list as an interactive Kanban board in the
terminal — small enough for VS Code's bottom panel."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
import zlib

from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.suggester import Suggester
from textual.widgets import Button, Footer, Input, Label, OptionList, Select, Static
from textual.widgets.option_list import Option

from . import gantt as gt
from . import autotag as at
from . import junit
from . import splash as sp
from . import version as ver
from . import theme as th
from .gh import GitHub, milestone_tag, tag_milestone
from .model import STAR, TAG, Board, Card, is_inbox, recent_first

SECTION_COLORS = ["#4f8ff7", "#f25f5c", "#b48ead", "#56b6c2", "#e5c07b"]
INBOX_COLOR = "#d7a700"
MUTED = "bright_black"  # the terminal's grey: "dim" turns into black boxes in VS Code's terminal
LATER = "plus-tard"  # the tag that puts a card aside


class CardList(OptionList):
    """A column. A click selects the card (Entrée opens its detail); a double
    click shows the column full screen (KanbanApp.on_click)."""

    async def _on_click(self, event: events.Click) -> None:
        event.prevent_default()
        if event.chain >= 2:   # a double / triple click: the app edits, adds or zooms
            return
        i = event.style.meta.get("option")
        if i is not None:
            self.highlighted = i

    def render_line(self, y: int):
        # Textual never draws the mouse-over on the highlighted card, and a
        # column without the focus draws its cursor invisible (ANSI themes):
        # its first card then never lit up under the mouse. Drawn as hovered.
        h = self.highlighted
        if h is not None and not self.has_focus and self._mouse_hovering_over == h:
            self.set_reactive(CardList.highlighted, None)
            try:
                return super().render_line(y)
            finally:
                self.set_reactive(CardList.highlighted, h)
        return super().render_line(y)

    # ⌥↑ sent as « Échap » then ↑ (iTerm2 « Esc+ », Terminal.app « Option as
    # Meta »): the app holds Échap a moment, the arrow turns it into ⌥↑.
    def action_cursor_up(self) -> None:
        if not self.app.alt_arrow(-1):
            super().action_cursor_up()

    def action_cursor_down(self) -> None:
        if not self.app.alt_arrow(1):
            super().action_cursor_down()


# ── Tags: groups and completion ──
TYPE_TAGS = {"bug", "feature", "idée", "idee", "question", "ui", "doc", "perf"}
TAG_GROUPS = ["Jalons", "Type", "Thèmes"]


# Milestones colour the card's left bar, like the Gantt's phases (same order);
# the other tags are a bold coloured word before the text.
PHASE_COLORS = ["blue", "green", "magenta", "cyan", "yellow", "red"]
TYPE_COLORS = {"bug": "red", "feature": "green", "idée": INBOX_COLOR, "idee": INBOX_COLOR,
               "question": INBOX_COLOR, "ui": "magenta", "doc": "cyan", "perf": "#d19a66"}
THEME_COLORS = ["#4f8ff7", "#c678dd", "#56b6c2", "#2e9e6a", "#d19a66", "#e06c75", "#b48ead", "#d7a700"]
MILESTONE = re.compile(r"(?:v|volet|phase)(\d+)$", re.I)
# a colour named in the « ## Tags » table (third cell), in French too
FR_COLORS = {"rouge": "red", "vert": "green", "verte": "green", "bleu": "blue", "bleue": "blue",
             "jaune": "yellow", "orange": "#e5843a", "violet": "#a06cd5", "violette": "#a06cd5",
             "rose": "#e86aa6", "gris": "#888888", "grise": "#888888", "blanc": "white",
             "blanche": "white", "noir": "black", "noire": "black", "marron": "#a0522d",
             "brun": "#a0522d", "turquoise": "#40c4b4", "cyan": "cyan", "magenta": "magenta"}
FILE_COLORS: dict[str, str] = {}   # {tag: colour} of the file shown (KanbanApp.rebuild)


def color_name(name: str) -> str | None:
    """« magenta », « vert », « #2e9e6a », « bright_red » → a colour Rich
    knows; None for anything else (the tag keeps its own colour)."""
    from rich.color import Color, ColorParseError
    n = name.strip().lower().replace(" ", "_").replace("-", "_")
    n = FR_COLORS.get(n, n)
    try:
        Color.parse(n)
    except ColorParseError:
        return None
    return n


def file_colors(colors: dict[str, str]) -> dict[str, str]:
    """{tag: colour} from the Tags table, the names checked, by tag in lower case."""
    return {t.lower(): c for t, name in colors.items() if (c := color_name(name))}


def tag_color(tag: str) -> str:
    """Always the same colour for a tag (between runs too); the one named in
    the « ## Tags » table first."""
    t = tag.lower()
    if t in FILE_COLORS:
        return FILE_COLORS[t]
    if m := MILESTONE.fullmatch(t):
        return PHASE_COLORS[(int(m.group(1)) - 1) % len(PHASE_COLORS)]
    if t == LATER:
        return "#777777"
    return TYPE_COLORS.get(t) or THEME_COLORS[zlib.crc32(t.encode()) % len(THEME_COLORS)]


def tag_group(tag: str) -> str:
    """The tags in three groups (a hierarchy for the t menu): the milestones
    (@v1, @v2, @volet1, @plus-tard), the kind of card (@bug, @feature…) and the
    rest — what the card is about (@helmoltz, @kanban…)."""
    t = tag.lower()
    if re.fullmatch(r"v\d+|volet\d+", t) or t == LATER:
        return "Jalons"
    return "Type" if t in TYPE_TAGS else "Thèmes"


class TagSuggester(Suggester):
    """After an @, the most used tag that starts with what's typed; after a *,
    the milestone (*v1). Tab or → takes it."""

    def __init__(self, tags: list[str]):
        super().__init__(use_cache=False, case_sensitive=True)
        self.tags = tags  # most used first

    async def get_suggestion(self, value: str) -> str | None:
        m = re.search(r"(?<!\S)([@*])([\w\-]*)$", value)
        if not m:
            return None
        pre = m.group(2).lower()
        tags = self.tags if m.group(1) == "@" else [t for t in self.tags if MILESTONE.fullmatch(t.lower())]
        t = next((t for t in tags if t.lower().startswith(pre) and t.lower() != pre), None)
        return value + t[len(pre):] if t else None


# ── Small dialogs ──
class LineInput(Input):
    """One line of text: ↑ goes to its start, ↓ to its end."""
    BINDINGS = [Binding("up", "home", show=False), Binding("down", "end", show=False)]


class Ask(ModalScreen[str | None]):
    """One line of text (add, edit, search); with tags, @ completes them, and
    under the field a menu of the tags and an « auto tag » button (#40). A
    click outside the box closes it, keeping what is written (#41)."""
    BINDINGS = [Binding("escape", "cancel", "Annuler"), Binding("tab", "complete", show=False, priority=True),
                Binding("ctrl+t", "autotag", "auto tag", show=False)]

    def __init__(self, title: str, value: str = "", placeholder: str = "", tags: list[str] | None = None,
                 select: bool = True, autotag=None, info: dict[str, str] | None = None):
        super().__init__()
        self.title_, self.value, self.placeholder, self.tags = title, value, placeholder, tags
        self.select = select   # False: the value is a start (« @ »), typing goes after it
        self.autotag = autotag  # text → the tags to add (autotag.suggest), None: no button
        self.info = info or {}  # tag → description, in the menu

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self.title_, classes="dlg-title")
            yield LineInput(value=self.value, placeholder=self.placeholder,
                            suggester=TagSuggester(self.tags) if self.tags else None, select_on_focus=self.select)
            yield Static(id="ask-full")   # the whole text, on several lines, when it doesn't fit
            if self.tags:
                with Horizontal(id="ask-tags"):
                    yield Select([(Text.assemble((f"@{t}", f"bold {tag_color(t)}"), (f"  {self.info.get(t, '')}", MUTED)), t)
                                  for t in self.tags],
                                 prompt="@ un tag…", compact=True, id="tag-menu")
                    if self.autotag:
                        yield Button("auto tag", compact=True, id="autotag")
            hint = "Entrée pour valider · Échap pour annuler · clic dehors : fermer en gardant le texte · ↑↓ début / fin" + (" · ⌃T auto tag" if self.autotag else "")
            if self.tags:
                hint += " · *v1 : le jalon (la carte va dans « ## v1 », groupe de son tag) · @ puis Tab : tag (les plus utilisés d'abord : " + " ".join("@" + t for t in self.tags[:5]) + ")"
            yield Label(hint, classes="dlg-hint")

    def on_mount(self) -> None:
        self.call_after_refresh(self.show_full)

    @on(Input.Changed)
    def show_full(self) -> None:
        inp = self.query_one(LineInput)
        full = self.query_one("#ask-full", Static)
        too_long = Text(inp.value).cell_len >= inp.content_size.width > 0
        full.display = too_long
        full.update(Text(inp.value, style=MUTED) if too_long else "")

    def action_complete(self) -> None:
        """Tab: the suggested tag when there is one, else the next widget (the menu, the button)."""
        inp = self.query_one(Input)
        if self.focused is inp and inp._suggestion and len(inp._suggestion) > len(inp.value):
            inp.value = inp._suggestion + " "
            inp.cursor_position = len(inp.value)
        else:
            self.focus_next()

    def add_tags(self, tags: list[str]) -> None:
        """Each tag at the end of the text, unless it's there already; back to the field."""
        inp = self.query_one(LineInput)
        text = inp.value.rstrip()
        for t in tags:
            if t not in re.findall(r"(?<!\S)@([\w-]+)", text):
                text = f"{text} @{t}".strip()
        inp.value = text + " "
        inp.focus()
        inp.cursor_position = len(inp.value)

    @on(Select.Changed, "#tag-menu")
    def picked(self, e: Select.Changed) -> None:
        if isinstance(e.value, str):   # not the blank one (clear() below sends it too)
            self.add_tags([e.value])
            e.select.clear()

    @on(Button.Pressed, "#autotag")
    def action_autotag(self) -> None:
        if not self.autotag:
            return
        tags = self.autotag(self.query_one(LineInput).value)
        if tags:
            self.add_tags(tags)
        else:
            self.notify("Pas de tag à proposer : aucune carte qui ressemble à celle-ci", timeout=3)

    def on_click(self, e: events.Click) -> None:
        """Outside the box: closed, with what is written (like Entrée)."""
        if e.widget is self:
            self.dismiss(self.query_one(LineInput).value)

    @on(Input.Submitted)
    def done(self, e: Input.Submitted) -> None:
        self.dismiss(e.value)

    def action_cancel(self) -> None:
        self.dismiss(None)


class Choose(ModalScreen[str | None]):
    """Pick one entry (target section, confirmation)."""
    BINDINGS = [Binding("escape", "cancel", "Annuler")]

    def __init__(self, title: str, choices: list[str]):
        super().__init__()
        self.title_, self.choices = title, choices

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label(self.title_, classes="dlg-title")
            yield OptionList(*[Option(c, id=str(i)) for i, c in enumerate(self.choices)])

    @on(OptionList.OptionSelected)
    def picked(self, e: OptionList.OptionSelected) -> None:
        self.dismiss(self.choices[int(e.option.id)])

    def action_cancel(self) -> None:
        self.dismiss(None)


class TagPicker(ModalScreen[str | None]):
    """t: the tags to show, by group, the most used first; type to narrow.
    Returns the tag, "" for all of them, None when left with Échap."""
    BINDINGS = [Binding("escape", "cancel", "Annuler")]

    def __init__(self, counts: dict[str, int], current: str | None, info: dict[str, str] | None = None):
        super().__init__()
        self.counts, self.current, self.info = counts, current, info or {}

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Label("Afficher le tag…", classes="dlg-title")
            yield Input(placeholder="filtrer…", id="tag-q")
            yield OptionList(id="tag-list")
            yield Label("↑↓ puis Entrée · tape pour filtrer · Échap pour annuler", classes="dlg-hint")

    def on_mount(self) -> None:
        self.fill("")

    def fill(self, q: str) -> None:
        ol = self.query_one("#tag-list", OptionList)
        ol.clear_options()
        q = q.strip().lstrip("@").lower()
        opts: list[Option] = []
        if not q:
            opts.append(Option(("● " if not self.current else "  ") + "tous les tags", id="__all__"))
        for g in TAG_GROUPS:
            ts = [(t, n) for t, n in self.counts.items() if tag_group(t) == g and q in t.lower()]
            if g == "Jalons":   # in their order (@v1, @v2… / @volet1, @volet2…), not by use
                ts.sort(key=lambda tn: (int(m.group(1)) if (m := MILESTONE.fullmatch(tn[0].lower())) else 10**6, tn[0]))
            if not ts:
                continue
            opts.append(Option(Text(g, style=f"bold {MUTED}"), disabled=True))
            for t, n in ts:
                mark = "● " if t == self.current else "  "
                opts.append(Option(Text.assemble(f"{mark}  ", (f"@{t}", f"bold {tag_color(t)}"), (f"  {n}", MUTED),
                                                 (f"  {self.info[t]}" if t in self.info else "", MUTED)), id=t))
        ol.add_options(opts)
        first = next((i for i, o in enumerate(opts) if not o.disabled and (q or o.id == (self.current or "__all__"))), None)
        if first is not None:
            ol.highlighted = first

    @on(Input.Changed, "#tag-q")
    def narrow(self, e: Input.Changed) -> None:
        self.fill(e.value)

    @on(Input.Submitted, "#tag-q")
    def take_first(self, e: Input.Submitted) -> None:
        ol = self.query_one("#tag-list", OptionList)
        if ol.highlighted is not None:
            o = ol.get_option_at_index(ol.highlighted)
            self.dismiss("" if o.id == "__all__" else o.id)

    def on_key(self, e: events.Key) -> None:  # ↑↓ from the filter box move in the list
        if e.key in ("up", "down") and self.focused is self.query_one("#tag-q"):
            ol = self.query_one("#tag-list", OptionList)
            (ol.action_cursor_up if e.key == "up" else ol.action_cursor_down)()
            e.stop()

    @on(OptionList.OptionSelected, "#tag-list")
    def picked(self, e: OptionList.OptionSelected) -> None:
        self.dismiss("" if e.option.id == "__all__" else e.option.id)

    def action_cancel(self) -> None:
        self.dismiss(None)


class Detail(ModalScreen[None]):
    """A card's detail (or the help). With ``nav``, the arrows keep moving on
    the board underneath and the detail follows the card."""
    BINDINGS = [Binding("escape,enter,q", "close", "Fermer"),
                Binding("up,k", "nav(0, -1)", show=False), Binding("down,j", "nav(0, 1)", show=False),
                Binding("left,h", "nav(-1, 0)", show=False), Binding("right,l", "nav(1, 0)", show=False)]

    def __init__(self, body: Text, nav=None):
        super().__init__()
        self.body, self.nav = body, nav

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog wide"):
            yield Static(self.body, id="detail-body")
            yield Label("↑↓←→ carte suivante · les touches du tableau marchent (e, ⇧←→, 1-4…) · clic sur une autre carte : la sienne · Échap pour fermer"
                        if self.nav else "Échap pour fermer", classes="dlg-hint")

    def refresh_body(self) -> None:
        """The card changed underneath (e, a move…): its detail again."""
        if self.nav and (body := self.app.detail_text()) is not None:
            self.query_one("#detail-body", Static).update(body)

    def action_nav(self, dx: int, dy: int) -> None:
        body = self.nav(dx, dy) if self.nav else None
        if body is not None:
            self.query_one("#detail-body", Static).update(body)

    def on_click(self, e: events.Click) -> None:
        """Outside the box: on another card, its detail; anywhere else, closed."""
        if e.widget is not self:
            return
        if self.nav and (body := self.app.detail_at(e.screen_x, e.screen_y)) is not None:
            self.query_one("#detail-body", Static).update(body)
        else:
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


HELP = """[b]Se déplacer[/b]  ←→ colonne · ↑↓ carte · clic : sélectionner · Entrée : détail (les flèches et les touches du tableau y marchent, un clic sur une autre carte montre la sienne, ailleurs le ferme)
[b]Déplacer la carte[/b]  ⇧← ⇧→ (ou ⌥← ⌥→, < >) — hors de « À trier » : la section de son jalon (@v1 → ## v1), un @bug dans Correction, sinon la première — · 1 À trier · 2 À faire · 3 En cours · 4 Fait (colonnes libres : 1-9) · ⌥↑ ⌥↓ (ou ⇧↑ ⇧↓) monter / descendre (en haut = prioritaire)
[b]Écrire[/b]  @ ajouter une carte en commençant par ses tags (« @ » déjà tapé) · a ajouter dans la colonne où l'on est (À trier, ou À faire / En cours / Fait dans la section de la carte choisie, sinon la première) · e modifier le texte (↑↓ début / fin ; long, il s'affiche en entier dessous) · E ouvrir dans l'éditeur à la ligne
[b]GitHub[/b]  o ouvrir l'issue · i créer l'issue de la carte · c fermer / rouvrir l'issue · g actualiser
[b]Jalon[/b]  *v1 dans le texte d'une carte : elle va dans la section « ## v1 » (créée au besoin), sous le groupe de son premier tag (« ui: »), et garde @v1 — en l'écrivant ici (a, e) ou dans le fichier (kanban-tidy)
[b]Tags[/b]  @volet1, @v2… colorent la barre de gauche · les autres s'écrivent en gras, en couleur, avant le texte · leur sens : « - @tag: description » dans Règles, ou le tableau « ## Tags » (montré par t et Entrée) · leur couleur : 3e case du tableau, « | @ui | l'interface | magenta | » (un nom, en français aussi, ou #hex) — un jalon @v1 colore aussi sa section « ## v1 »
[b]Colonnes libres[/b]  « - columns: Lire, En cours, Archivé » dans Règles : ces colonnes à la place des quatre · la colonne d'une carte = sa marque « - [Lire] … » ([X] la dernière, sinon la première) · ⇧←→ et 1-9 la changent · f cache la dernière
[b]Filtres[/b]  / chercher · t choisir le tag (par groupes : jalons, type, thèmes) · s section · f cacher « Fait » · w texte complet · Échap tout effacer
[b]Souris[/b]  double clic sur une carte : la modifier · ailleurs dans une colonne : y ajouter une carte · triple clic : la colonne en plein écran
[b]Champ d'ajout / modification[/b]  « @ un tag… » : le menu des tags · auto tag (⌃T) : les tags des cartes qui ressemblent · Tab : suivant · clic dehors : fermer en gardant le texte
[b]Plein écran[/b]  triple clic sur une colonne (ou z) : elle seule, sur toute la largeur · ←→ la colonne voisine · Échap (ou re-triple clic) : les quatre
[b]Gantt[/b]  G : le Gantt par tâche, v : par agent / par tâche, G ou Échap : retour au tableau · notes « gantt: a-b », lignes agents: / unit: / start: dans Règles · ligne rouge = avancement (cartes cochées, notes « at: 60% »), ┊ = horloge · ↑↓ (j k) ou un clic : éclaire une ligne d'un bout à l'autre
[b]Tests[/b]  U : la barre verte / rouge façon JUnit (pytest, unittest, Maven, Gradle) · r lancer / relancer · ↑↓ un test → sa trace · Entrée ou clic sur un échec : son fichier à la ligne dans VS Code · U ou Échap : retour au tableau · commande : tests
[b]Accueil[/b]  l'animation au lancement, par-dessus le tableau déjà utilisable : la première touche ou le premier clic l'arrête (et fait son travail) · kanban --no-splash (ou KANBAN_NO_SPLASH=1) : sans
[b]Versions[/b]  en haut à droite celle du projet (« - version: » dans Règles, sinon pyproject.toml / package.json / Cargo.toml, sinon le dernier tag git) · en bas à droite celle de kanban-terminal (KT)
[b]Fichier[/b]  rechargé tout seul quand il change · r recharger · q quitter
[b]Thème[/b]  clair / sombre comme VS Code (suit ses changements) · T basculer à la main
[b]Claude[/b]  x traiter la carte avec Claude · X traiter « À trier » (Pending) · le tableau revient quand Claude se ferme"""


class KanbanApp(App):
    TITLE = "kanban"
    CSS = """
    Screen { layout: vertical; }
    #bar { height: 1; padding: 0 1; background: $panel; color: $muted; }
    #foot { dock: bottom; height: 1; }
    #foot Footer { dock: none; width: 1fr; }
    #app-version { width: auto; padding: 0 1; color: $muted; background: $footer-background; }
    #board { height: 1fr; }
    .col { width: 1fr; height: 1fr; border: round $panel-lighten-2; padding: 0; }
    .col:focus-within { border: round $accent; }
    .col.hidden { display: none; }
    #board.zoom .col { display: none; }
    #board.zoom .col.zoomed { display: block; }
    .col-title { height: 1; padding: 0 1; text-style: bold; color: $muted; }
    .col OptionList { height: 1fr; border: none; padding: 0; background: transparent; scrollbar-size-vertical: 1; }
    .col OptionList:focus { border: none; }
    #gantt { height: 1fr; padding: 0 1; display: none; overflow-y: auto; }
    Screen { layers: base splash; }
    .spark { layer: splash; position: absolute; width: 1; height: 1; background: transparent; }
    .gantt-view #gantt { display: block; }
    .gantt-view #board, .gantt-view #detail { display: none; }
    #tests { height: 1fr; display: none; padding: 0 1; }
    .tests-view #tests { display: block; }
    .tests-view #board, .tests-view #detail { display: none; }
    #tests-head { height: auto; }
    #tests-list { height: 1fr; border: none; padding: 0; background: transparent; }
    #tests-trace { height: auto; max-height: 45%; overflow-y: auto; padding: 0 0 0 2; }
    /* ANSI themes turn « 50% » colours into the dim attribute (black boxes in
       VS Code) and draw a list's selection invisible when the focus is elsewhere. */
    Input > .input--placeholder, Input > .input--suggestion { color: $muted; text-style: none; }
    .dialog OptionList > .option-list--option-highlighted, #tests-list > .option-list--option-highlighted {
        color: $block-cursor-foreground; background: $block-cursor-background; text-style: bold;
    }
    #detail { height: auto; max-height: 3; padding: 0 1; color: $text; background: $boost; }
    #detail.empty { display: none; }
    ModalScreen { align: center middle; }
    .dialog { width: 70%; max-width: 100; height: auto; max-height: 90%; border: round $accent; background: $surface; padding: 0 1; }
    .dialog.wide { width: 90%; max-width: 140; }
    .dialog OptionList { height: auto; max-height: 12; border: none; }
    #ask-tags { height: auto; margin-top: 1; }
    #tag-menu { width: 1fr; }
    #autotag { margin-left: 2; }
    .dlg-title { text-style: bold; padding: 0 0 1 0; }
    .dlg-hint { color: $muted; }
    #ask-full { height: auto; padding: 0 1 1 1; }
    """
    BINDINGS = [
        Binding("left,h", "col(-1)", "←", show=False),
        Binding("right,l", "col(1)", "→", show=False),
        # ⌥←→ too: macOS terminals send them as « word left / right » (ESC b / ESC f, read as ctrl+←→)
        Binding("shift+left,less_than_sign,alt+left,ctrl+left", "move(-1)", "⇧← déplacer", show=False),
        Binding("shift+right,greater_than_sign,alt+right,ctrl+right", "move(1)", "⇧→ déplacer"),
        *[Binding(str(n + 1), f"move_nth({n})", show=False) for n in range(9)],
        Binding("a", "add", "ajouter"), Binding("at", "add('@')", show=False), Binding("e", "edit", "modifier"), Binding("E", "editor", show=False),
        Binding("o", "open_issue", "issue"), Binding("i", "create_issue", show=False), Binding("c", "close_issue", show=False),
        Binding("slash", "search", "chercher"), Binding("t", "cycle_tag", "tag"), Binding("s", "cycle_section", show=False),
        Binding("f", "toggle_done", show=False), Binding("w", "toggle_wrap", show=False), Binding("escape", "back", show=False), Binding("z", "zoom", show=False),
        Binding("alt+up,shift+up", "reorder(-1)", show=False), Binding("alt+down,shift+down", "reorder(1)", show=False),
        Binding("g", "refresh_gh", show=False), Binding("T", "toggle_mode", show=False), Binding("r", "reload", show=False),
        Binding("G", "toggle_gantt", "gantt"), Binding("U", "toggle_tests", "tests"),
        Binding("v", "gantt_view", "par agent / par tâche"),
        Binding("up,k", "gantt_row(-1)", show=False), Binding("down,j", "gantt_row(1)", show=False),
        Binding("x", "claude", "claude"), Binding("X", "claude_inbox", show=False),
        Binding("question_mark", "help", "aide"), Binding("q", "quit", "quitter"),
    ]

    def get_theme_variable_defaults(self) -> dict[str, str]:
        """$muted: the terminal's grey, never a « 50% » colour (see CSS)."""
        return {**super().get_theme_variable_defaults(), "muted": "ansi_bright_black"}

    def __init__(self, path: str, repo: str | None = None, mode: str = th.DARK, follow: bool = True,
                 splash: bool = False):
        super().__init__()
        self.splash = splash      # the welcome animation first, over the board (play_splash)
        self.splash_frames: list = []
        self.splash_n = 0
        self.splash_timer = None
        self.sparks: list[Static] = []
        self.mode = mode          # light / dark, like the editor around (theme.py)
        self.follow = follow      # keep following VS Code / the OS when they change
        self._sys_mode: str | None = None
        self.board = Board(path)
        self.project_version = ver.project_version(self.board.path)   # top right (version.py)
        self.gh = GitHub(os.path.dirname(self.board.path), repo)
        self.query_text = ""
        self.tag: str | None = None
        self.section: str | None = None
        self.hide_done = False
        self.wrap = False
        self.shown: dict[str, list[Card]] = {}
        self.zoomed: str | None = None     # the column shown full screen (triple click, z)
        self._esc = None                   # Échap held a moment (see alt_arrow)
        self.gantt_by: str | None = None   # None: the board · "agent" / "task": the Gantt view
        self.gantt_row: int | None = None  # the Gantt row lit up (↑↓ or a click), None: none
        self.test_view = False             # U: the JUnit-style test view
        self.tests: junit.Result | None = None
        self.tests_running = False

    # ── layout ──
    def compose(self) -> ComposeResult:
        yield Static(id="bar")
        with Horizontal(id="board"):
            for key, name in self.board.columns:   # the four, or « - columns: » (free)
                with Vertical(classes="col", id=f"col-{key}"):
                    yield Label(name, classes="col-title", id=f"title-{key}")
                    yield CardList(id=f"list-{key}")
        yield Static(id="gantt")
        with Vertical(id="tests"):
            yield Static(id="tests-head")
            yield OptionList(id="tests-list")
            yield Static(id="tests-trace")
        yield Static(id="detail")
        with Horizontal(id="foot"):
            yield Footer()
            yield Static(f"KT {ver.label(ver.app_version())}", id="app-version")

    def on_resize(self) -> None:
        self.call_after_refresh(self.rebuild)
        if self.test_view:   # the bar follows the width
            self.call_after_refresh(lambda: self.query_one("#tests-head", Static).update(
                self.test_head(max(self.query_one("#tests-head", Static).size.width, 20))))

    def on_mount(self) -> None:
        self.apply_mode()
        if self.follow:
            self._sys_mode = th.from_settings()
            self.set_interval(3.0, self.check_mode)
        self.rebuild()
        self.call_after_refresh(self.rebuild)
        self.query_one(f"#list-{self.board.first_key}", OptionList).focus()
        self.set_interval(1.0, self.watch_file)
        self.set_interval(5.0, self.draw_gantt)   # the red line follows the clock
        self.load_issues()
        if self.splash:   # the welcome, over the board (splash.py)
            self.call_after_refresh(self.play_splash)

    # ── the welcome: over the board, already usable ──
    SPLASH_FPS = 0.04

    async def play_splash(self) -> None:
        """One small widget a run of characters, on a layer above the board:
        between them, the board shows. The characters flash in the board's
        colours (its sections'), the title settles in the first one."""
        colors = [self.section_color(s) for s in self.board.work_sections] or list(SECTION_COLORS)
        colors = list(dict.fromkeys(colors + [INBOX_COLOR]))
        frames = sp.frames(self.size.width, self.size.height, colors)
        self.sparks = [Static(classes="spark") for _ in range(max(len(f) for f in frames))]
        await self.screen.mount_all(self.sparks)
        self.splash_frames, self.splash_n = frames, 0
        self.splash_timer = self.set_interval(self.SPLASH_FPS, self.splash_tick)
        self.splash_tick()

    def splash_tick(self) -> None:
        if self.splash_n >= len(self.splash_frames):
            self.end_splash()
            return
        runs = self.splash_frames[self.splash_n]
        for i, w in enumerate(self.sparks):
            if i < len(runs):
                x, y, t = runs[i]
                w.styles.offset = (x, y)
                w.styles.width = t.cell_len
                w.update(t)
                w.display = True
            else:
                w.display = False
        self.splash_n += 1

    def end_splash(self) -> None:
        """At its end, or at the first key / click (which still does its job)."""
        if self.splash_timer is None:
            return
        self.splash_timer.stop()
        self.splash_timer = None
        for w in self.sparks:
            w.remove()
        self.sparks = []

    async def on_event(self, event: events.Event) -> None:
        if isinstance(event, (events.Key, events.MouseDown)) and self.splash_timer:
            self.end_splash()
        await super().on_event(event)

    # ── light / dark ──
    def apply_mode(self) -> None:
        self.theme = "ansi-light" if self.mode == th.LIGHT else "textual-dark"

    @work(thread=True, exclusive=True, group="mode")
    def check_mode(self) -> None:
        """VS Code (or the OS) switched day / night: the board follows."""
        m = th.from_settings()
        if m and m != self._sys_mode:
            self._sys_mode = m
            self.mode = m
            self.call_from_thread(self.apply_mode)

    def action_toggle_mode(self) -> None:
        self.mode = th.DARK if self.mode == th.LIGHT else th.LIGHT
        self.apply_mode()

    # ── data → screen ──
    def section_color(self, section: str) -> str:
        if is_inbox(section):
            return INBOX_COLOR
        if section.strip().lower() in FILE_COLORS:   # « ## v1 » takes the colour of @v1
            return FILE_COLORS[section.strip().lower()]
        ws = self.board.work_sections
        return SECTION_COLORS[ws.index(section) % len(SECTION_COLORS)] if section in ws else "#888888"

    def tag_info(self) -> dict[str, str]:
        """The descriptions of the Rules section; a milestone without one is
        named after the section that holds all its cards (@volet1 → « 1 · Prepare »)."""
        info = dict(self.board.tag_info)
        for t in self.board.tags():
            if t not in info and tag_group(t) == "Jalons" and t != LATER:
                secs = {c.section for c in self.board.cards if t in c.tags and not is_inbox(c.section)}
                if len(secs) == 1:
                    info[t] = secs.pop()
        return info

    def bar_color(self, c: Card) -> str:
        """The left bar: the card's milestone, else its section."""
        if LATER in c.tags:
            return "#777777"
        m = next((t for t in c.tags if MILESTONE.fullmatch(t.lower())), None)
        return tag_color(m) if m else self.section_color(c.section)

    @staticmethod
    def label_tags(c: Card) -> list[str]:
        """The tags written before the text: all but the milestones (they colour
        the bar). The inbox mark [idée] and the tag @idée look the same."""
        tags = [LATER] if LATER in c.tags else [t for t in c.tags if not MILESTONE.fullmatch(t.lower())]
        if c.custom_mark and c.custom_mark not in tags:
            tags.insert(0, c.custom_mark)
        return tags

    @staticmethod
    def tags_of(c: Card) -> list[str]:
        """@plus-tard wins over the other tags: the card is put aside, whatever
        its version (@v1 @plus-tard → only @plus-tard, and it isn't under the @v1 filter)."""
        return [LATER] if LATER in c.tags else c.tags

    def visible(self, c: Card) -> bool:
        if self.tag and self.tag not in self.tags_of(c):
            return False
        if self.section and c.section != self.section and not is_inbox(c.section):
            return False
        if self.query_text:
            hay = (c.text + " " + " ".join(c.notes) + " " + " ".join(c.tags) + " " + (c.group or "")).lower()
            return all(w in hay for w in self.query_text.lower().split())
        return True

    def card_text(self, c: Card, width: int = 0) -> Text:
        head = Text()
        later = LATER in c.tags  # put aside: the whole card goes quiet
        head.append("▌", style=self.bar_color(c))
        for tg in self.label_tags(c):
            head.append(f"{tg} ", style=f"{MUTED} italic" if later else f"bold {tag_color(tg)}")
        body = Text(re.sub(r"\s*\(#\d+\)", "", c.text), style=f"{MUTED} italic" if later else MUTED if c.col == "done" and not self.board.free else "")  # the issue is a chip
        tail = Text()
        for n in c.issues:
            st = self.gh.state(n)
            tail.append(f" #{n}{'✓' if st == 'closed' else ''}", style=MUTED if later else "green" if st == "closed" else "cyan")
        if c.notes:
            tail.append(f" +{len(c.notes)}", style=MUTED)
        # One line per card by default (a short bottom panel shows more), w
        # unfolds; the text is cut, never the issue / tag chips.
        if not self.wrap and width > 4:
            room = width - head.cell_len - tail.cell_len
            if room < 8:
                tail = Text()
                room = width - head.cell_len
            if body.cell_len > room:
                body.truncate(max(1, room - 1))
                body.append("…", style=MUTED)
        return Text.assemble(head, body, tail)

    def rebuild(self, keep: tuple[str, str] | None = None) -> None:
        keep = keep or self.current_key()
        FILE_COLORS.clear()
        FILE_COLORS.update(file_colors(self.board.tag_colors))
        if [k for k, _ in self.board.columns] != [w.id[4:] for w in self.query(".col")]:
            self.call_later(self.recolumn)   # « - columns: » changed in the file
            return
        names = dict(self.board.columns)
        for key, _ in self.board.columns:
            cards = [c for c in self.board.cards if c.col == key and self.visible(c)]
            if key == "done":
                cards = recent_first(cards)  # the last done on top
            self.shown[key] = cards
            ol = self.query_one(f"#list-{key}", OptionList)
            hi = ol.highlighted
            ol.clear_options()
            width = ol.size.width - 1  # scrollbar
            ol.add_options([Option(self.card_text(c, width), id=str(i)) for i, c in enumerate(cards)])
            if cards:
                idx = next((i for i, c in enumerate(cards) if keep and (c.text, c.section) == keep), None)
                ol.highlighted = idx if idx is not None else min(hi or 0, len(cards) - 1)
            total = sum(1 for c in self.board.cards if c.col == key)
            n = len(cards)
            self.query_one(f"#title-{key}", Label).update(f"{names[key]}  {n}" + (f"/{total}" if n != total else ""))
            self.query_one(f"#col-{key}").set_class(self.hide_done and key == self.board.done_key, "hidden")
        self.update_bar()
        self.update_detail()
        self.draw_gantt()
        for scr in self.screen_stack:   # an open detail follows its card (e, a move… from inside it)
            if isinstance(scr, Detail):
                scr.refresh_body()

    async def recolumn(self) -> None:
        """The columns changed in the file (« - columns: » added, edited,
        removed): the board is made again with the new ones."""
        if getattr(self, "_recolumning", False):
            return
        self._recolumning = True
        try:
            self.zoomed = None
            await self.recompose()
            self.apply_mode()
        finally:
            self._recolumning = False
        self.rebuild()
        self.query_one(f"#list-{self.board.first_key}", OptionList).focus()

    def update_bar(self) -> None:
        parts = [os.path.basename(self.board.path)]
        if self.gh.ok:
            parts.append(self.gh.repo + ("" if self.gh.issues else " (issues…)"))
        f = []
        if self.tag:
            f.append(f"@{self.tag}")
        if self.section:
            f.append(f"section {self.section}")
        if self.query_text:
            f.append(f"« {self.query_text} »")
        if self.hide_done:
            f.append("sans Fait")
        bar = Text("  ·  ".join(parts) + ("   filtres : " + ", ".join(f) + " (Échap)" if f else "   ? aide"))
        if self.project_version:   # the project's version, on the right
            right = Text(ver.label(self.project_version), style="bold")
            w = self.query_one("#bar", Static).size.width - 2   # padding
            room = w - bar.cell_len - right.cell_len
            if room >= 2:
                bar.append(" " * room)
                bar.append_text(right)
        self.query_one("#bar", Static).update(bar)

    def focused_col(self) -> str:
        w = self.screen_stack[0].focused if self.screen_stack else None   # the board's, under a dialog too
        if isinstance(w, OptionList) and (w.id or "").startswith("list-"):
            return w.id[5:]
        return self.board.first_key

    def current(self) -> Card | None:
        key = self.focused_col()
        try:
            ol = self.query_one(f"#list-{key}", OptionList)
        except Exception:   # the columns are being made again (recolumn)
            return None
        cards = self.shown.get(key) or []
        if ol.highlighted is None or ol.highlighted >= len(cards):
            return None
        return cards[ol.highlighted]

    def current_key(self) -> tuple[str, str] | None:
        try:
            c = self.current()
        except Exception:
            return None
        return (c.text, c.section) if c else None

    def update_detail(self) -> None:
        c = self.current()
        d = self.query_one("#detail", Static)
        d.set_class(not c, "empty")   # no card chosen: the line goes, the board gets it
        if not c:
            d.update("")
            return
        t = Text()
        t.append(f"{c.section}", style=f"bold {self.section_color(c.section)}")
        if c.group:
            t.append(f" › {c.group}", style=MUTED)
        t.append(f"  l.{c.line + 1}  ", style=MUTED)
        t.append(c.text)
        d.update(t)

    @on(OptionList.OptionHighlighted)
    def highlighted(self, e: OptionList.OptionHighlighted) -> None:
        if (e.option_list.id or "").startswith("list-"):
            self.update_detail()

    def on_descendant_focus(self) -> None:
        self.update_detail()

    @on(OptionList.OptionSelected)
    def selected(self, e: OptionList.OptionSelected) -> None:
        if (e.option_list.id or "").startswith("list-"):
            self.action_detail()

    # ── file / GitHub ──
    def watch_file(self) -> None:
        if self.board.changed_on_disk():
            self.reload(quiet=False)

    def reload(self, quiet: bool = True) -> None:
        keep = self.current_key()
        try:
            self.board.load()
            self.project_version = ver.project_version(self.board.path)
        except OSError as err:
            self.notify(str(err), severity="error")
            return
        self.rebuild(keep)
        if not quiet:
            self.notify(f"{os.path.basename(self.board.path)} rechargé", timeout=2)

    @work(thread=True, exclusive=True)
    def load_issues(self) -> None:
        if not self.gh.ok:
            return
        try:
            self.gh.refresh()
        except Exception as err:
            self.call_from_thread(self.notify, f"GitHub : {err}", severity="warning")
            return
        self.call_from_thread(self.rebuild)

    def guard(self, fn, *a) -> bool:
        try:
            fn(*a)
            return True
        except LookupError as err:
            self.notify(str(err), severity="warning")
            self.reload()
            return False

    # ── actions ──
    def action_col(self, step: int) -> None:
        if self.alt_arrow(step, sideways=True):   # ⌥←→ sent as Échap then the arrow
            return
        keys = [k for k, _ in self.board.columns if not (k == self.board.done_key and self.hide_done)]
        cur = self.focused_col()
        i = keys.index(cur) if cur in keys else keys.index(self.board.first_key)
        key = keys[(i + step) % len(keys)]
        if self.zoomed:   # full screen: ←→ show the next column, full screen too
            self.zoom(key)
        ol = self.query_one(f"#list-{key}", OptionList)
        ol.screen.set_focus(ol)   # now (focus() waits): an open detail reads it at once

    def action_move(self, step: int) -> None:
        keys = [k for k, _ in self.board.columns]
        c = self.current()
        if not c:
            return
        i = keys.index(c.col) + step
        if 0 <= i < len(keys):
            self.action_move_to(keys[i])

    def action_reorder(self, step: int) -> None:
        """⌥↑ ⌥↓: the card goes up / down its list, in the file too (the higher,
        the sooner). Within its section; « Fait » keeps its order (the last done on top)."""
        key = self.focused_col()
        c = self.current()
        if not c:
            return
        if key == "done":
            self.notify("« Fait » est rangé tout seul : le dernier fait en haut", timeout=2)
            return
        cards = self.shown.get(key) or []
        i = cards.index(c) + step
        if not 0 <= i < len(cards) or cards[i].section != c.section:
            return
        if self.guard(self.board.swap, c, cards[i]):
            self.rebuild((c.text, c.section))

    def action_move_nth(self, n: int) -> None:
        """1-9: the card to the n-th column (1 À trier · 2 À faire · 3 En cours · 4 Fait, or the free ones)."""
        keys = [k for k, _ in self.board.columns]
        if n < len(keys):
            self.action_move_to(keys[n])

    def action_move_to(self, col: str) -> None:
        c = self.current()
        if not c or c.col == col:
            return
        self._do_move(c, col, None)   # out of the inbox: its milestone's section, else the first (Board.move)

    def _do_move(self, c: Card, col: str, section: str | None) -> None:
        if not self.guard(self.board.move, c, col, section):
            return
        want = re.sub(r"^P\d+\s+", "", c.text)
        card = next((x for x in self.board.cards if x.col == col and x.text == want), None)
        key = (card.text, card.section) if card else None
        if self.zoomed:
            self.zoom(col)
        self.rebuild(key)
        self.query_one(f"#list-{col}", OptionList).focus()
        self.call_after_refresh(self.rebuild, key)
        open_issues = [n for n in c.issues if self.gh.state(n) == "open"]
        if col == self.board.done_key and open_issues and self.gh.ok:
            nums = ", ".join("#" + n for n in open_issues)
            self.push_screen(Choose(f"Fermer {nums} sur GitHub ?", ["Oui, fermer", "Non"]),
                             lambda r: r and r.startswith("Oui") and self.close_issues(open_issues))

    @work(thread=True)
    def close_issues(self, nums: list[str]) -> None:
        for n in nums:
            try:
                self.gh.close(n)
                self.call_from_thread(self.notify, f"#{n} fermée")
            except Exception as err:
                self.call_from_thread(self.notify, f"#{n} : {err}", severity="error")
        self.call_from_thread(self.rebuild)

    def action_add(self, start: str = "") -> None:
        """a: a new card in the column you're in — « À trier » (Pending), or
        « À faire » / « En cours » / « Fait » in the section of the selected
        card (asked when the column is empty and there are several)."""
        col = self.focused_col()
        if self.board.free:   # free columns: in the selected card's section, else the first
            c = self.current()
            sec = c.section if c else next(iter(self.board.work_sections), None)
        elif col == "inbox" or not self.board.work_sections:
            col, sec = "inbox", None
        else:
            c = self.current()
            ws = self.board.work_sections
            # the selected card's section, else the first (*v1 in the text sends it to its own)
            sec = c.section if c and not is_inbox(c.section) else next((s for s in ws if s.strip().lower() != "plan"), ws[0])

        def write(text, section):
            if not (text and text.strip() and (section or col == "inbox" or self.board.free)):
                return
            text = text.strip()
            if self.guard(self.board.add, text, section, col if col != "inbox" else "todo"):
                want = TAG.sub("", STAR.sub("", text)).split()   # *v1 may have sent it elsewhere
                card = next((c for c in reversed(self.board.cards) if c.text.split() == want), None)
                key = (card.text, card.section) if card else None
                self.rebuild(key)
                self.query_one(f"#list-{card.col if card else col}", OptionList).focus()
                self.call_after_refresh(self.rebuild, key)

        def asked(text):
            if not (text and text.strip()):
                return
            write(text, sec)
        where = dict(self.board.columns)[col] + (f" · {sec}" if sec else "")
        self.push_screen(Ask(f"Nouvelle carte (dans « {where} »)", start, placeholder="texte… (#12 pour une issue, @v1 pour un tag)",
                             tags=list(self.board.tag_counts()), select=not start,
                             autotag=self.auto_tags, info=self.tag_info()), asked)

    def auto_tags(self, text: str) -> list[str]:
        """« auto tag »: the tags of the file's cards that look like this text (autotag.py)."""
        return at.suggest(text, self.board.cards)

    def action_edit(self) -> None:
        c = self.current()
        if not c:
            return
        full = c.text + "".join(f" @{t}" for t in c.tags)

        def done(text):
            if text and text.strip() and text.strip() != full:
                if self.guard(self.board.set_text, c, text):
                    self.rebuild()
        self.push_screen(Ask("Modifier la carte", full, tags=list(self.board.tag_counts()),
                             autotag=self.auto_tags, info=self.tag_info()), done)

    def action_editor(self) -> None:
        c = self.current()
        if c:
            self.open_at(self.board.path, c.line + 1)

    def open_at(self, path: str, line: int) -> None:
        """The file at that line: in VS Code (code -g), else $EDITOR in this terminal."""
        if shutil.which("code"):
            subprocess.Popen(["code", "-g", f"{path}:{line}"])
            return
        editor = os.environ.get("EDITOR", "vi")
        with self.suspend():
            subprocess.call([editor, f"+{line}", path])
        self.reload()

    # ── Claude (#185): the board steps aside, Claude Code runs in this very
    # terminal, in the file's folder; the board comes back (reloaded) when
    # Claude is closed. KANBAN_CLAUDE changes the command (default: claude).
    def run_claude(self, prompt: str) -> None:
        cmd = os.environ.get("KANBAN_CLAUDE", "claude").split()
        if not shutil.which(cmd[0]):
            self.notify(f"« {cmd[0]} » introuvable (Claude Code n'est pas installé ?)", severity="error")
            return
        with self.suspend():
            subprocess.call(cmd + [prompt], cwd=os.path.dirname(os.path.abspath(self.board.path)))
        self.reload()

    def action_claude(self) -> None:
        c = self.current()
        if not c:
            return
        name = os.path.basename(self.board.path)
        self.run_claude(f"Traite cette carte de {name} (section « {c.section} », ligne {c.line + 1}) :\n{c.raw.strip()}"
                        + "".join("\n" + n for n in c.notes))

    def action_claude_inbox(self) -> None:
        self.run_claude(f"Exécute « Pending » : traite les idées de la boîte de réception de {os.path.basename(self.board.path)}.")

    def action_open_issue(self) -> None:
        c = self.current()
        if not c or not c.issues:
            self.notify("Pas d'issue sur cette carte (i pour en créer une)")
            return
        if not self.gh.repo:
            self.notify("Dépôt GitHub inconnu (--repo propriétaire/nom)", severity="warning")
            return
        if len(c.issues) == 1:
            webbrowser.open(self.gh.url(c.issues[0]))
        else:
            self.push_screen(Choose("Quelle issue ?", ["#" + n + "  " + (self.gh.issues.get(n) or {}).get("title", "")[:70] for n in c.issues]),
                             lambda r: r and webbrowser.open(self.gh.url(r.split()[0][1:])))

    def action_create_issue(self) -> None:
        c = self.current()
        if not c or not self.gh.ok:
            if not self.gh.ok:
                self.notify("gh ou dépôt GitHub indisponible", severity="warning")
            return
        ms = next((tag_milestone(t, self.gh.milestones) for t in self.tags_of(c) if tag_milestone(t, self.gh.milestones)), None)
        choices = ([ms] if ms else []) + [m for m in self.gh.milestones if m != ms] + ["(sans milestone)"]

        def picked(m):
            if m is None:
                return
            self.make_issue(c, None if m == "(sans milestone)" else m)
        self.push_screen(Choose(f"Créer l'issue « {c.text[:60]} » — milestone :", choices), picked)

    @work(thread=True)
    def make_issue(self, c: Card, milestone: str | None) -> None:
        label = "bug" if c.section.lower().startswith(("correction", "bug")) else "enhancement"
        try:
            n = self.gh.create(c.text[:240], milestone, label)
        except Exception as err:
            self.call_from_thread(self.notify, f"GitHub : {err}", severity="error")
            return
        self.call_from_thread(self.guard, self.board.add_issue, c, n, milestone_tag(milestone or ""))
        self.call_from_thread(self.notify, f"#{n} créée")
        self.gh.refresh()
        self.call_from_thread(self.rebuild)

    def action_close_issue(self) -> None:
        c = self.current()
        if not c or not c.issues or not self.gh.ok:
            return
        n = c.issues[0]
        st = self.gh.state(n)
        verb = "Rouvrir" if st == "closed" else "Fermer"
        self.push_screen(Choose(f"{verb} #{n} sur GitHub ?", [f"Oui, {verb.lower()}", "Non"]),
                         lambda r: r and r.startswith("Oui") and self.toggle_issue(n, st == "closed"))

    @work(thread=True)
    def toggle_issue(self, n: str, reopen: bool) -> None:
        try:
            (self.gh.reopen if reopen else self.gh.close)(n)
            self.call_from_thread(self.notify, f"#{n} {'rouverte' if reopen else 'fermée'}")
        except Exception as err:
            self.call_from_thread(self.notify, f"#{n} : {err}", severity="error")
        self.call_from_thread(self.rebuild)

    def action_search(self) -> None:
        def done(text):
            if text is not None:
                self.query_text = text.strip()
                self.rebuild()
        self.push_screen(Ask("Chercher", self.query_text, "mots…"), done)

    def action_cycle_tag(self) -> None:
        """t: a menu of the tags, grouped (milestones, kind, themes), most used first."""
        def done(t):
            if t is None:
                return
            self.tag = t or None
            self.rebuild()
        self.push_screen(TagPicker(self.board.tag_counts(), self.tag, self.tag_info()), done)

    def action_cycle_section(self) -> None:
        ss = [None] + self.board.work_sections
        self.section = ss[(ss.index(self.section) + 1) % len(ss)] if self.section in ss else None
        self.rebuild()

    def action_toggle_done(self) -> None:
        self.hide_done = not self.hide_done
        if self.hide_done and self.focused_col() == self.board.done_key:
            keys = [k for k, _ in self.board.columns]
            self.query_one(f"#list-{keys[max(0, len(keys) - 2)]}", OptionList).focus()
        self.rebuild()

    def action_toggle_wrap(self) -> None:
        self.wrap = not self.wrap
        self.rebuild()

    def action_clear_filters(self) -> None:
        self.query_text, self.tag, self.section, self.hide_done = "", None, None, False
        self.rebuild()

    def action_refresh_gh(self) -> None:
        self.notify("GitHub…", timeout=1)
        self.load_issues()

    def action_reload(self) -> None:
        if self.test_view:
            self.run_tests()
        else:
            self.reload(quiet=False)

    # ── Gantt view (gantt.py): the same file, who works when ──
    VIEW_KEYS = {"toggle_gantt", "toggle_tests", "back", "quit", "help", "toggle_mode", "reload", "command_palette"}

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """In the Gantt and test views the cards are hidden: no key acts on them.
        ↑↓ pick a Gantt row only in the Gantt view."""
        if action in ("gantt_row", "gantt_view"):
            return bool(self.gantt_by)
        return action in self.VIEW_KEYS if (self.gantt_by or self.test_view) else True

    def action_gantt_row(self, step: int) -> None:
        """↑↓ (or j k): the Gantt row lit up across the whole width, to read it from its name to its bars."""
        n = gt.row_count(gt.parse(self.board.read_lines()), self.gantt_by or "agent")
        if n:
            self.gantt_row = (0 if step > 0 else n - 1) if self.gantt_row is None else (self.gantt_row + step) % n
            self.draw_gantt()

    # ── one column full screen ──
    def zoom(self, col: str | None) -> None:
        self.zoomed = col
        self.query_one("#board").set_class(bool(col), "zoom")
        for key, _ in self.board.columns:
            self.query_one(f"#col-{key}").set_class(key == col, "zoomed")
        self.call_after_refresh(self.rebuild)   # the cards get the whole width

    def action_zoom(self) -> None:
        """z: the column full screen, and back."""
        self.zoom(None if self.zoomed else self.focused_col())

    _double = None   # a double click waiting: a third one makes it a triple

    def on_click(self, e: events.Click) -> None:
        """On the board: a double click on a card edits it, on the rest of a
        column adds a card there; a triple click shows the column full screen
        (again: all of them). The double waits the click-chain time, in case a
        third click comes. In the Gantt, a click on a row lights it up; on the
        lit one, puts it out."""
        if not self.gantt_by:
            if e.chain >= 2 and not self.test_view and e.widget:
                col = next((w.id[4:] for w in e.widget.ancestors_with_self if (w.id or "").startswith("col-")), None)
                if not col:
                    return
                if self._double:
                    self._double.stop()
                    self._double = None
                ol = self.query_one(f"#list-{col}", OptionList)
                if e.chain == 2:
                    opt = e.style.meta.get("option") if e.widget is ol else None
                    self._double = self.set_timer(self.CLICK_CHAIN_TIME_THRESHOLD, lambda: self.double_click(col, opt))
                else:
                    self.zoom(None if self.zoomed else col)
                    ol.screen.set_focus(ol)
            return
        w = self.query_one("#gantt", Static)
        off = e.get_content_offset(w)
        if off is None:
            return
        row = off.y + int(w.scroll_offset.y) - gt.HEAD_LINES
        n = gt.row_count(gt.parse(self.board.read_lines()), self.gantt_by)
        if 0 <= row < n:
            self.gantt_row = None if row == self.gantt_row else row
            self.draw_gantt()

    def double_click(self, col: str, option: int | None) -> None:
        """The double click, once no third click came: a card → e, elsewhere in the column → a."""
        self._double = None
        ol = self.query_one(f"#list-{col}", OptionList)
        ol.screen.set_focus(ol)
        if option is not None and option < ol.option_count:
            ol.highlighted = option
            self.action_edit()
        else:
            self.action_add()

    def action_back(self) -> None:
        """Échap: from the Gantt or the test view, back to the board; from a
        column full screen, the four columns; on the board, the filters cleared."""
        if self.gantt_by:
            self.action_toggle_gantt()
        elif self.test_view:
            self.action_toggle_tests()
        elif self._esc is None and isinstance(self.focused, CardList):
            self._esc = self.set_timer(self.ESC_WAIT, self._back_now)   # maybe ⌥ + an arrow
        else:
            self._back_now()

    ESC_WAIT = 0.1    # s: Échap and the arrow of a ⌥↑ come in the same read

    def alt_arrow(self, step: int, sideways: bool = False) -> bool:
        """An arrow right after Échap: it was ⌥ + the arrow — ⌥↑↓ move the card
        up / down, ⌥←→ to the next column; Échap is forgotten."""
        if self._esc is None:
            return False
        self._esc.stop()
        self._esc = None
        (self.action_move if sideways else self.action_reorder)(step)
        return True

    def _back_now(self) -> None:
        self._esc = None
        if self.zoomed:
            self.zoom(None)
        else:
            self.action_clear_filters()

    def action_gantt_view(self) -> None:
        """v, in the Gantt: by task ↔ by agent."""
        self.gantt_by = "agent" if self.gantt_by == "task" else "task"
        self.gantt_row = None  # other rows
        self.draw_gantt()

    def action_toggle_gantt(self) -> None:
        """G: board ↔ Gantt by task (v, there, shows it by agent)."""
        self.gantt_by = None if self.gantt_by else "task"
        if self.test_view:
            self.gantt_by, self.test_view = "task", False
            self.screen.set_class(False, "tests-view")
        self.screen.set_class(bool(self.gantt_by), "gantt-view")
        self.gantt_row = None
        if not self.gantt_by:
            self.query_one(f"#list-{self.focused_col()}", OptionList).focus()
        else:
            self.set_focus(None)  # ↑↓ for the Gantt rows, not the hidden list
        self.refresh_bindings()
        self.draw_gantt()

    def draw_gantt(self) -> None:
        if not self.gantt_by:
            return
        w = self.query_one("#gantt", Static)
        plan = gt.parse(self.board.read_lines())
        if not plan.tasks:
            w.update(Text("Aucune carte avec une note « gantt: a-b » (voir gantt.py).\nG ou Échap : retour au tableau.", style=MUTED))
            return
        width = max((w.size.width or self.size.width) - 2, 40)
        other = "par agent" if self.gantt_by == "task" else "par tâche"
        w.update(Text.from_ansi("\n".join(gt.render(plan, width, by=self.gantt_by, selected=self.gantt_row)))
                 + Text(f"\nv : {other} · G ou Échap : retour au tableau", style=MUTED))

    # ── Test view (junit.py): the JUnit bar, green or red ──
    def action_toggle_tests(self) -> None:
        """U: the test view and back. Nothing runs by itself: r launches the tests."""
        self.test_view = not self.test_view
        if self.test_view and self.gantt_by:
            self.gantt_by = None
            self.screen.set_class(False, "gantt-view")
        self.screen.set_class(self.test_view, "tests-view")
        if self.test_view:
            self.query_one("#tests-list", OptionList).focus()
        else:
            self.query_one(f"#list-{self.focused_col()}", OptionList).focus()
        self.refresh_bindings()
        self.draw_tests()

    @work(thread=True, exclusive=True, group="tests")
    def run_tests(self) -> None:
        self.tests_running = True
        self.call_from_thread(self.draw_tests)
        res = junit.run(junit.project_root(self.board.path))
        self.tests, self.tests_running = res, False
        self.call_from_thread(self.draw_tests)

    def test_head(self, width: int) -> Text:
        res = self.tests
        t = Text()
        if res is None and not self.tests_running:
            t.append(f"{os.path.basename(junit.project_root(self.board.path))}\n", style="bold")
            t.append("r = lancer les tests", style="bold yellow")
            return t.append("  ·  U ou Échap = revenir au tableau", style=MUTED)
        if self.tests_running or res is None:
            t.append(f"{os.path.basename(junit.project_root(self.board.path))} · tests en cours…\n", style="bold")
            t.append("█" * min(width, 40) + "\n", style="yellow")
            return t.append(" ", style=MUTED)
        t.append(res.command + "\n", style="bold")
        t.append("█" * junit.bar_width(res, width) + "\n", style="green" if res.ok else "red")
        t.append(junit.summary(res))
        if res.problem:
            t.append("\n" + res.problem, style="red")
        return t

    def draw_tests(self) -> None:
        if not self.test_view:
            return
        head = self.query_one("#tests-head", Static)
        width = max((head.size.width or self.size.width - 2), 20)
        head.update(self.test_head(width))
        ol = self.query_one("#tests-list", OptionList)
        ol.clear_options()
        res = self.tests
        if res is None or self.tests_running:
            self.query_one("#tests-trace", Static).update("")
            return
        # failures first (the JUnit "Failures" tab), then the others, quieter
        order = res.failures + [c for c in res.cases if not c.bad]
        self.shown_tests = order
        for c in order:
            sign, style = {"failure": ("✗", "red"), "error": ("!", "red"), "skipped": ("–", "yellow")}.get(c.status, ("✓", "green"))
            # the name keeps the normal colour: grey on the selection bar can't be read
            line = Text.assemble((f"{sign} ", style), (c.title, "bold" if c.bad else ""), (f"  {c.time:.2f}s", MUTED))
            ol.add_option(Option(line))
        if not order and res.output:
            self.query_one("#tests-trace", Static).update(Text(res.output[-3000:], style=MUTED))
        elif order:
            ol.highlighted = 0
            self.show_trace(0)

    def show_trace(self, i: int | None) -> None:
        tests = getattr(self, "shown_tests", [])
        w = self.query_one("#tests-trace", Static)
        if i is None or i >= len(tests):
            w.update("")
            return
        c = tests[i]
        if not c.bad and c.status != "skipped":
            w.update(Text(f"{c.title} · ok", style=MUTED))
            return
        t = Text()
        t.append((c.message or c.status) + "\n", style="bold red" if c.bad else "yellow")
        root = junit.project_root(self.board.path)
        if where := self.test_location(i):
            t.append(f"Entrée ou clic : ouvrir {os.path.relpath(where[0], root)}:{where[1]}\n", style="cyan")
        detail = c.detail
        for r in {root, os.path.realpath(root)}:   # paths relative to the project
            detail = detail.replace(r + os.sep, "")
        t.append(detail, style=MUTED)
        w.update(t)

    def test_location(self, i: int | None) -> tuple[str, int] | None:
        tests = getattr(self, "shown_tests", [])
        if i is None or i >= len(tests) or not tests[i].bad:
            return None
        return junit.location(tests[i], junit.project_root(self.board.path))

    @on(OptionList.OptionSelected, "#tests-list")
    def _test_selected(self, event: OptionList.OptionSelected) -> None:
        """Entrée or a click on a failure: its file, at the line, in VS Code."""
        where = self.test_location(event.option_index)
        tests = getattr(self, "shown_tests", [])
        if where:
            self.open_at(*where)
        elif event.option_index < len(tests) and tests[event.option_index].bad:
            self.notify("Pas de fichier du projet dans la trace", timeout=2)

    @on(OptionList.OptionHighlighted, "#tests-list")
    def _test_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        self.show_trace(event.option_index)

    def action_help(self) -> None:
        self.push_screen(Detail(Text.from_markup(HELP)))

    def action_detail(self) -> None:
        t = self.detail_text()
        if t is not None:
            self.push_screen(Detail(t, nav=self.detail_nav))

    def detail_at(self, x: int, y: int) -> Text | None:
        """A click on the board under an open detail: the card there, selected, and its detail."""
        base = self.screen_stack[0]
        try:
            w, _ = base.get_widget_at(x, y)
            i = base.get_style_at(x, y).meta.get("option")
        except Exception:
            return None
        if not isinstance(w, CardList) or i is None:
            return None
        base.set_focus(w)
        w.highlighted = i
        self.update_detail()
        return self.detail_text()

    def detail_nav(self, dx: int, dy: int) -> Text | None:
        """The arrows in an open detail: the card above / below, the next column."""
        if dx:
            self.action_col(dx)
        else:
            ol = self.query_one(f"#list-{self.focused_col()}", OptionList)
            (ol.action_cursor_up if dy < 0 else ol.action_cursor_down)()
        self.update_detail()
        return self.detail_text() or Text("—", style=MUTED)

    def detail_text(self) -> Text | None:
        c = self.current()
        if not c:
            return None
        t = Text()
        t.append(f"{dict(self.board.columns)[c.col]} · {c.section}", style=f"bold {self.section_color(c.section)}")
        if c.group:
            t.append(f" › {c.group}", style=MUTED)
        t.append(f"   ligne {c.line + 1}\n\n", style=MUTED)
        t.append(c.text + "\n")
        info = self.tag_info()
        for tg in c.tags + ([c.custom_mark] if c.custom_mark and c.custom_mark not in c.tags else []):
            t.append(f"@{tg}", style=f"bold {tag_color(tg)}")
            t.append(f"  {info[tg]}\n" if tg in info else "\n", style=MUTED)
        if c.notes:
            t.append("\n")
            for n in c.notes:
                t.append(f"  • {n}\n", style=MUTED)
        for n in c.issues:
            i = self.gh.issues.get(n) or {}
            st = self.gh.state(n)
            t.append(f"\n#{n} ", style="green" if st == "closed" else "cyan")
            t.append(f"{i.get('title', '')}  ", style="")
            t.append(f"{st or '?'} · {self.gh.milestone(n) or 'sans milestone'}", style=MUTED)
        return t


# The board's keys inside an open detail (a modal screen doesn't pass them on):
# e, a, ⇧←→, 1-4, o i c, x… act on the card shown; the detail's own stay its.
_OWN = {"escape", "enter", "q", "up", "down", "left", "right", "h", "j", "k", "l"}
_BOARD_ACTIONS = {"move", "move_to", "move_nth", "add", "edit", "editor", "open_issue", "create_issue", "close_issue",
                  "reorder", "claude", "refresh_gh", "toggle_mode", "cycle_tag", "toggle_wrap"}
Detail.BINDINGS = Detail.BINDINGS + [
    Binding(",".join(k for k in b.key.split(",") if k not in _OWN), "app." + b.action, show=False)
    for b in KanbanApp.BINDINGS
    if b.action.split("(")[0] in _BOARD_ACTIONS and any(k not in _OWN for k in b.key.split(","))]
Detail._merged_bindings = Detail._merge_bindings()   # Textual merges them when the class is made


def tolerant_input() -> None:
    """Textual reads the keyboard as strict UTF-8: one byte that isn't (an
    old-style mouse report past column 95, « ESC [ M » + raw bytes, sent when
    the terminal or a program run meanwhile turned the SGR mouse mode off)
    killed the input thread — UnicodeDecodeError, the board frozen. Such
    bytes are now replaced and the event is dropped."""
    import codecs
    try:
        from textual.drivers import linux_driver, linux_inline_driver
    except ImportError:   # Windows: another driver
        return

    def factory(encoding: str):
        cls = codecs.getincrementaldecoder(encoding)
        return lambda errors="strict": cls("replace")
    for m in (linux_driver, linux_inline_driver):
        m.getincrementaldecoder = factory


def find_file(start: str) -> str | None:
    for name in ("idee.md", "idées.md", "ideas.md", "TODO.md", "todo.md", "KANBAN.md", "kanban.md"):
        p = os.path.join(start, name)
        if os.path.exists(p):
            return p
    return None


NEW_FILE = """## Règles
- agents: claude, toi
- unit: 1 min

## Tags
| tag | description | couleur |
|---|---|---|

## Idées

## Correction

## Plan

## Pending
"""


def new_file(folder: str) -> str:
    """An idee.md with the usual sections, for a folder that has no idea file (#31)."""
    path = os.path.join(folder, "idee.md")
    with open(path, "x", encoding="utf-8") as f:
        f.write(NEW_FILE)
    return path


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="kanban", description="Un fichier Markdown d'idées en Kanban interactif dans le terminal.")
    ap.add_argument("file", nargs="?", help="fichier Markdown, ou dossier où le chercher (par défaut : idee.md, ideas.md, TODO.md… du dossier courant)")
    ap.add_argument("--repo", help="dépôt GitHub propriétaire/nom (par défaut : celui du git du fichier)")
    ap.add_argument("--theme", choices=["auto", "light", "dark"], default=os.environ.get("KANBAN_THEME", "auto"),
                    help="clair, sombre, ou auto : comme le terminal / VS Code / le système (par défaut)")
    ap.add_argument("--no-splash", action="store_true", help="sans l'animation d'accueil (ou KANBAN_NO_SPLASH=1)")
    a = ap.parse_args(argv)
    path = os.path.expanduser(a.file) if a.file else os.getcwd()
    if os.path.isdir(path):  # kanban ~/Documents/projet : its idee.md, TODO.md…
        folder = path
        path = find_file(folder)
        if path is None:      # none: an idee.md to start with
            path = new_file(folder)
            print(f"kanban : {path} créé")
    if not path or not os.path.exists(path):
        sys.exit("kanban : aucun fichier trouvé (idee.md, ideas.md, TODO.md…). Donne son chemin : kanban chemin/vers/idees.md ou kanban chemin/vers/dossier")
    auto = a.theme == "auto"
    mode = th.detect() if auto else a.theme
    tolerant_input()
    splash = not a.no_splash and not os.environ.get("KANBAN_NO_SPLASH")
    KanbanApp(path, a.repo, mode, follow=auto, splash=splash).run()


if __name__ == "__main__":
    main()
