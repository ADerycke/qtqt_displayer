# -*- coding: utf-8 -*-
"""
Created on Wed Oct 29 11:30:48 2025

@author: Alexis
"""


#import basic lib
import numpy

#for plotting 
from matplotlib.gridspec import GridSpec
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
from matplotlib.pyplot import rcParams


#import internal logic
from . import plotter


class InverseFig(Figure):
    
    def __init__(self, *args, **kwargs):
        super().__init__(figsize=(17, 6))
        
        self.set_chart_parameters()
        #self.tight_layout()
        self.subplots_adjust(left=0.04, right=0.96, bottom=0.1, top=0.9)
        
        #figure generale
        structure = GridSpec(
            ncols=8,
            width_ratios=[1, 0.2, 1, 0.6, 1, 1, 1, 0.05],
            nrows=6,
            height_ratios=[0.2, 1, 1, 1, 1, 1],
        )
        
        #add chart sub plot
        self.subplot_FT = self.add_subplot(structure[1:3, 0])
        self.subplot_FT_bis =self.subplot_FT.twinx()
         
        self.subplot_like = self.add_subplot(structure[1, 2])
        self.subplot_post = self.add_subplot(structure[2, 2])
        self.subplot_age = self.add_subplot(structure[3:5, 2])
         
        self.subplot_history = self.add_subplot(structure[1:5, 4:7])
        self.subplot_history_bis =self.subplot_history.twinx()
        self.subplot_timescale = self.add_subplot(structure[0, 4:7], sharex=self.subplot_history)
         
        self.subplot_hist_legen = self.add_subplot(structure[1:5, 7])
         
         #add info sub plot
        self.subplot_samples = self.add_subplot(structure[3:, 0])
        self.subplot_plot_parameters = self.add_subplot(structure[5, 1])
        self.subplot_hist_parameters = self.add_subplot(structure[5, 3:7])
        
        #store information
        self.tT_min_time = -1
        self.tT_max_time = -1
        
        #update layout
        self.init_layout()

    def set_chart_parameters(self, *, font_size = 11):

        params = {
                 'legend.title_fontsize': font_size + 2,
                 'legend.fontsize': font_size,
                 'axes.labelsize': font_size,
                 'axes.titlesize':font_size + 2,
                 'xtick.labelsize':font_size - 2,
                 'ytick.labelsize':font_size - 2,
                 
                 'font.size':font_size - 2,
                 'font.family':'sans-serif',
                 'font.sans-serif':'DejaVu Sans',
                 'font.serif' :'DejaVu Serif',
                 
                 "axes.titlecolor": "black",
                 "axes.labelcolor": "black",
                 "xtick.color": "black",
                 "ytick.color": "black",
                 
                 #'figure.dpi': 300,
                 }
        rcParams.update(params)
 
    def init_layout(self):
        # chart layout
        plotter.layout_iteration([self.subplot_like, self.subplot_post])
        plotter.layout_pred_ages(self.subplot_age)
        plotter.layout_LFT([self.subplot_FT, self.subplot_FT_bis])
        plotter.layout_history([self, self.subplot_history, self.subplot_history_bis, self.subplot_hist_legen])
        plotter.layout_time_scale(self.subplot_timescale)
        
        plotter.layout_informations(self.subplot_samples)
        plotter.layout_informations(self.subplot_plot_parameters)
        plotter.layout_informations(self.subplot_hist_parameters)
        
    def plot_iteration(self, *args, **kwargs):
        plotter.plot_iteration([self.subplot_like, self.subplot_post], *args, **kwargs)
        
    def plot_pred_ages(self, *args, **kwargs):
        plotter.plot_pred_ages(self.subplot_age, *args, **kwargs)
    
    def plot_LFT(self, *args, **kwargs):
        plotter.plot_LFT([self.subplot_FT, self.subplot_FT_bis], *args, **kwargs)
        
    def plot_histoire(self, *args, **kwargs):
        plotter.plot_histoire([self, self.subplot_history, self.subplot_history_bis, self.subplot_hist_legen], *args, **kwargs)
    
    def plot_time_scale(self,  *args, **kwargs):
        plotter.plot_time_scale(self.subplot_timescale, time_min=self.tT_min_time, time_max=self.tT_max_time ,*args, **kwargs)

    def add_hist_information(self, *args, **kwargs):
        plotter.add_hist_information(self.subplot_hist_parameters, *args, **kwargs)
    
    def add_plotted_information(self, *args, **kwargs):
        plotter.add_plotted_information(self.subplot_plot_parameters, *args, **kwargs)
    
    def add_samples(self, *args, **kwargs):
        plotter.add_samples(self.subplot_samples, *args, **kwargs)
               
        
