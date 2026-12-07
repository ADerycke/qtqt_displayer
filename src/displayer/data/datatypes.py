# -*- coding: utf-8 -*-
"""
Created on Wed Oct 22 10:46:15 2025

@author: Alexis
"""

#basic librairy
import warnings

import numpy
from xarray import DataArray        # utilisé par RForward
from pathlib import Path
from pandas import read_csv
from os import path

#internal lib
from . import utils, parser

class RInversion:
    """Résultat d'une inversion QTQt : un fichier summary, plus les fichiers optionnels
    `<nom>_tto_fix.txt` (grille des histoires) et `<nom>_Hierachical.txt` (resample cinétique).

    Les tables sont des xarray.Dataset construits par les parseurs (parser.py) ; une table
    vaut None quand le fichier ne contient pas la donnée correspondante.

        inversion = RInversion(filepath="Mavanga_1.txt")
        plot_iteration(inversion.tT_history)

    Attribut        Dimensions                               Parseur
    --------------  ---------------------------------------  -------------------
    constrain       constrain_n                              ConstrainParser
    tT_history      iteration, point                         TtHistoryParser
    tT_pred         model, sample_id, point                  TtPredParser
    He              model, echantillon, crystal_nb           HeAgeParser
    FT              model, echantillon                       FTAgeParser
    FT_length       model, echantillon, length               FTLengthParser
    grid            sample, temperature, time                GridHistoryParser   (_tto_fix)
    resample        sample, he, iteration_nb                 ResampleParser      (_Hierachical)

    `info_list` (dict), `samples_list` et `color_list` gardent leur nom et leur rôle.
    """

    TTO_SUFFIX = "_tto_fix"
    HIERARCHICAL_SUFFIX = "_Hierachical"          # orthographe du fichier QTQt
    TABLES = ("constrain", "tT_history", "tT_pred", "He", "FT", "FT_length", "grid", "resample")

    def __init__(self, *, data=None, filepath=None, samples_list=None, color_list=None):

        self.info_list = {}
        # samples_list / color_list peuvent être partagés entre plusieurs inversions
        self.samples_list = samples_list
        self.color_list = color_list

        self.constrain = None
        self.tT_history = None
        self.tT_pred = None

        self.He = None
        self.FT = None
        self.FT_length = None

        # optional data
        self.grid = None
        self.resample = None

        if data is not None: self.update_data(data)
        if filepath is not None: self.process_file(filepath)

    # ------------------------------------------------------------------
    # lecture
    # ------------------------------------------------------------------
    @classmethod
    def read_files(cls, filepath):
        """Retourne (summary, tto_fix, hierarchical) : DataFrame d'une colonne, ou None si le fichier optionnel n'existe pas.

        Le summary est lu avec sa 1re ligne (titre) comme nom de colonne ; les fichiers optionnels
        sont lus sans en-tête (header=None).
        """
        summary = read_csv(filepath, sep='chaineimpossible', engine='python', encoding='latin1')

        file_name, file_ext = path.splitext(filepath)
        optional = []
        for suffix in (cls.TTO_SUFFIX, cls.HIERARCHICAL_SUFFIX):
            optional_path = file_name + suffix + file_ext
            if path.exists(optional_path):
                optional.append(read_csv(optional_path, sep='chaineimpossible', engine='python', header=None))
            else:
                optional.append(None)

        return summary, optional[0], optional[1]

    def process_file(self, filepath):
        """Lit les fichiers puis remplit toutes les tables."""

        summary, tto_fix, hierarchical = self.read_files(filepath)
        file_name = path.splitext(filepath)[0]

        # samples : doivent exister avant tT_pred (qui renseigne max_time_)
        sample_parser = parser.SampleParser(data=summary, summary_name=file_name,
                                             color_list=self.color_list, samples_list=self.samples_list)
        self.color_list, self.samples_list = sample_parser.to_sample_list()
        self.info_list = parser.InversionInfoParser(data=summary).to_dict()

        # data of the summary file
        self.constrain = parser.ConstrainParser(data=summary).to_xarray()
        self.tT_history = parser.TtHistoryParser(data=summary).to_xarray()
        self.tT_pred = parser.TtPredParser(data=summary, sample_list=self.samples_list).to_xarray()
        self.He = parser.HeAgeParser(data=summary).to_xarray()
        self.FT = parser.FTAgeParser(data=summary).to_xarray()
        self.FT_length = parser.FTLengthParser(data=summary).to_xarray()

        # optional files
        self.grid = None if tto_fix is None else parser.GridHistoryParser(data=tto_fix).to_xarray()
        self.resample = None if hierarchical is None else parser.ResampleParser(data=hierarchical).to_xarray()

        self._update_eU()

    # ------------------------------------------------------------------
    # post-traitement
    # ------------------------------------------------------------------
    def _update_eU(self):
        """Resample -> cinétique FT (FT_kin_) et eU initial des cristaux (eU_tab_) de chaque échantillon.

        On prend l'itération de meilleure vraisemblance. Pour chaque cristal, le resample donne un
        pourcentage de variation de l'eU : eU initial = eU du modèle Max Like / (1 + pourcentage / 100).
        La jointure He <-> resample se fait par échantillon (nom pour He, identifiant pour resample),
        et non plus par ordre d'apparition.
        """
        if self.resample is None:
            return

        likelihood = self.resample["likelihood"].values          # (iteration_nb,)
        ft_kin = self.resample["ft_kin"].values                  # (sample, iteration_nb)
        he_kin = self.resample["he_kin"].values                  # (sample, he, iteration_nb)
        best = int(numpy.nanargmax(likelihood))

        he_names, he_eu = [], None
        if self.He is not None and "max_like" in list(self.He["model"].values):
            he_names = list(self.He["echantillon"].values)
            he_eu = self.He["eu"].values[list(self.He["model"].values).index("max_like")]   # (echantillon, crystal_nb)

        for sample in self.samples_list.list_summary_samples():
            i = sample.id_
            sample.FT_kin_ = float(ft_kin[i, best])

            percent = he_kin[i, :, best]                          # un pourcentage par cristal (NaN si absent)
            has_he = ~numpy.isnan(percent)
            if percent.size == 0 or not has_he[0]:                # pas de données He pour cet échantillon
                continue

            if sample.clean_name_ not in he_names:
                warnings.warn(f"Resample : cristaux He pour '{sample.clean_name_}' mais aucun résultat He de ce nom")
                continue
            eu_model = he_eu[he_names.index(sample.clean_name_)]  # (crystal_nb,)
            if len(eu_model) < has_he.sum():
                warnings.warn(f"Resample : {has_he.sum()} cristaux pour '{sample.clean_name_}', {len(eu_model)} dans les résultats He")
            sample.eU_tab_ = [float(eu_model[j]) / (1 + float(percent[j]) / 100)
                              for j in numpy.flatnonzero(has_he) if j < len(eu_model)]

    # ------------------------------------------------------------------
    # échange de données (ex. entre un thread de calcul et l'interface)
    # ------------------------------------------------------------------
    def to_dict(self):
        """Toutes les données dans un dict, relisible par update_data()."""
        data = {'info_list': self.info_list, 'samples_list': self.samples_list, 'color_list': self.color_list}
        data.update({name: getattr(self, name) for name in self.TABLES})
        return data

    def update_data(self, data):

        self.info_list = data['info_list']
        self.samples_list = data['samples_list']
        self.color_list = data['color_list']

        for name in self.TABLES:
            setattr(self, name, data.get(name))

    def __repr__(self):
        present = [name for name in self.TABLES if getattr(self, name) is not None]
        n_sample = 0 if self.samples_list is None else self.samples_list.get_summary_len()
        return f"RInversion({n_sample} samples; tables: {', '.join(present) or 'none'})"


