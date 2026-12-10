# IMPORT LIBRARY

#basic librairy
import warnings

import numpy

#for plotting 
from matplotlib.ticker import FuncFormatter, MultipleLocator
from matplotlib.lines import Line2D
from matplotlib.collections import LineCollection
from matplotlib.patches import Rectangle, Patch
from matplotlib.colors import LinearSegmentedColormap, Normalize, to_rgba

from scipy.interpolate import UnivariateSpline
from pyrolite.util.time import Timescale

#internal lib
from . import utils


# === HELPERS : lecture des Dataset produits par les parseurs ===

MODEL_KEYS = {"like": "max_like", "post": "max_post", "expect": "expected", "mode": "max_mode"}

def model_key(model):
    """'Max Likelihood' / 'Max Posterior' / 'Expected' (ou 'like', 'post'...) -> nom dans la dimension 'model'."""
    text = str(model).lower()
    for part, key in MODEL_KEYS.items():
        if part in text:
            return key
    return "max_like"


def _model_values(dataset, variable, key):
    """Tableau numpy de `variable` pour un modèle : (echantillon, ...) ; None si le modèle est absent."""
    models = list(dataset["model"].values)
    if key not in models:
        return None
    return dataset[variable].values[models.index(key)]


def _trim(time, temp):
    """Chemin (n, 2) sans les points de remplissage NaN."""
    ok = ~(numpy.isnan(time) | numpy.isnan(temp))
    return numpy.column_stack((time[ok], temp[ok]))


def selected_chain(tT_history, chain=-1):
    """Numéro de la chaîne affichée. chain = -1 (automatique) : la chaîne 0 avec parallel tempering,
    sinon celle qui contient la likelihood maximale."""
    if int(chain) != -1:
        return int(chain)
    if "chain" not in tT_history or tT_history.attrs.get("tempering", 0):
        return 0
    return int(tT_history["chain"].values[numpy.nanargmax(tT_history["likelihood"].values)])


def _chain_rows(tT_history, chain):
    """Lignes de tT_history qui appartiennent à la chaîne `chain` (toutes sans variable 'chain')."""
    if "chain" not in tT_history:
        return numpy.arange(len(tT_history["step"].values))
    chain = selected_chain(tT_history, chain)
    chains = tT_history["chain"].values
    rows = numpy.flatnonzero(chains == chain)
    if rows.size == 0:
        available = ", ".join(str(int(n)) for n in numpy.unique(chains))
        raise ValueError(f"Chaîne {chain} absente (disponibles : {available}). "
                         "Avec tempering, les autres chaînes demandent le fichier _PTchain du même run.")
    return rows


def has_posterior(tT_history, chain=-1):
    """False pour une chaîne dont le posterior n'est pas calculé (tempering, température différente de 1)."""
    return bool(numpy.isfinite(tT_history["posterior"].values[_chain_rows(tT_history, chain)]).any())


def posterior_options(tT_history, chain, color, classement):
    """(color, classement) utilisables pour la chaîne : sans posterior, 'Posterior' devient 'Likelihood'."""
    if has_posterior(tT_history, chain) or not ('Post' in color or 'Post' in classement):
        return color, classement
    warnings.warn("Pas de posterior pour cette chaîne : couleur et ordre des chemins selon la likelihood")
    return tuple('Likelihood' if 'Post' in key else key for key in (color, classement))


# === FIG : plot_iteration === plot_iteration(tT_history, info_list, chain=-1):

def plot_iteration(plot_list, tT_history, info_list, *, chain=-1):
    """Likelihood et posterior par itération d'une seule chaîne (`chain`, voir selected_chain).

    Sans posterior pour la chaîne, son graphe est masqué et la likelihood est tracée en gris."""
    
    # == detail graph ==
    plot_like = plot_list[0]
    plot_post = plot_list[1]
    
    chain = selected_chain(tT_history, chain)
    rows = _chain_rows(tT_history, chain)
    step = tT_history["step"].values[rows]
    with_post = has_posterior(tT_history, chain)
    like_color = 'red' if with_post else 'grey'
    
    # === graphique du like ===
    plot_like.clear()
    plot_like.plot(step, tT_history["likelihood"].values[rows], color=like_color, linewidth = 0.5)
    
    # === graphique du Post ===
    plot_post.clear()
    plot_post.set_visible(with_post)
    if with_post:
        plot_post.plot(step, tT_history["posterior"].values[rows], color='blue', linewidth = 0.5)

    # Defining the label
    total_time = utils.val_to_time_str(info_list['time total'])
    several = info_list.get('Number of chains', 1) > 1 or (
        "chain" in tT_history and len(numpy.unique(tT_history["chain"].values)) > 1)
    layout_iteration(plot_list, total_time = total_time, like_color = like_color,
                     chain = chain if several else None)
    plot_like.spines['bottom'].set_visible(not with_post)
    
    
def layout_iteration(plot_list, *, total_time = 'total time', like_color = 'red', chain = None):
    
    # == detail graph ==
    plot_like = plot_list[0]
    plot_post = plot_list[1]
    
    chain_text = '' if chain is None else f' - chain {chain}'
    plot_like.set_xlabel('Exploration info.' + ' (' + total_time +')' + chain_text)
    plot_like.xaxis.set_label_position('top') 
    
    plot_like.set_ylabel('likelihood', style='italic', color= like_color)
    plot_like.yaxis.set_label_position('right') 
    plot_like.tick_params(labelbottom=False, labeltop=True, labelleft=True, labelright=False)
    plot_like.tick_params(axis='x', labelrotation=20)
    plot_like.xaxis.set_major_formatter(FuncFormatter(lambda x, p: '{:,}'.format(int(x)).replace(",", " ")))

    # suppr border
    plot_like.spines['bottom'].set_visible(False)

    plot_like.xaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black' ,labelcolor='black' ,top=True ,bottom=True  )
    plot_like.xaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,color='black' ,labelcolor='black' ,top=True ,bottom=True  )

    plot_like.yaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black' ,labelcolor='black' ,left=True ,right=False  )
    plot_like.yaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,color='black' ,labelcolor='black' ,left=True ,right=False  )
    
    # Defining the label
    plot_post.tick_params(labelbottom=False, labeltop=False, labelleft=True, labelright=False )
    # Defining the label
    plot_post.set_ylabel('posterior', style='italic', color= 'blue')
    plot_post.yaxis.set_label_position('right') 
    plot_post.spines['bottom'].set_visible(True)
    plot_post.spines['top'].set_visible(False)
    
    plot_post.xaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black' ,labelcolor='black' ,bottom=True ,top=False  )
    plot_post.xaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,color='black' ,labelsize='10' ,labelcolor='black' ,bottom=True ,top=False  )

    plot_post.yaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black' ,labelcolor='black' ,left=True ,right=False  )
    plot_post.yaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,color='black' ,labelcolor='black' ,left=True ,right=False  )



