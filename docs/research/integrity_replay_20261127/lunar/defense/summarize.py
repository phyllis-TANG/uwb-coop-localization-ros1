"""Validate complete trajectories, pair source epochs, and score every 20 Hz clock."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from replay_study import SETTINGS
from score_availability import Update, display_trace, disposition_counts, write_table

LIMITS = (.1, .5, 1., 5., 10.)
NAMES = list(SETTINGS) + ['historical_nine']
PAIRS = [('guard', 'eq6'), ('eq6', 'window11'), ('window9fixed', 'window11'), ('window9', 'window9fixed'),
         ('window11', 'selective'), ('none', 'nine'), ('none', 'selective'),
         ('nine', 'selective'), ('historical_nine', 'guard')]
PAIRS += [(name, name+'_tight') for name in ('none', 'nine', 'selective')]
PAIRS += [('none_tight','nine_tight'), ('none_tight','selective_tight'), ('nine_tight','selective_tight')]
FLOAT = ('x','y','pe','hpl','wall')


def read_runs(folder, old_folder, seeds):
    runs = ({f'L{i}_{case}_S{s}' for i in (1,2) for case in ('F','N') for s in range(1,seeds+1)}
            if seeds else {f'L1_B_S{s}' for s in range(1,4)})
    result = defaultdict(list)
    for directory, names in [(folder,list(SETTINGS)), (old_folder,['historical_nine'])]:
        if {p.name.split('.')[0] for p in directory.glob('*.csv.gz')} != runs:
            raise ValueError(f'Run inventory mismatch in {directory}')
        for run in sorted(runs):
            with gzip.open(directory/(run+'.csv.gz'), 'rt') as f:
                for r in csv.DictReader(f):
                    assert r['run'] == run and r['setting'] in names
                    for k in FLOAT:
                        r[k] = float(r[k]) if r[k] else None
                    r['epoch'], r['missing'] = int(r['epoch']), int(r['missing'])
                    assert all(np.isfinite(r[k]) for k in ('pe','x','y','wall'))
                    assert r['hpl'] is None or np.isfinite(r['hpl']) and r['hpl'] >= 0
                    result[run, r['setting'], int(r['rover'])].append(r)
    for run in runs:
        for name in NAMES:
            for rover in (1,2):
                seq = result[run,name,rover]
                assert [r['epoch'] for r in seq] == list(range(91))
                for r in seq:
                    screen = '_B_' in run and 33 <= r['epoch'] <= 54
                    assert bool(r['missing']) == screen
    return result


def median(values):
    return float(np.median(values)) if values else None


def breach(r):
    return r['hpl'] is not None and r['pe'] > r['hpl']


def paired(a,b):
    assert [(r['run'],r['epoch']) for r in a] == [(r['run'],r['epoch']) for r in b]
    both = [(u,v) for u,v in zip(a,b) if u['hpl'] is not None and v['hpl'] is not None]
    return dict(common=len(both), only_before=sum(r['hpl'] is not None for r in a)-len(both),
                only_after=sum(r['hpl'] is not None for r in b)-len(both),
                delta_pe_m=median([v['pe']-u['pe'] for u,v in both]),
                delta_hpl_m=median([v['hpl']-u['hpl'] for u,v in both]),
                shrank=sum(v['hpl']<u['hpl'] for u,v in both),
                new_breaches=sum(breach(v) and not breach(u) for u,v in both),
                resolved=sum(breach(u) and not breach(v) for u,v in both),
                newly_issued_breaches=sum(u['hpl'] is None and breach(v) for u,v in zip(a,b)))


def summarize(traces, screen, out):
    source, clocks, pairs = [], [], []
    runs = sorted({key[0] for key in traces})
    for layout in (['L1'] if screen else ['all','L1','L2']):
        for case in (['B'] if screen else ['all','F','N']):
            chosen = [s for s in runs if layout in ('all',s[:2]) and case in ('all',s.split('_')[1])]
            for rover in (1,2):
                meta = dict(layout=layout, condition=case, rover=rover)
                sequences = {}
                for name in NAMES:
                    seq = [r for run in chosen for r in traces[run,name,rover]]
                    sequences[name] = seq
                    for scope in (['full','affected'] if screen else ['full']):
                        rr = seq if scope=='full' else [r for r in seq if r['missing']]
                        issued = [r for r in rr if r['hpl'] is not None]
                        reasons = Counter(r['status'] for r in rr if r['hpl'] is None)
                        source.append(dict(**meta,setting=name,scope=scope,total=len(rr),issued=len(issued),
                                           covered=len(issued)-sum(map(breach,issued)),exceeded=sum(map(breach,issued)),
                                           missing=sum(bool(r['missing']) for r in rr),paused=len(rr)-len(issued),
                                           pause_reasons='|'.join(f'{k}={v}' for k,v in sorted(reasons.items())),
                                           hpl_above_1m=sum(r['hpl']>1 for r in issued),
                                           pe_m=median([r['pe'] for r in issued]),hpl_m=median([r['hpl'] for r in issued])))
                    counts = defaultdict(Counter)
                    for run in chosen:
                        ticks = display_trace([Update(r['epoch'],r['wall'],r['hpl']) for r in traces[run,name,rover]],.02,.25)
                        for al in LIMITS:
                            counts[al].update(disposition_counts(ticks,al))
                    for al, c in counts.items():
                        total = sum(c.values())
                        assert total == len(chosen)*1800
                        clocks.append(dict(**meta,setting=name,al_m=al,ticks=total,
                                           **{k:c[k] for k in ('available','above_limit','rejected','waiting','expired')},
                                           availability_pct=100*c['available']/total))
                for before,after in PAIRS:
                    stats = paired(sequences[before],sequences[after])
                    if before=='guard' and after=='eq6':
                        for a,b in zip(sequences[before],sequences[after]):
                            assert (a['x'],a['y'],a['status']) == (b['x'],b['y'],b['status'])
                            assert a['hpl'] is None or b['hpl'] <= a['hpl']
                    pairs.append(dict(**meta,before=before,after=after,**stats))
    for name,rows in [('source',source),('clock',clocks),('paired',pairs)]:
        write_table(out/(name+'.csv'),rows)
    return clocks


def plot(traces, clocks, out):
    def save(fig, name):
        fig.tight_layout()
        fig.savefig(out/(name+'.png'),dpi=135)
        plt.close(fig)
    run='L1_F_S1'
    for name, settings in [('formula',['guard','eq6']),('trace',['none','nine','selective'])]:
        fig, axes=plt.subplots(2,1,figsize=(9,6),sharex=True)
        for rover, ax in enumerate(axes,1):
            for i,s in enumerate(settings):
                seq=traces[run,s,rover]
                line,=ax.plot([r['hpl'] for r in seq],label=s+' HPL')
                if name=='trace' or i==0:
                    ax.plot([r['pe'] for r in seq],ls=':',color=line.get_color(),label=s+' PE')
            ax.axhline(1,color='black',ls='--',lw=.8,label='AL 1 m')
            ax.axvspan(30,60,alpha=.08,color='red')
            ax.set_ylabel(f'R{rover} (m)')
            ax.legend(ncol=4,fontsize=8)
        axes[0].set_title('Surrounding anchors, first seed, peer fault')
        axes[-1].set_xlabel('Source time (s)')
        save(fig,name)
    fig,axes=plt.subplots(len(NAMES),2,figsize=(9,2.7*len(NAMES)))
    for i,name in enumerate(NAMES):
        for rover in (1,2):
            ax=axes[i,rover-1]
            rows=[r for (run,s,v),seq in traces.items() if (s,v)==(name,rover) for r in seq if r['hpl'] is not None]
            x=[r['pe'] for r in rows]; y=[r['hpl'] for r in rows]
            ax.hexbin(x,y,bins='log',gridsize=65,mincnt=1,cmap='viridis')
            end=max(x+y+[1]); ax.plot([0,end],[0,end],color='red',lw=.7)
            ax.axhline(1,color='grey',ls='--'); ax.axvline(1,color='grey',ls='--')
            ax.set(xlabel='PE (m)',ylabel='HPL (m)',title=f'{name} | R{rover} | issued {len(x)}')
    save(fig,'stanford')
    fig,axes=plt.subplots(2,2,figsize=(10,7),sharex=True,sharey=True)
    for i,layout in enumerate(('L1','L2')):
        for j,rover in enumerate((1,2)):
            ax=axes[i,j]
            for name in ('none','nine','selective','selective_tight','guard','historical_nine'):
                rr=[r for r in clocks if (r['layout'],r['condition'],r['rover'],r['setting'])==(layout,'all',rover,name)]
                ax.plot([r['al_m'] for r in rr],[r['availability_pct'] for r in rr],'.-',label=name)
            ax.axvline(1,color='grey',ls='--')
            ax.set(xscale='log',xlabel='Alert limit (m)',ylabel='Full-clock availability (%)',title=f'{layout} | R{rover}')
    axes[0,0].legend(fontsize=7)
    save(fig,'availability')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('historical',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--seeds',type=int,choices=(0,3,30),required=True,help='0 selects the separate three screen controls')
    args=p.parse_args()
    traces=read_runs(args.folder,args.historical,args.seeds)
    args.out.mkdir(exist_ok=False,parents=True)
    clocks=summarize(traces,not args.seeds,args.out)
    if args.seeds==30:
        plot(traces,clocks,args.out)
