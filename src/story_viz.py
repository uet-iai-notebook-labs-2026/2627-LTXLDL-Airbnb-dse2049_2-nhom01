"""Story figures from persisted KPI evidence; reports are authored separately."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

COLORS = ['#6B7280', '#087F8C', '#C88B39']


def decimal_fmt(value):
    """Display decimal medians consistently, e.g. 133.815 -> 133.82."""
    return str(Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def read(paths, name):
    return pd.read_csv(paths.kpi_file(name), keep_default_na=True)


def order(provenance):
    return ['Centro Storico', provenance['config']['story']['candidate_area']+'_outer', 'Other_outer']


def make_story_plots(paths, provenance):
    names = order(provenance)
    loc = read(paths, 'story_locations')
    g = read(paths, 'story_groups').set_index('story_group').reindex(names)
    plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':10,
                         'axes.spines.top':False, 'axes.spines.right':False})

    def save(fig, path):
        fig.savefig(path, dpi=220, bbox_inches='tight', facecolor='white')
        plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(9, 4.2))
    bounds = pd.read_csv(paths.root / provenance['config']['sampling']['analysis_areas_file'], dtype=str)
    for ax in axes:
        for _, r in bounds.iterrows():
            x0,y0,x1,y1 = [float(r[c].replace(',', '.')) for c in ['lon_min','lat_min','lon_max','lat_max']]
            ax.add_patch(Rectangle((x0,y0),x1-x0,y1-y0,fill=False,edgecolor='#9CA3AF',linewidth=.8))
            if ax is axes[0]:
                label_y=(y0+y1)/2 if y1-y0<.03 else y1-.018
                ax.text((x0+x1)/2,label_y,r.analysis_area,fontsize=7,color='#4B5563',
                        ha='center',va='center',bbox=dict(facecolor='white',edgecolor='none',alpha=.85,pad=.5))
        for name,color in zip(names,COLORS):
            part=loc[loc.story_group.eq(name)]
            ax.scatter(part.longitude,part.latitude,s=10 if name==names[1] else 6,
                       c=color,alpha=.65,label=f'{name} (n={len(part)})',zorder=3)
        ax.set(xlabel='Kinh độ',ylabel='Vĩ độ')
        ax.set_aspect(1/np.cos(np.deg2rad(loc.latitude.mean())))
    axes[0].set_title('Toàn mẫu và tám ô phân tích',fontsize=10)
    axes[1].set(xlim=(12.43,12.64),ylim=(41.82,41.97),title='Phóng to cụm listing nội đô')
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',ncol=3,fontsize=8)
    fig.tight_layout(rect=(0,.1,1,1))
    save(fig,paths.spatial_figures_dir/'story_groups_map.png')

    fig, axes=plt.subplots(1,2,figsize=(9,3.8))
    for ax,col,title,unit,ncol in zip(axes,['price_median_eur','estimated_occupancy_pct'],
                                    ['Giá niêm yết trung vị','Occupancy ước tính trung bình'],
                                    ['EUR/đêm','% số đêm trong 365 ngày'],
                                    ['price_valid_count','occupancy_valid_count']):
        bars=ax.bar(names,g[col],color=COLORS,width=.6)
        ax.set(title=title,ylabel=unit,ylim=(0,g[col].max()*1.28))
        ax.tick_params(axis='x',labelsize=8)
        for bar,(_,row) in zip(bars,g.iterrows()):
            ax.text(bar.get_x()+bar.get_width()/2,bar.get_height(),
                    f'{decimal_fmt(row[col])}\nn={int(row[ncol])}',ha='center',va='bottom',fontsize=9)
    fig.tight_layout(w_pad=2)
    save(fig,paths.spatial_figures_dir/'story_price_occupancy.png')

    t=read(paths,'story_occupancy')
    fig,ax=plt.subplots(figsize=(9,3.8))
    for name,color in zip(names,COLORS):
        part=t[t.story_group.eq(name)].sort_values('snapshot')
        dates=pd.to_datetime(part.snapshot)
        ax.plot(dates,part.estimated_occupancy_pct,marker='o',color=color,label=name,linewidth=2)
        for date,value in zip(dates,part.estimated_occupancy_pct):
            ax.annotate(f'{value:.2f}',(date,value),xytext=(0,7),textcoords='offset points',ha='center',fontsize=8)
    ticks=pd.to_datetime(sorted(t.snapshot.unique()))
    ax.set_xticks(ticks, [date.strftime('%Y-%m-%d') for date in ticks])
    ax.set(ylabel='Occupancy ước tính (%)',ylim=(0,max(t.estimated_occupancy_pct)*1.22),
           title='Cửa sổ 365 ngày trước mỗi snapshot (có chồng lấn)')
    ax.legend(loc='lower right',fontsize=8)
    ax.grid(axis='y',alpha=.2)
    fig.tight_layout()
    save(fig,paths.temporal_figures_dir/'story_occupancy.png')

    a=read(paths,'story_llm_aspects')
    cov=read(paths,'story_llm_coverage').set_index('story_group')
    fig,axes=plt.subplots(1,2,figsize=(9,4.2))
    for ax,polarity,features,title in zip(axes,['positive','negative'],
            [['host','location','cleanliness'],['location','noise']],['Khía cạnh tích cực','Khía cạnh tiêu cực']):
        x=np.arange(len(features))
        for i,(name,color) in enumerate(zip(names,COLORS)):
            part=a[a.story_group.eq(name)&a.polarity.eq(polarity)].set_index('aspect')
            vals=part.reindex(features).mention_pct
            ax.bar(x+(i-1)*.24,vals,.23,color=color,label=f'{name} (n={int(cov.loc[name,"review_count"])})')
        ax.set_xticks(x,features)
        ax.set(title=title,ylabel='% review LLM hợp lệ')
        ax.set_ylim(0,100 if polarity=='positive' else max(10,a[a.polarity.eq('negative')].mention_pct.max()*1.4))
        ax.grid(axis='y',alpha=.15)
    handles,labels=axes[0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',ncol=3,fontsize=8)
    fig.tight_layout(rect=(0,.1,1,1),w_pad=2)
    save(fig,paths.llm_figures_dir/'story_aspects.png')