# === FIG : plot_chain_likelihood(history) === likelihood de toutes les chaînes (figure des chaînes)

# palette Okabe-Ito (lisible par les daltoniens), sans le jaune, trop pâle sur fond blanc
CHAIN_COLORS = ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#56B4E9', '#D55E00', '#000000']

def chain_style(chain):
    """(couleur, type de trait) d'une chaîne : 7 couleurs, puis les mêmes en tirets."""
    return CHAIN_COLORS[chain % len(CHAIN_COLORS)], ('-', '--', ':')[chain // len(CHAIN_COLORS) % 3]


def chain_label(chain, temperatures=()):
    if chain < len(temperatures) and numpy.isfinite(temperatures[chain]):
        return f"chain {chain} (T = {temperatures[chain]:.3f})"
    return f"chain {chain}"


def plot_chain_likelihood(plot_burn, plot_post, history, *, burn_in_end=None, plot_legend=None):
    """Likelihood de toutes les chaînes, en deux graphiques aux échelles Y indépendantes :
    le burn-in (plot_burn) et la suite (plot_post), car leurs variations sont très différentes.
    Les limites en X se touchent : leur écart est le nombre d'itérations de chaque partie.

    history : Dataset (iteration, point) avec toutes les chaînes (pt_chain, ou tT_history sans
    _PTchain). burn_in_end : première itération après le burn-in (None : pas de burn-in, plot_burn
    est alors masqué). plot_legend : axe réservé à la légende (par défaut, sous plot_post).
    Les échanges entre chaînes ne sont pas tracés (un tous les 100 itérations : illisible sur les
    longs runs). Avec tempering, la chaîne 0 (principale) est plus épaisse, par-dessus les autres."""

    for axe in (plot_burn, plot_post):
        axe.clear()
    chain = history["chain"].values.astype(int)
    step = history["step"].values
    likelihood = history["likelihood"].values
    temperatures = history.attrs.get("temperatures", ())

    has_burn = burn_in_end is not None and step.min() < burn_in_end
    cut = burn_in_end if has_burn else step.min()           # première itération du 2e graphique

    for k in (int(v) for v in numpy.unique(chain)):
        rows = numpy.flatnonzero(chain == k)
        rows = rows[numpy.argsort(step[rows], kind="stable")]
        x, y = step[rows], likelihood[rows]
        color, style = chain_style(k)
        main = k == 0 and bool(history.attrs.get("tempering", 0))
        for axe, part in ((plot_burn, x < cut), (plot_post, x >= cut)):
            if part.any():
                axe.plot(x[part], y[part], color=color, linestyle=style, linewidth=2 if main else 0.8,
                         label=chain_label(k, temperatures), zorder=3 - 0.01 * k)    # chaîne 0 au-dessus

    plot_post.set_xlim(cut - 0.5, step.max() + 0.5)
    for axe in (plot_burn, plot_post):
        axe.set_in_layout(axe is plot_post or has_burn)
    plot_burn.set_visible(has_burn)
    if has_burn:
        plot_burn.set_xlim(step.min() - 0.5, cut - 0.5)

    layout_chain_likelihood(plot_burn, plot_post, plot_legend=plot_legend)


def layout_chain_likelihood(plot_burn, plot_post, *, plot_legend=None):

    has_burn = plot_burn.get_visible()
    first = plot_burn if has_burn else plot_post            # graphique qui porte l'axe Y de gauche
    first.set_ylabel('likelihood')
    plot_burn.set_xlabel('burn-in iteration')
    plot_post.set_xlabel('post burn-in iteration' if has_burn else 'iteration')
    plot_burn.set_facecolor('0.94')                         # burn-in en gris, comme avant la division

    for axe in (plot_burn, plot_post):
        axe.xaxis.set_label_position('top')
        axe.xaxis.set_major_formatter(FuncFormatter(lambda x, p: '{:,}'.format(int(x)).replace(",", " ")))
        for axis, sides in ((axe.xaxis, ('top', 'bottom')), (axe.yaxis, ('left', 'right'))):
            both = {s: True for s in sides}
            axis.set_tick_params(which='major', direction='inout', length=5, width=1, color='black', **both)
            axis.set_tick_params(which='minor', direction='in', length=2, width=0.5, color='black', **both)
        # une échelle Y par graphique, valeurs toujours à gauche : rien ne dépasse à droite de la
        # colonne, sinon la mise en page (constrained) y laisse un vide avant l'échelle de couleur
        axe.tick_params(labeltop=True, labelbottom=False, labelleft=False, labelright=False)
    plot_burn.axes.tick_params(labelleft=True, labelright=False)
    plot_post.axes.tick_params(labelleft=False, labelright=True)
        

    handles, labels = plot_post.get_legend_handles_labels()
    if handles:
        if plot_legend is None:                             # sous le graphique
            kwargs = dict(loc='upper center', bbox_to_anchor=(0.5, -0.02))
        else:                                               # dans un axe réservé à la légende
            # bbox_to_anchor explicite : pyrolite impose bbox_to_anchor=(1, 1) par défaut à Axes.legend
            # (selon sa version), ce qui décalait la légende sur le coin haut-droit de l'axe
            kwargs = dict(loc='center', bbox_to_anchor=(0.5, 0.5))
        legend = (plot_legend or plot_post).legend(handles, labels, ncols=min(len(handles), 3), frameon=False,
                                                   fontsize='small', **kwargs)
        if plot_legend is not None:
            # entièrement dans son axe : hors du calcul des marges (matplotlib 3.6 y laissait un vide
            # entre les graphiques t(T) et l'échelle de couleur)
            legend.set_in_layout(False)


# === FIG : plot_pred_ages(He, FT, sample_list) ===

CRYSTAL_MARKERS = {0: "o", 1: "D", 2: "v"}      # apatite, zircon, autre ; sinon un pixel

def plot_pred_ages(plot_age, He, FT, sample_list, *, model='like'):
    """He : Dataset (model, echantillon, crystal_nb) ; FT : Dataset (model, echantillon) ; None si absent."""
    
    plot_age.clear()
    key = model_key(model)
    
    #plot the He data
    if He is not None and key in list(He["model"].values):
        names = He["echantillon"].values
        obs, d_obs = _model_values(He, "obs_age", key), _model_values(He, "obs_age_error", key)
        pred, d_pred = _model_values(He, "pred_age", key), _model_values(He, "pred_age_error", key)
        kind = _model_values(He, "crystal_type", key)
        
        for i, nom in enumerate(names):
            color = sample_list.get_color_by_name(nom)
            for j in range(obs.shape[1]):  #obligation d'itération pour le cas où des cristaux sont différents
                if numpy.isnan(obs[i, j]) or numpy.isnan(pred[i, j]):
                    continue
                marker = CRYSTAL_MARKERS.get(int(kind[i, j]), ",") if not numpy.isnan(kind[i, j]) else ","
                plot_age.scatter(obs[i, j], pred[i, j], s=30,
                                 color=color,
                                 marker=marker,
                                 label=nom,
                                 linewidths=0.5,
                                 edgecolors = "black",
                                 alpha=0.50)
                plot_age.errorbar(obs[i, j], pred[i, j], xerr=d_obs[i, j], yerr=d_pred[i, j],
                                  fmt=marker,
                                  markersize=0,
                                  ecolor=color)
    
    #plot the FT data
    if FT is not None and key in list(FT["model"].values):
        names = FT["echantillon"].values
        obs, d_obs = _model_values(FT, "obs_age", key), _model_values(FT, "obs_age_error", key)
        pred, d_pred = _model_values(FT, "pred_age", key), _model_values(FT, "pred_age_error", key)
        
        for i, nom in enumerate(names):
            if numpy.isnan(obs[i]) or numpy.isnan(pred[i]):
                continue
            color = sample_list.get_color_by_name(nom)
            plot_age.scatter(obs[i], pred[i], s=30,
                             color=color,
                             marker="s",
                             label=nom,
                             linewidths=0.5,
                             edgecolors = "black",
                             alpha=0.50)
            plot_age.errorbar(obs[i], pred[i], xerr=d_obs[i], yerr=d_pred[i], fmt="s", markersize=0, ecolor=color)

    # Layout mandatory
    y_min, y_max = plot_age.get_ylim()
    x_min, x_max = plot_age.get_xlim()
    
    #plot_age.text(x_max*1.15, (y_max-y_min)/2+y_min, 'prediction : ' + txt_info, style='italic', rotation='vertical',verticalalignment='center')
    
    y_min = y_min * 0.9
    y_max = y_max * 1.1
    x_min = x_min * 0.9
    x_max = x_max * 1.1
    
    plot_age.set_xlim(left=x_min, right=x_max)
    plot_age.set_ylim(bottom=y_min, top=y_max)

    major, minor = utils.get_scale(x_max - x_min)
    layout_pred_ages(plot_age, tick_pos=(major,minor))
    
def layout_pred_ages(plot_age, *, tick_pos = (-1,-1)):
    
    plot_age.axline((0, 0), slope=1, linewidth=0.5, color='black', alpha = 0.75, linestyle='--')  
    
    legend_elements = [Line2D([0], [0], marker='o', label='AHe', markeredgecolor='gray',markerfacecolor='w', color='w', markersize=5),
                       Line2D([0], [0], marker='D', label='ZHe', markeredgecolor='gray',markerfacecolor='w', color='w', markersize=5),
                       Line2D([0], [0], marker='v', label='He', markeredgecolor='gray',markerfacecolor='w', color='w', markersize=5),
                       Line2D([0], [0], marker='s', label='FT', markeredgecolor='gray',markerfacecolor='w', color='w', markersize=5)
                      ]
    plot_age.legend(handles=legend_elements, ncol=2, bbox_to_anchor=(0, 1), fontsize='x-small')

    plot_age.set_xlabel('Obs. ages [Ma]')
    plot_age.set_ylabel('Pred. ages [Ma]')
    plot_age.xaxis.set_label_position('bottom') 
    plot_age.yaxis.set_label_position('left') 

    plot_age.xaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black' ,labelcolor='black' ,bottom=True ,top=True  )
    plot_age.xaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,color='black' ,labelcolor='black' ,bottom=True ,top=True  )
    plot_age.xaxis.set_major_formatter('{x:.0f}')
    
    plot_age.yaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black' ,labelcolor='black' ,left=True ,right=True  )
    plot_age.yaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,color='black' ,labelcolor='black' ,left=True ,right=True  )
    plot_age.yaxis.set_major_formatter('{x:.0f}')
    
    if tick_pos[0] > 0 :
        major, minor = tick_pos
        plot_age.xaxis.set_major_locator(MultipleLocator(major))
        plot_age.xaxis.set_minor_locator(MultipleLocator(minor))
        plot_age.yaxis.set_major_locator(MultipleLocator(major))
        plot_age.yaxis.set_minor_locator(MultipleLocator(minor))