class ResampleFig(Figure):
    
    def __init__(self, *args, num_graphs=2, font_size=11, **kwargs):
        super().__init__(figsize=(10, num_graphs * 3))
        
        self.set_chart_parameters()
        #self.tight_layout()
        
        self.num_graphs = num_graphs
        self.font_size = font_size
        self.axs = self.subplots(self.num_graphs, 1, sharex=True)
        
        self.linestyles = ['-', '--', '-.', ':',
                      (0, (5, 1)),
                      (0, (3, 5, 1, 5)),
                      (0, (5, 5)),
                      (0, (3, 1, 1, 1)), 
                      (0, (1, 1)),
                      (0, (5, 10))
                      ]
    
    def set_chart_parameters(self, *, font_size = 11):
        params = {
                 'legend.title_fontsize': font_size + 2,
                 'legend.fontsize': font_size,
                 'axes.labelsize': font_size,
                 'axes.titlesize':font_size + 2,
                 'xtick.labelsize':font_size - 2,
                 'ytick.labelsize':font_size - 2,
                 'font.size':font_size - 2,
                 "axes.titlecolor": "black",
                 "axes.labelcolor": "black",
                 "xtick.color": "black",
                 "ytick.color": "black",
                 
                 #'figure.dpi': 300,
                 }
        rcParams.update(params)
        
    def update_size(self, num_graphs):
        self.num_graphs = num_graphs
        self.clf()
        
        self.set_chart_parameters()
        #self.tight_layout()
        
        self.set_size_inches(10, self.num_graphs * 3, forward=True)
        self.axs = self.subplots(self.num_graphs, 1, sharex=True)
        
                
    def plot_resample(self, resample, sample_list):
        """resample : Dataset (sample, he, iteration_nb) produit par ResampleParser."""
        
        iteration = resample["iteration"].values.astype(int)
        likelihood = resample["likelihood"].values
        ft_kin = resample["ft_kin"].values               # (sample, iteration_nb)
        he_kin = resample["he_kin"].values               # (sample, he, iteration_nb) : variation de l'eU en %
        nb_he = resample["nb_he"].values.astype(int)     # (sample,)
        num_sample = len(nb_he)

        # un graphique pour la vraisemblance, un pour la cinétique FT, puis un par échantillon avec des données He
        num_graphs = 2 + int((nb_he > 0).sum())
        if num_graphs != self.num_graphs :
            self.update_size(num_graphs)

        #premier graph likelihood
        graph_pos = 0
        self.axs[graph_pos].plot(iteration, likelihood, linestyle='-', color='red', linewidth = 0.5)
        self.axs[graph_pos].set_ylabel('likelihood')

        #deuxieme graph FT kin
        graph_pos = 1
        for i in range(num_sample):
            self.axs[graph_pos].plot(iteration, ft_kin[i], linestyle="-", color=sample_list.get_color_by_id(i))
        self.axs[graph_pos].set_ylabel('FT kinetic\nparameters')
        
        # Boucle sur chaque échantillon
        for i in range(num_sample):
            
            if nb_he[i] > 0 :
                graph_pos = 1 + graph_pos
                # eU initial de chaque cristal (dans l'ordre des cristaux ayant un resample)
                tab_eU_tempo = sample_list.get_tabeU_by_id(i)
                crystals = [j for j in range(he_kin.shape[1]) if not numpy.isnan(he_kin[i, j]).all()]

                for k, j in enumerate(crystals):
                    if tab_eU_tempo is None or k >= len(tab_eU_tempo):
                        continue
                    y_bis = tab_eU_tempo[k] * (1+(he_kin[i, j]/100))

                    # Tracer la courbe dans le subplot correspondant à l'échantillon
                    self.axs[graph_pos].plot(iteration, y_bis, linestyle=self.linestyles[j % len(self.linestyles)], color=sample_list.get_color_by_id(i))

                # Ajouter des labels et une légende à chaque subplot
                sample = sample_list.get_sample_by_id(i)
                self.axs[graph_pos].set_ylabel(sample.name_ + '\neU [ppm]')
        
        for i in range(num_graphs):
            # Masquer les axes x de tous les subplots sauf le premier et le dernier
            self.axs[i].spines['bottom'].set_visible(False)
            self.axs[i].spines['top'].set_visible(False)
            self.axs[i].xaxis.set_tick_params(which='major', direction='inout', length=5, width=1, 
                                     color='black', labelcolor='black', top=True, bottom=True)
            self.axs[i].xaxis.set_tick_params(which='minor', direction='in', length=2, width=0.5, 
                                     color='black', labelcolor='black', top=True, bottom=True)
            self.axs[i].yaxis.set_tick_params(which='major', direction='inout', length=5, width=1, 
                                     color='black', labelcolor='black', left=True, right=True)
            self.axs[i].yaxis.set_tick_params(which='minor', direction='in', length=2, width=0.5, 
                                     color='black', labelcolor='black', left=True, right=True)
            
            if i == 0 : 
                self.axs[i].spines['bottom'].set_visible(True)
                self.axs[i].spines['top'].set_visible(True) 
                self.axs[i].set_xlabel('iteration')
                self.axs[i].xaxis.set_label_position('top')
            elif i == 1:
                self.axs[i].get_xaxis().set_visible(True)
                self.axs[i].xaxis.set_label_position('top')
                self.axs[i].spines['top'].set_visible(True)
                self.axs[i].tick_params(axis='x', labeltop=True, labelbottom=False)
                self.axs[i].xaxis.set_major_formatter(FuncFormatter(lambda x, p: '{:,}'.format(int(x)).replace(",", " ")))
            elif i == num_graphs - 1:  # Le dernier subplot
                self.axs[i].get_xaxis().set_visible(True)
                self.axs[i].xaxis.set_label_position('bottom')
                self.axs[i].spines['bottom'].set_visible(True)
                self.axs[i].set_xlabel('iteration')
                self.axs[i].tick_params(axis='x', labeltop=False, labelbottom=True)
                self.axs[i].xaxis.set_major_formatter(FuncFormatter(lambda x, p: '{:,}'.format(int(x)).replace(",", " ")))


