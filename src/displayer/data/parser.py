"""Parseurs QTQt : un parseur = une classe autonome (pas de classe mère).

Parseurs : SampleParser, InversionInfoParser (summary) | HeAgeParser, FTAgeParser, FTLengthParser,
TtPredParser, TtHistoryParser, GridHistoryParser, ConstrainParser, ResampleParser,
GRChainParser, PTChainParser (chaînes parallèles).
Les fonctions partagées (clean_name, to_float, grab, find_envelop...) sont dans utils.py.

Schéma commun à chaque parseur
------------------------------
    parser = XxxParser(data=df)        # ou XxxParser() puis parser.process_file(df)
    ds = parser.to_xarray()            # xarray.Dataset, ou None s'il n'y a rien
    df = parser.to_pandas()            # seulement pour les parseurs « tabulaires »

* machine à états  : feed(text, idx) met à jour l'état ou produit un record
* records          : une dataclass(slots=True) par parseur (valeurs typées)
* constantes       : FILTER_PATTERN, regex... en attributs de classe
* sortie           : Dataset dense, NaN pour les valeurs absentes

Conventions de dimensions communes
----------------------------------
    model        : "max_like" | "max_post" | "expected" (+ "max_mode", "env_sup", "env_inf" pour t(T))
    echantillon  : nom de l'échantillon (fichier de données)
    crystal_nb   : numéro d'ordre du cristal dans l'échantillon (He)
    sample_id    : numéro « Sample ID » du fichier de sortie (t(T), grille, resample)
    chain        : numéro de la chaîne parallèle (0 = chaîne écrite dans le summary)
    step         : numéro d'itération QTQt, burn-in compris (PT chain)
    run          : rang du run dans un fichier de chaînes (QTQt les empile tant qu'il reste ouvert)
"""
import re
import warnings
from collections import Counter
from dataclasses import dataclass, asdict, field

import numpy
import pandas
from pandas import to_numeric

from . import utils
from .utils import clean_name, to_float, grab


# =============================================================================
# OUTILS PARTAGÉS (fonctions, pas de classe mère)
# =============================================================================
MODEL_ORDER = ("max_like", "max_post", "expected")
_MODEL_MARKERS = (("Max Like", "max_like"), ("Max Post", "max_post"), ("EXPECTED", "expected"))


def _model_of(text):
    """'Max Like' / 'Max Post' / 'EXPECTED' en début de ligne -> nom du modèle, sinon None."""
    for marker, model in _MODEL_MARKERS:
        if text.startswith(marker):
            return model
    return None


def _text_lines(data):
    """Lignes de la 1re colonne (Series), sans les lignes vides.

    read_csv supprime les lignes vides ; plusieurs parseurs lisent à des décalages fixes (ex. « 4 lignes
    sous 'FT age' »). En les retirant ici, le résultat est le même quel que soit le mode de lecture du fichier
    (read_csv, ou readlines / splitlines qui gardent les lignes vides).
    """
    col = data.iloc[:, 0].astype(str)
    return col[col.str.strip() != ""].reset_index(drop=True)


def _scan(data, pattern):
    """Toutes les lignes (liste) + positions de celles qui matchent `pattern` (filtre vectorisé)."""
    col = _text_lines(data)
    mask = col.str.contains(pattern, na=False).to_numpy()
    return col.tolist(), numpy.flatnonzero(mask)


def _float_block(lines, ncols):
    """Bloc de lignes de texte -> tableau (n, ncols) de float (NaN si illisible / trop court)."""
    out = numpy.full((len(lines), ncols), numpy.nan)
    for i, line in enumerate(lines):
        for j, tok in enumerate(line.split()[:ncols]):
            out[i, j] = to_float(tok)
    return out


def _first_seen(values):
    """Valeurs uniques dans leur ordre d'apparition."""
    return list(dict.fromkeys(values))


def _model_order(models, full=MODEL_ORDER):
    present = set(models)
    return [m for m in full if m in present]


def _drop_duplicates(df, cols, what):
    """Deux entrées pour la même clé : on garde la première et on prévient."""
    dup = df.duplicated(cols, keep="first")
    if dup.any():
        warnings.warn(f"{what}: {int(dup.sum())} doublon(s) sur {list(cols)} ignoré(s)")
        df = df[~dup]
    return df


def _dense_dataset(df, dims, orders, var_dims=None):
    """DataFrame « à plat » -> Dataset dense.

    `dims`     : colonnes de `df` qui servent de dimensions
    `orders`   : {dim: liste ordonnée des valeurs}. Les autres colonnes (numériques) deviennent
                 des variables ; les combinaisons absentes valent NaN.
    `var_dims` : {colonne: sous-ensemble de dims} pour une variable qui ne dépend que de
                 certaines dimensions (ex. `step` ne dépend que de `iteration`). Sa valeur est
                 répétée sur les lignes du DataFrame : elle doit être identique d'une ligne à l'autre.
    """
    import xarray
    dims = tuple(dims)
    var_dims = var_dims or {}
    pos = {d: df[d].map({v: i for i, v in enumerate(orders[d])}).to_numpy() for d in dims}
    data_vars = {}
    for col in df.columns:
        if col in dims:
            continue
        vd = tuple(var_dims.get(col, dims))
        arr = numpy.full(tuple(len(orders[d]) for d in vd), numpy.nan)
        arr[tuple(pos[d] for d in vd)] = df[col].to_numpy(dtype=float)
        data_vars[col] = (vd, arr)
    return xarray.Dataset(data_vars, coords={d: list(orders[d]) for d in dims})


def _history_dataset(df):
    """Format commun des chemins explorés (TtHistoryParser, PTChainParser) : dims (iteration, point),
    step, chain, likelihood, posterior, nb_point par iteration ; time, temp, z par point."""
    per_iteration = ("iteration",)
    return _dense_dataset(
        df, ("iteration", "point"),
        {"iteration": list(range(int(df["iteration"].max()) + 1)),
         "point": list(range(int(df["point"].max()) + 1))},
        var_dims={name: per_iteration for name in ("step", "chain", "likelihood", "posterior", "nb_point")},
    )


# =============================================================================
# 0. SUMMARY : liste des échantillons + paramètres d'inversion
#    (pas de to_xarray : ce ne sont pas des tableaux)
# =============================================================================
@dataclass(slots=True)
class SampleRecord:
    index: int
    path: str
    name: str          # même nom que la coordonnée `echantillon` des autres parseurs


class SampleParser:
    """En-tête du fichier summary : nombre de fichiers, puis une ligne 'chemin : n : m' par fichier.

    process_file() ne fait que lire ; to_sample_list() enregistre les échantillons dans la
    SampleList (datatypes) comme le faisait get_samples().
    """

    SEPARATOR = " : "

    def __init__(self, *, data=None, summary_name="", color_list=None, samples_list=None):
        self.summary_name = summary_name
        self.color_list = color_list
        self.samples_list = samples_list
        self.records: list[SampleRecord] = []
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        nb_file = int(data.iloc[0, 0])
        paths = data.iloc[1: nb_file + 1, 0].astype(str).str.split(self.SEPARATOR).str[0]
        self.records = [
            SampleRecord(i, path, clean_name(path.replace("\\", "/").split("/")[-1]))
            for i, path in enumerate(paths)
        ]

    def to_pandas(self):
        if not self.records:
            return None
        return pandas.DataFrame([asdict(r) for r in self.records])

    def to_sample_list(self):
        """Retourne (color_list, samples_list), comme l'ancien get_samples()."""
        from . import datatypes
        if self.samples_list is None:
            self.samples_list = datatypes.SampleList(self.summary_name)
        else:
            self.samples_list.summary_name_ = self.summary_name      # évite les ID en double
        if self.color_list is None:
            self.color_list = utils.init_color_table()
        for r in self.records:
            self.samples_list.add_sample(r.path, r.index, self.color_list)
        return self.color_list, self.samples_list