# === FIG : plot_LFT(FT_length, sample_list) === note : bar position on QTQt are not the same ansd can note be reproduce simply....

def plot_LFT(plot_list, FT_length, sample_list, *, model='Like'):
    """FT_length : Dataset (model, echantillon, length) avec 'obs_bar' (histogramme) et 'curve' (prédiction)."""
    
    # == detail graph ==
    plot_FT = plot_list[0]
    plot_FT_bis = plot_list[1]
    
    plot_FT.clear()
    plot_FT_bis.clear()
    
    if FT_length is not None and model_key(model) in list(FT_length["model"].values):
        key = model_key(model)
        names = FT_length["echantillon"].values
        x = FT_length["length"].values
        curves = _model_values(FT_length, "curve", key)                           # (echantillon, length)
        bars = FT_length["obs_bar"].values[list(FT_length["model"].values).index("max_like")]   # observé : identique pour tous les modèles
        
        #gestion de la largeur et transparence des barres
        has_data = [numpy.nansum(bars[n]) > 0 for n in range(len(names))]
        nb_LFT = sum(has_data)
        
        width = 0.8
        if nb_LFT == 1 :
            alpha_FT = 0.5
        else:
            alpha_FT = 0.1
        
        #ajout des barre (stacker les une sur les autres pour plus de lisibilité)
        for n, nom in enumerate(names):
            if has_data[n]:
                color = sample_list.get_color_by_name(nom)
                color = to_rgba(color)[:3] # recuperation du rgb
                
                plot_FT.bar(x - 0.5, bars[n], width=width, align='center', facecolor=(*color, alpha_FT), edgecolor=(*color, 1.0), linewidth=1)
                plot_FT_bis.plot(x, curves[n], color=color, linewidth=3, alpha=1)

    y_min, y_max = plot_FT.get_ylim()
    major, minor = utils.get_scale((y_max - y_min))
    layout_LFT(plot_list, tick_pos = (major,minor))

    
