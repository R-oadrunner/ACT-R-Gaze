import csv
import math
import random
import threading
import time
import actr
import os

import prepare_images
import eye_render

# =========================
# Configuration
# =========================

COLUMNS = 8
ROWS = 5

TILE_SIZE = 40
EYE_SIZE = TILE_SIZE
PUPIL_SIZE = 7

# Maximale Auslenkung der Pupillenmitte aus der Augenmitte. 80 % des Wegs,
# der die Pupille gerade noch vollstaendig im Auge haelt.
PUPIL_TRAVEL = (EYE_SIZE - PUPIL_SIZE) / 2 * 0.8

# Virtueller Abstand des Auges zur Bildschirmebene, in Pixeln. Steuert, wie
# schnell die Pupillenauslenkung mit der Zielentfernung saettigt: kleine Werte
# ergeben eine staerker gekruemmte Kennlinie, grosse Werte eine fast lineare.
EYE_VIEW_DISTANCE = 400.0

# Vorgerendertes Augenbild statt zweier Rechtecke.
#
# True  -> ein GIF je Blickrichtung aus eye_render.py, ein Visicon-Feature
# False -> weisses und schwarzes Rechteck wie bisher, zwei OVAL-Features
#
# Die GIFs muessen vorher erzeugt worden sein:
#     python eye_render.py
USE_EYE_IMAGES = True

# DEBUG-Option: Auge folgt live der Aufmerksamkeit des Modells.
#
# False (Default) -> Auge zeigt pro Trial auf das feste Ziel aus
#                    possible_gaze_objects. So ist es als Experimentalreiz
#                    gemeint: das Modell soll herausfinden, wohin geblickt wird.
# True            -> Auge springt bei jeder Blickverschiebung des Modells auf
#                    das gerade beachtete Objekt.
#
# ACHTUNG: Bei True ist das Auge kein Reiz mehr, sondern eine Anzeige dessen,
# was das Modell ohnehin schon angesehen hat. Fuer Messungen ungeeignet, zum
# Zuschauen und Debuggen nuetzlich.
EYE_FOLLOWS_MODEL = False

# Pause nach jedem Trial, ausschliesslich zum Zuschauen.
#
# Reine Wanduhr-Wartezeit: das Modell laeuft nicht weiter, die Modellzeit steht
# still, es wird nichts neu gezeichnet. Auf Zykluszahlen, Trialdauer und die
# REPORT-DECISION-Schwelle hat die Pause keinen Einfluss - sie liegt komplett
# ausserhalb der Modelllaeufe.
#
# Greift nur bei real_time=True. Bei real_time=False laeuft der Task bewusst so
# schnell wie moeglich (Tests, Batch), da waere Warten sinnlose Verzoegerung.
# 0 schaltet die Pause ab.
TRIAL_PAUSE_SECONDS = 2

# Wanduhr-Protokoll der Darstellung, eine Zeile je Trial (siehe Abschnitt
# "Display timing log"). Nur bei real_time=True, relativ zum
# Arbeitsverzeichnis ACT-R/perception/, wird angehaengt. None schaltet ab.
DISPLAY_TIMING_LOG = "display-timing.csv"

# Ereignisse pro run_n_events()-Haeppchen in run_model_until() (B4-Fix).
# run_until_condition() blockierte den Hauptthread unabbrechbar, selbst wenn
# key_handler bei ESC sofort lief (live bestaetigt, 14.09.2026; danach mit dem
# arbeitenden Modell nachgemessen, 21.09.2026: >20 s nach ESC kein Ruecksprung,
# waehrend das Modell weiterarbeitete) - ein gesetztes running=False entblockt
# einen bereits wartenden Socket-Aufruf nicht von selbst. Deshalb Schleife
# kurzer run_n_events()-Rufe, die zwischen den Haeppchen auf running und auf
# das Ziel prueft; ESC endet den Lauf nach hoechstens einem Ereignis-Abstand
# (gemessen 0,75 s, groesste Luecke ist die Retrieval-Failure-Zeit von ca. 1 s).
#
# k=1 bewusst: der Overhead (ein lokaler Socket-Roundtrip pro Ereignis) ist
# vernachlaessigbar (60 Trials in wenigen Sekunden), dafuer feuern
# clean-final-object/save-final-object nie noch im selben Haeppchen mit und
# setzen REPORT-DECISION zurueck, bevor Python es sieht.
TRIAL_POLL_EVENT_CHUNK = 1

# Leerlauf-Ausstieg fuer run_model_until(): run_n_events() kehrt bei leerer
# Ereignisschlange sofort mit 0 Ereignissen zurueck (das Modell steht - tot
# oder wartet auf nichts mehr). Ohne Ausstieg wuerde die Schleife dann
# unbemerkt im Leerlauf drehen (gemessen: 5,3 Mio. Aufrufe); run_until_
# condition() kehrte in diesem Fall bisher einfach zurueck. Nach so vielen
# aufeinanderfolgenden 0-Ereignis-Rufen gilt das Modell als stehend.
TRIAL_STALL_POLLS = 3

# Position des Experimentfensters. update-attended-loc liefert BILDSCHIRM-
# koordinaten, die Zeichenbefehle erwarten FENSTERkoordinaten - die Differenz
# ist genau dieser Ursprung. Wird explizit an open_exp_window uebergeben,
# damit der Wert nicht vom Default der Schnittstelle abhaengt.
WINDOW_X = 300
WINDOW_Y = 300

# Toleranz beim Zurueckrechnen einer Bildschirmposition auf eine Gitterzelle.
# Objektmittelpunkte treffen exakt, alles andere (Rahmenlinien, Auge) faellt
# durch die Pruefung.
CELL_TOLERANCE = 0.01

SPACING_X = 55
SPACING_Y = 15

MARGIN_X = 120
MARGIN_Y = 80

INNER_PADDING_X = 20
INNER_PADDING_Y = 20

# Fensterhintergrund. open_exp_window (actr.py) hat keinen eigenen
# Hintergrundfarbparameter, und die Tcl/Tk-Umsetzung dahinter liegt ausserhalb
# von ACT-R/perception/ (Fremdcode). Deshalb zeichnet redraw() stattdessen ein
# deckendes Rechteck ueber das ganze Fenster als allererstes Item, vor
# draw_border(). add_button_to_exp_window liefert dafuer ein KIND OVAL-Feature
# ohne action-Parameter - nicht klickbar, und von find-object (sucht
# "kind image") ohnehin ignoriert.
BACKGROUND_COLOUR = "white"

# Rahmenfarbe um jedes Objektbild im Gitter und um das Augenbild, zentral hier
# konfigurierbar (siehe draw_frame).
FRAME_COLOUR = "gray"


# Bilder statt farbiger Text-Buttons im Gitter.
#
# True  -> add_image_to_exp_window, Visicon-Features sind KIND IMAGE
# False -> add_button_to_exp_window wie bisher, Features sind KIND OVAL
#
# ACHTUNG: model-dummy.lisp muss dazu passen. Die Produktion find-object
# sucht bei True nach "kind image", bei False nach "kind oval".
#
# Die GIFs muessen vorher mit prepare_images.py erzeugt worden sein:
#     python prepare_images.py
USE_IMAGES = True

# Objektvorrat: True = alle 4 Kategorien (48 Objekte),
# False = nur die 3 Kategorien des Versuchsplans (36 Objekte, siehe
# items_order/df_items_correct.csv - Kleidungsstuecke kommt dort nicht vor).
USE_ALL_CATEGORIES = True

CATEGORIES_TRIAL_PLAN = ("Lebensmittel", "Tiere", "Haushaltsgegenstaende")

# Kategorie, die aktuell im Gitter gezeigt wird. Ein Bildschirm zeigt immer
# genau eine Kategorie - die 28 Gitterplaetze werden mit den 12 Objekten
# dieser Kategorie belegt (mit Wiederholungen, siehe build_grid).
CATEGORY = "Tiere"


COLOURS = [
    #"black",
    #"red",
    #"blue",
    #"light-gray",
    #"dark-red",
    #"dark-blue",
    #"dark-magenta",
    #"brown",
    #"white",
    #
    "green",
    "dark-green",
    "dark-yellow",
    "yellow",
    #
    "dark-cyan",
    "light-blue",
    "gray",
    "dark-gray",
    #
    "pink",
    "magenta",
    "purple",
    "cyan"
]

ANIMALS_GERMAN = [
    ("Hund",            COLOURS[0]),
    ("Katze",           COLOURS[1]),
    ("Elefant",         COLOURS[2]),
    ("Pferd",           COLOURS[3]),
    ("Gold\nfisch",     COLOURS[4]),
    ("Delfin",          COLOURS[5]),
    ("Krabbe",          COLOURS[6]),
    ("Qualle",          COLOURS[7]),
    ("Kolibri",         COLOURS[8]),
    ("Adler",           COLOURS[9]),
    ("Taube",           COLOURS[10]),
    ("Fleder\nmaus",    COLOURS[11]),
]

ANIMALS_ENGLISH = [
    ("Dog",             COLOURS[0]),
    ("Cat",             COLOURS[1]),
    ("Ele\nphant",   COLOURS[2]),
    ("Horse",           COLOURS[3]),
    ("Gold\nfish",      COLOURS[4]),
    ("Dol\nphin",       COLOURS[5]),
    ("Crab",            COLOURS[6]),
    ("Jelly\nfish",   COLOURS[7]),
    ("Hum\nming\nbird", COLOURS[8]),
    ("Eagle",         COLOURS[9]),
    ("Pigeon",        COLOURS[10]),
    ("Bat",             COLOURS[11]),
]

ANIMALS = ANIMALS_ENGLISH