class InversionInfoParser:
    """Paramètres d'inversion et taux d'acceptation, lus dans le fichier summary complet.

    Les clés sur les chaînes (voir chain_info) décrivent ici ce que montre le summary seul :
    plusieurs chaînes seulement s'il les contient toutes (sans tempering). RInversion les
    complète avec les fichiers _GRchain / _PTchain quand ils existent.
    """

    MOVE_NAMES = ("time", "temperature", "offset", "Birth", "Death", "FT", "He", "VR")
    MOVE_RE = re.compile(r"Move\s+(\d+)\s*:\s*Proposed\s+(\d+)\s+(\S+)\s+accepted\s+(\d+)\s+(\S+)")
    DEFAULT_REHEATING = "Max allowable dTdt = 10 No reheating = 0 Rate Tolerance = 0.0"   # lignes absentes des fichiers récents
    RESAMPLED = ("FT", "He", "VR")

    def __init__(self, *, data=None):
        self.info: dict = {}
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        lines = _text_lines(data).tolist()
        self.info = {}
        for section in (self._parse_monitoring, self._parse_reheating, self._parse_adaptive_timestep,
                        self._parse_acceptance, self._parse_timing, self._parse_chains):
            self.info.update(section(lines))
        self._apply_statistical_rules()

    # ---------- sections ----------
    def _parse_monitoring(self, lines):
        i = utils.find_line(lines, 'Monitoring')
        run, sig = lines[i + 1], lines[i + 2]
        return {
            'Thinning': int(utils.value_after(run, 'Thinning')),
            'Gaussian exploration': utils.yes_no(utils.value_after(run, 'Gaussian Proposal') != 0),
            'Keep complex history': utils.yes_no(utils.value_after(run, 'Reject Complex') == 0),
            'time gaussian': utils.value_after(sig, 'Sigtime'),
            'temperature gaussian': utils.value_after(sig, 'Sigtemp'),
            'offset gaussian': utils.value_after(sig, 'Sigoffset'),
            'FT resample': utils.value_after(sig, 'FTscale (Resampling)'),
            'He resample': utils.value_after(sig, 'MHescale (Resampling)'),
            'VR resample': utils.value_after(sig, 'VRscale (Resampling)'),
        }

    def _parse_reheating(self, lines):
        i = utils.find_line(lines, 'Max allowable dTdt', required=False)
        line = lines[i] if i is not None else self.DEFAULT_REHEATING
        return {
            'Max allowable dTdt': utils.value_after(line, 'Max allowable dTdt'),
            'allow reheating': utils.yes_no(utils.value_after(line, 'No reheating') == 0),
            'Rate tolerance': utils.value_after(line, 'Rate Tolerance'),
        }

    def _parse_adaptive_timestep(self, lines):
        i = utils.find_line(lines, 'AdaptiveTimestep', required=False)
        if i is None:
            return {'Adaptive time step': 'no',
                    'Temperature steps diffusion Ap': 0.0, 'Temperature steps diffusion Other': 0.0,
                    'Temperature steps radi dam Ap': 0.0, 'Temperature steps radi dam Other': 0.0}
        diff, radi = lines[i + 1], lines[i + 2]
        return {
            'Adaptive time step': utils.yes_no(utils.value_after(lines[i], 'AdaptiveTimestep') == 1),
            'Temperature steps diffusion Ap': utils.value_after(diff, 'apatite'),
            'Temperature steps diffusion Other': utils.value_after(diff, 'zircon/other'),
            'Temperature steps radi dam Ap': utils.value_after(radi, 'apatite'),
            # le libellé est tronqué ('zircon/') dans le fichier
            'Temperature steps radi dam Other': utils.value_after(radi, 'zircon/'),
        }

    def _parse_acceptance(self, lines):
        """Taux d'acceptation de chaque 'Move n'. Valeur illisible (-1.#IND00, nan) -> 0."""
        ratios = {}
        for line in lines:
            m = self.MOVE_RE.search(line)
            if m:
                n, ratio = int(m.group(1)), m.group(5)
                ratios[n] = 0.0 if '#' in ratio or 'nan' in ratio.lower() else float(ratio)
        missing = [n for n in range(1, len(self.MOVE_NAMES) + 1) if n not in ratios]
        if missing:
            raise ValueError(f"Moves introuvables : {missing}")
        return {f'Acceptance {name}': ratios[n] for n, name in enumerate(self.MOVE_NAMES, start=1)}

    def _parse_timing(self, lines):
        """Durée du burn-in et durée totale (secondes), ex. ' 5787.921000 seconds for burn'. NaN si absente."""
        out = {}
        for key, label in (('time burn', 'seconds for burn'), ('time total', 'seconds for total')):
            i = utils.find_line(lines, label, required=False)
            out[key] = utils.value_before(lines[i], label) if i is not None else numpy.nan
        return out

    def _parse_chains(self, lines):
        """Nombre de chaînes dans le bloc CHAIN : lignes par itération (1 si pas de bloc)."""
        marks = [i for i, line in enumerate(lines) if line.lstrip().startswith("CHAIN")]
        steps = [line.split(maxsplit=1)[0] for line in lines[marks[0] + 1: marks[1]]] if len(marks) > 1 else []
        return self.chain_info(max(Counter(steps).values(), default=1))

    @staticmethod
    def chain_info(n_chain, tempering=False, temperatures=None, swap_rate=None):
        """Clés du dictionnaire qui décrivent les chaînes."""
        return {
            'Parallel chains': utils.yes_no(n_chain > 1),
            'Number of chains': n_chain,
            'Parallel tempering': utils.yes_no(tempering),
            'Chain temperatures': [1.0] * n_chain if temperatures is None else temperatures,   # NaN = inconnue
            'Swap rate': swap_rate or {},                                    # {'0-1': taux...}
        }

    def _apply_statistical_rules(self):
        """Un paramètre de rééchantillonnage n'a de sens que si le move correspondant a été accepté."""
        info = self.info
        for key in self.RESAMPLED:
            if info[f'{key} resample'] == 0:
                info[f'Acceptance {key}'] = 0
            if info[f'Acceptance {key}'] == 0:
                info[f'{key} resample'] = 0
        if info['Acceptance offset'] == 0:
            info['offset gaussian'] = 0

    # ---------- sorties ----------
    def to_dict(self):
        return dict(self.info) if self.info else None

    def to_pandas(self):
        """DataFrame d'une seule ligne (une colonne par paramètre)."""
        if not self.info:
            return None
        return pandas.DataFrame([self.info])


# =============================================================================
# 1. He AGES
# =============================================================================
@dataclass(slots=True)
class HeRecord:
    echantillon: str
    model: str            # "max_like" | "max_post" | "expected"
    expect: int           # 1 ou 2 (utile seulement pour "expected")
    radius: float
    pred_age: float
    obs_age: float
    obs_age_error: float
    tc: float
    crystal_type: float   # indicateur 0/1 du fichier (pas un numéro de cristal)
    eu: float
    ft: float
    cor_pred_age: float
    u: float
    th: float
    sm: float


