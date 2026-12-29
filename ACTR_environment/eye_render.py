"""
Rendert die vorgerenderten Augen-GIFs fuer perception.py (Option C).

Statt das Auge zur Laufzeit aus Rechtecken zusammenzusetzen, wird fuer jede
Gitterzelle ein fertiges Bild erzeugt. draw_eye() waehlt dann nur noch die
passende Datei. Vorteile:

  * beliebig gute Optik (Mandelform, Iris, Lichtreflex) - die AGI kann von
    sich aus weder gefuellte Kreise noch Antialiasing
  * genau EIN Visicon-Feature statt zwei, und die Blickgeometrie steckt im
    Bild statt in Laufzeitarithmetik
  * kein Linien-Feature-Problem wie bei draw_circle (40 Linien = 40 Features)

Erzeugt wird ein Bild je Gitterzelle (ROWS x COLUMNS) plus eines fuer den
neutralen Blick - also 41 Dateien, ca. 40 KB. Damit ist jede Blickrichtung
abgedeckt, ohne die Liste der belegten Felder hier zu duplizieren.

Aufruf (aus ACT-R/perception/):

    python eye_render.py
    python eye_render.py --size 60          # groesseres Auge
    python eye_render.py --clean

Benoetigt Pillow (siehe requirements.txt).

WICHTIG: Die Geometriekonstanten unten muessen mit perception.py
uebereinstimmen. Sie werden zusammen mit den erzeugten Dateien in
eye-manifest.json abgelegt; perception.py prueft beim Import dagegen und
bricht mit einer klaren Meldung ab, wenn beides auseinanderlaeuft.
"""

import argparse
import json
import math
import os
import sys

import prepare_images

AGI_IMAGES_DIR = prepare_images.AGI_IMAGES_DIR
MANIFEST_PATH = os.path.join(AGI_IMAGES_DIR, "eye-manifest.json")

GIF_PREFIX = "eye-"

# =========================
# Geometrie - Spiegel von perception.py
# =========================

COLUMNS = 8
ROWS = 5

TILE_SIZE = 40
SPACING_X = 55
SPACING_Y = 15
MARGIN_X = 120
MARGIN_Y = 80
INNER_PADDING_X = 20
INNER_PADDING_Y = 20

EYE_SIZE = TILE_SIZE
PUPIL_SIZE = 7
PUPIL_TRAVEL = (EYE_SIZE - PUPIL_SIZE) / 2 * 0.8
EYE_VIEW_DISTANCE = 400.0

# Name, unter dem das Auge im Visicon erscheint. Das Modell schliesst genau
# diesen Wert aus (- value "eye" in model-dummy.lisp), damit das Auge nicht
# als Stimulus gefunden wird.
EYE_VISICON_NAME = "eye"


# =========================
# Aussehen
# =========================

SUPERSAMPLE = 8

COLOR_SCLERA = (253, 253, 250)
COLOR_IRIS = (74, 123, 167)
COLOR_IRIS_RIM = (44, 78, 110)
COLOR_PUPIL = (16, 16, 16)
COLOR_OUTLINE = (42, 42, 42)
COLOR_HIGHLIGHT = (255, 255, 255)

# alle relativ zur Kantenlaenge des Bildes
HALF_WIDTH = 0.45
LID_UPPER = 0.36
LID_LOWER = 0.33
IRIS_RADIUS = 0.145
PUPIL_RADIUS = 0.070
HIGHLIGHT_RADIUS = 0.038
OUTLINE_WIDTH = 0.030

# Sicherheitsabstand der Iris zur Lidkante, relativ zur Kantenlaenge.
IRIS_MARGIN = 0.02


# =========================
# Blickgeometrie (identisch zu perception.pupil_offset)
# =========================

def compute_grid_width():
    return COLUMNS * (TILE_SIZE + SPACING_X) - SPACING_X


def compute_grid_height():
    return ROWS * (TILE_SIZE + SPACING_Y) - SPACING_Y


def cell_center(row_gaze, col_gaze):
    x = MARGIN_X + INNER_PADDING_X + (col_gaze - 1) * (TILE_SIZE + SPACING_X) + TILE_SIZE/2
    y = MARGIN_Y + INNER_PADDING_Y + (row_gaze - 1) * (TILE_SIZE + SPACING_Y) + TILE_SIZE/2
    return x, y


def eye_center():
    width = compute_grid_width() + 2 * INNER_PADDING_X
    height = compute_grid_height() + 2 * INNER_PADDING_Y
    return MARGIN_X + width/2, MARGIN_Y + height/2


def max_gaze_sine():
    x_eye_center, y_eye_center = eye_center()
    largest = 0.0
    for row in range(1, ROWS + 1):
        for col in range(1, COLUMNS + 1):
            x_target, y_target = cell_center(row, col)
            distance = math.hypot(x_target - x_eye_center, y_target - y_eye_center)
            largest = max(largest, distance / math.hypot(distance, EYE_VIEW_DISTANCE))
    return largest


