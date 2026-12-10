# -*- coding: utf-8 -*-
"""
Created on Wed Oct 29 11:30:48 2025

@author: Alexis
"""


#import basic lib
import warnings

import numpy

#for plotting 
from matplotlib.gridspec import GridSpec
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter
from matplotlib.lines import Line2D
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
    """Figure annexe des chaînes parallèles :
        - la likelihood de toutes les chaînes en deux graphiques (burn-in | suite), de largeurs
          proportionnelles au nombre d'itérations ;
        - un bandeau d'information (add_chain_information) ;
        - un graphique t(T) par chaîne, axes du temps partagés, chemins ordonnés par itération,
          avec une même échelle de couleur.
    La taille suit le nombre de chaînes (update_size, aussi destiné à l'interface graphique).
    """
    
    WIDTH = 10              # pouces
    HEIGHT_LIKE = 3
    HEIGHT_INFO = 1         # minimum ; grandit avec le nombre de taux d'échange (info_height)
    HEIGHT_CHAIN = 3
    SPINE_COLOR = '0.65'    # bords haut et bas des graphiques t(T)
    LIKE_GAP = 0.03         # espace entre les deux graphiques de likelihood (part des itérations)
    
    # utilisés quand `parameters` ne les donne pas
    DEFAULTS = {'chemin': 'all', 'hist_color': 'Likelihood', 'colormap': 'viridis_r', 'gradiant': 30,
                'time_min': 0, 'time_max': -1, 'temp_min': 0, 'temp_max': -1, 'main_sample': 'all'}
    
    def __init__(self, *args, num_chain=2, font_size=11, **kwargs):
        super().__init__(figsize=(self.WIDTH, self.HEIGHT_LIKE + self.legend_height(num_chain)
                                  + self.info_height(num_chain) + num_chain * self.HEIGHT_CHAIN),
                         layout='constrained')      # reste lisible quand le canvas est redimensionné
        self.font_size = font_size
        self.update_size(num_chain)
    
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
        
    @classmethod
    def info_height(cls, num_chain):
        """Hauteur du bandeau d'information (pouces) : une ligne par paire de chaînes voisines."""
        return max(cls.HEIGHT_INFO, 0.55 + 0.22 * (num_chain - 1))
    
    @staticmethod
    def legend_height(num_chain):
        """Hauteur de la légende des chaînes (pouces) : 3 chaînes par ligne."""
        return 0.12 + 0.2 * -(-num_chain // 3)
    
    def update_size(self, num_chain):
        """Reconstruit les graphiques (vides) et la taille de la figure pour `num_chain` chaînes."""
        self.num_chain = num_chain
        self.num_graphs = num_chain + 1
        self.clf()
        
        self.set_chart_parameters(font_size=self.font_size)
        heights = [self.HEIGHT_LIKE, self.legend_height(num_chain), self.info_height(num_chain)] \
            + [self.HEIGHT_CHAIN] * num_chain
        self.set_size_inches(self.WIDTH, sum(heights), forward=True)
        
        # 2e colonne : échelle de couleur commune aux graphiques t(T)
        structure = GridSpec(len(heights), 2, figure=self, width_ratios=[1, 0.025], height_ratios=heights)

        # likelihood en deux graphiques côte à côte (burn-in | suite) séparés par un espace ; leurs
        # largeurs suivent le nombre d'itérations (set_likelihood_widths). Dessous, une ligne sans
        # axes visibles porte la légende des chaînes.
        self.subplot_like_legend = self.add_subplot(structure[1, 0])
        self.subplot_like_legend.axis('off')
        self.like_grid = structure[0, 0].subgridspec(1, 3, width_ratios=[1, self.LIKE_GAP, 1], wspace=0)
        self.subplot_like = [self.add_subplot(self.like_grid[0, 0]), self.add_subplot(self.like_grid[0, 2])]
        self.subplot_chain_parameters = self.add_subplot(structure[2, 0])
        plotter.layout_informations(self.subplot_chain_parameters)
        self.subplot_history = []
        for i in range(num_chain):
            shared = self.subplot_history[0] if i else None
            self.subplot_history.append(self.add_subplot(structure[i + 3, 0], sharex=shared))
        self.subplot_history_bis = [axe.twinx() for axe in self.subplot_history]
        for axe in self.subplot_history_bis:        # requis par plot_histoire, mais pas d'échelle Depth ici
            axe.set_visible(False)
        self.subplot_hist_legen = self.add_subplot(structure[3:, 1])
        self.axs = self.subplot_like + self.subplot_history

    def set_likelihood_widths(self, n_burn=None, n_post=1):
        """Largeur des deux graphiques de likelihood proportionnelle à leur nombre d'itérations
        (n_burn None ou 0 : pas de burn-in, le graphique de gauche et l'espace disparaissent)."""
        if not n_burn:
            self.like_grid.set_width_ratios([1e-3, 1e-3, 1])
        else:
            self.like_grid.set_width_ratios([n_burn, self.LIKE_GAP * (n_burn + n_post), n_post])

    def add_chain_information(self, *args, **kwargs):
        """À appeler après plot_chains, qui peut reconstruire la figure (update_size)."""
        plotter.add_chain_information(self.subplot_chain_parameters, *args, **kwargs)
        
    def plot_chains(self, tT_history, tT_pred, constrain, *, pt_chain=None, sample_list=None, parameters=None):
        """tT_history : chemins après burn-in de toutes les chaînes ; pt_chain : idem avec le burn-in
        et les échanges (None sans fichier _PTchain). parameters : le même dict que pour la figure
        principale (chemin 'all-downscale', hist_color, colormap, limites t(T), gradiant)."""
        
        param = dict(self.DEFAULTS, **(parameters or {}))
        chains = [int(k) for k in numpy.unique(tT_history["chain"].values)]
        if len(chains) != self.num_chain:
            self.update_size(len(chains))
        
        history = tT_history if pt_chain is None else pt_chain
        temperatures = history.attrs.get("temperatures", ())
        burn_in_end = tT_history["step"].values.min()
        plotter.plot_chain_likelihood(*self.subplot_like, history, burn_in_end=burn_in_end,
                                      plot_legend=self.subplot_like_legend)
        burn, post = (numpy.diff(axe.get_xlim())[0] for axe in self.subplot_like)
        self.set_likelihood_widths(burn if self.subplot_like[0].get_visible() else None, post)
        
        # une seule échelle de couleur : likelihood si une des chaînes n'a pas de posterior
        color = param['hist_color']
        with_post = {k: plotter.has_posterior(tT_history, k) for k in chains}
        if 'Post' in color and not all(with_post.values()):
            warnings.warn("Chaînes sans posterior : les chemins des chaînes sont colorés par la likelihood")
            color = 'Likelihood'
        values = tT_history['posterior' if 'Post' in color else 'likelihood'].values
        
        # mêmes limites pour toutes les chaînes
        limits = {key: param[key] for key in ('time_min', 'time_max', 'temp_min', 'temp_max')}
        for key, variable in (('time_max', 'time'), ('temp_max', 'temp')):
            if limits[key] == -1:
                limits[key] = float(numpy.nanmax(tT_history[variable].values)) * 1.05
        
        options = dict(param, **limits, hist_color=color, classement='Iteration', predicted_paths=[],
                       chemin='all-downscale' if 'downscale' in param['chemin'] else 'all')
        for axe, axe_bis, k in zip(self.subplot_history, self.subplot_history_bis, chains):
            plotter.plot_histoire([self, axe, axe_bis, self.subplot_hist_legen], tT_history, tT_pred, constrain,
                                  sample_list=sample_list, legend=False,
                                  color_range=(numpy.nanmin(values), numpy.nanmax(values)),
                                  parameters=dict(options, chain=k))
            line_color, style = plotter.chain_style(k)
            label = plotter.chain_label(k, temperatures) + ('' if with_post[k] else ' - no posterior')
            axe.legend(handles=[Line2D([], [], color=line_color, linestyle=style, linewidth=2, label=label)],
                       loc='upper left', bbox_to_anchor=(0, 1), frameon=True, fontsize='small')
        
        # temps gradué en haut du 1er graphique et en bas du dernier
        for axe in self.subplot_history:
            axe.tick_params(axis='x', which='both', top=True, bottom=True, labeltop=False, labelbottom=False,
                            color=self.SPINE_COLOR)
            for side in ('top', 'bottom'):
                axe.spines[side].set_visible(True)
                axe.spines[side].set_color(self.SPINE_COLOR)
        first, last = self.subplot_history[0], self.subplot_history[-1]
        first.tick_params(axis='x', labeltop=True)
        first.set_xlabel('Time [Ma]')
        first.xaxis.set_label_position('top')
        last.tick_params(axis='x', labelbottom=True)