def layout_LFT(plot_list, *, tick_pos = (-1,-1)):
    
    # == detail graph ==
    plot_FT = plot_list[0]
    plot_FT_bis = plot_list[1]

    plot_FT_bis.tick_params(labelbottom=False, labeltop=False, labelleft=False, labelright=False, bottom=False, top=False, left=False, right=False)
    plot_FT_bis.spines['right'].set_visible(False)
    plot_FT_bis.spines['bottom'].set_visible(False)
    plot_FT_bis.spines['top'].set_visible(False)
    plot_FT_bis.spines['left'].set_visible(False)
    
    plot_FT_bis.set_xlim(7, 18)
    plot_FT_bis.set_ylim(ymin=0)        
    plot_FT.set_xlim(6, 19)
    
    legend_elements = [Line2D([0], [0], marker='s', label='obs.', markeredgecolor='gray',markerfacecolor='w', color='w', markersize=5),
                       Line2D([], [], color='gray', label="pred.", linestyle='solid', linewidth= 1.5),
                      ]
    plot_FT.legend(handles=legend_elements, ncol=1, bbox_to_anchor=(0, 1), fontsize='x-small')
    
    
    plot_FT.set_xlabel('Tracks length [µm]')
    plot_FT.set_ylabel('nb of tracks')
    plot_FT.xaxis.set_label_position('top')
    plot_FT.yaxis.set_label_position('left')
    plot_FT.tick_params(labelbottom=True, labeltop=False, labelleft=True, labelright=False, bottom=True, top=False, left=True, right=False)
    plot_FT.spines['right'].set_visible(False)
    plot_FT.spines['top'].set_visible(False)
    
    plot_FT.xaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black', labelcolor='black' ,bottom=True ,top=False  )
    plot_FT.xaxis.set_tick_params(which='minor' ,direction='out',length=2 ,width=0.5 ,color='black', labelcolor='black' ,bottom=True ,top=False  )
    plot_FT.yaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black', labelcolor='black' ,left=True ,right=False  )
    plot_FT.yaxis.set_tick_params(which='minor' ,direction='out',length=2 ,width=0.5 ,color='black', labelcolor='black' ,left=True ,right=False  )
    
    if tick_pos[0] > 0 :
        major, minor = tick_pos
        plot_FT.yaxis.set_major_locator(MultipleLocator(major))
        plot_FT.yaxis.set_minor_locator(MultipleLocator(minor))
        plot_FT.xaxis.set_major_locator(MultipleLocator(5))
        plot_FT.xaxis.set_minor_locator(MultipleLocator(1))


# === FIG : plot_histoire(tT_history, tT_pred, constrain, *, sample_list, grid, ...) ===

PREDICTED_MODELS = {"Max Likelihood": "max_like", "Max Posterior": "max_post",
                    "Max Mode": "max_mode", "Expected": "expected"}

def _is_sample_id(value):
    return str(value).isdigit()


