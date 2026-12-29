"""
Konvertiert die Stimulus-PNGs aus img/stimuli/ in skalierte GIFs und legt sie
in ACT-R/environment/gui/AGI-images/ ab.

Hintergrund: Die ACT-R AGI kann Bilder nur aus dem AGI-images-Verzeichnis der
Environment laden (siehe environment/gui/dialogs/999-image-item.tcl), und der
dortige Tcl-Handler SKALIERT NICHT - er beschneidet das Bild auf die
angegebene Breite/Hoehe. Die Quelldateien (ca. 1024 px) muessen deshalb vorab
exakt auf die Anzeigegroesse gebracht werden.

Aufruf (aus ACT-R/perception/):

    python prepare_images.py                 # nach TILE_SIZE (40 px) konvertieren
    python prepare_images.py --size 70       # andere Kachelgroesse
    python prepare_images.py --dry-run       # nur anzeigen, nichts schreiben
    python prepare_images.py --clean         # erzeugte GIFs wieder entfernen

Benoetigt Pillow (siehe requirements.txt). Pillow wird erst in convert()
importiert, damit perception.py die Scan-Funktionen ohne Pillow nutzen kann.

Die Namensregeln in diesem Modul sind die einzige Quelle der Wahrheit -
perception.py importiert sie, damit Konverter und Task nie auseinanderlaufen.
"""

import argparse
import os
import sys

# =========================
# Pfade
# =========================

# .../Spiegel_min/ACT-R/perception/prepare_images.py -> Projektwurzel
PERCEPTION_DIR = os.path.dirname(os.path.abspath(__file__))
ACTR_DIR = os.path.dirname(PERCEPTION_DIR)
PROJECT_DIR = os.path.dirname(ACTR_DIR)

STIMULI_DIR = os.path.join(PROJECT_DIR, "img", "stimuli")
AGI_IMAGES_DIR = os.path.join(ACTR_DIR, "environment", "gui", "AGI-images")

# Praefix aller erzeugten Dateien. Haelt die eigenen Bilder im fremden
# AGI-images-Verzeichnis erkennbar und macht --clean gefahrlos.
GIF_PREFIX = "stim-"

# Muss mit TILE_SIZE in perception.py uebereinstimmen.
DEFAULT_SIZE = 40

# Kategorienummer aus dem Dateinamen -> Ordnername
CATEGORY_NUMBERS = {
    1: "Lebensmittel",
    2: "Tiere",
    3: "Haushaltsgegenstaende",
    4: "Kleidungsstuecke",
}

# Objekte je Kategorie (3 Gruppen a 4 Objekte)
OBJECTS_PER_GROUP = 4
OBJECTS_PER_CATEGORY = 12

# Leerfeld - in allen vier Kategorieordnern byte-identisch, wird einmal abgelegt.
BLANK_STEM = "9.white"


# =========================
# Namensregeln
# =========================

def parse_stimulus_filename(filename):
    """
    '2.1.3.Elephant.png' -> (Kategorienummer, Gruppe, Index, Name, Objektindex)

    Objektindex ist die durchgehende Nummer 1..12 innerhalb der Kategorie,
    berechnet als (Gruppe - 1) * 4 + Index. Diese Nummerierung entspricht
    exakt der Reihenfolge der bisherigen ANIMALS-Listen in perception.py.

    Gibt None zurueck fuer alles, was kein Stimulus ist (z. B. 9.white.png).
    """
    stem, ext = os.path.splitext(filename)

    if ext.lower() != ".png":
        return None

    parts = stem.split(".")

    if len(parts) != 4:
        return None

    try:
        category, group, index = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None

    name = parts[3]
    object_index = (group - 1) * OBJECTS_PER_GROUP + index

    return category, group, index, name, object_index


def gif_name(png_filename):
    """'2.1.3.Elephant.png' -> 'stim-2.1.3.Elephant.gif'"""
    stem = os.path.splitext(png_filename)[0]
    return GIF_PREFIX + stem + ".gif"


BLANK_GIF = gif_name(BLANK_STEM + ".png")


# =========================
# Scan
# =========================

