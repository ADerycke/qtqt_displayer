"""Export des résultats d'une inversion (xarray de RInversion) vers des tableaux.

Fonctions pures, sans Qt : utilisables par cli.py, par la GUI ou dans un script.

    inversion.export(["ages", "lengths", "paths"])  # -> <run>_ages.csv, <run>_lengths.csv, <run>_paths.csv
"""
import warnings
from pathlib import Path

import numpy
import pandas

MODELS = (("max_like", "Max Like"), ("max_post", "Max Post"), ("expected", "Expect"))
CRYSTALS = {0: "ap.", 1: "zr.", 2: "other"}

# {variable du Dataset : titre de colonne} -> c'est ici qu'on modifie le contenu d'un CSV
HE_OBS = {"radius": "Rs [µm]", "obs_age": "obs. ages [Ma]", "obs_age_error": "obs. error [Ma]"}
HE_PRED = {"pred_age": "ages [Ma]", "pred_age_error": "error [Ma]", "tc": "Tc cross [Ma]", "eu": "eU [ppm]"}
FT_OBS = {"obs_age": "obs. ages [Ma]", "obs_age_error": "obs. error [Ma]",
          "obs_kin": "obs kin. par.", "obs_kin_error": "obs kin. par. error"}
FT_PRED = {"pred_age": "ages [Ma]", "pred_age_error": "error [Ma]",
           "pred_kin": "kin. par.", "pred_kin_error": "kin. par. error"}
# (titre de colonne, modèle, variable) de tT_pred
PATH_COLUMNS = (
    ("Max Like - time [Ma]", "max_like", "time"), ("Max Like - temp [°C]", "max_like", "temp"),
    ("Max Post - time [Ma]", "max_post", "time"), ("Max Post - temp [°C]", "max_post", "temp"),
    ("Expect - time [Ma]", "expected", "time"), ("Expect - temp [°C]", "expected", "temp"),
    # env_sup / env_inf = haut / bas de la figure : l'axe des températures y est inversé
    ("Envelope min [°C]", "env_sup", "temp"), ("Envelope max [°C]", "env_inf", "temp"),
)


def _wide(ds, observed, predicted):
    """Une ligne par échantillon (et cristal) : les observations une fois, puis les prédictions par modèle."""
    models = list(ds["model"].values)
    index = [d for d in ("echantillon", "crystal_nb") if d in ds.dims]

    def frame(model, names):
        # dim_order garde l'ordre des échantillons du fichier QTQt
        return ds[list(names)].sel(model=model, drop=True).to_dataframe(dim_order=index)

    parts = [frame(models[0], observed).rename(columns=observed)]
    for model, label in MODELS:
        if model in models:
            parts.append(frame(model, predicted).rename(
                columns={k: f"{label} - {v}" for k, v in predicted.items()}))
    return pandas.concat(parts, axis=1)


def ages_table(inversion):
    """Âges He (un par cristal) puis FT (un par échantillon). None s'il n'y a ni l'un ni l'autre."""
    frames = []
    if inversion.He is not None:
        df = _wide(inversion.He, HE_OBS, HE_PRED)
        kind = inversion.He["crystal_type"].isel(model=0, drop=True).to_series()
        df.insert(0, "crystal", kind.reindex(df.index).map(CRYSTALS))
        df.insert(0, "type", "He")
        df = df[df["obs. ages [Ma]"].notna()].reset_index()       # enlève le remplissage du tableau dense
        frames.append(df.drop(columns="crystal_nb"))
    if inversion.FT is not None:
        df = _wide(inversion.FT, FT_OBS, FT_PRED)
        df.insert(0, "type", "FT")
        frames.append(df[df["obs. ages [Ma]"].notna()].reset_index())
    if not frames:
        return None
    out = pandas.concat(frames, ignore_index=True).rename(columns={"echantillon": "sample"})
    front = ["sample", "type", "crystal"]
    return out.reindex(columns=front + [c for c in out.columns if c not in front])


def lengths_table(inversion):
    """Distribution des longueurs de traces : une ligne par (échantillon, longueur)."""
    ds = inversion.FT_length
    if ds is None:
        return None
    order = ("echantillon", "length")
    out = ds["obs_bar"].isel(model=list(ds["model"].values).index("max_like"), drop=True) \
        .transpose(*order).to_dataframe(name="observed FTL [µm]")
    for model, label in MODELS:
        if model in ds["model"].values:
            out[f"{label} predicted FTL [µm]"] = ds["curve"].sel(model=model, drop=True) \
                .transpose(*order).values.ravel()
    return out.reset_index().rename(columns={"echantillon": "sample", "length": "length [µm]"})


def paths_table(inversion):
    """Chemins t(T) prédits, un bloc de colonnes par chemin et une ligne par point.

    Max Like et Max Post ont chacun leur axe du temps ; Expected et les enveloppes le partagent.
    Les échantillons sont empilés les uns sous les autres.
    """
    ds = inversion.tT_pred
    if ds is None:
        return None
    frames = []
    for sample_id in ds["sample_id"].values:
        sample = ds.sel(sample_id=sample_id)
        df = pandas.DataFrame({title: sample[variable].sel(model=model).values
                               for title, model, variable in PATH_COLUMNS
                               if model in ds["model"].values})
        df = df.dropna(how="all")             # enlève le remplissage du tableau dense
        name = None if inversion.samples_list is None else inversion.samples_list.get_name_by_id(int(sample_id))
        df.insert(0, "sample", int(sample_id) if name is None else name)
        frames.append(df)
    return pandas.concat(frames, ignore_index=True)


def write_table(df, filepath):
    """Écrit un tableau en .csv (séparateur ';', point décimal) ou .xlsx."""
    if df is None or df.empty:
        return False
    suffix = Path(filepath).suffix.lower()
    if suffix == ".csv":
        # utf-8-sig : Excel affiche correctement 'µ' et les accents des noms d'échantillons
        df.to_csv(filepath, index=False, encoding="utf-8-sig", sep=";", decimal=".")
    elif suffix == ".xlsx":
        df.to_excel(filepath, index=False)
    else:
        raise ValueError(f"Format de tableau non géré : '{suffix}' (.csv ou .xlsx)")
    return True


# nom demandé par l'utilisateur -> fonction qui construit le tableau ; un nouvel export = une ligne ici
TABLES = {"ages": ages_table, "lengths": lengths_table, "paths": paths_table}


def export_tables(inversion, tables, folder, name="", *, file_format=".csv"):
    """Écrit les tableaux demandés dans `folder` : <name>_<table><file_format> (<table><file_format> si name="").

    Retourne {table: chemin} des fichiers écrits ; une table sans données est signalée et ignorée.
    """
    tables = [tables] if isinstance(tables, str) else list(tables)
    unknown = [t for t in tables if t not in TABLES]
    if unknown:     # tout est vérifié avant d'écrire le premier fichier
        raise ValueError(f"Export inconnu : {unknown} (disponibles : {list(TABLES)})")

    written = {}
    for table in tables:
        stem = f"{name}_{table}" if name else table
        path = Path(folder) / f"{stem}{file_format}"
        if write_table(TABLES[table](inversion), path):
            written[table] = path
        else:
            warnings.warn(f"Export '{table}' : aucune donnée, fichier non créé")
    return written