#ANIMALS = [
#    ("Hund",        "Hund",        COLOURS[0]),
#    ("Katze",       "Katze",       COLOURS[1]),
#    ("Elefant",     "Elefant",     COLOURS[2]),
#    ("Pferd",       "Pferd",       COLOURS[3]),
#    ("Goldfisch",   "Gold\nfisch", COLOURS[4]),
#    ("Delfin",      "Delfin",      COLOURS[5]),
#    ("Krabbe",      "Krabbe",      COLOURS[6]),
#    ("Qualle",      "Qualle",      COLOURS[7]),
#    ("Kolibri",     "Kolibri",     COLOURS[8]),
#    ("Adler",       "Adler",       COLOURS[9]),
#    ("Taube",       "Taube",       COLOURS[10]),
#    ("Fledermaus",  "Fleder\nmaus", COLOURS[11]),
#]

# =========================
# Objektlisten
# =========================

# Aus den Dateinamen in img/stimuli/ abgeleitet, nicht von Hand gepflegt.
# prepare_images.scan_stimuli() liefert je Kategorie 12 Eintraege
# (Objektname, GIF-Dateiname), sortiert nach Objektindex 1..12. Diese
# Reihenfolge ist identisch mit der bisherigen ANIMALS-Liste, alle
# Layout-Indizes in build_grid bleiben also unveraendert gueltig.
ALL_OBJECTS = prepare_images.scan_stimuli()

if not USE_ALL_CATEGORIES:
    ALL_OBJECTS = {
        name: objects
        for name, objects in ALL_OBJECTS.items()
        if name in CATEGORIES_TRIAL_PLAN
    }

if CATEGORY not in ALL_OBJECTS:
    raise ValueError(
        "Kategorie %r nicht verfuegbar. Vorhanden: %s"
        % (CATEGORY, ", ".join(sorted(ALL_OBJECTS)))
    )

# Trial-Nummern-Grenzen der Kategorie-Bloecke im 180-Trial-Plan (F). Keine
# eigene Spalte in items_order/df_items_correct.csv - gegen
# trial_sequence_180.json's "folder"-Feld verifiziert (exakte
# Uebereinstimmung mit diesen Grenzen.
TRIAL_CATEGORY_BOUNDARIES = [
    (60, "Tiere"),
    (120, "Lebensmittel"),
    (180, "Haushaltsgegenstaende"),
]


def category_for_trial(trial):
    for boundary, category in TRIAL_CATEGORY_BOUNDARIES:
        if trial <= boundary:
            return category

    raise ValueError("trial %r ausserhalb 1..180" % trial)


for _boundary, _category in TRIAL_CATEGORY_BOUNDARIES:
    if _category not in ALL_OBJECTS:
        raise ValueError(
            "Kategorie %r (aus TRIAL_CATEGORY_BOUNDARIES) nicht verfuegbar. "
            "Vorhanden: %s" % (_category, ", ".join(sorted(ALL_OBJECTS)))
        )

# Objekte der aktuell gezeigten Kategorie, Index 1..12. Default fuer
# Nicht-F-Aufrufe von build_grid()/add_stimulus_object() ohne category-Arg.
OBJECTS = ALL_OBJECTS[CATEGORY]


# function to add stimuli with colours. category als Parameter statt der
# fixen globalen CATEGORY/OBJECTS (F, 07.09.2026) - der 180-Trial-Plan
# wechselt die Kategorie alle 60 Trials, CATEGORY bleibt nur der Default fuer
# Nicht-F-Aufrufe.
def add_stimulus_object(x, y, object_index, category=CATEGORY):
    name, image = ALL_OBJECTS[category][object_index - 1]

    # Farbe nur fuer den Text-Button-Fallback (USE_IMAGES = False). 12 Farben
    # auf 12 Objekte - fuer Tiere ergibt das exakt die bisherige Zuordnung.
    colour = COLOURS[(object_index - 1) % len(COLOURS)]

    # Anzeigetext ebenfalls nur fuer den Fallback. Fuer Tiere die formatierte
    # Fassung aus ANIMALS (mit Zeilenumbruechen), sonst der Objektname.
    if category == "Tiere":
        text = ANIMALS[object_index - 1][0]
    else:
        text = name

    stimuli.append(Stimulus(x, y, colour, name, text, image))

#def add_stimulus_animals(x, y, animal_index):
#    visicon_text, display_text, colour = ANIMALS[animal_index - 1]
#    stimuli.append(Stimulus(x, y, colour, visicon_text, display_text))

expWindow = None
stimuli = []

running = True

# Zustand des Augenbildes
eye_item = None               # Item-Kennung des aktuell gezeichneten Auges
current_eye_cell = None       # (row, col) bzw. neutrale Stellung
eye_following_active = False  # nur waehrend der Zielphase eines Trials True

# Item-Kennungen fuer den Rechteck-Fallback (USE_EYE_IMAGES = False). Gleiches
# Bedarf wie eye_item: seit redraw() nicht mehr bei jedem Trial alles neu
# aufbaut, muss auch dieser Pfad alte Rechtecke gezielt entfernen statt sie
# nur zu addieren - sonst B2 erneut, nur lokal auf das Auge bezogen.
eye_rect_item = None
pupil_rect_item = None

# attention_handler laeuft in einem eigenen Thread (actr.py startet pro
# eingehendem Kommando einen), set_eye wird aber auch aus dem Hauptthread
# ueber redraw aufgerufen - deshalb der Lock um eye_item/current_eye_cell
# (und, im Rechteck-Fallback, eye_rect_item/pupil_rect_item).
eye_lock = threading.Lock()

# Kennung des Pupillen-Phantom-Features (Punkt 3, C-Hybrid, 03.09.2026) - ein
# unsichtbares add_visicon_features-Feature, das dem Modell den exakten
# Blickziel-Wert liefert, unabhaengig von der bewusst mehrdeutigen visuellen
# Pupillenposition. Siehe set_pupil_target(). Nur vom Hauptthread aus
# angefasst (Trial-Schleife) - kein eye_lock noetig.
pupil_feature_id = None





# =========================
# Stimulus
# =========================

modelPath = None
# Task 3 (07.09.2026, eng abgegrenzt auf Suchen+Melden:
# model-perception.lisp sucht und meldet ein echtes Objekt, aber ohne
# verlaesslichen Bezug zur Blickrichtung (Confederate-Feedback/Cross-Trial-
# Lernen bleiben ausgeklammert, naechster Schritt).
modelName = 'model-perception.lisp'
#modelName = 'model-dummy.lisp'

if modelPath is not None:
    actr.load_act_r_model(modelPath)
else:
    modelPath = os.getcwd() + os.sep + modelName
    actr.load_act_r_model(modelPath)

# model-dummy.lisp's Notausgang (B1) zaehlt Suchzyklen ueber den "count"-Slot
# seines goal-Chunk-Typs, zurueckgesetzt pro Trial (siehe Trial-Schleife in
# start()). model-perception.lisp hat keinen count-Slot - sein Ausstieg laeuft
# ueber report-object -> report-decision (Task 3, 07.09.2026). Der Reset waere
# fuer dieses Modell wirkungslos und erzeugt nur "Invalid slot name COUNT
# specified for mod-focus" (gefunden nach dem Modellwechsel in 1ad01e9 - der
# Aufruf selbst ist aelter und war nie modellabhaengig gemacht worden).
MODEL_USES_SEARCH_CYCLE_COUNTER = (modelName == 'model-dummy.lisp')

# Goal-Zustand, in dem model-perception.lisp nach einem Trial fuer den
# naechsten bereitsteht. report-object meldet das Ergebnis (REPORT-DECISION),
# aufgeraeumt wird erst danach: clean-final-object und save-final-object
# warten beide auf "?vocal> state free". Die Sprachausgabe der Antwort laeuft
# also noch, wenn run_until_condition() schon zurueckgekehrt ist - selbst mit
# abgeschaltetem Ton, das Vocal-Modul simuliert die Sprechzeit trotzdem. Erst
# save-final-object setzt den Zustand zurueck auf ESTIMATE-GAZE. Ohne
# Abwarten reichte die feste Neutralphase (1 s) nicht immer: der naechste
# Trial begann dann noch in REPORT-DECISION, run_until_condition() kehrte
# sofort zurueck (1 Aufruf, keine Suche) und der Trial meldete das Objekt des
# Vorgaengers (Scheintrial, 12 % der Trials in einem 60-Trial-Lauf).
# None = nicht noetig: model-dummy.lisp raeumt nichts auf und kennt diesen
# Zustand nicht.
MODEL_READY_STATE = ('ESTIMATE-GAZE' if modelName == 'model-perception.lisp'
                     else None)

# model-perception.lisp's Feedback-Regeln (get-feedback-correct/-incorrect)
# brauchen das echte Trial-Ziel im Goal (target-item/-x/-y) - die zweite
# Person kennt es, statt es aus der Pupille zurueckzurechnen. Gesetzt per
# mod_focus in der Trial-Schleife. model-dummy.lisp hat diese Slots nicht
# (dort gaebe es "Invalid slot name", wie beim COUNT-Slot oben).
MODEL_TAKES_TRIAL_TARGET = (modelName == 'model-perception.lisp')

# Feedback-Stufen (Design Rebecca): was die zweite Person nach der Antwort
# sagt. Geht per mod_focus als Goal-Slot feedback-mode ins Modell (gleicher
# Schalter MODEL_TAKES_TRIAL_TARGET), die Regeln dazu stehen in
# model-perception.lisp (get-feedback-*).
#   none          - kein Feedback, A lernt nichts
#   yes_no        - nur "yes" bzw. "no"
#   yes_no_object - "yes" bzw. "no, <Objekt>", danach geht A's Aufmerksamkeit
#                   aufs Ziel
FEEDBACK_MODES = ("none", "yes_no", "yes_no_object")