def plot_histoire(plot_list, tT_history, tT_pred, constrain, *,
                  sample_list=None, grid=None,
                  tqdm_stream='',
                  
                  history='all', color='Max like', classement='Max like', 
                  gradiant=30, surface_t=10, time_min=0, time_max=-1, temp_min=0, temp_max=-1, 
                  predicted_path = ['Max Like', 'Max Post', 'Expected'], main_sample = 0,
                  constante=[0], colormap=[''],
                  chain=-1,
                  color_range=None, legend=True,
                  
                  parameters=None,
                  ):
    """tT_history : Dataset (iteration, point) ; tT_pred : Dataset (model, sample_id, point) ;
    constrain : Dataset (constrain_n) ; grid : Dataset (sample, temperature, time), optionnel (heatmap).

    chain : chaîne dont on trace les chemins explorés (history 'all...') ; -1 (défaut) : chaîne 0
    avec tempering, sinon celle de likelihood maximale. Les chemins prédits (tT_pred), les
    enveloppes et la heatmap sont calculés par QTQt et ne sont pas filtrés.
    color_range : (min, max) de l'échelle de couleur des chemins, pour comparer plusieurs graphiques.
    legend : False pour ne pas afficher la légende des chemins prédits et des boîtes."""
    
    # == detail graph ==
    custom_fig = plot_list[0]
    plot_history = plot_list[1]
    plot_history_bis = plot_list[2]
    plot_hist_legen = plot_list[3]
    
    plot_history.clear()
    plot_history_bis.clear()
    plot_hist_legen.clear()
    
    # == cas du passage d'info par un bibliotheque
    if parameters != None :
        history = parameters['chemin']
        color = parameters['hist_color']
        classement = parameters['classement']
        gradiant = parameters['gradiant']
        time_min = parameters['time_min']
        time_max = parameters['time_max']
        temp_min = parameters['temp_min']
        temp_max = parameters['temp_max']
        predicted_path = parameters['predicted_paths']
        main_sample = parameters['main_sample']
        colormap = parameters['colormap']
        chain = parameters.get('chain', chain)
        

    x_max=time_max
    x_min=time_min
    y_max=temp_max
    y_min=temp_min
    
    one_sample = _is_sample_id(main_sample)
    if one_sample:
        main_sample = int(main_sample)
    
    # == Chemins prédits : liste de (modèle, id de l'échantillon, chemin (n, 2)) ==
    wanted = [PREDICTED_MODELS[name] for name in predicted_path if name in PREDICTED_MODELS]
    if history == 'simple':
        wanted += ["env_sup", "env_inf"]
    
    models = list(tT_pred["model"].values)
    sample_ids = [int(i) for i in tT_pred["sample_id"].values]
    all_time, all_temp = tT_pred["time"].values, tT_pred["temp"].values
    
    predicted = []   # (model, sample_id, path)
    for m, model in enumerate(models):
        if model not in wanted:
            continue
        for n, sample_id in enumerate(sample_ids):
            if one_sample and sample_id != main_sample:
                continue
            path = _trim(all_time[m, n], all_temp[m, n])
            if len(path) > 0:
                predicted.append((model, sample_id, path))
    
    def color_of(sample_id):
        return sample_list.get_color_by_id(sample_id) if sample_list is not None else "black"
    
    # == built data for envelopp ploting :
    if history == 'simple':
        envelopes = {}   # sample_id -> {"env_sup": path, "env_inf": path}
        for model, sample_id, path in predicted:
            if model in ("env_sup", "env_inf"):
                envelopes.setdefault(sample_id, {})[model] = path
    
    # == Filter data if 'heatmap' represenation rather than 'all'
    if history == "heatmap" and grid is not None:
        all_X, all_Y, all_Z_masked, all_env = [], [], [], []
        max_Y_heatmap = -1
        max_X_heatmap = -1
        
        nb_time_all = grid["nb_time"].values
        n_row_all = grid["n_row"].values
        nb_tempe_all = grid["nb_tempe"].values
        time_step_all = grid["time_step"].values
        max_tempe_all = grid["max_tempe"].values
        
        # Boucle sur tous les échantillons
        for n in range(len(nb_time_all)):
            n_row, nb_tempe = int(n_row_all[n]), int(nb_tempe_all[n])
            time_step, max_tempe = float(time_step_all[n]), float(max_tempe_all[n])
            
            # Création de la grille temps/température (n_row = nb_time + 1 colonnes, de t = 0 à t = nb_time * time_step)
            X_Time = numpy.arange(n_row) * time_step
            Y_Temp = numpy.linspace(-max_tempe, nb_tempe - max_tempe, nb_tempe)
            X, Y = numpy.meshgrid(X_Time, Y_Temp)
        
            # Extraction des données pour l'échantillon courant
            Z = grid["prob"].values[n, :nb_tempe, :n_row]
        
            # select the sample to display and hide the data near 0
            non_null = Z[numpy.isfinite(Z) & (Z != 0)]
            threshold = non_null.min() if non_null.size else 0
            Z_masked = numpy.ma.masked_less(numpy.nan_to_num(Z), threshold)
            
            # enveloppes de ce sample
            env = {f"{tag}_{side}": grid[f"env_{tag}_{side}"].values[n, :n_row]
                   for tag in ("068", "096", "100") for side in ("min", "max")}
        
            # Stockage des résultats
            all_X.append(X)
            all_Y.append(Y)
            all_Z_masked.append(Z_masked)
            all_env.append(env)
            
            # calculate max for the range (latter min and max)
            valid = ~numpy.ma.getmaskarray(Z_masked)
            if valid.any():
                max_Y_heatmap = max(max_Y_heatmap, Y_Temp[numpy.where(valid)[0]].max())
                max_X_heatmap = max(max_X_heatmap, X_Time[numpy.where(valid)[1]].max())
    
    # == Order t(T) paths and color
    if 'all' in history :
        values = {"step": tT_history["step"].values,
                  "likelihood": tT_history["likelihood"].values,
                  "posterior": tT_history["posterior"].values}
        color, classement = posterior_options(tT_history, chain, color, classement)
        color_key = 'posterior' if 'Post' in color else 'likelihood'
        order_key = ('step' if 'Iter' in classement else
                     'posterior' if 'Post' in classement else 'likelihood')
        
        index = _chain_rows(tT_history, chain)
        if 'downscale' in history:
            index = index[utils.tT_downscale(values[color_key][index])]
        
        # tri : les valeurs les plus hautes sont dessinées en dernier
        index = index[numpy.argsort(values[order_key][index], kind="stable")]
        
        data_color = values[color_key][index]
        # (iteration, point, 2) : les points de remplissage NaN interrompent simplement la ligne
        data_tT_plot = numpy.stack((tT_history["time"].values[index], tT_history["temp"].values[index]), axis=-1)
        

    #init min and max :
    if x_max == -1 :
        if 'all' in history :
            x_max = numpy.nanmax(data_tT_plot[:,:,0])*1.05
        elif history == 'heatmap':
            x_max = max_X_heatmap*1.05
        else:
            x_max = max(numpy.nanmax(p[:, 0]) for _, _, p in predicted)*1.05
    if y_max == -1 :
        if 'all' in history :
            y_max = numpy.nanmax(data_tT_plot[:,:,1])*1.05
        elif history == 'heatmap':
            y_max = max_Y_heatmap*1.05
        else:
            y_max = max(numpy.nanmax(p[:, 1]) for _, _, p in predicted)*1.05
    if x_min == -1 : x_min = 0
    if y_min == -1 : y_min = 0
    
    if custom_fig :
        custom_fig.tT_min_time = x_min
        custom_fig.tT_max_time = x_max
        
    # == Paths and legend layout
    #paths 
    if 'all' in history:
        if 'Post' in color:
            text_legend_1 = 't(T) path posterior'
        else:
            text_legend_1 = 't(T) path likelihood'
    elif history=='simple':
        text_legend_1 = ''
    elif history=='heatmap':
        text_legend_1 = 'Percent of all paths'
    
    #init cmap for color
    if colormap == 'QTQt_old':
        cmap = LinearSegmentedColormap.from_list("mycmap", ['blue','cyan','lime','yellow','magenta','red'])
    else:
        cmap = colormap

    # == Simple path layout (les enveloppes sont tracées à part par fill_between)
    drawn = [(model, sample_id, path) for model, sample_id, path in predicted
             if model not in ("env_sup", "env_inf")]
    chemin_style, chemin_color, chemin_width = [], [], []
    for model, sample_id, _ in drawn:
        if model == 'max_like':
            style, line_color, width = 'dashed', 'blue', 1.5
        elif model == 'max_post':
            style, line_color, width = 'dashed', 'white', 1.5
        elif model == 'max_mode':
            style, line_color, width = 'dotted', 'grey', 0.5
        else:   # expected
            style, line_color, width = 'solid', color_of(sample_id), 4
        chemin_style.append(style)
        chemin_color.append(line_color)
        chemin_width.append(width)


    # == Plot exploration t(T) paths 
    if 'all' in history: #all paths
        norm = None if color_range is None else Normalize(*color_range)
        if isinstance(tqdm_stream, str): #case for no interface
            t_T_path_graph = LineCollection(data_tT_plot,
                                            cmap=cmap,
                                            norm=norm,
                                            array=data_color,
                                            linewidths=0.01,
                                            linestyles='solid',
                                            alpha=1)
        else: #connecte to the time interface
            from tqdm import tqdm
            t_T_path_graph = LineCollection(tqdm(data_tT_plot, file=tqdm_stream),
                                            cmap=cmap,
                                            norm=norm,
                                            array=data_color,
                                            linewidths=0.01,
                                            linestyles='solid',
                                            alpha=1)
        plot_history.add_collection(t_T_path_graph)
        
        # legende
        plot_hist_legen.set_visible(True)
        legende_1 = custom_fig.colorbar(t_T_path_graph,cax=plot_hist_legen, orientation="vertical", aspect = 40, label=text_legend_1)
        legende_1.ax.tick_params(labelsize='x-small', labelrotation=45)
    
    elif history == 'heatmap' and grid is not None:  #add meshgrid and envelopp
        
        #security
        if not one_sample : main_sample = 0
    
        #heatmap
        t_T_path_graph = plot_history.contourf(all_X[main_sample], all_Y[main_sample], all_Z_masked[main_sample], 25, cmap=cmap, alpha=1)
        
        #envelop
        for cle, valeur in all_env[main_sample].items():
            if "068" in cle : line_color = "white"
            if "096" in cle : line_color = "gray"
            if "100" in cle : line_color = "black"
            #lissage
            spline = UnivariateSpline(all_X[main_sample][0], valeur) 
            y_smooth = spline(all_X[main_sample][0])
            plot_history.plot(all_X[main_sample][0], y_smooth, color = line_color, linewidth=0.75, alpha=0.75)
        
        #legende
        plot_hist_legen.set_visible(True)
        legende_1 = custom_fig.colorbar(t_T_path_graph, cax=plot_hist_legen, orientation="vertical", aspect = 40, label=text_legend_1)
        legende_1.ax.tick_params(labelsize='x-small', labelrotation=0)
        
    elif history == 'simple': #add envoloppe rather than t(T) paths
        for sample_id, env in envelopes.items():
            if "env_sup" in env and "env_inf" in env:
                # les deux enveloppes partagent l'axe du temps
                plot_history.fill_between(
                    env["env_sup"][:, 0],
                    env["env_sup"][:, 1],
                    env["env_inf"][:, 1],
                    alpha=0.2,
                    color=color_of(sample_id)
                )
            
        #legende
        plot_hist_legen.set_visible(False)

    
    # == Plot predicted t(T) paths 
    if drawn:
        chemin = LineCollection([path for _, _, path in drawn],
                                colors = chemin_color,
                                linewidths=2,
                                linestyles=chemin_style,
                                alpha=0.75)
        plot_history.add_collection(chemin)

        # === plot the expected path to add another scale (depth) ===
        x = drawn[0][2][:, 0]
        y = drawn[0][2][:, 1]
        y_bis = numpy.divide(y-surface_t,gradiant)
        plot_history_bis.plot(x, y_bis, color='red', alpha=0) #transparent path    
    
    
    # == additionnale data to plot
    #add the temperature line
    for n in range(len(constante)):
        if constante[n] != 0:
            plot_history.hlines(y=constante[n], xmin=x_min, xmax=x_max, linewidth=0.5,
                                color='black', alpha = 0.5, linestyle='--', zorder=4)

    #add the boxes (exploration box, constrains...)
    if constrain is not None:
        for n in range(constrain.sizes["constrain_n"]):
            kind = str(constrain["kind"].values[n])
            if kind == "explo_box":
                edge, size, tiret, fill = 'grey', 0.5, '--', False
            elif kind == "sample_contraint":
                edge, size, tiret, fill = 'green', 1, '-', True
            else:   # external_contraint
                edge, size, tiret, fill = 'black', 1, '-', True
            time_ori = constrain["time"].values[n] + constrain["dtime"].values[n]
            time_d = constrain["dtime"].values[n] * 2
            temp_ori = constrain["temp"].values[n] + constrain["dtemp"].values[n]
            temp_d = constrain["dtemp"].values[n] * 2
            plot_history.add_patch(Rectangle((time_ori,temp_ori), -time_d, -temp_d,
                                             alpha= 0.5, linestyle= tiret, linewidth = size,
                                             edgecolor=edge, facecolor='white', fill=fill, zorder=3))
        
    # === Layout updated ==    
    #axes min-max
    plot_history.set_xlim(x_max, x_min)
    plot_history.set_ylim(y_max, y_min)
    plot_history_bis.set_xlim(x_max, x_min)
    plot_history_bis.set_ylim((y_max-surface_t)/gradiant, (y_min-surface_t)/gradiant)
    
    #axes markers
    time_major, time_minor = utils.get_scale(x_max - x_min)
    tempe_major, tempe_minor = utils.get_scale(y_max - y_min)
    depth_major, depth_minor = utils.get_scale((y_max-surface_t)/gradiant - (y_min-surface_t)/gradiant)
    
    layout_history(plot_list, gradiant=gradiant, tick_pos=(time_major, time_minor, tempe_major, tempe_minor, depth_major, depth_minor), history = history, legend = legend)

    