class RForward:
    
    def __init__(self, *,data=None):
        
        self.info_list = {}
        self.sample_list = {}
        self.color_list = []
        
        self.tabl_tT = DataArray()
        self.tabl_tT_vertical = DataArray()
        
        self.tabl_He = DataArray()
        
        self.tabl_FT = DataArray()
        
        self.tabl_LFT = DataArray()

        
        if data is not None: self.set_data(data)
        
    
    def set_data(self, data):
        
        self.info_list = data['info_list']
        
class Sample:
    
    def __init__(self, summary_name, filepath, ID, color):
        
        path_obj = Path(filepath)
        self.filepath_ = filepath
        self.folder_ = str(path_obj.parent)
        
        self.name_ = str(path_obj.name).replace('.txt','')
        self.clean_name_ = utils.clean_name(self.name_)
        self.id_ = ID
        
        self.parent_ = summary_name
        
        self.color_ = color
        
        #additionnal data
        self.FT_kin_ = None
        self.eU_tab_ = None
        self.max_time_ = None
    
    def __repr__(self):
        return 'sample = ' + self.name_ + '\n - clean_name : ' + self.clean_name_ + '\n - summary : ' + self.parent_ + '\n - id : ' + self.id_
    
    
class SampleList:

    def __init__(self, summary_name):
        self.summary_name_ = summary_name
        self.samples_: list[Sample] = []

    def add_sample(self, filepath, ID, tab_color):
        # vérifie si un sample avec le même nom existe déjà
        for sample in self.samples_:
            if sample.filepath_ == filepath:
                sample.parent_ = self.summary_name_
                return
        # sinon ajout
        self.samples_.append(Sample(self.summary_name_, filepath, ID, tab_color[0]))
        #remove the color as is use
        tab_color.pop(0)

    def get_sample_by_name(self, name):
        for sample in self.samples_:
            if sample.name_ == name and sample.parent_ == self.summary_name_ :
                return sample
            
        return None
    
    def get_sample_by_clean_name(self, clean_name):
        
        for sample in self.samples_:
            print(clean_name + ' vs ' + sample.clean_name_)
            if sample.clean_name_ == clean_name and sample.parent_ == self.summary_name_ :
                return sample
            
        return None

    def get_sample_by_id(self, ID):
        for sample in self.samples_:
            if sample.id_ == ID and sample.parent_ == self.summary_name_ :
                return sample
            
        return None
        
    def get_name_by_id(self, ID):
        for sample in self.samples_:
            if sample.id_ == ID and sample.parent_ == self.summary_name_ :
                return sample.clean_name_
            
        return None
    
    def get_color_by_name(self, clean_name):
        for sample in self.samples_:
            if sample.clean_name_ == clean_name and sample.parent_ == self.summary_name_ :
                return sample.color_
            
        return None
    
    def get_color_by_id(self, ID):
        for sample in self.samples_:
            if sample.id_ == ID and sample.parent_ == self.summary_name_ :
                return sample.color_
            
        return None
    
    def get_tabeU_by_id(self, ID):
        for sample in self.samples_:
            if sample.id_ == ID and sample.parent_ == self.summary_name_ :
                return sample.eU_tab_
            
        return None
    
    def get_summary_len(self):
        n = 0
        for sample in self.samples_:
            if sample.parent_ == self.summary_name_ :
                n += 1
                
        return n
    
    def get_max_time_summary(self):
        n = -1
        for sample in self.samples_:
            if sample.parent_ == self.summary_name_ and sample.max_time_ > n :
                n = sample.max_time_
        return n
    
    def list_summary_samples(self):
        summary_samples : list[Sample] = []
        for sample in self.samples_:
            if sample.parent_ == self.summary_name_ :
                summary_samples.append(sample)
        
        return summary_samples
  
    def __repr__(self):
        return 'actual summary = ' + self.summary_name_ + '\n - nb of sample : ' + str(len(self.samples_))
  
    
if __name__ == "__main__" :
    
    
    # parent = "test.txt"
    
    # file_path = "D:/QTQt/Modelisation - QTQt/McClure - publication/Data - AHe ZHe AFT - rmr0 a 0/Anderson (Gerin).txt"
    # ID = 0 
    
    # test = Sample(parent,file_path,ID)
    
    test = RInversion()