# Die Stufe wechselt alle FEEDBACK_BLOCK_TRIALS Trials; Block k (0-basiert)
# nutzt Stufe k der Reihenfolge, zyklisch.
FEEDBACK_BLOCK_TRIALS = 60

# Reihenfolge je Versuchsperson. 0 entspricht dem bisherigen Ablauf (immer
# mit Objekt). 1-3 sind Platzhalter - die echte Zuordnung der
# Versuchspersonen liegt nicht im Repo.
FEEDBACK_ORDERS = {
    0: ["yes_no_object"],
    1: ["none", "yes_no", "yes_no_object"],
    2: ["none", "yes_no_object", "yes_no"],
    3: ["yes_no", "none", "yes_no_object"],
    4: ["yes_no", "yes_no_object", "none"],
    5: ["yes_no_object", "none", "yes_no"],
    6: ["yes_no_object", "yes_no", "none"],
    7: ["none"],
}
PARTICIPANT_ID = 1

# Explizite Reihenfolge, uebersteuert PARTICIPANT_ID; None = aus
# FEEDBACK_ORDERS[PARTICIPANT_ID]. Beides wird erst beim Trial ausgewertet,
# kann also auch nach dem Import gesetzt werden.
FEEDBACK_ORDER = None

for _order in FEEDBACK_ORDERS.values():
    for _mode in _order:
        if _mode not in FEEDBACK_MODES:
            raise ValueError("Unbekannte Feedback-Stufe %r" % _mode)


