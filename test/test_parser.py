# -*- coding: utf-8 -*-
"""
Created on Thu Oct 15 11:50:35 2026

@author: Alexis
"""

# general lib
from pandas import read_csv
from os import path

# internal lib
from displayer.data import parser


#%% CHARGER UN FICHIER 
# load files
# filepath = savers.get_file()[0]
current_dir = path.dirname(path.abspath(__file__))
parent_dir = path.dirname(current_dir)
filepaths = [parent_dir + '\examples\\Gerin (Ginster) - 25 uncertainty (large).txt']
filepath = filepaths[0]
QTQt_summary = read_csv(filepath, sep='chaineimpossible', engine='python', encoding='latin1')

#%% info
info = parser.get_inversion_info(QTQt_summary)

#%%
data_FT_like, data_FT_post, data_FT_expect = parser.extract_FT_Ages(QTQt_summary)