class HeAgeParser:
    """Machine à états : chaque ligne filtrée met à jour l'état ou produit un record."""

    FILTER_PATTERN = "Max Like|Max Post|EXPECTED|File Name|He =|HeR"

    # Champs d'une ligne HeR repérés par mot-clé (insensible à l'ordre, aux espaces dans
    # le nom et aux champs manquants -> NaN).
    _NUM = r"(\S+)"
    FIELD_RE = {
        "radius":        re.compile(r"^HeR = " + _NUM),
        "pred_age":      re.compile(r"Pred Age = " + _NUM),
        "obs_age":       re.compile(r"Obs Age = " + _NUM),
        "obs_age_error": re.compile(r"\bError = " + _NUM),
        "tc":            re.compile(r"HeClosureTime " + _NUM),
        "crystal_type":  re.compile(r"HeClosureTime \S+ " + _NUM),
        "eu":            re.compile(r"\beU = " + _NUM),
        "ft":            re.compile(r"\bFt = " + _NUM),
        "cor_pred_age":  re.compile(r"CorrAge = " + _NUM),
        "u":             re.compile(r"\bU = " + _NUM),
        "th":            re.compile(r"\bTh = " + _NUM),
        "sm":            re.compile(r"\bSm = " + _NUM),
    }

    def __init__(self, *, data=None):
        self.mem_type = ""
        self.mem_expected = 1
        self.expected_flag = False
        self.nom = ""
        self.skip_sample = False
        self.records: list[HeRecord] = []
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        lines, positions = _scan(data, self.FILTER_PATTERN)
        for i in positions:
            self.feed(lines[i])

    def feed(self, text: str):
        text = text.strip()
        model = _model_of(text)
        if model is not None:
            self.mem_type = model
            self.expected_flag = model == "expected"
            if self.expected_flag:
                self.mem_expected = 0
        elif text.startswith("File Name ="):
            self._on_filename(text)
        elif text.startswith("HeR ="):
            self._on_crystal(text)
        elif text.startswith("He ="):          # exclut 'NFT = ... NHe = 0'
            self._on_he_count(text)

    def _on_filename(self, text):
        if self.expected_flag:
            self.mem_expected = self.mem_expected % 2 + 1      # 1, 2, 1, 2...
        self.nom = clean_name(text.split("/")[-1])
        self.skip_sample = False

    def _on_he_count(self, text):
        try:
            val = int(text.split()[2])
        except (IndexError, ValueError):
            return
        if val == 0:                 # échantillon sans cristal : ignoré
            self.skip_sample = True

    def _on_crystal(self, text):
        if self.skip_sample:
            return
        self.records.append(HeRecord(
            echantillon=self.nom,
            model=self.mem_type,
            expect=self.mem_expected,
            **{name: grab(rx, text) for name, rx in self.FIELD_RE.items()},
        ))

    def to_pandas(self, keep_expected: int = 1):
        if not self.records:
            return None
        df = pandas.DataFrame([asdict(r) for r in self.records])
        # EXPECTED : on ne garde que le n°1 (comme avant)
        df = df[(df["model"] != "expected") | (df["expect"] == keep_expected)]
        if df.empty:
            return None
        df = df.drop(columns="expect")
        # numéro de cristal = ordre d'apparition dans l'échantillon
        df["crystal_nb"] = df.groupby(["model", "echantillon"], sort=False).cumcount()
        df["pred_age_error"] = df.obs_age_error / df.obs_age * df.pred_age
        return df

    def to_xarray(self, keep_expected: int = 1):
        df = self.to_pandas(keep_expected)
        if df is None:
            return None
        return _dense_dataset(
            df, ("model", "echantillon", "crystal_nb"),
            {"model": _model_order(df["model"]),
             "echantillon": _first_seen(df["echantillon"]),
             "crystal_nb": list(range(int(df["crystal_nb"].max()) + 1))},
        )


# =============================================================================
# 2. FT AGES
# =============================================================================
@dataclass(slots=True)
class FTAgeRecord:
    echantillon: str
    model: str
    expect: int
    pred_age: float
    obs_age: float
    obs_age_error: float
    pred_mtl: float
    obs_mtl: float
    pred_sd: float
    obs_sd: float
    pred_kin: float
    obs_kin: float
    obs_kin_error: float


class FTAgeParser:
    """Machine à états. La cinétique (pred/obs kin) est lue 4 lignes sous la ligne 'FT age'."""

    FILTER_PATTERN = "Max Like|Max Post|EXPECTED|File Name|FT age"
    RE_AGES = re.compile(r"FT age = (\S+) (\S+)")          # Pred FT age / Pred AFT age
    RE_MTL = re.compile(r"MTL = (\S+) (\S+)")
    RE_SD = re.compile(r"SD = (\S+) (\S+)")
    RE_ERROR = re.compile(r"\bError (\S+)")
    KIN_LINE_OFFSET = 4          # la ligne cinétique est 4 lignes sous 'FT age ='
    KIN_COLS = (11, 12, 13)      # pred_kin, obs_kin, obs_kin_error dans cette ligne

    def __init__(self, *, data=None):
        self.mem_type = ""
        self.mem_expected = 1
        self.expected_flag = False
        self.nom = ""
        self.lines: list[str] = []
        self.records: list[FTAgeRecord] = []
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        self.lines, positions = _scan(data, self.FILTER_PATTERN)
        for i in positions:
            self.feed(self.lines[i], i)

    def feed(self, text: str, idx: int):
        text = text.strip()
        model = _model_of(text)
        if model is not None:
            self.mem_type = model
            self.expected_flag = model == "expected"
            if self.expected_flag:
                self.mem_expected = 0
        elif text.startswith("File Name ="):
            if self.expected_flag:
                self.mem_expected = self.mem_expected % 2 + 1
            self.nom = clean_name(text.split("/")[-1])
        elif "FT age =" in text:
            self._on_ages(text, idx)

    def _on_ages(self, text, idx):
        m = self.RE_AGES.search(text)
        if m is None:
            return
        pred_age = to_float(m.group(1))
        if numpy.isnan(pred_age) or pred_age == -1:        # pas de données FT pour cet échantillon
            return

        kin_idx = idx + self.KIN_LINE_OFFSET
        kin = self.lines[kin_idx].split() if kin_idx < len(self.lines) else []
        pred_kin, obs_kin, obs_kin_error = (
            to_float(kin[c]) if c < len(kin) else numpy.nan for c in self.KIN_COLS
        )
        self.records.append(FTAgeRecord(
            echantillon=self.nom, model=self.mem_type, expect=self.mem_expected,
            pred_age=pred_age,
            obs_age=to_float(m.group(2)),
            obs_age_error=grab(self.RE_ERROR, text, default=0.0),   # '-1.#IND00' -> 0 (comme avant)
            pred_mtl=grab(self.RE_MTL, text, 1), obs_mtl=grab(self.RE_MTL, text, 2),
            pred_sd=grab(self.RE_SD, text, 1), obs_sd=grab(self.RE_SD, text, 2),
            pred_kin=pred_kin, obs_kin=obs_kin, obs_kin_error=obs_kin_error,
        ))

    def to_pandas(self, keep_expected: int = 1):
        if not self.records:
            return None
        df = pandas.DataFrame([asdict(r) for r in self.records])
        df = df[(df["model"] != "expected") | (df["expect"] == keep_expected)]
        if df.empty:
            return None
        df = df.drop(columns="expect")
        df = _drop_duplicates(df, ["model", "echantillon"], "FTAgeParser")
        df["pred_age_error"] = df.obs_age_error / df.obs_age * df.pred_age
        df["pred_kin_error"] = df.obs_kin_error / df.obs_kin * df.pred_kin
        return df

    def to_xarray(self, keep_expected: int = 1):
        df = self.to_pandas(keep_expected)
        if df is None:
            return None
        return _dense_dataset(
            df, ("model", "echantillon"),
            {"model": _model_order(df["model"]), "echantillon": _first_seen(df["echantillon"])},
        )