def feedback_mode_for_trial(trial, p_id=PARTICIPANT_ID):
    """Feedback-Stufe fuer den 1-basierten Trial."""
    order = FEEDBACK_ORDER if FEEDBACK_ORDER is not None else FEEDBACK_ORDERS[p_id]
    mode = order[((trial - 1) // FEEDBACK_BLOCK_TRIALS) % len(order)]

    if mode not in FEEDBACK_MODES:
        raise ValueError("Unbekannte Feedback-Stufe %r" % mode)

    return mode


# =========================
# Stimulus
# =========================

class Stimulus:
    def __init__(self, x, y, color, name, text, image):
        self.x = x
        self.y = y
        self.color = color
        self.name = name    # ACT-R: Wert im Visicon (sauber, ohne Umbrueche)
        self.text = text    # UI: Beschriftung im Text-Button-Fallback
        self.image = image  # Dateiname des GIFs in AGI-images
        self.renderObject = None

#class Stimulus:
#    def __init__(self, x, y, color, visicon_text, display_text):
#        self.x = x
#        self.y = y
#        self.color = color
#        self.visicon_text = visicon_text   # ACT-R: clean
#        self.display_text = display_text    # UI: formatted
#        self.renderObject = None

# =========================
# Grid
# =========================

# Alle 28 Gitterpositionen fuer alle 3 Layouts, identisch mit
# items_order/column_row_idx.xlsx (Spalten column, row, idx_layout1..3;
# x = column-1, y = row-1, 0-basiert wie Stimulus.x/.y). Die Positionen
# selbst sind ueber alle 3 Layouts gleich, nur der Objektindex je Zelle
# unterscheidet sich - keine neue Geometrie fuer Layout 2/3 noetig.
GRID_POSITIONS = [
    # (x, y, idx_layout1, idx_layout2, idx_layout3)
    # row 1
    (1, 0, 1, 5, 9),
    (2, 0, 5, 9, 1),
    (3, 0, 9, 1, 5),
    (4, 0, 2, 6, 10),
    (5, 0, 6, 10, 2),
    (6, 0, 10, 2, 6),
    # row 2
    (0, 1, 6, 10, 2),
    (1, 1, 11, 3, 7),
    (2, 1, 3, 7, 11),
    (3, 1, 7, 11, 3),
    (4, 1, 12, 4, 8),
    (5, 1, 4, 8, 12),
    (6, 1, 8, 12, 4),
    (7, 1, 9, 1, 5),
    # row 3
    (0, 2, 2, 6, 10),
    (1, 2, 8, 12, 4),
    (2, 2, 10, 2, 6),
    (5, 2, 11, 3, 7),
    (6, 2, 1, 5, 9),
    (7, 2, 7, 11, 3),
    # row 4
    (0, 3, 12, 4, 8),
    (1, 3, 4, 8, 12),
    (2, 3, 5, 9, 1),
    (5, 3, 5, 9, 1),
    (6, 3, 10, 2, 6),
    (7, 3, 3, 7, 11),
    # row 5
    (1, 4, 9, 1, 5),
    (6, 4, 2, 6, 10),
]


def build_grid(layout=1, category=CATEGORY):
    global stimuli
    stimuli = []

    #for row in range(ROWS):
    #    for col in range(COLUMNS):
    #        color = random.choice(COLOURS)
    #        text = "H"
    #        stimuli.append(Stimulus(col, row, color, text))


    #################################################
    # Layout 1, 2, 3 - siehe GRID_POSITIONS. layout waehlt die Spalte
    # idx_layout1/2/3 (1-basiert wie im Auftrag/df_items_correct.csv).
    # category waehlt den Objektvorrat (F: wechselt alle 60 Trials).
    #################################################

    for x, y, idx1, idx2, idx3 in GRID_POSITIONS:
        add_stimulus_object(x, y, (idx1, idx2, idx3)[layout - 1], category)

    # row 1
    #stimuli.append(Stimulus(0, 0, ANIMALS["Hund"], "Hund"))
    #stimuli.append(Stimulus(1, 0, ANIMALS["Katze"], "Katze"))
    #stimuli.append(Stimulus(2, 0, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(3, 0, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(4, 0, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(5, 0, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(6, 0, ANIMALS["Elefant"], "Elefant"))

    # row 2
    #stimuli.append(Stimulus(0, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(1, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(2, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(3, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(4, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(5, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(6, 1, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(7, 1, ANIMALS["Elefant"], "Elefant"))

    # row 3
    #stimuli.append(Stimulus(0, 2, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(1, 2, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(2, 2, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(5, 2, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(6, 2, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(7, 2, ANIMALS["Elefant"], "Elefant"))

    # row 4
    #stimuli.append(Stimulus(0, 3, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(1, 3, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(2, 3, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(5, 3, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(6, 3, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(7, 3, ANIMALS["Elefant"], "Elefant"))

    # row 5
    #stimuli.append(Stimulus(1, 4, ANIMALS["Elefant"], "Elefant"))
    #stimuli.append(Stimulus(6, 4, ANIMALS["Elefant"], "Elefant"))



# =========================
# Rendering
# =========================

def round_half_up(value):
    """
    Rundung fuer Pixelpositionen, die als Platzierung eines Objekts dienen
    (nicht fuer screen_to_cell()'s Snap-auf-naechste-Zelle - das ist ein
    anderer Anwendungsfall).

    Pythons eingebautes round() rundet .5 zur naechsten GERADEN Zahl
    (Banker's Rounding). x_eye_center - EYE_SIZE/2 ergibt bei der aktuellen
    Geometrie exakt 472.5 (COLUMNS=8 -> ungerade Gitterbreite -> halbzahlige
    Augenmitte) - ein Wert, der bei jedem Lauf exakt gleich ist, nicht vom
    Zufall abhaengt. round(472.5) == 472, nicht 473: eine systematische
    0.5px-Verschiebung der gerenderten Augenmitte, die rein aus der Paritaet
    von 472 folgt und nichts mit der Bildschirmgeometrie zu tun hat. Fund aus
    dem D-Testlauf gegen model-perception.lisp (23.08.2026) - eine zukuenftige
    Modellintegration muesste sonst genau diese zufaellige Rundungsrichtung
    kennen, um z.B. die Augenmitte korrekt zu invertieren.
    """
    return math.floor(value + 0.5)


def compute_grid_width():
    return COLUMNS * (TILE_SIZE + SPACING_X) - SPACING_X

def compute_grid_height():
    return ROWS * (TILE_SIZE + SPACING_Y) - SPACING_Y


def compute_window_size():
    """
    Pixelgroesse des gesamten Experimentfensters - dieselbe Formel, die vorher
    inline in start() stand. Wird dort fuer open_exp_window gebraucht und in
    redraw() fuer das Hintergrundrechteck (BACKGROUND_COLOUR).
    """
    window_w = 2 * MARGIN_X + compute_grid_width() + 2 * INNER_PADDING_X
    window_h = 2 * MARGIN_Y + compute_grid_height() + 2 * INNER_PADDING_Y

    return window_w, window_h


def draw_border(window):
    width = compute_grid_width() + 2 * INNER_PADDING_X
    height = compute_grid_height() + 2 * INNER_PADDING_Y

    x0 = MARGIN_X
    y0 = MARGIN_Y

    actr.add_line_to_exp_window(window, (x0, y0), (x0 + width, y0), "black")
    actr.add_line_to_exp_window(window, (x0 + width, y0), (x0 + width, y0 + height), "black")
    actr.add_line_to_exp_window(window, (x0 + width, y0 + height), (x0, y0 + height), "black")
    actr.add_line_to_exp_window(window, (x0, y0 + height), (x0, y0), "black")


def draw_frame(window, x, y, size, colour=FRAME_COLOUR):
    """
    Quadratischer Rahmen aus 4 Linien, der ein Bild an Position (x, y) mit
    Kantenlaenge size exakt umschliesst - gleiches Vier-Linien-Muster wie
    draw_border(). Gibt die vier Item-Kennungen zurueck, damit der Aufrufer
    sie bei Bedarf gezielt wieder entfernen kann (siehe set_eye).
    """
    x0, y0 = x, y
    x1, y1 = x + size, y + size

    return [
        actr.add_line_to_exp_window(window, (x0, y0), (x1, y0), colour),
        actr.add_line_to_exp_window(window, (x1, y0), (x1, y1), colour),
        actr.add_line_to_exp_window(window, (x1, y1), (x0, y1), colour),
        actr.add_line_to_exp_window(window, (x0, y1), (x0, y0), colour),
    ]


def draw_grid(window):
    global stimuli

    x_start = MARGIN_X + INNER_PADDING_X
    y_start = MARGIN_Y + INNER_PADDING_Y

    for stim in stimuli:
        x = x_start + stim.x * (TILE_SIZE + SPACING_X)
        y = y_start + stim.y * (TILE_SIZE + SPACING_Y)

        if USE_IMAGES:
            # name landet als VALUE im Visicon, image ist die Datei in
            # AGI-images. Erzeugt ein Feature mit KIND IMAGE.
            stim.renderObject = actr.add_image_to_exp_window(
                window,
                stim.name,
                stim.image,
                x=x,
                y=y,
                width=TILE_SIZE,
                height=TILE_SIZE
            )

            # Rahmen um jedes Objektbild, FRAME_COLOUR. Wird wie der Rest des
            # Gitters in redraw() ueber clear_exp_window komplett neu
            # aufgebaut - anders als beim Auge (set_eye) ist hier kein
            # gezieltes Entfernen einzelner Rahmen noetig.
            draw_frame(window, x, y, TILE_SIZE)
        else:
            stim.renderObject = (actr.add_button_to_exp_window(
                window,
                text=stim.text, # display_text
                x=x,
                y=y,
                width=TILE_SIZE,
                height=TILE_SIZE,
                color=stim.color
            ))


        #stim.renderObject = actr.add_button_to_exp_window(
        #    window,
        #    text=stim.display_text,  # wichtig: nicht visicon_text
        #    x=x,
        #    y=y,
        #    width=TILE_SIZE,
        #    height=TILE_SIZE,
        #    color=stim.color
        #)



def cell_center(row_gaze, col_gaze):
    """
    Mittelpunkt einer Gitterzelle in Fensterpixeln.

    row_gaze/col_gaze sind 1-basiert wie in possible_gaze_objects (NICHT wie
    Stimulus.x/.y, die 0-basiert sind). Gebrochene Werte sind
    erlaubt und werden fuer die neutrale Blickrichtung genutzt.
    """
    x = MARGIN_X + INNER_PADDING_X + (col_gaze - 1) * (TILE_SIZE + SPACING_X) + TILE_SIZE/2
    y = MARGIN_Y + INNER_PADDING_Y + (row_gaze - 1) * (TILE_SIZE + SPACING_Y) + TILE_SIZE/2

    return x, y


def stimulus_at(row_gaze, col_gaze):
    """
    Stimulus an der 1-basierten Gitterzelle (row_gaze, col_gaze), oder None,
    wenn dort kein Objekt steht.

    Rechnet auf Stimulus.x/.y um (0-basiert, x = Spalte, y = Zeile zu den zwei Koordinatensystemen). Liefert fuer die neutrale
    Blickrichtung automatisch None: row_gaze_neutral/col_gaze_neutral sind
    3.0/4.5, nicht-ganzzahlig, treffen also nie eine echte Zelle. Genau das
    nutzt set_pupil_target() aus, um Neutral- und Zielphase zu unterscheiden.
    """
    for stim in stimuli:
        if stim.y == row_gaze - 1 and stim.x == col_gaze - 1:
            return stim

    return None


def eye_center():
    """Mittelpunkt des Auges - die freie 2x2-Luecke in der Gittermitte."""
    width = compute_grid_width() + 2 * INNER_PADDING_X
    height = compute_grid_height() + 2 * INNER_PADDING_Y

    return MARGIN_X + width/2, MARGIN_Y + height/2


def max_gaze_sine():
    """
    Groesster sin(theta)-Wert ueber alle Gitterzellen. Dient als Normierung,
    damit die aeusserste Zelle die volle Pupillenauslenkung erreicht.
    """
    x_eye_center, y_eye_center = eye_center()
    largest = 0.0

    for row in range(1, ROWS + 1):
        for col in range(1, COLUMNS + 1):
            x_target, y_target = cell_center(row, col)
            distance = math.hypot(x_target - x_eye_center, y_target - y_eye_center)
            largest = max(largest, distance / math.hypot(distance, EYE_VIEW_DISTANCE))

    return largest


MAX_GAZE_SINE = max_gaze_sine()


def pupil_offset(row_gaze, col_gaze):
    """
    Verschiebung der Pupillenmitte gegenueber der Augenmitte, in Pixeln.

    Die frueheren Fassung rechnete x und y getrennt mit unterschiedlichen
    Faktoren (32/COLUMNS gegen 32/ROWS) auf Feldindizes. Weil die Gitter-
    schritte 95 px horizontal, aber nur 55 px vertikal betragen, war die
    vertikale Komponente um Faktor 2,8 ueberhoeht - die Pupille zeigte bei
    diagonalen Zielen bis zu 27 Grad neben das Ziel.

    Jetzt wird der echte Pixelvektor vom Augenmittelpunkt zur Zielzelle
    benutzt. Die Richtung stimmt damit exakt. Der Betrag folgt der Drehung
    eines Auges: bei Blickwinkel theta ist die sichtbare Auslenkung der
    Pupille proportional zu sin(theta), mit

        sin(theta) = d / sqrt(d^2 + EYE_VIEW_DISTANCE^2)

    Das saettigt fuer weit entfernte Ziele, statt linear weiterzulaufen.
    Die Normierung auf MAX_GAZE_SINE sorgt dafuer, dass die aeusserste Zelle
    genau PUPIL_TRAVEL erreicht.

    Nebenbei erledigt sich der fruehere Off-by-one (Division durch COLUMNS
    statt COLUMNS-1): es wird gar nicht mehr in Feldschritten gerechnet.
    """
    x_eye_center, y_eye_center = eye_center()
    x_target, y_target = cell_center(row_gaze, col_gaze)

    dx = x_target - x_eye_center
    dy = y_target - y_eye_center

    distance = math.hypot(dx, dy)

    if distance == 0:
        return 0.0, 0.0

    sine = distance / math.hypot(distance, EYE_VIEW_DISTANCE)
    scale = PUPIL_TRAVEL * (sine / MAX_GAZE_SINE) / distance

    return dx * scale, dy * scale


def geometry_signature():
    """
    Die Konstanten, von denen die vorgerenderten Augenbilder abhaengen.
    Wird gegen das Manifest von eye_render.py geprueft, damit eine Aenderung
    hier nicht stillschweigend zu falschen Blickrichtungen fuehrt.
    """
    return {
        "COLUMNS": COLUMNS,
        "ROWS": ROWS,
        "TILE_SIZE": TILE_SIZE,
        "SPACING_X": SPACING_X,
        "SPACING_Y": SPACING_Y,
        "MARGIN_X": MARGIN_X,
        "MARGIN_Y": MARGIN_Y,
        "INNER_PADDING_X": INNER_PADDING_X,
        "INNER_PADDING_Y": INNER_PADDING_Y,
        "EYE_SIZE": EYE_SIZE,
        "EYE_VIEW_DISTANCE": EYE_VIEW_DISTANCE,
    }


def check_eye_images():
    """Prueft beim Import, dass die Augenbilder zur aktuellen Geometrie passen."""
    manifest = eye_render.load_manifest()

    if manifest is None:
        raise RuntimeError(
            "Augenbilder fehlen. Bitte einmal 'python eye_render.py' ausfuehren "
            "oder USE_EYE_IMAGES = False setzen."
        )

    expected = geometry_signature()
    actual = manifest.get("geometry", {})

    differences = [
        "%s: Bilder=%s, perception.py=%s" % (key, actual.get(key), value)
        for key, value in expected.items()
        if actual.get(key) != value
    ]

    if differences:
        raise RuntimeError(
            "Augenbilder passen nicht zur aktuellen Geometrie:\n  "
            + "\n  ".join(differences)
            + "\nBitte 'python eye_render.py' neu ausfuehren."
        )

    return manifest


EYE_MANIFEST = check_eye_images() if USE_EYE_IMAGES else None

# Name des Auges im Visicon. model-dummy.lisp schliesst genau diesen Wert
# aus (- value "eye"), damit das Auge nicht als Stimulus gefunden wird.
EYE_VISICON_NAME = eye_render.EYE_VISICON_NAME


def eye_image_name(row_gaze, col_gaze):
    """
    Dateiname des passenden Augenbildes.

    Ganzzahlige Koordinaten meinen eine Gitterzelle, gebrochene den neutralen
    Blick - row_gaze_neutral/col_gaze_neutral sind 3.0 und 4.5, also nie beide
    ganzzahlig.
    """
    if float(row_gaze).is_integer() and float(col_gaze).is_integer():
        return eye_render.eye_gif_name(row_gaze, col_gaze)

    return eye_render.eye_gif_name()


def set_eye(window, row_gaze, col_gaze):
    """
    Tauscht NUR das Augenbild aus - ohne clear_exp_window und ohne das uebrige
    Fenster anzufassen. Das gezielte Entfernen laesst den Attended-Status der
    Objekte unberuehrt, anders als ein kompletter Neuaufbau.

    Reihenfolge bewusst NEU-vor-ALT: das neue Bild wird zuerst gezeichnet
    (deckt das alte an identischer Position/Groesse sofort vollstaendig ab),
    erst danach wird das alte entfernt. Umgekehrt (erst entfernen, dann neu
    zeichnen) gaebe es eine kurze Luecke ganz ohne Auge - genau das Muster,
    das fuer den redraw()-Umbau (Punkt 2, Visicon-Report 23.08.2026) als
    Ursache der sichtbaren Unterbrechung identifiziert wurde. Empirisch
    geprueft: zwei Bilder mit gleichem value ("eye") gleichzeitig fuehren zu
    keinem Fehler, jedes AGI-Item ist ein eigenstaendiges Tk-Canvas-Objekt.

    Nur fuer USE_EYE_IMAGES = True. Der Rechteck-Fallback zeichnet weiterhin
    direkt in draw_eye.

    Bewusst OHNE draw_frame(): der quadratische Rahmen (Task B) ist fuer die
    Objektbilder in draw_grid() gedacht, nicht fuers Auge. Auf Wunsch der
    Betreuerin entfernt (23.08.2026).
    """
    global eye_item, current_eye_cell

    x_eye_center, y_eye_center = eye_center()

    with eye_lock:
        old_eye_item = eye_item

        x_eye = round_half_up(x_eye_center - EYE_SIZE/2) # cannot handle float values
        y_eye = round_half_up(y_eye_center - EYE_SIZE/2)

        eye_item = actr.add_image_to_exp_window(
            window,
            EYE_VISICON_NAME,
            eye_image_name(row_gaze, col_gaze),
            x=x_eye,
            y=y_eye,
            width=EYE_SIZE,
            height=EYE_SIZE
        )

        if old_eye_item is not None:
            actr.remove_items_from_exp_window(window, old_eye_item)

        current_eye_cell = (row_gaze, col_gaze)

    return eye_item


def set_pupil_target(window, row_gaze, col_gaze):
    """
    Verwaltet ein unsichtbares Visicon-Phantom-Feature (actr.add_visicon_
    features, kein Tk-Widget - kein Einfluss auf die Darstellung), das dem
    Modell den exakten Blickziel-Wert liefert, unabhaengig von der bewusst
    mehrdeutigen visuellen Pupillenposition (Punkt 3, C-Hybrid, 03.09.2026).

    kind oval, color black: passt zu model-perception.lisp's find-pupil/
    attend-pupil-trial/move-eyes-to-pupil (alle drei erwarten genau das).
    model-dummy.lisp sucht ausschliesslich kind image und ignoriert dieses
    Feature vollstaendig - keine Wirkung auf das aktuell aktive Modell.
    model-perception.lisp selbst ist noch nicht ueber perception.py
    eingebunden (F ist blockiert) - diese Funktion legt nur die Infrastruktur
    dafuer an, aendert nichts an model-perception.lisp.

    Position/Groesse UNVERAENDERT von pupil_offset()/PUPIL_SIZE uebernommen -
    die reale, gewollte Mehrdeutigkeit (2-5px zwischen Nachbarzielen) bleibt
    erhalten, nur der value-Slot ist praezise: exakt stim.name, dieselbe
    Zeichenkette, die das Objekt selbst im Grid traegt (siehe draw_grid()).
    Empirisch verifiziert (03.09.2026, isoliertes act-r.exe): der Custom-Value
    ueberlebt move-attention bis in den visual-Buffer unveraendert; reale
    Objektnamen wie "Towels"/"Hairdryer"/"Hairbrush" kommen ASCII-rein und
    kollisionsfrei an (die Namen kommen unveraendert aus den Dateinamen, siehe
    scan_stimuli() in prepare_images.py - keine Umlaute erreichen diese
    Bruecke ueberhaupt). Geprueft wurde damals noch mit den deutschen,
    transliterierten Namen (vor der Umbenennung auf Englisch, 0c0b679).

    Koordinatensystem: add_visicon_features nimmt BILDSCHIRMkoordinaten, alle
    anderen Features (Bilder, Linien, Auge) stehen im Visicon ebenfalls in
    Bildschirmkoordinaten (Fensterursprung WINDOW_X/WINDOW_Y bereits
    addiert). eye_center() und pupil_offset() liefern dagegen FENSTER-
    koordinaten, hier wird der Ursprung deshalb addiert. Ohne ihn lag das
    Phantom ca. 300 px neben dem Auge (in der Zielphase bei (480, 230) statt
    bei ca. (780, 530)), die Pupillenauslenkung im Modell ergab -314/-300 px
    und find-an-object suchte in einem Bereich bei x = -6850 - beim Test von
    C wurde nur der value-Slot geprueft, nie die Position.

    stimulus_at() liefert fuer die neutrale Blickrichtung automatisch None -
    dort existiert kein Ziel, das Feature wird dann nur entfernt, nicht neu
    gesetzt.

    Bewusst NICHT aus set_eye()/draw_eye() heraus aufgerufen: EYE_FOLLOWS_MODEL
    ruft set_eye() auch aus dem attention_handler-Hintergrundthread mit der
    aktuellen Modell-Fixation auf (Debug-Funktion, verfolgt wo das Modell
    GERADE hinschaut). Der praezise Zielwert darf dem nicht folgen, sondern
    muss durchgehend fuers echte Trial-Ziel stehen - deshalb ein eigener
    Aufruf an denselben zwei Stellen wie eye_following_active in der
    Trial-Schleife, nicht mit set_eye() verschmolzen. Laeuft dadurch nur im
    Hauptthread - kein eye_lock noetig.

    Reihenfolge NEU-vor-ALT wie set_eye(), aus denselben Gruenden (kein
    Zeitfenster ganz ohne Pupillen-Feature).
    """
    global pupil_feature_id

    old_feature_id = pupil_feature_id
    stim = stimulus_at(row_gaze, col_gaze)

    if stim is not None:
        x_eye_center, y_eye_center = eye_center()
        x_pupil_offset, y_pupil_offset = pupil_offset(row_gaze, col_gaze)

        new_feature = actr.add_visicon_features(
            ["isa", ["visual-location", "oval"],
             "screen-x", round_half_up(x_eye_center + x_pupil_offset) + WINDOW_X,
             "screen-y", round_half_up(y_eye_center + y_pupil_offset) + WINDOW_Y,
             "value", stim.name,
             "width", PUPIL_SIZE,
             "height", PUPIL_SIZE,
             "color", "black"]
        )
        pupil_feature_id = new_feature[0] if new_feature else None
    else:
        pupil_feature_id = None

    if old_feature_id is not None:
        actr.delete_visicon_features(old_feature_id)


def screen_to_cell(screen_x, screen_y):
    """
    Umkehrung von cell_center(): Bildschirmposition -> (row, col), 1-basiert.

    Erwartet BILDSCHIRMkoordinaten, wie update-attended-loc sie liefert.
    Gibt None zurueck, wenn die Position zu keiner Gitterzelle gehoert -
    Objektmittelpunkte treffen exakt, Rahmenlinien und Auge fallen durch.
    """
    x_win = screen_x - WINDOW_X
    y_win = screen_y - WINDOW_Y

    col = (x_win - MARGIN_X - INNER_PADDING_X - TILE_SIZE/2) / (TILE_SIZE + SPACING_X) + 1
    row = (y_win - MARGIN_Y - INNER_PADDING_Y - TILE_SIZE/2) / (TILE_SIZE + SPACING_Y) + 1

    col_rounded = round(col)
    row_rounded = round(row)

    if abs(col - col_rounded) > CELL_TOLERANCE:
        return None
    if abs(row - row_rounded) > CELL_TOLERANCE:
        return None
    if not 1 <= col_rounded <= COLUMNS:
        return None
    if not 1 <= row_rounded <= ROWS:
        return None

    return row_rounded, col_rounded


def attention_handler(model, loc=None):
    """
    Monitor auf update-attended-loc: wird bei jeder Blickverschiebung des
    Modells aufgerufen. Params laut ACT-R: model-name und [x y z] oder nil.

    Laeuft in einem eigenen Thread, waehrend das Modell laeuft.
    """
    if not (EYE_FOLLOWS_MODEL and eye_following_active):
        return True

    if expWindow is None or not USE_EYE_IMAGES:
        return True

    if loc is None:
        # Aufmerksamkeit geloescht -> zurueck in die Neutralstellung
        cell = (row_gaze_neutral, col_gaze_neutral)
    else:
        cell = screen_to_cell(loc[0], loc[1])

        if cell is None:
            # nichts, was zu einer Gitterzelle gehoert (Rahmen, Auge, ...)
            return True

    # Gleiche Zelle wie zuletzt: nicht neu zeichnen. Vermeidet Flackern und
    # spart einen Display-Wechsel, wenn das Modell dasselbe Objekt erneut
    # anschaut - bei :visual-num-finsts 4 kommt das regelmaessig vor.
    if cell == current_eye_cell:
        return True

    set_eye(expWindow, cell[0], cell[1])

    return True


def draw_eye(window, row_gaze, col_gaze):

    width = compute_grid_width() + 2 * INNER_PADDING_X
    height = compute_grid_height() + 2 * INNER_PADDING_Y

    #x = MARGIN_X + (width/2)
    #y = MARGIN_Y + (height/5*3)

    #actr.draw_circle(
    #    window,
    #    cx=x,
    #    cy=y,
    #    r=EYE_SIZE,
    #    color = "black"
    #)

    #actr.draw_circle(
    #    window,
    #    cx=x,
    #    cy=y,
    #    r=PUPIL_SIZE,
    #    color = "black"
    #)

    x_eye_center = MARGIN_X + (width / 2) # x position of eye (center)
    y_eye_center = MARGIN_Y + (height / 2) # y position of eye (center)

    x_eye = x_eye_center - EYE_SIZE/2
    y_eye = y_eye_center - EYE_SIZE/2

    if USE_EYE_IMAGES:
        set_eye(window, row_gaze, col_gaze)
        return

    # Rechteck-Fallback (USE_EYE_IMAGES = False). Seit redraw() nicht mehr bei
    # jedem Trial alles neu aufbaut, braucht auch dieser Pfad gezieltes
    # Ersetzen statt blindem Addieren - sonst haeufen sich Auge/Pupille pro
    # Phasenwechsel an (B2, lokal aufs Auge bezogen). Gleiche Reihenfolge wie
    # set_eye: neu zeichnen, dann erst alt entfernen.
    global eye_rect_item, pupil_rect_item

    x_pupil_offset, y_pupil_offset = pupil_offset(row_gaze, col_gaze)

    x_pupil = x_eye_center - PUPIL_SIZE/2 + x_pupil_offset
    y_pupil = y_eye_center - PUPIL_SIZE/2 + y_pupil_offset

    with eye_lock:
        old_eye_rect_item = eye_rect_item
        old_pupil_rect_item = pupil_rect_item

        eye_rect_item = actr.add_button_to_exp_window(
            window,
            x=round_half_up(x_eye), # cannot handle float values
            y=round_half_up(y_eye),
            width=EYE_SIZE,
            height=EYE_SIZE,
            color="white"
        )

        # Farbe bewusst NICHT black (Punkt 3, C-Hybrid, 03.09.2026): das neue
        # Pupillen-Phantom-Feature aus set_pupil_target() ist kind oval,
        # color black, um zu model-perception.lisp's find-pupil/
        # attend-pupil-trial/move-eyes-to-pupil zu passen. Ein zweites
        # sichtbares kind-oval-color-black-Feature an derselben Stelle wuerde
        # dieselbe Suche treffen (zwei Kandidaten, einer mit value OVAL,
        # einer mit dem echten Zielwert) - dieselbe Fehlerklasse wie B2, nur
        # erst sichtbar, sobald model-perception.lisp eingebunden wird. Bleibt
        # rein visuell unveraendert (dimgray liest sich im Fallback weiterhin
        # klar als Pupille), matcht aber keine color-black-Suche mehr.
        pupil_rect_item = actr.add_button_to_exp_window(
            window,
            x=round_half_up(x_pupil),
            y=round_half_up(y_pupil),
            width=PUPIL_SIZE,
            height=PUPIL_SIZE,
            color="dimgray"
        )

        if old_eye_rect_item is not None:
            actr.remove_items_from_exp_window(window, old_eye_rect_item)
        if old_pupil_rect_item is not None:
            actr.remove_items_from_exp_window(window, old_pupil_rect_item)




def redraw(window, row_gaze, col_gaze):
    """
    Voller Neuaufbau: loescht das Fenster und zeichnet Hintergrund, Rand,
    komplettes Gitter und Auge neu.

    Wird seit dem redraw()-Umbau (Punkt 2, 23.08.2026) NICHT mehr pro Trial
    aufgerufen, sondern nur noch EINMAL beim Start eines Laufs (siehe start()) -
    build_grid() laeuft ebenfalls nur einmal pro start(), das Gitter ist also
    ueber den ganzen Lauf hinweg identisch. Innerhalb eines Trials wechselt nur
    das Auge zwischen Neutral- und Zielphase, dafuer genuegt draw_eye()/
    set_eye() (kein Vollaufbau noetig, kein Grund fuer die sichtbare Luecke,
    die der volle Neuaufbau zwangslaeufig verursacht - clear_exp_window plus
    ~145 Zeichenbefehle sind ~145 synchrone Socket-Roundtrips).

    HAKEN FUER F (geplanter Layoutwechsel: neues Layout alle 10 Trials, neue
    Kategorie alle 60): redraw() bleibt deshalb bewusst bestehen, nicht nur
    aus set_eye() heraus aufgerufen. Ein Layoutwechsel zwischen Trial-Bloecken
    ruft build_grid() (mit neuem Layout/neuer Kategorie) gefolgt von redraw()
    erneut auf - EINMAL pro Block, nicht pro Trial. Innerhalb eines Blocks
    bleibt es bei set_eye()/set_pupil_target() fuer die Phasenwechsel.
    """
    global eye_item, current_eye_cell, eye_rect_item, pupil_rect_item, pupil_feature_id

    # Ohne dieses clear legt jeder redraw einen kompletten neuen Satz Items
    # ins Fenster (4 Linien + 28 Bilder + Auge = 33 Features). Die alten
    # bleiben mit :attended T stehen, die neuen kommen als NEW dazu - das
    # Modell findet dieselben Objekte dadurch endlos wieder als "unbeachtet".
    actr.clear_exp_window(window)

    # clear hat auch das Auge (und beim Rechteck-Fallback Auge+Pupille)
    # entfernt - die gemerkten Item-Kennungen zeigen jetzt ins Leere und
    # duerfen nicht mehr zum Entfernen benutzt werden.
    with eye_lock:
        eye_item = None
        current_eye_cell = None
        eye_rect_item = None
        pupil_rect_item = None

        # pupil_feature_id ist KEIN Device-Item (add_visicon_features geht am
        # Device vorbei) - clear_exp_window raeumt es nicht mit auf, es muss
        # explizit geloescht werden. Am Anfang von start() ist es hier noch
        # None, bei einem Layout-/Kategoriewechsel mitten im Lauf (F: alle 10
        # bzw. 60 Trials) aber nicht: der Wechsel passiert vor der
        # Neutralphase, das Ziel des letzten Trials des Blocks steht noch. Nur
        # die Kennung zu vergessen liess das Feature als Waise im Visicon
        # stehen (kind oval, color black, Att T) - das Modell fand es in jeder
        # folgenden Neutral- und Zielphase als "Pupille", pro Wechsel eine
        # weitere.
        if pupil_feature_id is not None:
            actr.delete_visicon_features(pupil_feature_id)
        pupil_feature_id = None

    # Deckendes Hintergrundrechteck als allererstes Item, noch vor dem Rahmen
    # und dem Gitter - siehe BACKGROUND_COLOUR. add_button_to_exp_window ohne
    # action-Parameter ist nicht klickbar und erzeugt KIND OVAL, find-object
    # (model-dummy.lisp) sucht ausschliesslich KIND IMAGE und ignoriert es
    # damit.
    window_w, window_h = compute_window_size()
    actr.add_button_to_exp_window(
        window,
        x=0,
        y=0,
        width=window_w,
        height=window_h,
        color=BACKGROUND_COLOUR
    )

    draw_border(window)
    draw_grid(window)
    draw_eye(window, row_gaze, col_gaze)

    #actr.process_events()
    #time.sleep(0.05)

    #actr.process_events()

    # Run model
    #actr.run(2)

    # Final update
    #actr.process_events()

    #actr.print_visicon()




# =========================
# Key handling
# =========================

def key_handler(model, key):
    global running

    # Der Wert, der hier bei ESC tatsaechlich ankommt, ist "Escape" - live per
    # Diagnose-Print bestaetigt (14.09.2026), nicht "esc", wie
    # 99-exp-window.tcl (Zeile 124/299-301, translate_key) aus dem reinen
    # Quellcode heraus haette vermuten lassen. Vermutlich kanonisiert das
    # kompilierte act-r.exe den Tastennamen zwischen Tcl-Seite und den
    # output-key-Monitoren noch einmal - ungeklaert, fuer den Vergleich hier
    # nicht noetig.
    if key == "Escape":
        running = False
        return False

    return True


# =========================
# Check goal buffer for updating gaze
# =========================

def until_report_object(current_time):
    goal = actr.buffer_read("goal")

    if goal is None:
        return False

    state = actr.chunk_slot_value(goal, "state")

    # Debug
    # print(current_time, state)

    return state == "REPORT-DECISION"


def until_model_ready(current_time):
    """
    Wartebedingung nach einem Trial: das Modell hat aufgeraeumt und steht
    wieder in MODEL_READY_STATE (siehe dort zur Begruendung). Wie
    until_report_object() als run_until_condition()-Callback nutzbar, der
    Parameter wird nicht gebraucht.
    """
    goal = actr.buffer_read("goal")

    if goal is None:
        return False

    return actr.chunk_slot_value(goal, "state") == MODEL_READY_STATE


def run_model_until(done, real_time):
    """
    Laesst das Modell in run_n_events()-Haeppchen laufen (siehe
    TRIAL_POLL_EVENT_CHUNK), bis done(None) wahr wird. done ist eine der
    Bedingungen oben (until_report_object, until_model_ready).

    Rueckgabe:
      "done"    - die Bedingung ist erfuellt
      "aborted" - running wurde von key_handler auf False gesetzt (ESC)
      "stalled" - die Ereignisschlange war TRIAL_STALL_POLLS Rufe lang leer,
                  das Modell steht, ohne dass die Bedingung erfuellt ist
                  (run_until_condition() kehrte hier bisher stillschweigend
                  zurueck)

    done wird vor jedem Haeppchen geprueft, also auch schon vor dem ersten
    Ereignis - wie bei run_until_condition(). Ein Modell, das im letzten
    Ereignis fertig wird und dann steht, meldet deshalb "done", nicht
    "stalled".
    """
    idle_polls = 0

    while running:
        if done(None):
            return "done"

        # run_n_events liefert [Modellzeit, ausgefuehrte Ereignisse, ...]
        events = actr.run_n_events(TRIAL_POLL_EVENT_CHUNK, real_time)[1]
        idle_polls = idle_polls + 1 if events == 0 else 0

        if idle_polls >= TRIAL_STALL_POLLS:
            return "stalled"

    return "aborted"



# =========================
# Add time and date in lisp file
# =========================

from datetime import datetime

def log_run_start():
    with open("model-output.lisp", "a", encoding="utf-8") as f:
        f.write("\n" + "=" * 60 + "\n")
        f.write(f"Run started: {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        f.write("=" * 60 + "\n\n")



# =========================
# Display timing log
# =========================

# Nur bei real_time=True (DISPLAY_TIMING_LOG). Wanduhrzeit in ms seit
# Laufbeginn (time.perf_counter), eine Zeile je Trial. Zweck: pruefen, ob das
# Auge noch aufs Ziel zeigt, solange die Ansage laeuft.
#
# eye_neutral_ms ist das draw_eye(neutral) zu Beginn des NAECHSTEN Trials
# (erst dann wird die Zeile geschrieben); beim letzten Trial bleibt es leer.
# Bei Layout-/Kategoriewechseln laeuft davor redraw(), das Fenster wird dort
# schon etwas frueher geleert.
#
# speech: output-speech des Vocal-Moduls ("ms:Text"), also die SIMULIERTE
# Aeusserung. Die echte Ansage startet als PowerShell-Prozess im selben
# Produktionsfeuer (!eval! ... :wait nil), in Modellzeit ca. 0,15-0,2 s vor
# output-speech, plus Prozess-Startzeit. Ihr ENDE ist von hier aus nicht
# erfassbar: der Prozess gehoert act-r.exe und meldet sich nicht zurueck.
DISPLAY_TIMING_FIELDS = [
    "trial", "row", "col", "target_item", "feedback_mode",
    "eye_target_ms", "feedback_start_ms", "model_ready_ms", "pause_end_ms",
    "eye_neutral_ms", "speech",
]


class DisplayTimingLog:
    def __init__(self, path):
        self.t0 = time.perf_counter()
        self.lock = threading.Lock()  # speech() kommt aus dem Monitor-Thread
        self.row = None
        self.file = open(path, "a", encoding="utf-8", newline="")
        self.file.write("# Run started: %s, TRIAL_PAUSE_SECONDS = %s\n"
                        % (f"{datetime.now():%Y-%m-%d %H:%M:%S}", TRIAL_PAUSE_SECONDS))
        self.writer = csv.DictWriter(self.file, DISPLAY_TIMING_FIELDS, delimiter=";")
        self.writer.writeheader()

    def now(self):
        return round((time.perf_counter() - self.t0) * 1000)

    def start_trial(self, trial, row, col, target_item, feedback_mode):
        with self.lock:
            self.row = {"trial": trial, "row": row, "col": col,
                        "target_item": target_item, "feedback_mode": feedback_mode,
                        "speech": []}

    def mark(self, field):
        with self.lock:
            if self.row is not None:
                self.row[field] = self.now()

    def speech(self, text):
        with self.lock:
            if self.row is not None:
                self.row["speech"].append("%d:%s" % (self.now(), text))

    def finish_trial(self):
        with self.lock:
            if self.row is not None:
                self.row["speech"] = " | ".join(self.row["speech"])
                self.writer.writerow(self.row)
                self.file.flush()
                self.row = None

    def close(self):
        self.finish_trial()
        self.file.close()


display_timing = None


def speech_handler(model, text):
    """Monitor auf output-speech (nur waehrend eines real_time-Laufs registriert)."""
    if display_timing is not None:
        display_timing.speech(text)



# =========================
# Experiment control
# =========================

row_gaze_object = 4
col_gaze_object = 4.5

row_gaze_neutral = (ROWS + 1)/2
col_gaze_neutral = (COLUMNS + 1)/2

last_output = None


def load_trial_plan():
    """
    Liest alle 180 Trials aus items_order/df_items_correct.csv (relativ zum
    Repo-Root, zwei Ebenen ueber ACT-R/perception/). Blickziel-Formel:
    col_gaze = COLUMNS + 1 - column_mirrow (row unveraendert uebernommen).
    column_mirrow ist gespiegelt.

    item wird nur informativ mitgefuehrt, nicht zur Platzierung genutzt - die
    laeuft ausschliesslich ueber layout + Gitterposition (build_grid()).
    Ein roher Vergleich item == stim.name waere ohnehin nie exakt: item ist
    deutsch (z. B. "Fön"/"Haarbürste"), stim.name seit der Umbenennung der
    Stimuli englisch (z. B. "Hairdryer"/"Hairbrush", siehe
    img/stimuli/name_mapping.md). Die CSV bleibt bewusst deutsch.
    """
    path = os.path.join(os.getcwd(), os.pardir, os.pardir,
                         "items_order", "df_items_correct.csv")

    trials = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter=";"):
            trial = int(row["trial"])
            col_gaze = COLUMNS + 1 - int(row["column_mirrow"])
            trials.append({
                "trial": trial,
                "row_gaze": int(row["row"]),
                "col_gaze": col_gaze,
                "layout": int(row["layout"]),
                "category": category_for_trial(trial),
                "item": row["item"],
            })

    trials.sort(key=lambda t: t["trial"])

    if len(trials) != 180:
        raise ValueError("Erwartet 180 Trials, gelesen: %d" % len(trials))

    return trials


def start(real_time=True, p_id=PARTICIPANT_ID, duration=10000):
    global expWindow, running, eye_following_active, pupil_feature_id, display_timing

    running = True

    trials = load_trial_plan()
    build_grid(trials[0]["layout"], trials[0]["category"])

    actr.reset()

    # until_report_object() und until_model_ready() werden seit dem
    # run_n_events()-Polling (B4, run_model_until()) direkt als Python-
    # Funktionen aufgerufen, nicht mehr als Lisp-Kommando ueber
    # run_until_condition() - keine add_command-Registrierung mehr noetig.

    # B4: key_handler war lange nur registriert, nie ueber output-key
    # verdrahtet - ESC wirkte nie. collect_data() in
    # actr.py verarbeitet eingehende Aufrufe in einem eigenen Thread, auch
    # waehrend der Hauptthread in einem Modelllauf wartet - key_handler wird
    # also auch mitten im Trial ausgeloest, nicht erst danach. Ein laufendes
    # run_until_condition() bricht das aber nicht ab, deshalb das Polling in
    # run_model_until().
    actr.add_command("perception-key-handler", key_handler, "Key handler")
    actr.monitor_command("output-key", "perception-key-handler")

    # Live-Verfolgung des Blicks (nur aktiv bei EYE_FOLLOWS_MODEL = True).
    # update-attended-loc feuert bei jeder Aufmerksamkeitsverschiebung und
    # liefert Bildschirmkoordinaten - unabhaengig von :show-focus.
    actr.add_command(
        "perception-attention",
        attention_handler,
        "Update the eye image when the model shifts attention."
    )
    actr.monitor_command("update-attended-loc", "perception-attention")

    # Wanduhr-Protokoll der Darstellung, nur real_time (siehe "Display timing
    # log"). output-speech liefert die Aeusserungen des Vocal-Moduls.
    if DISPLAY_TIMING_LOG:  ########################################################## real_time and DISPLAY_TIMING_LOG:
        display_timing = DisplayTimingLog(DISPLAY_TIMING_LOG)
        actr.add_command("perception-speech", speech_handler,
                         "Log speech output for the display timing log.")
        actr.monitor_command("output-speech", "perception-speech")

    window_w, window_h = compute_window_size()

    expWindow = actr.open_exp_window(
        "Perception Model Task",
        visible=True,
        width=window_w,
        height=window_h,
        x=WINDOW_X,
        y=WINDOW_Y
    )


    actr.install_device(expWindow)
    duration_neutral = 1000

    # Einmaliger Vollaufbau (Hintergrund, Rand, Gitter, Auge in Neutral-
    # stellung). Danach wechselt innerhalb der Trial-Schleife nur noch das
    # Auge (draw_eye/set_eye) - siehe redraw()-Docstring zur Begruendung und
    # zum Wiederanknuepfpunkt fuer einen kuenftigen Layoutwechsel (F).
    redraw(expWindow, row_gaze=row_gaze_neutral, col_gaze=col_gaze_neutral)

    possible_gaze_objects = [
        # row 1
        (1, 2),
        (1, 3),
        (1, 4),
        (1, 5),
        (1, 6),
        (1, 7),
        # row 2
        (2, 1),
        (2, 2),
        (2, 3),
        (2, 4),
        (2, 5),
        (2, 6),
        (2, 7),
        (2, 8),
        # row 3
        (3, 1),
        (3, 2),
        (3, 3),
        (3, 6),
        (3, 7),
        (3, 8),
        # row 4
        (4, 1),
        (4, 2),
        (4, 3),
        (4, 6),
        (4, 7),
        (4, 8),
        # row 5
        (5, 2),
        (5, 7),
    ]

    # Konsistenzpruefung: jedes Blickziel aus dem CSV-Trial-Plan muss eine
    # tatsaechlich belegte Gitterzelle sein - faengt Dateninkonsistenzen vor
    # dem realen Lauf ab, nicht erst mitten in einem spaeten Trial.
    invalid_trials = [
        t["trial"] for t in trials
        if (t["row_gaze"], t["col_gaze"]) not in possible_gaze_objects
    ]
    if invalid_trials:
        raise ValueError(
            "Blickziel ausserhalb des Gitters bei Trial(s): %s"
            % ", ".join(str(t) for t in invalid_trials)
        )

    xpossible_gaze_objects = [
        # row 1
        #(2, 1),
        #(2, 2),
        #(2, 3),
        #(2, 4),
        #(2, 5),
        (2, 6),
        (2, 7),
        (2, 8),
    ]

    xpossible_gaze_objects = [
        # row 1
        (2, 8),
        (2, 7),
        #(2, 6),
        #(2, 5),
        #(2, 4),
        (2, 3),
        (2, 2),
        (2, 1),
    ]

    xgaze_objects = possible_gaze_objects

    log_run_start()

    # Layout/Kategorie des ersten Trials sind schon oben (build_grid vor
    # actr.reset()) gezeichnet - hier nur der Vergleichswert fuer den
    # Wechsel-Check unten.
    current_layout = trials[0]["layout"]
    current_category = trials[0]["category"]

    for t in trials:
        # B4-Not-Aus: running wird nur von key_handler (ESC) auf False
        # gesetzt. Ohne diese Pruefung wuerde die aeussere Trial-Schleife nach
        # einem abgebrochenen Trial (siehe run_model_until()) einfach mit dem
        # naechsten weitermachen - kein echter Not-Aus, nur ein
        # Trial-Ueberspringen. ESC soll den ganzen Lauf beenden.
        if not running:
            break

        if (t["layout"], t["category"]) != (current_layout, current_category):
            current_layout, current_category = t["layout"], t["category"]

            # Layoutwechsel alle 10 Trials, Kategoriewechsel alle 60 (F) -
            # genau der Wiederanknuepfpunkt, den redraw()s Docstring als
            # "Haken fuer F" beschreibt: build_grid() gefolgt von redraw(),
            # einmal pro Block, nicht pro Trial.
            build_grid(current_layout, current_category)
            redraw(expWindow, row_gaze=row_gaze_neutral, col_gaze=col_gaze_neutral)

        row_gaze_object, col_gaze_object = t["row_gaze"], t["col_gaze"]

        # Nur das Auge wechselt zurueck auf die Neutralstellung - Hintergrund,
        # Rand und Gitter stehen seit dem einmaligen redraw() vor der Schleife
        # unveraendert und werden hier NICHT neu aufgebaut (Punkt 2). Kein
        # kompletter Neuaufbau mehr pro Trial, kein sichtbares Leerfenster
        # dazwischen.
        draw_eye(expWindow, row_gaze=row_gaze_neutral, col_gaze=col_gaze_neutral)

        # Zeile des Vortrials abschliessen (sein Auge ist jetzt neutral), dann
        # die neue beginnen.
        if display_timing is not None:
            display_timing.mark("eye_neutral_ms")
            display_timing.finish_trial()
            target_stim = stimulus_at(row_gaze_object, col_gaze_object)
            display_timing.start_trial(t["trial"], row_gaze_object, col_gaze_object,
                                       target_stim.name if target_stim else None,
                                       feedback_mode_for_trial(t["trial"], p_id))

        # Neutralstellung ist keine echte Gitterzelle (row_gaze_neutral/
        # col_gaze_neutral sind nicht-ganzzahlig) - stimulus_at() liefert hier
        # None, set_pupil_target() entfernt also nur ein evtl. vorhandenes
        # Feature aus dem letzten Trial, statt eines neu zu setzen. Ohne
        # diesen Aufruf wuerde der Zielwert des letzten Trials in die
        # Neutralphase des naechsten hineinhaengen (Punkt 3, C-Hybrid).
        set_pupil_target(expWindow, row_gaze_neutral, col_gaze_neutral)
        actr.run(duration_neutral / 1000, real_time)

        # Zaehler des Notausgangs zuruecksetzen - nur fuer model-dummy.lisp,
        # siehe MODEL_USES_SEARCH_CYCLE_COUNTER. Muss NACH der Neutralphase
        # passieren - dort laeuft das Modell 1 s, der Notausgang greift aber
        # schon nach ca. 0,85 s, der Zaehler waere sonst bereits voll.
        # run_n_events(1) ist noetig, weil mod_focus ein geplantes Ereignis
        # ist und erst mit dem naechsten Ereignis wirkt.
        if MODEL_USES_SEARCH_CYCLE_COUNTER:
            actr.mod_focus("state", "search", "count", 0)
            actr.run_n_events(1)

        draw_eye(expWindow, row_gaze=row_gaze_object, col_gaze=col_gaze_object)

        if display_timing is not None:
            display_timing.mark("eye_target_ms")

        # Praeziser Zielwert fuers echte Trial-Ziel - bewusst nicht in
        # set_eye()/draw_eye() verschmolzen, siehe set_pupil_target()-
        # Docstring (EYE_FOLLOWS_MODEL darf den Zielwert nicht mitverschieben).
        set_pupil_target(expWindow, row_gaze_object, col_gaze_object)

        # Ground Truth fuer die Rueckmeldung der zweiten Person: Name wie im
        # Visicon (stim.name) und Bildschirmkoordinaten der Zielzelle - exakt
        # die screen-x/-y des Zielbilds (cell_center() liefert bei der
        # aktuellen Geometrie ganze Zahlen, plus Fensterursprung). Der Name
        # geht als Lisp-String ('...') ins Modell, damit er mit possible-item
        # (String aus dem visual-Chunk) vergleichbar ist. mod_focus wirkt mit
        # dem naechsten Ereignis, also vor jeder Regel der Zielphase.
        # feedback-mode geht als Symbol (NONE, YES_NO, YES_NO_OBJECT), siehe
        # FEEDBACK_MODES.
        if MODEL_TAKES_TRIAL_TARGET:
            target = stimulus_at(row_gaze_object, col_gaze_object)
            x_target, y_target = cell_center(row_gaze_object, col_gaze_object)
            actr.mod_focus("target-item", "'%s'" % target.name,
                           "target-x", round_half_up(x_target) + WINDOW_X,
                           "target-y", round_half_up(y_target) + WINDOW_Y,
                           "feedback-mode", feedback_mode_for_trial(t["trial"], p_id))

        # Zielphase: ab hier darf das Auge dem Modell folgen. In der
        # Neutralphase bleibt es bewusst aus, sonst gaebe es keine neutrale
        # Ausgangsstellung mehr - das Modell sucht dort naemlich schon.
        eye_following_active = True
        outcome = run_model_until(until_report_object, real_time)
        eye_following_active = False

        # REPORT-DECISION setzen die get-feedback-Regeln, die Rueckkehr hier
        # ist also der Beginn des Feedbacks.
        if display_timing is not None and outcome == "done":
            display_timing.mark("feedback_start_ms")

        # ESC mitten im Trial: kein Aufraeumen abwarten, keine Pause, Lauf
        # beenden (Teardown unten laeuft normal).
        if outcome == "aborted":
            break

        if outcome == "stalled":
            print("WARNUNG: Trial %d: Ereignisschlange leer, REPORT-DECISION "
                  "nicht erreicht - das Modell steht." % t["trial"])

        # REPORT-DECISION ist erreicht, das Modell aber noch nicht fertig: es
        # spricht die Antwort noch und raeumt erst danach auf (siehe
        # MODEL_READY_STATE). Hier abwarten, bei unveraenderter Anzeige, statt
        # den naechsten Trial mitten ins Aufraeumen starten zu lassen. Steht
        # das Modell, ohne den Zustand zu erreichen (Ereignisschlange leer),
        # nur warnen - der naechste Trial wuerde sonst unbemerkt ein
        # Scheintrial.
        elif MODEL_READY_STATE is not None:
            outcome = run_model_until(until_model_ready, real_time)

            if outcome == "aborted":
                break

            if outcome == "stalled":
                print("WARNUNG: Trial %d: Modell hat nach dem Trial %s nicht "
                      "erreicht (Ereignisschlange leer) - der naechste Trial "
                      "startet mit unaufgeraeumtem Modell."
                      % (t["trial"], MODEL_READY_STATE))

            if display_timing is not None and outcome == "done":
                display_timing.mark("model_ready_ms")

        # Trial ist hier vollstaendig beendet: Modell steht, Anzeige bleibt
        # unveraendert stehen. Die Pause dient nur dazu, das Ergebnis noch
        # sehen zu koennen, bevor der naechste Trial das Auge neu setzt.
        if real_time and TRIAL_PAUSE_SECONDS > 0:
            time.sleep(TRIAL_PAUSE_SECONDS)

        if display_timing is not None:
            display_timing.mark("pause_end_ms")



    #actr.run(duration_trial / 1000, real_time)


    #actr.run(duration / 1000, real_time)

    # run model
    #actr.run(10)
    #actr.run(10, real_time=True)
    #actr.run_until_condition("lost-game-over-test", real_time)



    #actr.run(duration / 1000, real_time)

    #start_time = time.time()

    #while running and (time.time() - start_time) < duration / 1000:
    #    actr.run(0.05, True)  # 50 ms ACT-R in Echtzeit
    #    actr.process_events()

    # update (and print) visicon
    #actr.process_events()
    #actr.print_visicon()

    #start_time = time.time()

    #while running and (time.time() - start_time) < duration / 1000:
    #    actr.process_events()

    # Letzter Trial kann mit gesetztem Zielwert enden (die Schleife raeumt
    # ihn erst zu Beginn des NAECHSTEN Trials weg) - hier explizit abbauen,
    # analog zur B3-Regel fuer add_command/monitor_command: was start()
    # anlegt, muss start() auch wieder abbauen, sonst ist der naechste Lauf
    # nicht sauber (siehe auch die defensive Ruecksetzung in redraw()).
    if pupil_feature_id is not None:
        actr.delete_visicon_features(pupil_feature_id)
        pupil_feature_id = None

    actr.clear_exp_window(expWindow)
    actr.call_command("close-exp-window", expWindow)

    # Wanduhr-Protokoll: letzte (bzw. per ESC abgebrochene) Zeile schreiben,
    # Monitor vor dem Kommando abmelden (B3-Regel).
    if display_timing is not None:
        actr.remove_command_monitor("output-speech", "perception-speech")
        actr.remove_command("perception-speech")
        display_timing.close()
        display_timing = None

    # Monitor VOR dem Kommando abmelden, gleiche Regel wie bei
    # perception-attention weiter unten.
    actr.remove_command_monitor("output-key", "perception-key-handler")
    actr.remove_command("perception-key-handler")

    # Monitor VOR dem Kommando abmelden, sonst bleibt eine Referenz auf ein
    # entferntes Kommando stehen.
    actr.remove_command_monitor("update-attended-loc", "perception-attention")
    actr.remove_command("perception-attention")

    actr.reset()


def run():
    return start()