MAX_GAZE_SINE = max_gaze_sine()


def gaze_vector(row_gaze, col_gaze):
    """
    Blickrichtung als Einheitsvektor plus normierter Betrag in [0, 1].

    Identisch zu perception.pupil_offset(), nur ohne die letzte Multiplikation
    mit der Auslenkungsgrenze - die faellt hier anders aus als beim
    Rechteck-Auge (siehe iris_offset).
    """
    x_eye_center, y_eye_center = eye_center()
    x_target, y_target = cell_center(row_gaze, col_gaze)

    dx = x_target - x_eye_center
    dy = y_target - y_eye_center
    distance = math.hypot(dx, dy)

    if distance == 0:
        return 0.0, 0.0, 0.0

    sine = distance / math.hypot(distance, EYE_VIEW_DISTANCE)

    return dx / distance, dy / distance, sine / MAX_GAZE_SINE


def iris_offset(row_gaze, col_gaze, size=EYE_SIZE):
    """
    Verschiebung der Irismitte in Anzeigepixeln.

    Anders als beim Rechteck-Auge ist die Grenze hier nicht kreisfoermig,
    sondern elliptisch: die Iris darf horizontal viel weiter wandern als
    vertikal, weil die Lider sie oben und unten frueher verdecken. Genau so
    verhaelt sich ein echtes Auge auch.

    Wichtig: begrenzt wird der BETRAG entlang der Blickrichtung, nicht x und y
    getrennt. Der Vektor bleibt dadurch exakt parallel zur Blickrichtung - die
    getrennte Skalierung war ja der urspruengliche Fehler.
    """
    ux, uy, magnitude = gaze_vector(row_gaze, col_gaze)

    if magnitude == 0:
        return 0.0, 0.0

    # Halbachsen des erlaubten Bereichs: Lidgrenze minus Irisradius minus Rand
    a = size * (HALF_WIDTH - IRIS_RADIUS - IRIS_MARGIN)
    b = size * (min(LID_UPPER, LID_LOWER) - IRIS_RADIUS - IRIS_MARGIN)

    # groesster Betrag in Richtung (ux, uy), der in dieser Ellipse bleibt
    limit = 1.0 / math.hypot(ux / a, uy / b)

    return ux * magnitude * limit, uy * magnitude * limit


# =========================
# Dateinamen
# =========================

def neutral_gaze():
    """Neutrale Blickrichtung - geradeaus, Pupille zentriert."""
    return (ROWS + 1) / 2, (COLUMNS + 1) / 2


def eye_gif_name(row_gaze=None, col_gaze=None):
    """eye_gif_name() -> neutral, eye_gif_name(2, 5) -> Zelle Zeile 2 Spalte 5."""
    if row_gaze is None or col_gaze is None:
        return GIF_PREFIX + "neutral.gif"
    return "%sr%d-c%d.gif" % (GIF_PREFIX, int(row_gaze), int(col_gaze))


# =========================
# Zeichnen
# =========================

def almond_points(size, half_width, lid_upper, lid_lower, steps=180):
    """Mandelfoermige Augenkontur als Polygonzug."""
    cx = cy = size / 2
    a = size * half_width
    b_up = size * lid_upper
    b_dn = size * lid_lower

    upper = []
    lower = []

    for i in range(steps + 1):
        t = -1.0 + 2.0 * i / steps
        x = cx + a * t
        k = math.sqrt(max(0.0, 1.0 - t * t))
        upper.append((x, cy - b_up * k))
        lower.append((x, cy + b_dn * k))

    return upper + list(reversed(lower))


def render_eye(offset_x, offset_y, size=EYE_SIZE):
    """
    Rendert ein Auge als RGBA-Bild der Kantenlaenge size.
    offset_x/offset_y ist die Pupillenverschiebung in Anzeigepixeln.
    """
    from PIL import Image, ImageDraw

    s = size * SUPERSAMPLE
    scale = SUPERSAMPLE

    outline_w = max(1, int(round(s * OUTLINE_WIDTH)))
    shape = almond_points(s, HALF_WIDTH, LID_UPPER, LID_LOWER)

    # Maske bestimmt die Silhouette (inkl. Kontur, damit sie nicht abgeschnitten wird)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).polygon(shape, fill=255, outline=255, width=outline_w)

    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Sklera
    draw.polygon(shape, fill=COLOR_SCLERA + (255,))

    # Iris, Pupille und Lichtreflex - wandern mit dem Blick. Was ueber die
    # Lidkante hinausragt, schneidet die Maske spaeter weg (wie beim echten Auge).
    cx = s / 2 + offset_x * scale
    cy = s / 2 + offset_y * scale

    def circle(radius, color):
        r = s * radius
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color + (255,))

    circle(IRIS_RADIUS, COLOR_IRIS_RIM)
    circle(IRIS_RADIUS * 0.86, COLOR_IRIS)
    circle(PUPIL_RADIUS, COLOR_PUPIL)

    hr = s * HIGHLIGHT_RADIUS
    hx = cx - s * 0.05
    hy = cy - s * 0.06
    draw.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=COLOR_HIGHLIGHT + (255,))

    # Kontur zuletzt, damit sie ueber der Iris liegt
    draw.line(shape + [shape[0]], fill=COLOR_OUTLINE + (255,), width=outline_w, joint="curve")

    layer.putalpha(mask)

    return layer.resize((size, size), Image.LANCZOS)