# =============================================================================
# 3. FT LENGTH
# =============================================================================
@dataclass(slots=True)
class FTLengthRecord:
    echantillon: str
    model: str
    expect: int
    curve: numpy.ndarray                 # courbe prédite (N_LENGTH points)
    obs_bar: numpy.ndarray | None        # histogramme observé (max_like seulement)


class FTLengthParser:
    """Machine à états. Le marqueur de bloc dépend du format du fichier (avec ou sans 'Lc0')."""

    N_LENGTH = 200          # points de la courbe (0 -> 20 µm, pas de 0.1)
    STEP = 0.1
    OBS_SLICE = (-20, -2)   # lignes de l'histogramme observé, relatives au marqueur
    MARKER_LC0 = ("Lc0 ", 0)                                  # (marqueur, décalage)
    MARKER_OLD = ("1 0.100000 0.000000 0.000000 0.000000", 1)

    def __init__(self, *, data=None):
        self.mem_type = ""
        self.mem_expected = 1
        self.expected_flag = False
        self.nom = ""
        self.marker, self.shift = self.MARKER_LC0
        self.lines: list[str] = []
        self.records: list[FTLengthRecord] = []
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        has_lc0 = _text_lines(data).str.contains("Lc0", na=False).any()
        self.marker, self.shift = self.MARKER_LC0 if has_lc0 else self.MARKER_OLD
        pattern = f"Max Like|Max Post|EXPECTED|File Name|{re.escape(self.marker)}"
        self.lines, positions = _scan(data, pattern)
        for i in positions:
            self.feed(self.lines[i], i)

    def feed(self, text: str, idx: int):
        text = text.strip()
        model = _model_of(text)
        if model is not None:
            self.mem_type = model
            self.expected_flag = model == "expected"
            if self.expected_flag:
                self.mem_expected = 0
        elif text.startswith("File Name ="):
            if self.expected_flag:
                self.mem_expected = self.mem_expected % 2 + 1
            self.nom = clean_name(text.split("/")[-1])
        elif self.marker in text:
            self._on_block(idx)

    def _on_block(self, a):
        start = a + 1 - self.shift
        pred = _float_block(self.lines[start:start + self.N_LENGTH], 3)[:, 2]   # colonne 'curve'
        curve = numpy.full(self.N_LENGTH, numpy.nan)
        curve[:len(pred)] = pred

        obs_bar = None
        if self.mem_type == "max_like":
            lo, hi = self.OBS_SLICE
            bars = _float_block(self.lines[a + lo:a + hi], 3)[:, 2]
            obs_bar = numpy.full(self.N_LENGTH, numpy.nan)
            # même placement qu'avant : une barre tous les 10 points (1 µm), à partir de 1 µm
            for k, v in enumerate(bars, start=1):
                if 10 * k < self.N_LENGTH:
                    obs_bar[10 * k] = v

        self.records.append(FTLengthRecord(self.nom, self.mem_type, self.mem_expected, curve, obs_bar))

    def to_pandas(self, keep_expected: int = 1):
        """Format « à plat » : une ligne par (model, echantillon, length)."""
        recs = [r for r in self.records if r.model != "expected" or r.expect == keep_expected]
        if not recs:
            return None
        length = numpy.round(numpy.arange(self.N_LENGTH) * self.STEP, 1)
        frames = [
            pandas.DataFrame({
                "model": r.model,
                "echantillon": r.echantillon,
                "length": length,
                "curve": r.curve,
                "obs_bar": r.obs_bar if r.obs_bar is not None else numpy.nan,
            })
            for r in recs
        ]
        return pandas.concat(frames, ignore_index=True)

    def to_xarray(self, keep_expected: int = 1):
        df = self.to_pandas(keep_expected)
        if df is None:
            return None
        return _dense_dataset(
            df, ("model", "echantillon", "length"),
            {"model": _model_order(df["model"]),
             "echantillon": _first_seen(df["echantillon"]),
             "length": _first_seen(df["length"])},
        )


# =============================================================================
# 4. t(T) PRÉDITS (Max Like / Max Post / EXPECTED / mode / enveloppes)
# =============================================================================
@dataclass(slots=True)
class TtPathRecord:
    sample_id: int
    model: str                 # max_like | max_post | expected | max_mode | env_sup | env_inf
    time: numpy.ndarray
    temp: numpy.ndarray


class TtPredParser:
    """Machine à états sur 'Sample ID' / 'MODE'. `sample_list` (optionnel) reçoit max_time_ comme avant."""

    FILTER_PATTERN = "Max Like|Max Post|EXPECTED|Sample ID|MODE"
    # colonnes du bloc EXPECTED : Time, T_Expected, T_Mode, T_env_sup, T_env_inf
    EXPECTED_COLUMNS = (("expected", 1), ("max_mode", 2), ("env_sup", 3), ("env_inf", 4))
    PATH_ORDER = ("max_like", "max_post", "expected", "max_mode", "env_sup", "env_inf")

    def __init__(self, *, data=None, sample_list=None):
        self.sample_list = sample_list
        self.mem_type = ""
        self.in_mode = False
        self.lines: list[str] = []
        self.records: list[TtPathRecord] = []
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        self.lines, positions = _scan(data, self.FILTER_PATTERN)
        for i in positions:
            self.feed(self.lines[i], i)

    def feed(self, text: str, idx: int):
        text = text.strip()
        model = _model_of(text)
        if model is not None:
            self.mem_type = model
        elif text.startswith("MODE"):                 # 'MODE' ... 'MODEEND'
            self.in_mode = "END" not in text
        elif text.startswith("Sample ID ="):
            self._on_expected(text, idx)
        elif text.startswith("Sample ID"):
            self._on_standard(text, idx)

    def _on_standard(self, text, idx):
        """Chemin Max Like / Max Post."""
        if self.mem_type == "expected":
            return
        sample_id = int(text.split()[2])
        nb_constrain = int(self.lines[idx + 1])
        nb_point = int(self.lines[idx + 2 + nb_constrain]) + 1
        start = idx + 3 + nb_constrain
        arr = _float_block(self.lines[start:start + nb_point], 2)
        self.records.append(TtPathRecord(sample_id, self.mem_type, arr[:, 0], arr[:, 1]))

    def _on_expected(self, text, idx):
        """Bloc EXPECTED : 4 chemins (expected, mode, enveloppes) partageant l'axe du temps."""
        if self.in_mode:
            return
        sample_id = int(text.split()[3])
        # l'en-tête annonce n points, mais le fichier contient aussi le point t = 0 : n + 1 lignes
        nb_point = int(self.lines[idx + 1].split()[0]) + 1
        arr = _float_block(self.lines[idx + 2:idx + 2 + nb_point], 5)
        if self.sample_list is not None:
            self.sample_list.get_sample_by_id(sample_id).max_time_ = numpy.nanmax(arr[:, 0])
        for model, col in self.EXPECTED_COLUMNS:
            self.records.append(TtPathRecord(sample_id, model, arr[:, 0], arr[:, col]))

    def to_pandas(self):
        """Format « à plat » : une ligne par (model, sample_id, point)."""
        if not self.records:
            return None
        frames = [
            pandas.DataFrame({
                "model": r.model,
                "sample_id": r.sample_id,
                "point": numpy.arange(len(r.time)),
                "time": r.time,
                "temp": r.temp,
            })
            for r in self.records
        ]
        return pandas.concat(frames, ignore_index=True)

    def to_xarray(self):
        df = self.to_pandas()
        if df is None:
            return None
        return _dense_dataset(
            df, ("model", "sample_id", "point"),
            {"model": _model_order(df["model"], full=self.PATH_ORDER),
             "sample_id": _first_seen(df["sample_id"]),
             "point": list(range(int(df["point"].max()) + 1))},
        )