class ChainFig(Figure):
    
    def __init__(self, *args, num_chain=2, font_size=11, **kwargs):
        self.num_chain = num_chain
        self.num_graphs = num_chain + 1
        super().__init__(figsize=(10, self.num_graphs * 3))
        
        self.set_chart_parameters()
        #self.tight_layout()
        
        
        self.font_size = font_size

    
    def set_chart_parameters(self, *, font_size = 11):
        params = {
                 'legend.title_fontsize': font_size + 2,
                 'legend.fontsize': font_size,
                 'axes.labelsize': font_size,
                 'axes.titlesize':font_size + 2,
                 'xtick.labelsize':font_size - 2,
                 'ytick.labelsize':font_size - 2,
                 'font.size':font_size - 2,
                 "axes.titlecolor": "black",
                 "axes.labelcolor": "black",
                 "xtick.color": "black",
                 "ytick.color": "black",
                 
                 #'figure.dpi': 300,
                 }
        rcParams.update(params)
        
    def update_size(self, num_chain):
        self.num_chain = num_chain
        self.num_graphs = num_chain + 1
        self.clf()
        
        self.set_chart_parameters()
        #self.tight_layout()
        
        self.set_size_inches(10, self.num_graphs * 3, forward=True)
        self.axs = self.subplots(self.num_graphs, 1, sharex=True)
        
                
    def plot_resample(self, resample, sample_list):
        """resample : Dataset (sample, he, iteration_nb) produit par ResampleParser."""