def save_gif(image, path):
    """RGBA -> GIF mit 1-Bit-Transparenz."""
    from PIL import Image

    alpha = image.getchannel("A")
    palette = image.convert("RGB").convert("P", palette=Image.ADAPTIVE, colors=255)
    transparent = alpha.point(lambda a: 255 if a <= 128 else 0)
    palette.paste(255, transparent)
    palette.save(path, transparency=255, optimize=True)


# =========================
# Erzeugen
# =========================

def build(size=EYE_SIZE, dry_run=False, target_dir=AGI_IMAGES_DIR):
    if not dry_run:
        os.makedirs(target_dir, exist_ok=True)

    entries = {}

    targets = [(None, None)] + [
        (row, col)
        for row in range(1, ROWS + 1)
        for col in range(1, COLUMNS + 1)
    ]

    for row, col in targets:
        if row is None:
            gaze_row, gaze_col = neutral_gaze()
        else:
            gaze_row, gaze_col = row, col

        offset_x, offset_y = iris_offset(gaze_row, gaze_col, size)
        filename = eye_gif_name(row, col)

        entries[filename] = {
            "row": row,
            "col": col,
            "offset_x": round(offset_x, 4),
            "offset_y": round(offset_y, 4),
        }

        if dry_run:
            print("  [dry-run] %-18s Offset (%6.2f, %6.2f)" % (filename, offset_x, offset_y))
            continue

        save_gif(render_eye(offset_x, offset_y, size), os.path.join(target_dir, filename))

    manifest = {
        "eye_visicon_name": EYE_VISICON_NAME,
        "geometry": geometry_signature(size),
        "neutral": eye_gif_name(),
        "files": entries,
    }

    if not dry_run:
        with open(MANIFEST_PATH, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2, ensure_ascii=False)

    return len(targets)


def geometry_signature(size=EYE_SIZE):
    """
    Die Werte, bei deren Aenderung die Bilder neu erzeugt werden muessen.
    perception.py vergleicht seine eigenen Konstanten hiermit.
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
        "EYE_SIZE": size,
        "EYE_VIEW_DISTANCE": EYE_VIEW_DISTANCE,
    }


def load_manifest():
    """Liest eye-manifest.json oder gibt None zurueck, wenn es fehlt."""
    if not os.path.isfile(MANIFEST_PATH):
        return None

    with open(MANIFEST_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def clean(target_dir=AGI_IMAGES_DIR, dry_run=False):
    removed = 0

    for filename in sorted(os.listdir(target_dir)) if os.path.isdir(target_dir) else []:
        if filename.startswith(GIF_PREFIX) and filename.lower().endswith(".gif"):
            if dry_run:
                print("  [dry-run] loeschen: %s" % filename)
            else:
                os.remove(os.path.join(target_dir, filename))
            removed += 1

    if os.path.isfile(MANIFEST_PATH) and not dry_run:
        os.remove(MANIFEST_PATH)

    return removed


# =========================
# CLI
# =========================

def main():
    parser = argparse.ArgumentParser(
        description="Vorgerenderte Augen-GIFs fuer die ACT-R AGI erzeugen."
    )
    parser.add_argument("--size", type=int, default=EYE_SIZE,
                        help="Kantenlaenge in Pixeln, muss EYE_SIZE in "
                             "perception.py entsprechen (Default: %d)" % EYE_SIZE)
    parser.add_argument("--dry-run", action="store_true",
                        help="nur anzeigen, was passieren wuerde")
    parser.add_argument("--clean", action="store_true",
                        help="erzeugte GIFs und Manifest entfernen")
    args = parser.parse_args()

    print("Ziel: %s" % AGI_IMAGES_DIR)
    print()

    if args.clean:
        print("%d Datei(en) entfernt." % clean(dry_run=args.dry_run))
        return 0

    count = build(size=args.size, dry_run=args.dry_run)

    print()
    print("%d Augenbild(er) mit %dx%d px erzeugt%s."
          % (count, args.size, args.size, " (dry-run)" if args.dry_run else ""))
    print("Neutral: %s" % eye_gif_name())
    print("Manifest: %s" % MANIFEST_PATH)

    return 0


if __name__ == "__main__":
    sys.exit(main())
