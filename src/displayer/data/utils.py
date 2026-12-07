"""Outils partagés par les parseurs (fonctions pures, pas d'état).

* texte / nombres : clean_name, to_float, grab, find_line, value_after, value_before, yes_no
* enveloppes      : find_envelop
* affichage       : init_color_table, def_valeur, tab_samples_get_id
"""
import re
from typing import Optional

import numpy
from pandas import Series
from matplotlib.colors import TABLEAU_COLORS, hex2color

_NUMBER = r'[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?'    # regex d'un nombre décimal


# ----------------------------------------------------------------------------
# Texte et nombres
# ----------------------------------------------------------------------------
def clean_name(name, *, sanitize: bool = False) -> str:
    """Nom d'échantillon à partir d'un nom de fichier.

    Par défaut (comme les parseurs) : le nom est conservé tel quel, sans l'extension '.txt'.
    `sanitize=True` : ancien comportement, espaces -> '_' et suppression de ( ) [ ] '.
    """
    if sanitize:
        clean = str(name).replace(".txt", "")
        clean = clean.replace(" ", "_")
        for char in "()[]'":
            clean = clean.replace(char, "")
        return clean
    return str(name).strip().removesuffix(".txt")


def to_float(token, default: float = numpy.nan) -> float:
    """float(token), ou `default` si illisible (couvre '-1.#IND00')."""
    try:
        return float(token)
    except (TypeError, ValueError):
        return default


def grab(pattern, text: str, group: int = 1, default: float = numpy.nan) -> float:
    """Nombre capturé par la regex compilée `pattern` dans `text`, sinon `default`."""
    m = pattern.search(text)
    return to_float(m.group(group), default) if m else default


def find_line(lines: list, keyword: str, required: bool = True) -> Optional[int]:
    """Position de la première ligne contenant `keyword` (None si absente et non requise)."""
    for i, line in enumerate(lines):
        if keyword in line:
            return i
    if required:
        raise ValueError(f"Ligne '{keyword}' introuvable dans le fichier summary")
    return None


def value_after(line: str, label: str, default: Optional[float] = None) -> float:
    """Valeur numérique qui suit `label`, avec ou sans '=' ; ex. 'Thinning = 1' ou 'FTscale (Resampling)  0.000'."""
    m = re.search(rf'{re.escape(label)}\s*=?\s*({_NUMBER})', line)
    if m:
        return float(m.group(1))
    if default is not None:
        return default
    raise ValueError(f"'{label}' introuvable dans : {line.strip()!r}")


def value_before(line: str, label: str, default: Optional[float] = None) -> float:
    """Valeur numérique qui précède `label` ; ex. '5787.921000 seconds for burn'."""
    m = re.search(rf'({_NUMBER})\s+{re.escape(label)}', line)
    if m:
        return float(m.group(1))
    if default is not None:
        return default
    raise ValueError(f"'{label}' introuvable dans : {line.strip()!r}")


def yes_no(flag: bool) -> str:
    return 'yes' if flag else 'no'


# ----------------------------------------------------------------------------
# Enveloppes (utilisé par GridHistoryParser)
# ----------------------------------------------------------------------------
def find_envelop(column, value):
    """Intervalle (start, end) autour du maximum qui contient au moins `value` de la masse.

    * Élargissement simultané : à chaque pas, le segment gagne une case de chaque côté du
      maximum. Un côté arrêté par le bord de la colonne reste en place, l'autre continue.
    * Les zéros ne bloquent pas l'élargissement : une valeur isolée, au-delà d'un trou, est
      prise en compte dès que la masse cible l'exige.
    * Les bornes renvoyées sont les cases non nulles extrêmes du segment (jamais un zéro).
    * Si la masse totale est inférieure à `value`, on renvoie toute l'étendue non nulle.
    * `column` : Series, liste ou tableau ; les NaN sont traités comme 0.

    Retourne (start, end), positions entières inclusives.
    """
    v = numpy.nan_to_num(numpy.asarray(column, dtype=float), nan=0.0)
    n = len(v)
    peak = int(v.argmax())

    # masse du segment [peak - k, peak + k] (borné à la colonne), pour tous les k d'un coup
    cumulative = numpy.concatenate(([0.0], numpy.cumsum(v)))
    k = numpy.arange(n)
    lo = numpy.maximum(peak - k, 0)
    hi = numpy.minimum(peak + k, n - 1)
    mass = cumulative[hi + 1] - cumulative[lo]

    reached = mass >= value
    step = int(reached.argmax()) if reached.any() else n - 1      # plus petit k atteignant la cible

    # on ramène les bornes aux cases non nulles du segment
    segment = numpy.flatnonzero(v[lo[step]:hi[step] + 1] > 0) + lo[step]
    if len(segment) == 0:
        return peak, peak
    return int(segment[0]), int(segment[-1])


# ----------------------------------------------------------------------------
# Affichage / couleurs (inchangés)
# ----------------------------------------------------------------------------
def def_valeur(valeur, prefixe='', remplacement='', sufixe=''):  # change valeur to display for exploration parameters
    if 'nan' in valeur:
        text = remplacement
    elif '-' in valeur:
        text = remplacement
    elif float(valeur) == 0:
        text = remplacement
    else:
        valeur = float(valeur)
        if "%" in sufixe:
            valeur = valeur * 100
        text = prefixe + str(round(valeur)) + sufixe

    return text


def init_color_table():
    # load an initial color liste for sample
    tab_color = []
    for i in range(50):  # 50 = nb of max files for QTQt
        for item, value in TABLEAU_COLORS.items():
            tab_color.append(hex2color(value))

    return tab_color


def tab_samples_get_id(tab_samples, id_target):
    for cle, sous_dict in tab_samples.items():
        if sous_dict['id'] == id_target:
            return cle

    return ''
