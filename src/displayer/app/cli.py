# -*- coding: utf-8 -*-
"""
Created on Mon Oct 13 17:09:44 2025

@author: Alexis
"""

# general lib
import os
from pathlib import Path

# figure lib
from matplotlib.pyplot import figure

# internal lib
from displayer.data.datatypes import RInversion
from displayer.plotting.customfig import InverseFig, ResampleFig, ChainFig
from displayer.plotting import plotter
from displayer.core import savers


# GENERAL FUNCTION TO PROCESS FILES
def process_one_file(filepath, export_paths, figure_param, *, color_list=None, samples_list=None, font_size = 11):
    
    # copie locale : figure_param est partagé entre les fichiers et ne doit pas être modifié
    figure_param = dict(figure_param)
            
    # SECURITY
    if figure_param['chemin'] == 'heatmap' and figure_param['main_sample'] == 'all':
        figure_param['main_sample'] = 'oldest'

    # OPEN AND PROCESS FILE (DIRECTLY IN THE CLASS)
    # read and parse the QTQt summary file to usable xarray Datasets (one attribute per table)
    data_inversion = RInversion(filepath=filepath, color_list=color_list, samples_list=samples_list)

    # handle detrital/vertical data : 'oldest' = id of the sample with the oldest t(T) path
    if figure_param["main_sample"] == "oldest":
        summary_samples = data_inversion.samples_list.list_summary_samples()
        figure_param["main_sample"] = max(summary_samples, key=lambda sample: sample.max_time_).id_
    
    # chaîne sans posterior (tempering) : couleur et ordre des chemins selon la likelihood
    if 'all' in figure_param['chemin']:
        figure_param['hist_color'], figure_param['classement'] = plotter.posterior_options(
            data_inversion.tT_history, figure_param.get('chain', -1),
            figure_param['hist_color'], figure_param['classement'])
    
    # CONTRUIRE LA FIGURE
    displayer_figure = figure(FigureClass=InverseFig)
    #displayer_figure.show()

    # AFFICHER LA FIGURE PRINCIPAL
    displayer_figure.plot_iteration(data_inversion.tT_history, data_inversion.info_list,
                                    chain=figure_param.get('chain', -1))
    displayer_figure.plot_pred_ages(data_inversion.He, data_inversion.FT,
                                   data_inversion.samples_list,
                                   model=figure_param['model'])
    displayer_figure.plot_LFT(data_inversion.FT_length, data_inversion.samples_list,
                              model=figure_param['model'])
    displayer_figure.plot_histoire(data_inversion.tT_history, data_inversion.tT_pred, data_inversion.constrain,
                                   sample_list=data_inversion.samples_list,
                                   grid=data_inversion.grid,
                                   parameters=figure_param,
                                   )
    displayer_figure.plot_time_scale(niveau=figure_param['niveau'])
    displayer_figure.add_hist_information(data_inversion.info_list)
    displayer_figure.add_plotted_information(figure_param)
    displayer_figure.add_samples(data_inversion.samples_list)
    displayer_figure.canvas.draw()

    # AFFICHER LA FIGURE SECONDAIRE
    if data_inversion.resample is not None:
        resample_figure = figure(FigureClass=ResampleFig)
        resample_figure.plot_resample(data_inversion.resample, data_inversion.samples_list)
        resample_figure.canvas.draw()
        
    # FIGURE DES CHAÎNES PARALLÈLES (seulement s'il y a plusieurs chaînes à comparer)
    several_chains = len(set(data_inversion.tT_history["chain"].values)) > 1
    if several_chains:
        chain_figure = figure(FigureClass=ChainFig)
        chain_figure.plot_chains(data_inversion.tT_history, data_inversion.tT_pred, data_inversion.constrain,
                                 pt_chain=data_inversion.pt_chain,
                                 sample_list=data_inversion.samples_list,
                                 parameters=figure_param)
        chain_figure.add_chain_information(data_inversion.info_list)
        chain_figure.canvas.draw()
        
    # EXPORT FIGURE
    if figure_param['fig_format'] != '':       
        displayer_figure.figure.savefig(export_paths[0], bbox_inches='tight')
        if data_inversion.resample is not None:
            resample_figure.figure.savefig(export_paths[1], bbox_inches='tight')
        if several_chains:      # <nom>_resample -> <nom>_chains
            other = Path(export_paths[1])
            chain_path = other.with_name(other.stem.removesuffix('resample') + 'chains' + other.suffix)
            chain_figure.savefig(chain_path, bbox_inches='tight')
        
    # EXPORT DATA
    if figure_param['tab_format'] != '':
        # list of possible export type :"ages" 'FT and He ages, "lengths" 'FT lengths, "paths" 'predicted t(T) paths
        data_inversion.export(["ages", "lengths", "paths"],
                              folder=Path(export_paths[2]).parent,
                              name="" if figure_param['grp_export'] else Path(filepath).stem,
                              file_format=figure_param['tab_format'])
    
    
    return data_inversion.color_list, data_inversion.samples_list