def layout_history(plot_list, *, gradiant=30, tick_pos = (-1,-1,-1,-1,-1,-1), history = "none", legend = True):
    
    # == detail graph ==
    custom_fig = plot_list[0]
    plot_history = plot_list[1]
    plot_history_bis = plot_list[2]
    plot_hist_legen = plot_list[3]

    #Defining the label
    plot_history.set_ylabel('Temperature [°C]')
    plot_history.yaxis.label.set_color('darkred')
    plot_history.yaxis.set_label_position('left') 
    plot_history.tick_params(labelbottom=False, labeltop=False, labelleft=True, labelright=False, bottom=False, top=True, left=True, right=False)
    
    plot_history_bis.set_ylabel('Depth [km] (' + str(gradiant) + '°/km)' )
    plot_history_bis.yaxis.label.set_color('darkgreen')
    plot_history_bis.yaxis.set_label_position('left')    
    plot_history_bis.tick_params(labelleft=True, labelright=False,left=True, right=False)
    plot_history_bis.spines['left'].set_position(('outward',50))
    
    #suppr border
    plot_history.spines['right'].set_visible(False)
    plot_history.spines['bottom'].set_visible(False)
    plot_history.spines['top'].set_visible(False)
    plot_history.spines['left'].set_color('darkred')
    
    plot_history_bis.spines['right'].set_visible(False)
    plot_history_bis.spines['bottom'].set_visible(False)
    plot_history_bis.spines['top'].set_visible(False)
    plot_history_bis.spines['left'].set_color('darkgreen')
    
    #axes marker
    plot_history.xaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,
                                       color='black' ,labelcolor='black' ,
                                       bottom=False ,top=True)
    plot_history.xaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,
                                       color='black' ,labelcolor='black' ,
                                       bottom=False ,top=True  )
    plot_history.xaxis.set_major_formatter('{x:.0f}')
    plot_history.yaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,
                                       color='darkred' ,labelcolor='darkred' ,
                                       left=True ,right=False  )
    plot_history.yaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,
                                       color='darkred' ,labelcolor='darkred' ,
                                       left=True ,right=False  )
    plot_history.yaxis.set_major_formatter('{x:.0f}')
    
    plot_history_bis.yaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,
                                           color='darkgreen' ,labelcolor='darkgreen' ,
                                           left=True ,right=False  )
    plot_history_bis.yaxis.set_tick_params(which='minor' ,direction='in',length=2 ,width=0.5 ,
                                           color='darkgreen' ,labelcolor='darkgreen' ,
                                           left=True ,right=False  )
    plot_history_bis.yaxis.set_major_formatter('{x:.0f}')
    
    # echange the z position to get the temperature on the Qt graph
    plot_history.patch.set_alpha(0)
    plot_history.set_zorder(plot_history_bis.get_zorder()+1)
    plot_history.patch.set_visible(False)
    
    #tick position
    if tick_pos[0] > 0 :
        time_major, time_minor, tempe_major, tempe_minor, depth_major, depth_minor = tick_pos
        plot_history.xaxis.set_major_locator(MultipleLocator(time_major))
        plot_history.xaxis.set_minor_locator(MultipleLocator(time_minor))
        plot_history.yaxis.set_major_locator(MultipleLocator(tempe_major))
        plot_history.yaxis.set_minor_locator(MultipleLocator(tempe_minor))
        plot_history_bis.yaxis.set_major_locator(MultipleLocator(depth_major))
        plot_history_bis.yaxis.set_minor_locator(MultipleLocator(depth_minor))
    
        
    # == init legend ==
    plot_history.patch.set_alpha(0)
    #plot_hist_legen.set_visible(False)
    if not legend:
        return

    legend_elements = [Patch(facecolor='white', edgecolor='grey',alpha= 1, linestyle= '--', linewidth = 0.5, label="exploration box"),
                       Patch(facecolor='white', edgecolor='black',alpha= 1, linestyle= '-', linewidth = 1, label="constrain box"),
                       Line2D([], [], color='black', linestyle='solid', linewidth= 3, label="expected path"),
                      ]

    if history != 'heatmap':
        pos_y = 0.27
        legend_elements.append(Line2D([], [], color='blue', linestyle='dashed', linewidth= 1.5, label="max likelihood path"))
        legend_elements.append(Line2D([], [], color='grey', linestyle='dashed', linewidth= 1.5, label="max posterior path"))
        legend_elements.append(Line2D([], [], color='black', linestyle='dotted', linewidth= 1.5, label="96% envelop (all paths)"))   
    else:
        pos_y = 0.27
        legend_elements.append(Line2D([], [], color='white', linestyle='solid', linewidth= 1.5, label="68% envelopp"))
        legend_elements.append(Line2D([], [], color='gray', linestyle='solid', linewidth= 1.5, label="96% envelopp"))
        legend_elements.append(Line2D([], [], color='black', linestyle='solid', linewidth= 1.5, label="99% envelopp"))
    
    plot_history.legend(handles=legend_elements, ncol=1, fontsize='x-small', bbox_to_anchor=(0.80, pos_y))
    