def scan_stimuli(stimuli_dir=STIMULI_DIR):
    """
    Liest img/stimuli/ und liefert:

        {Kategoriename: [(Name, GIF-Dateiname), ...]}   # 12 Eintraege, Index 1..12

    Die Listen sind nach Objektindex sortiert, d. h. Position 0 ist Objekt 1.
    Erhebt einen Fehler, wenn eine Kategorie nicht genau 12 luecklose Objekte hat -
    stille Luecken wuerden sonst zu falschen Objekten im Gitter fuehren.
    """
    if not os.path.isdir(stimuli_dir):
        raise FileNotFoundError("Stimulus-Verzeichnis nicht gefunden: %s" % stimuli_dir)

    categories = {}

    for category in sorted(os.listdir(stimuli_dir)):
        category_dir = os.path.join(stimuli_dir, category)

        if not os.path.isdir(category_dir):
            continue

        by_index = {}

        for filename in sorted(os.listdir(category_dir)):
            parsed = parse_stimulus_filename(filename)

            if parsed is None:
                continue

            _, _, _, name, object_index = parsed
            by_index[object_index] = (name, gif_name(filename))

        if not by_index:
            continue

        expected = list(range(1, OBJECTS_PER_CATEGORY + 1))
        missing = [i for i in expected if i not in by_index]

        if missing:
            raise ValueError(
                "Kategorie %s: Objektindizes fehlen: %s" % (category, missing)
            )

        categories[category] = [by_index[i] for i in expected]

    return categories


def source_files(stimuli_dir=STIMULI_DIR):
    """Liefert [(PNG-Pfad, GIF-Dateiname), ...] inklusive des Leerfelds."""
    files = []
    seen = set()

    for category in sorted(os.listdir(stimuli_dir)):
        category_dir = os.path.join(stimuli_dir, category)

        if not os.path.isdir(category_dir):
            continue

        for filename in sorted(os.listdir(category_dir)):
            if not filename.lower().endswith(".png"):
                continue

            target = gif_name(filename)

            # 9.white.png liegt in jeder Kategorie und ist ueberall identisch
            if target in seen:
                continue

            seen.add(target)
            files.append((os.path.join(category_dir, filename), target))

    return files


# =========================
# Konvertierung
# =========================

def convert(size=DEFAULT_SIZE, dry_run=False, stimuli_dir=STIMULI_DIR,
            target_dir=AGI_IMAGES_DIR):
    """
    Skaliert alle PNGs seitenverhaeltnistreu auf size x size (weiss aufgefuellt)
    und speichert sie als GIF im Zielverzeichnis.
    """
    from PIL import Image  # bewusst lokal: perception.py braucht kein Pillow

    files = source_files(stimuli_dir)

    if not dry_run:
        os.makedirs(target_dir, exist_ok=True)

    for png_path, target in files:
        if dry_run:
            print("  [dry-run] %s -> %s" % (os.path.basename(png_path), target))
            continue

        with Image.open(png_path) as image:
            image = image.convert("RGB")
            image.thumbnail((size, size), Image.LANCZOS)

            canvas = Image.new("RGB", (size, size), (255, 255, 255))
            canvas.paste(
                image,
                ((size - image.width) // 2, (size - image.height) // 2),
            )

            canvas.convert("P", palette=Image.ADAPTIVE, colors=256).save(
                os.path.join(target_dir, target)
            )

    return len(files)


def clean(target_dir=AGI_IMAGES_DIR, dry_run=False):
    """Entfernt alle von diesem Skript erzeugten GIFs wieder."""
    if not os.path.isdir(target_dir):
        return 0

    removed = 0

    for filename in sorted(os.listdir(target_dir)):
        if filename.startswith(GIF_PREFIX) and filename.lower().endswith(".gif"):
            if dry_run:
                print("  [dry-run] loeschen: %s" % filename)
            else:
                os.remove(os.path.join(target_dir, filename))
            removed += 1

    return removed


# =========================
# CLI
# =========================

def main():
    parser = argparse.ArgumentParser(
        description="Stimulus-PNGs in skalierte GIFs fuer die ACT-R AGI umwandeln."
    )
    parser.add_argument(
        "--size", type=int, default=DEFAULT_SIZE,
        help="Kantenlaenge in Pixeln, muss TILE_SIZE in perception.py "
             "entsprechen (Default: %d)" % DEFAULT_SIZE,
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="nur anzeigen, was passieren wuerde",
    )
    parser.add_argument(
        "--clean", action="store_true",
        help="erzeugte GIFs entfernen statt konvertieren",
    )
    args = parser.parse_args()

    print("Quelle: %s" % STIMULI_DIR)
    print("Ziel  : %s" % AGI_IMAGES_DIR)
    print()

    if args.clean:
        removed = clean(dry_run=args.dry_run)
        print("%d GIF(s) entfernt." % removed)
        return 0

    try:
        categories = scan_stimuli()
    except (FileNotFoundError, ValueError) as error:
        print("FEHLER: %s" % error, file=sys.stderr)
        return 1

    for category, objects in sorted(categories.items()):
        print("  %-24s %2d Objekte: %s" % (
            category, len(objects), ", ".join(name for name, _ in objects)
        ))

    print()
    count = convert(size=args.size, dry_run=args.dry_run)
    print()
    print("%d Datei(en) auf %dx%d px konvertiert%s." % (
        count, args.size, args.size, " (dry-run)" if args.dry_run else ""
    ))
    print("Leerfeld: %s" % BLANK_GIF)

    return 0


if __name__ == "__main__":
    sys.exit(main())