# %%  MAIN PROGRAMME IN CASE OF LOCAL EXECUTION (BUILT TO ALLOW ONECODE FUNCTION)
if __name__ == "__main__":
    
    # LIST OF PLOTTING OPTION, EDITH IT AS YOU NEED
    figure_param = {
        
        # EXPORT PARAMETERS
        # allow you to select output folder with navigation window (available only for gui displayer):
        'auto_save_path' : True, # True, False
        # put all exported files in a folder name after the inversion run:
        'grp_export' : False, # True, False
        # format for the exported data (empty = no export) :
        'tab_format' : '.xlsx', # '', '.csv', '.xlsx'
        # format for the exported image (empty = no export) :
        'fig_format': '', # '', ".png", ".pdf", ".svg",
        
        # t(T) paths display options :
        #type of representation
        'chemin' : 'heatmap', # 'no', 'all', 'all-downscale', 'heatmap', 'simple'
        #color and order
        'hist_color' : "Likelihood", # "Posterior"
        'colormap' : 'viridis_r', # 'viridis_r', 'cividis_r', 'jet', 'QTQt_old',...
        'classement':'Likelihood', # 'Likelihood', "Posterior", "Iteration"
                
        # parallel chains : chain to display
        # -1 = automatic (chain 0 with tempering, otherwise the chain of the max likelihood), or 0, 1, 2...
        # with tempering, chains other than 0 need the _PTchain file and have no posterior
        'chain' : -1,
        
        # multi sample parameters :
        'main_sample' : 'oldest', # int: number of the main samples,  "oldest": plot the oldest one, "all": plot all detail about samples
        
        # Prediction 
        #predicted paths to show on t(T)
        'predicted_paths' : ['Expected', 'Max Likelihood'], # list of the wanted predited plot, "Max Likelihood", "Max Posterior", "Expected", 'Max Mode'
        #predicted results (ages and FT) represented :
        'model' : 'Max Likelihood', #"Max Likelihood", "Max Posterior", "Expected"
        
        # geological time scale :
        'niveau' :"Epoch", # "Eon", "Era", "Period", "Epoch", "Superepoch", "Age"
        
        # t(T) box parameters (use it to constrain the t(T) box) :
        'gradiant' : 25, # in °/km
        'time_min' : 0, # set -1 for automatic
        'time_max' : -1, # set -1 for automatic
        'temp_min' : 0, # set -1 for automatic
        'temp_max' : -1, # set -1 for automatic

        }
            
    # LOAD FILES
    # if you have installed the gui version, you can use the following line
    filepaths = savers.get_file()
    
    # otherwise enterte a list of paths to the different files to process (only the run output)
    # current_dir = os.path.dirname(os.path.abspath(__file__))
    # parent_dir = os.path.dirname(current_dir)
    # filepaths = [parent_dir + '\examples\\test.txt']
    
    if figure_param['auto_save_path'] == False and (figure_param['tab_format'] != '' or figure_param['fig_format'] != '' ):
        export_dir = savers.get_directory(filepath = filepaths[0])
    else:
        export_dir = ''
    
    
    color_list, samples_list = None, None
    for file in filepaths:
        # init output files names
        if figure_param['fig_format'] != '' or figure_param['tab_format'] !='':
            inverse_fig, resample_fig, ages_table, lengths_table = savers.get_output_filepath(file,
                                                                                   image_format=figure_param['fig_format'],
                                                                                   table_format=figure_param['tab_format'],
                                                                                   groupe=figure_param['grp_export'],
                                                                                   autopath=figure_param['auto_save_path'],
                                                                                   folder=export_dir
                                                                                   )
            export_paths=(inverse_fig,resample_fig,ages_table,lengths_table)
        else :
            export_paths = ()
        
        color_list, samples_list = process_one_file(file, export_paths, figure_param, color_list=color_list, samples_list=samples_list)