# === FIG : plot_time_scale(*, niveau='Epoch', data_tT, **,time_min=-1, time_max=0, temp_min=-1, temp_max=0): ===
#['Eon', 'Era', 'Period', 'Superepoch', 'Epoch', 'Age']

def plot_time_scale(plot_timescale, *, niveau='Epoch', time_min=-1, time_max=-1):
    
    plot_timescale.clear()
    
    for ix, level in enumerate(Timescale().levels):
        if level == niveau:
            stage = Timescale().data.loc[Timescale().data.Level == level, :]
            for pix, period in stage.iterrows():
                plot_timescale.barh(ix,
                                    period.Start - period.End,
                                    facecolor=period.Color,
                                    left=period.End,
                                    height=0.8,
                                    edgecolor="grey",
                                    linewidth=0.5
                                    )

    x_max=time_max
    x_min=time_min
    
    if x_min == -1 : x_min = 0
    if x_max == -1 : x_max = 10
    
    major, minor = utils.get_scale(x_max - x_min)
    
    layout_time_scale(plot_timescale, tick_pos=(major, minor))
    
   
def layout_time_scale(plot_timescale, *, tick_pos = (-1,-1)):
    
    plot_timescale.set_xlabel('Time [Ma]')
    plot_timescale.xaxis.set_label_position('top')
    
    plot_timescale.tick_params(labelbottom=False, labeltop=True, labelleft=False, labelright=False, bottom=True, top=True, left=False, right=False)
    
    plot_timescale.spines['left'].set_visible(False)
    plot_timescale.xaxis.set_tick_params(which='major' ,direction='inout',length=5 ,width=1 ,color='black', labelcolor='black' ,bottom=True ,top=True  )
    plot_timescale.xaxis.set_tick_params(which='minor' ,direction='out',length=2 ,width=0.5 ,color='black', labelcolor='black' ,bottom=True ,top=True  )
    
    plot_timescale.xaxis.set_major_formatter('{x:.0f}')
    
    if tick_pos[0] > 0 :
        major, minor = tick_pos
        plot_timescale.xaxis.set_major_locator(MultipleLocator(major))
        plot_timescale.xaxis.set_minor_locator(MultipleLocator(minor))


# === FIG : plot_info(info_list)