# =============================================================================
# 5. HISTOIRE t(T) (CHAIN)
# =============================================================================
class TtHistoryParser:
    """Bloc 'CHAIN' ... 'CHAIN END' : une ligne par itération, longueur variable.

    Chaînes parallèles sans tempering : QTQt écrit toutes les chaînes dans ce bloc, une ligne par
    chaîne à chaque itération (chaîne 0, 1, 2... puis itération suivante). `chain` est donc le rang
    de la ligne parmi celles de même `step` ; il vaut 0 partout pour une chaîne unique ou avec
    tempering (seule la chaîne froide est écrite). `iteration` compte les lignes (échantillons),
    pas les itérations QTQt : utiliser `step` pour ces dernières.
    """

    N_HEAD = 4          # Step, Likelihood, Posterior, nb_point
    ROUND = 2

    def __init__(self, *, data=None):
        self.nb_sample = 0
        self.head = None        # (n_iter, 4)
        self.body = None        # (n_iter, n_point, n_val)
        self.n_val = 0
        self.chain = None       # (n_iter,)
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        col = data.iloc[:, 0].astype(str)
        loc = numpy.flatnonzero(col.str.contains("CHAIN", na=False).to_numpy())
        if len(loc) < 2:
            return
        self.nb_sample = int(col.iloc[0])
        rows = col.iloc[loc[0] + 1: loc[1]]                      # toutes les itérations
        tab = rows.str.split(expand=True).apply(to_numeric, errors="coerce").round(self.ROUND)

        # point = (time, temp, z) s'il y a plusieurs échantillons, (time, temp) sinon
        self.n_val = 3 if self.nb_sample > 1 else 2
        head = tab.iloc[:, :self.N_HEAD].to_numpy(dtype=float)
        body = tab.iloc[:, self.N_HEAD:].to_numpy(dtype=float)
        n_point = -(-body.shape[1] // self.n_val)                # arrondi au-dessus
        padded = numpy.full((body.shape[0], n_point * self.n_val), numpy.nan)
        padded[:, :body.shape[1]] = body
        self.head = head
        self.chain = pandas.Series(head[:, 0]).groupby(head[:, 0]).cumcount().to_numpy()
        self.body = padded.reshape(body.shape[0], n_point, self.n_val)

    def to_pandas(self):
        """Format « à plat » : une ligne par (iteration, point) réellement présent.

        Le remplissage NaN des itérations plus courtes n'est pas stocké ; le point 0 de chaque
        itération est toujours conservé pour ne perdre aucune itération.
        """
        if self.head is None:
            return None
        valid = ~numpy.isnan(self.body).all(axis=2)
        valid[:, 0] = True
        it, pt = numpy.nonzero(valid)
        cols = {
            "iteration": it,
            "point": pt,
            "step": self.head[it, 0],
            "chain": self.chain[it],
            "likelihood": self.head[it, 1],
            "posterior": self.head[it, 2],
            "nb_point": self.head[it, 3],
            "time": self.body[it, pt, 0],
            "temp": self.body[it, pt, 1],
        }
        if self.n_val > 2:
            cols["z"] = self.body[it, pt, 2]
        return pandas.DataFrame(cols)

    def to_xarray(self):
        df = self.to_pandas()
        if df is None:
            return None
        return _history_dataset(df)


# =============================================================================
# 6. GRILLE DES HISTOIRES (probabilité t-T + enveloppes)
# =============================================================================
class GridHistoryParser:
    """Un bloc par 'Sample' : en-tête (nb_time nb_tempe time_step max_temp) puis nb_time lignes."""

    SAMPLE_MARKER = "Sample"
    ENVELOPES = {"068": 0.6827, "096": 0.9545, "100": 0.9973}
    PER_SAMPLE = ("nb_time", "n_row", "nb_tempe", "time_step", "max_tempe")

    def __init__(self, *, data=None):
        self.samples = []      # un dict par échantillon
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        lines, positions = _scan(data, self.SAMPLE_MARKER)
        header = str(data.columns[0])
        if header.startswith(self.SAMPLE_MARKER):
            # le chargeur a pris la 1re ligne du fichier ('Sample 0 ...') pour un nom de colonne : on la rétablit
            lines = [header] + lines
            positions = numpy.concatenate(([0], positions + 1))
        for k, i in enumerate(positions):
            end = positions[k + 1] if k + 1 < len(positions) else len(lines)    # fin du bloc
            self.samples.append(self._read_sample(lines, i, end))

    def _read_sample(self, lines, idx, end):
        """L'en-tête annonce nb_time, mais le bloc contient nb_time + 1 lignes (de t = 0 à t = nb_time * time_step,
        du présent vers le plus ancien). On les lit toutes ; un fichier à nb_time lignes reste accepté."""
        head = lines[idx + 1].split()
        nb_time, nb_tempe = int(head[0]), int(head[1])
        time_step, max_temp = float(head[2]), int(head[3])

        rows = [l for l in lines[idx + 2: end] if l.strip()][: nb_time + 1]
        block = numpy.array([l.split() for l in rows], dtype=float)
        n_row = block.shape[0]
        num_path = block[:, -1]
        values = (block[:, :-1] / num_path[:, None]).T               # (nb_tempe, n_row)

        env = {}
        for tag, level in self.ENVELOPES.items():
            lo = numpy.empty(n_row)
            hi = numpy.empty(n_row)
            for m in range(n_row):
                lo[m], hi[m] = utils.find_envelop(values[:, m], level)
            env[f"env_{tag}_min"] = lo - max_temp
            env[f"env_{tag}_max"] = hi - max_temp

        return {"prob": values * 100, "env": env, "nb_time": nb_time, "n_row": n_row,
                "nb_tempe": nb_tempe, "time_step": time_step, "max_tempe": max_temp}

    def to_pandas(self):
        """Format « à plat » : une ligne par (sample, temperature, time).

        Les enveloppes (par sample et time) et les infos par échantillon sont répétées sur les lignes.
        """
        if not self.samples:
            return None
        frames = []
        for i, s in enumerate(self.samples):
            temp_idx, time_idx = numpy.meshgrid(
                numpy.arange(s["nb_tempe"]), numpy.arange(s["n_row"]), indexing="ij")
            time_idx = time_idx.ravel()
            cols = {
                "sample": i,
                "temperature": temp_idx.ravel(),
                "time": time_idx,
                "prob": s["prob"].ravel(),
            }
            for key, values in s["env"].items():
                cols[key] = values[time_idx]
            for key in self.PER_SAMPLE:
                cols[key] = s[key]
            frames.append(pandas.DataFrame(cols))
        return pandas.concat(frames, ignore_index=True)

    def to_xarray(self):
        df = self.to_pandas()
        if df is None:
            return None
        per_sample_time = ("sample", "time")
        var_dims = {c: per_sample_time for c in df.columns if c.startswith("env_")}
        var_dims.update({k: ("sample",) for k in self.PER_SAMPLE})
        return _dense_dataset(
            df, ("sample", "temperature", "time"),
            {"sample": list(range(len(self.samples))),
             "temperature": list(range(int(df["temperature"].max()) + 1)),
             "time": list(range(int(df["time"].max()) + 1))},
            var_dims=var_dims,
        )


# =============================================================================
# 7. CONTRAINTES
# =============================================================================
@dataclass(slots=True)
class ConstrainRecord:
    time: float
    dtime: float
    temp: float
    dtemp: float
    flag: float
    kind: str      # "explo_box" (1re ligne) | "external_contraint"


class ConstrainParser:
    """Bloc 'Setting tt points 1 = n' suivi de n lignes (Time dTime Temp dTemp ?).

    Les contraintes propres aux échantillons ('Setting tt points 2, 3...') étaient désactivées
    dans l'ancien code ('not usable by now') et ne sont pas lues ici non plus.
    """

    MARKER = "Setting tt points 1 ="
    COLUMNS = ("time", "dtime", "temp", "dtemp", "flag")

    def __init__(self, *, data=None):
        self.records: list[ConstrainRecord] = []
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        lines = _text_lines(data).tolist()
        for i, line in enumerate(lines):
            if self.MARKER in line:
                self._read_block(lines, i)
                break

    def _read_block(self, lines, idx):
        nb = int(lines[idx].split()[5])              # 'Setting tt points 1 = <nb>'
        arr = _float_block(lines[idx + 1: idx + 1 + nb], len(self.COLUMNS))
        for k, row in enumerate(arr):
            self.records.append(ConstrainRecord(
                *row, kind="explo_box" if k == 0 else "external_contraint"))

    def to_pandas(self):
        if not self.records:
            return None
        return pandas.DataFrame([asdict(r) for r in self.records]).rename_axis("constrain_n")

    def to_xarray(self):
        import xarray
        df = self.to_pandas()
        if df is None:
            return None
        data_vars = {c: ("constrain_n", df[c].to_numpy(dtype=float)) for c in self.COLUMNS}
        data_vars["kind"] = ("constrain_n", df["kind"].to_numpy(dtype=object))
        return xarray.Dataset(data_vars, coords={"constrain_n": numpy.arange(len(df))})


# =============================================================================
# 8. RESAMPLE
# =============================================================================
class ResampleParser:
    """Fichier de rééchantillonnage : en-tête échantillons, puis nb_iteration x nb_sample lignes.

    Deux formats de ligne : avec 'iteration likelihood' en tête (vraisemblance < 0) ou sans
    (les lignes suivantes de la même itération) ; ces dernières sont préfixées de deux jetons
    fictifs pour aligner les colonnes (même astuce que l'ancien code).
    """

    HEAD_COLS = ("sample_nb", "obs_ft_age", "obs_mlt", "obs_kin", "obs_kin_error", "nb_he")
    COL_SAMPLE, COL_FT_KIN, COL_NB_HE = 2, 4, 5

    @staticmethod
    def _he_col(j):
        """Colonne de la cinétique du He n°j (disposition irrégulière du fichier)."""
        return 5 + 2 if j == 0 else 5 + 4 + 2 * j

    def __init__(self, *, data=None):
        self.nb_sample = 0
        self.nb_iteration = 0
        self.info = None          # DataFrame (une ligne par échantillon)
        self.rows = None          # DataFrame (une ligne par (itération, échantillon))
        self.he_kin = None        # (n_rows, max_he)
        if data is not None:
            self.process_file(data)

    def process_file(self, data):
        lines = _text_lines(data).tolist()
        self.nb_sample = int(lines[0])
        self.nb_iteration = int(lines[1 + self.nb_sample])

        # --- en-tête : un échantillon par ligne, séparé par des tabulations ---
        info_rows = [[to_float(t) for t in l.rstrip("\r\n").split("\t")] for l in lines[1:1 + self.nb_sample]]
        width = max(len(r) for r in info_rows)
        info = pandas.DataFrame([r + [numpy.nan] * (width - len(r)) for r in info_rows])
        n_head = len(self.HEAD_COLS)
        he_names = [f"he{k // 2}" if k % 2 == 0 else f"he{k // 2}_error" for k in range(width - n_head)]
        info.columns = list(self.HEAD_COLS) + he_names
        self.info = info

        # --- données : une ligne par (itération, échantillon) ---
        start = 2 + self.nb_sample
        raw = lines[start:start + self.nb_iteration * self.nb_sample]
        recs, hek = [], []
        for line in raw:
            tok = line.split()
            if len(tok) < 2 or not to_float(tok[1]) < 0:             # pas de 'iteration likelihood'
                tok = ["nan", "nan"] + tok
            nb_he = int(to_float(tok[self.COL_NB_HE], 0)) if len(tok) > self.COL_NB_HE else 0
            recs.append((to_float(tok[0]), to_float(tok[1]), int(to_float(tok[self.COL_SAMPLE], -1)),
                         to_float(tok[self.COL_FT_KIN]) if len(tok) > self.COL_FT_KIN else numpy.nan,
                         nb_he))
            hek.append([to_float(tok[self._he_col(j)]) if self._he_col(j) < len(tok) else numpy.nan
                        for j in range(nb_he)])
        self.rows = pandas.DataFrame(recs, columns=["iteration", "likelihood", "sample", "ft_kin", "nb_he"])
        max_he = max((len(h) for h in hek), default=0)
        self.he_kin = numpy.full((len(hek), max_he), numpy.nan)
        for i, h in enumerate(hek):
            self.he_kin[i, :len(h)] = h

    def to_pandas(self):
        """Format « à plat » : une ligne par (sample, iteration_nb, he).

        `iteration` et `likelihood` viennent des lignes de l'échantillon 0 (une valeur par
        iteration_nb) ; `nb_he` et les `info_*` (observations) sont répétés par échantillon.
        Un échantillon n'a de lignes que pour ses propres He (au moins une ligne he = 0).
        """
        if self.rows is None or self.rows.empty:
            return None
        rows = self.rows[self.rows["sample"].between(0, self.nb_sample - 1)].copy()
        rows["iteration_nb"] = rows.groupby("sample").cumcount()
        rows = rows[rows["iteration_nb"] < self.nb_iteration]
        he_kin = self.he_kin[rows.index.to_numpy()] if self.he_kin.shape[1] else None

        # iteration / likelihood : lus sur l'échantillon 0, alignés sur iteration_nb
        base = rows[rows["sample"] == 0].set_index("iteration_nb")
        rows["iteration"] = rows["iteration_nb"].map(base["iteration"])
        rows["likelihood"] = rows["iteration_nb"].map(base["likelihood"])
        rows["nb_he"] = rows.groupby("sample")["nb_he"].transform("first")     # valeur du 1er enregistrement

        # observations par échantillon (ligne i de l'en-tête = échantillon i)
        for col in self.info.columns:
            rows[f"info_{col}"] = rows["sample"].map(
                pandas.Series(self.info[col].to_numpy(dtype=float)[:self.nb_sample]))

        # une ligne par He : au moins he = 0 pour ne perdre aucune ligne
        n_he = numpy.maximum(rows["nb_he"].to_numpy().astype(int), 1)
        pos = numpy.repeat(numpy.arange(len(rows)), n_he)                        # position dans `rows`
        he = numpy.concatenate([numpy.arange(k) for k in n_he])
        out = rows.iloc[pos].reset_index(drop=True)
        out["he"] = he
        out["he_kin"] = he_kin[pos, he] if he_kin is not None else numpy.nan

        front = ["sample", "iteration_nb", "he", "iteration", "likelihood", "ft_kin", "he_kin", "nb_he"]
        return out[front + [c for c in out.columns if c.startswith("info_")]]

    def to_xarray(self):
        df = self.to_pandas()
        if df is None:
            return None
        per_iteration = ("iteration_nb",)
        per_sample = ("sample",)
        var_dims = {"iteration": per_iteration, "likelihood": per_iteration,
                    "ft_kin": ("sample", "iteration_nb"), "nb_he": per_sample}
        var_dims.update({c: per_sample for c in df.columns if c.startswith("info_")})
        return _dense_dataset(
            df, ("sample", "he", "iteration_nb"),
            {"sample": list(range(self.nb_sample)),
             "he": list(range(int(df["he"].max()) + 1)),
             "iteration_nb": list(range(self.nb_iteration))},
            var_dims=var_dims,
        )


# =============================================================================
# CHAÎNES PARALLÈLES
# Contrairement aux autres sorties, _PTchain et _GRchain ne sont pas réécrits à chaque run :
# QTQt ajoute les runs à la suite tant que le logiciel reste ouvert. Chaque parseur sépare
# donc les runs (self.runs) ; par défaut on lit le dernier, celui du summary.
# =============================================================================
def _per_run(runs, run, build):
    """Table du run `run` (indice Python, -1 = dernier) ; run=None : tous, avec une colonne 'run'.

    `build(run_record)` renvoie un DataFrame ou None.
    """
    if not runs:
        return None
    if run is not None:
        return build(runs[run])
    frames = []
    for i, record in enumerate(runs):
        df = build(record)
        if df is not None:
            df.insert(0, "run", i)
            frames.append(df)
    return pandas.concat(frames, ignore_index=True) if frames else None


# =============================================================================
# 9. CHAÎNES PARALLÈLES : suivi post burn-in (_GRchain)
# =============================================================================
@dataclass(slots=True)
class GRRunRecord:
    nb_chain: int
    values: numpy.ndarray       # (n_iter, nb_chain, 3)


class GRChainParser:
    """Fichier _GRchain, pour chaque run : une ligne avec le nombre de chaînes, puis un bloc par
    itération conservée (après burn-in), avec une ligne 'n_params likelihood prior' par chaîne
    (chaîne 0 en premier).

    Une ligne à un seul champ marque donc le début d'un run. Les blocs n'ont pas de numéro :
    `iteration` commence à 0, comme dans TtHistoryParser. `n_params` = nombre de points t(T)
    moins 1. Un bloc incomplet (run interrompu) est ignoré.
    """

    COLUMNS = ("n_params", "likelihood", "prior")

    def __init__(self, *, data=None):
        self.runs: list[GRRunRecord] = []
        if data is not None:
            self.process_file(data)

    @property
    def nb_run(self):
        return len(self.runs)

    def process_file(self, data):
        # data est lu sans en-tête : la 1re ligne est le nombre de chaînes du 1er run
        lines = _text_lines(data).tolist()
        if not lines:
            return
        starts = [i for i, line in enumerate(lines) if len(line.split()) == 1]
        if not starts or starts[0] != 0:
            raise ValueError("GRChainParser: la 1re ligne doit être le nombre de chaînes")
        for a, b in zip(starts, starts[1:] + [len(lines)]):
            self._read_run(int(lines[a]), lines[a + 1:b])

    def _read_run(self, nb_chain, lines):
        block = _float_block(lines, len(self.COLUMNS))
        n_iter, rest = divmod(len(block), nb_chain)
        if rest:
            warnings.warn(f"GRChainParser: bloc incomplet ({rest} ligne(s)) ignoré")
        if n_iter:
            values = block[:n_iter * nb_chain].reshape(n_iter, nb_chain, len(self.COLUMNS))
            self.runs.append(GRRunRecord(nb_chain, values))

    def _table(self, record):
        it, chain = numpy.indices(record.values.shape[:2]).reshape(2, -1)
        df = pandas.DataFrame({"iteration": it, "chain": chain})
        for k, name in enumerate(self.COLUMNS):
            df[name] = record.values[:, :, k].ravel()
        df["posterior"] = df.likelihood + df.prior
        return df

    def to_pandas(self, run: int | None = -1):
        """Format « à plat » : une ligne par (iteration, chain). run=None : tous les runs."""
        return _per_run(self.runs, run, self._table)

    def to_xarray(self, run: int = -1):
        """Un seul run (dernier par défaut) ; attrs 'run' et 'nb_run'."""
        if not self.runs:
            return None
        record = self.runs[run]
        ds = _dense_dataset(
            self._table(record), ("iteration", "chain"),
            {"iteration": list(range(record.values.shape[0])),
             "chain": list(range(record.nb_chain))},
        )
        return ds.assign_attrs(run=run % self.nb_run, nb_run=self.nb_run)


# =============================================================================
# 10. CHAÎNES PARALLÈLES : états complets et échanges (_PTchain)
# =============================================================================
@dataclass(slots=True)
class PTStateRecord:
    step: int
    stage: str                  # "step" | "preswap" | "postswap"
    chain: int
    n_params: int               # nombre de points t(T) moins 1
    likelihood: float
    prior: float
    path: numpy.ndarray         # (n_params + 1, 3) : time, temp, z (NaN si absent)


@dataclass(slots=True)
class PTSwapRecord:
    step: int
    pair: str                   # "0-1", "1-2"...
    attempted: int              # cumul depuis le début du run ('Swap rate [i-j]: tentés acceptés %')
    accepted: int               # cumul depuis le début du run


@dataclass(slots=True)
class PTRunRecord:
    temperatures: dict = field(default_factory=dict)      # {chain: temperature}
    states: list = field(default_factory=list)            # PTStateRecord
    swaps: list = field(default_factory=list)             # PTSwapRecord
    last_block: int = 0         # dernière itération annoncée, tous blocs confondus
    last_step: int = 0          # dernière itération d'un bloc 'Iteration'

    @property
    def tempering(self):
        """False : chaînes toutes à la même température, sans échange."""
        return bool(self.swaps) or any(t != 1.0 for t in self.temperatures.values())


class PTChainParser:
    """Fichier _PTchain (parallel tempering). Machine à états sur trois types de blocs :

        Chain k: temperature = T, ...                 en-tête d'un run (chaînes 1..n-1)
        === Iteration i  N                            état des chaînes à la fin de l'itération i
        === PRESWAP / POSTSWAP Iteration i/N ===      états avant / après échange, puis 'Swap rate'

    Ligne d'état : 'it  i  chain  N  n_params  likelihood  prior  (time temp [z]) * (n_params + 1)'.

    Sans tempering, le format est le même avec des températures à 1.000 et sans blocs d'échange.

    Un nouveau run commence à un en-tête qui suit des données, ou, sans en-tête, quand le numéro
    d'itération revient en arrière.

    La chaîne 0 n'est pas décrite dans l'en-tête : on lui donne la température 1 (chaîne froide).
    `temperature` est reprise telle quelle du fichier (< 1 = vraisemblance aplatie).
    """

    COLD_TEMPERATURE = 1.0
    N_HEAD = 7                  # jetons d'une ligne d'état avant les points
    RE_CHAIN = re.compile(r"^Chain (\d+): temperature = ([^\s,]+)")
    RE_BLOCK = re.compile(r"^=== (PRESWAP |POSTSWAP )?Iteration (\d+)")
    RE_SWAP = re.compile(r"^Swap rate \[(\d+-\d+)\]:\s*(\d+)\s+(\d+)")

    def __init__(self, *, data=None):
        self.runs: list[PTRunRecord] = []
        self.step = None
        self.stage = ""
        self.n_bad = 0
        if data is not None:
            self.process_file(data)

    @property
    def nb_run(self):
        return len(self.runs)

    def process_file(self, data):
        for line in _text_lines(data):
            self.feed(line)
        if self.n_bad:
            warnings.warn(f"PTChainParser: {self.n_bad} ligne(s) d'état incomplète(s) ignorée(s)")
        self.runs = [r for r in self.runs if r.states]          # en-tête seul : run pas commencé
        for r in self.runs:
            r.temperatures.setdefault(0, self.COLD_TEMPERATURE)

    def _current(self):
        if not self.runs:
            self._new_run()
        return self.runs[-1]

    def _new_run(self):
        self.runs.append(PTRunRecord())
        return self.runs[-1]

    def feed(self, text: str):
        text = text.strip()
        if text.startswith("it\t") or text.startswith("it "):
            self._on_state(text)
        elif text.startswith("==="):
            m = self.RE_BLOCK.match(text)
            if m:
                self._on_block((m.group(1) or "step").strip().lower(), int(m.group(2)))
        elif text.startswith("Chain "):
            m = self.RE_CHAIN.match(text)
            if m:
                run = self._current()
                if run.states or run.swaps:
                    run = self._new_run()
                run.temperatures[int(m.group(1))] = to_float(m.group(2))
        elif text.startswith("Swap rate"):
            m = self.RE_SWAP.match(text)
            if m:
                self._current().swaps.append(
                    PTSwapRecord(self.step, m.group(1), int(m.group(2)), int(m.group(3))))
        # les autres lignes (points initiaux de l'en-tête) ne sont pas lues

    def _on_block(self, stage, step):
        run = self._current()
        if step < run.last_block or (stage == "step" and step <= run.last_step):
            run = self._new_run()
        self.stage, self.step = stage, step
        run.last_block = step
        if stage == "step":
            run.last_step = step

    def _on_state(self, text):
        tok = text.split()
        try:
            step, chain, n_params = int(tok[1]), int(tok[2]), int(tok[4])
            # 2 valeurs par point (time, temp) ou 3 (+ z) : déduit de la longueur de la ligne
            n_val, rest = divmod(len(tok) - self.N_HEAD, n_params + 1)
            if rest or n_val not in (2, 3):
                raise ValueError
            path = numpy.full((n_params + 1, 3), numpy.nan)
            path[:, :n_val] = numpy.array(tok[self.N_HEAD:], dtype=float).reshape(n_params + 1, n_val)
        except (IndexError, ValueError, ZeroDivisionError):
            self.n_bad += 1
            return
        self._current().states.append(PTStateRecord(step, self.stage, chain, n_params,
                                                    to_float(tok[5]), to_float(tok[6]), path))

    def _table(self, run, stage):
        recs = [r for r in run.states if r.stage == stage]
        if not recs:
            return None
        sizes = numpy.array([len(r.path) for r in recs])

        def repeat(values):
            return numpy.repeat(numpy.array(values), sizes)

        path = numpy.concatenate([r.path for r in recs])
        df = pandas.DataFrame({
            "step": repeat([r.step for r in recs]),
            "chain": repeat([r.chain for r in recs]),
            "point": numpy.concatenate([numpy.arange(k) for k in sizes]),
            "temperature": repeat([run.temperatures.get(r.chain, numpy.nan) for r in recs]),
            "n_params": repeat([r.n_params for r in recs]),
            "likelihood": repeat([r.likelihood for r in recs]),
            "prior": repeat([r.prior for r in recs]),
            "time": path[:, 0],
            "temp": path[:, 1],
            "z": path[:, 2],
        })
        df.insert(df.columns.get_loc("prior") + 1, "posterior", df.likelihood + df.prior)
        if df["z"].isna().all():
            df = df.drop(columns="z")
        return _drop_duplicates(df, ["step", "chain", "point"], "PTChainParser")

    @staticmethod
    def _swap_table(run):
        if not run.swaps:
            return None
        df = pandas.DataFrame([asdict(r) for r in run.swaps])
        df["rate"] = df.accepted / df.attempted.where(df.attempted > 0)
        return _drop_duplicates(df, ["step", "pair"], "PTChainParser")

    def to_pandas(self, stage: str = "step", run: int | None = -1):
        """Format « à plat » : une ligne par (step, chain, point) pour le type de bloc `stage`.
        run=None : tous les runs."""
        return _per_run(self.runs, run, lambda r: self._table(r, stage))

    def swaps_to_pandas(self, run: int | None = -1):
        """Une ligne par (step, pair) : compteurs cumulés de la ligne 'Swap rate'."""
        return _per_run(self.runs, run, self._swap_table)

    def to_xarray(self, run: int = -1):
        """Un seul run (dernier par défaut), au même format que TtHistoryParser.to_xarray.

        Une 'iteration' est un état (step, chain), burn-in compris, rangé par step puis chain.
        Avec tempering, une chaîne de température différente de 1 n'échantillonne pas le posterior :
        il y vaut NaN (to_pandas garde likelihood + prior).

        attrs : 'run', 'nb_run', 'tempering' (0 / 1), 'temperatures' (une par chaîne),
        'swap_pairs' et 'swap_rates' (taux au dernier échange), 'accepted_swap_step' et
        'accepted_swap_pair' (un élément par échange accepté ; détail : swaps_to_pandas).
        """
        df = self.to_pandas(run=run)
        if df is None:
            return None
        record = self.runs[run]
        df = df.sort_values(["step", "chain", "point"], ignore_index=True)
        if record.tempering:
            df.loc[df.temperature != self.COLD_TEMPERATURE, "posterior"] = numpy.nan
        df.insert(0, "iteration", df.groupby(["step", "chain"]).ngroup())
        temperatures = [float(record.temperatures.get(k, numpy.nan)) for k in range(int(df.chain.max()) + 1)]
        ds = _history_dataset(df.rename(columns={"n_params": "nb_point"}).drop(columns=["temperature", "prior"]))

        swaps = self.swaps_to_pandas(run=run)
        rates, done_step, done_pair = {}, [], []
        if swaps is not None:
            rates = swaps.dropna(subset=["rate"]).groupby("pair")["rate"].last().to_dict()
            gained = swaps.groupby("pair")["accepted"].diff().fillna(swaps["accepted"])    # compteurs cumulés
            done_step = [int(v) for v in swaps.loc[gained > 0, "step"]]
            done_pair = [str(v) for v in swaps.loc[gained > 0, "pair"]]
        return ds.assign_attrs(run=run % self.nb_run, nb_run=self.nb_run, tempering=int(record.tempering),
                               temperatures=temperatures, swap_pairs=list(rates),
                               swap_rates=[float(v) for v in rates.values()],
                               accepted_swap_step=done_step, accepted_swap_pair=done_pair)