def add_hist_information(plot_hist_parameters, parameters): 
        
    #built the legend data
    legend_str=[
        #column :
        'Acceptance :',
        'point birth = ' + utils.val_to_str(parameters['Acceptance Birth'],sufixe='%'),
        'point death = ' + utils.val_to_str(parameters['Acceptance Death'],sufixe='%'),
        '',
        '',
            
        #column 1:
        't(T) point move :',
        'time = ' + utils.val_to_str(parameters['time gaussian'],sufixe='Ma', remplacement='no') + ' ' + utils.val_to_str(parameters['Acceptance time'],prefixe='(',sufixe='%)'),
        'temp. = ' +  utils.val_to_str(parameters['temperature gaussian'], sufixe='°C', remplacement='no') + ' ' +  utils.val_to_str(parameters['Acceptance temperature'], prefixe='(', sufixe='%)'),
        'offset = ' +  utils.val_to_str(parameters['offset gaussian'], sufixe='°/km', remplacement='no') + ' ' +   utils.val_to_str(parameters['Acceptance offset'], prefixe='(', sufixe='%)'),
        '',
        
        #column 2:
        'Error resample :',
        'FT = ' +  utils.val_to_str(parameters['FT resample'], sufixe='%', remplacement='no') + ' ' +  utils.val_to_str(parameters['Acceptance FT'],prefixe='(',sufixe='%)'),
        'He = ' +  utils.val_to_str(parameters['He resample'], sufixe='%', remplacement='no') + ' ' +  utils.val_to_str(parameters['Acceptance He'],prefixe='(',sufixe='%)'),
        'VR = ' +  utils.val_to_str(parameters['VR resample'], sufixe='%', remplacement='no') + ' ' +  utils.val_to_str(parameters['Acceptance VR'],prefixe='(',sufixe='%)'),
        '',
        
        #column 3:
        'Exploration param. :',
        'keep complex histories = ' + str(parameters['Keep complex history']), 
        'resample outside of prior = ' + str(parameters['Gaussian exploration']),
        'dT/dt limite = ' +  utils.val_to_str(parameters['Max allowable dTdt'],sufixe='°/Ma', remplacement='no', test = 1000),
        'paths keep = 1 over ' + str(parameters['Thinning']),
        
        #column 4:
        'Calculation param. :',
        'diffusion (ap.-oth.) = ' + utils.val_to_str(parameters['Temperature steps diffusion Ap'], sufixe='°C') + ' - ' + utils.val_to_str(parameters['Temperature steps diffusion Other'], sufixe='°C'),
        'annealing (ap.-oth.) = ' + utils.val_to_str(parameters['Temperature steps radi dam Ap'], sufixe='°C') + ' - ' + utils.val_to_str(parameters['Temperature steps radi dam Other'], sufixe='°C'),
        'FT adapatative timestep = ' + str(parameters['Adaptive time step']),
        '',
        ]
    
    #convert to legend elements 
    legend_elements = []
    for i in range(len(legend_str)):
        legend_elements.append(Line2D([],[],color='none',label=legend_str[i]))
        
    leg = plot_hist_parameters.legend(
        handles=legend_elements,
        #loc='upper left',
        bbox_to_anchor=(0.1, 0.8),
        ncol=5,
        edgecolor="steelblue",
        facecolor='whitesmoke',
        handlelength=0,
        handletextpad=0,
        borderaxespad=0,
        alignment='center',
        fontsize='medium',
        frameon=True,
        )
    #self.plot_hist_parameters.patch.set_alpha(0.5)
    
    
    #font parameters legend elements   
    for t in leg.get_texts():
        txt = t.get_text()
        fsize = t.get_fontsize()
        t.set_fontsize(fsize-1)
        
        if ":" in txt:
            t.set_fontweight("bold")
    
        if "no" in txt:
            t.set_fontstyle("italic")
            t.set_color("grey")


# === FIG : bandeau d'information de la figure des chaînes (même style qu'add_hist_information)

def add_chain_information(plot_chain_parameters, parameters, convergence=None):
    """parameters : info_list de l'inversion. convergence : lignes de texte à afficher dans la
    colonne 'Convergence' (pas encore calculée). Une ligne par taux d'acceptation d'échange."""
    
    plot_chain_parameters.clear()
    layout_informations(plot_chain_parameters)
    swaps = parameters.get('Swap rate', {})
    
    columns = [
        ['Chains :',
         'number = ' + str(parameters.get('Number of chains', '?')),
         'parallel tempering = ' + str(parameters.get('Parallel tempering', '?'))],
        ['Swap acceptance :'] + ([f'{pair} = {rate:.0%}' for pair, rate in swaps.items()] or ['no swap']),
        ['Convergence :'] + list(convergence or ['not computed yet']),
        ]
    
    # la légende se remplit colonne par colonne : toutes doivent avoir la même longueur
    n_row = max(len(column) for column in columns)
    legend_str = [text for column in columns for text in column + [''] * (n_row - len(column))]
    legend_elements = [Line2D([], [], color='none', label=text) for text in legend_str]
    
    leg = plot_chain_parameters.legend(
        handles=legend_elements,
        loc='center left',
        bbox_to_anchor=(0, 0.5),
        ncol=len(columns),
        edgecolor="steelblue",
        facecolor='whitesmoke',
        handlelength=0,
        handletextpad=0,
        borderaxespad=0,
        fontsize='medium',
        frameon=True,
        )
    
    for t in leg.get_texts():
        txt = t.get_text()
        t.set_fontsize(t.get_fontsize() - 1)
        if ":" in txt:
            t.set_fontweight("bold")
        if "no" in txt.split() or txt.endswith("= no"):
            t.set_fontstyle("italic")
            t.set_color("grey")


def add_plotted_information(plot_plot_parameters, inversion_param):
    
    #built the legend data
    legend_str=[
            #column :
            'Plotted options :',
            'predicted data = ' + str(inversion_param['model'])
            ]
    
    if inversion_param['chemin'] == "heatmap":
        legend_str.append(
            't(T) representation = paths heatmap'
            )
    elif inversion_param['chemin'] == "simple":
         legend_str.append(
             't(T) representation = paths envelop'
             )
    elif 'all' in inversion_param['chemin']:
        legend_str.append(
            't(T) coloration = ' + str(inversion_param['hist_color'])
            )
        legend_str.append(
            'paths z order = ' + str(inversion_param['classement'])
            )
    
    #convert to legend elements 
    legend_elements = []
    for i in range(len(legend_str)):
        legend_elements.append(Line2D([],[],color='none',label=legend_str[i]))
        
    leg = plot_plot_parameters.legend(
        handles=legend_elements,
        #loc='center',
        bbox_to_anchor=(1, 0.5),
        ncol=1,
        #edgecolor="white",
        #facecolor='white',
        handlelength=0,
        handletextpad=0,
        borderaxespad=0,
        #alignment='center',
        fontsize='large',
        frameon=False,
        )
    
    #font parameters legend elements   
    for t in leg.get_texts():
        txt = t.get_text()
        fsize = t.get_fontsize()
        t.set_fontsize(fsize-1)
        if ":" in txt:
            t.set_fontweight("bold")
        if "=" in txt:
            t.set_fontstyle("italic")

            
# === FIG : plot_legend

def add_samples(plot_samples, sample_list):
        
    legend_elements = []
    
    for sample in sample_list.list_summary_samples():
        nom = sample.name_
        color = sample.color_
        legend_elements.append(Patch(facecolor=color, edgecolor='black', alpha=0.5, label=nom))
    
    plot_samples.legend(
        title='Samples (files) :',
        handles=legend_elements,
        bbox_to_anchor=(-0.2, 0.9),
        ncols=1,
        edgecolor="gray",
        alignment='left'
        )
    plot_samples.patch.set_alpha(0.0)
    
def layout_informations(subplot):
    
    subplot.tick_params(labelleft=False, labelright=False,left=False, right=False,labeltop=False, labelbottom=False,top=False, bottom=False)
    
    subplot.spines['right'].set_visible(False)
    subplot.spines['bottom'].set_visible(False)
    subplot.spines['top'].set_visible(False)
    subplot.spines['left'].set_visible(False)
    
    subplot.patch.set_alpha(0.0)

