"""Score completed decisions with the fixed ground reference and render defense figures."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from ground_inputs import HERE, ROOT
from evaluate import A_SHA, PLAN

CLOCK = np.arange(1280)/20
TIMES = np.arange(1,64)
LIMITS = np.asarray(PLAN['limits_m'])
AL = PLAN['primary_limit_m']


def write(out, name, rows):
    with (out/name).open('w') as f:
        writer = csv.DictWriter(f,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def display(rows, hpl, xy, truth):
    ready = np.array([r['ready'] for r in rows])
    assert np.all(np.diff(ready)>=0)
    idx = np.searchsorted(ready,CLOCK,side='right')-1
    seen = idx>=0
    idx = np.maximum(0,idx)
    age = CLOCK-TIMES[idx]
    current = seen & (age<=2)
    valid = current & np.isfinite(hpl[idx])
    level = np.where(valid,hpl[idx]+.5*age,np.nan)
    error = np.linalg.norm(xy[idx]-truth,axis=1)
    counts = dict(clock_ticks=len(CLOCK),waiting=sum(~seen),expired=sum(seen & ~current),
                  paused_ticks=sum(current & ~valid),issued_ticks=sum(valid),display_exceeded=sum(error>level),
                  misleading_ticks_05=sum((level<=AL)&(error>AL)))
    return level,counts


def main(directory,out,frozen=None):
    out.mkdir(exist_ok=True,parents=True)
    with gzip.open(ROOT/'docs/research/ground_continuous_b/runs/2026111901_nominal/truth.json.gz','rt') as f:
        truth=np.array(json.load(f))
    # The deterministic trajectory template is shared by all noise draws.
    source=truth[20*TIMES]
    totals=defaultdict(Counter)
    breakdown=defaultdict(Counter)
    samples=defaultdict(list)
    pairs=defaultdict(list)
    service=defaultdict(Counter)
    inputs=[]
    timing={}
    if frozen:
        with np.load(frozen) as saved:
            timing={name:(digest,ticks) for name,digest,ticks in zip(saved["names"],saved["digests"],saved["ticks"],strict=True)}
    risks=(PLAN['primary_risk'],PLAN['sensitivity_risk'])
    for seed in range(PLAN['seed_first'],PLAN['seed_last_inclusive']+1):
        for scene in PLAN['scenes']:
            name=f'{seed}_{scene}'
            with gzip.open(directory/(name+'.json.gz'),'rt') as f:
                data=json.load(f)
            digest=hashlib.sha256(json.dumps(data['obs'],separators=(',',':')).encode()).hexdigest()
            assert data['a_sha']==A_SHA and digest==data['input_sha256'] and data['obs']['id']==name
            if frozen:
                expected,ticks=timing[name]
                assert expected==digest
                for row,tick in zip(data['rows'],ticks,strict=True):
                    row['ready']=int(tick)/20
            inputs.append(dict(run=name,sha256=digest))
            for risk in risks:
                for robot in (1,2):
                    compare={}
                    for method in PLAN['methods']:
                        rows=[r for r in data['rows'] if (r['risk'],r['method'])==(risk,method)]
                        assert [r['t'] for r in rows]==TIMES.tolist()
                        h=np.array([r['hpl'][robot-1] for r in rows],dtype=float)
                        xy=np.asarray([r['xy'][robot-1] for r in rows])
                        pe=np.linalg.norm(xy-source[:,robot-1],axis=1)
                        issued=np.isfinite(h)
                        assert np.array_equal(issued,[r['status']=='accepted' for r in rows])
                        assert np.all(np.isfinite(xy)) and np.all(h[issued]>=0)
                        clock,counts=display(rows,h,xy,truth[:,robot-1])
                        key=(risk,robot,method)
                        c=totals[key]
                        c.update(counts)
                        c.update(total=len(rows),issued=sum(issued),exceeded=sum(pe>h),paused=sum(~issued),
                                 over_AL=sum(h>AL),missing_epochs=sum(r['missing']>0 for r in rows),
                                 missing_links=sum(r['missing'] for r in rows))
                        c.update(r['status'] for r in rows)
                        for al in LIMITS:
                            c[f'available_ticks_{al:g}m']+=sum(clock<=al)
                        breakdown[risk,robot,method,scene].update(total=len(h),issued=sum(issued),
                            paused=sum(~issued),exceeded=sum(pe>h),source_over_AL=sum(h>AL),missing=sum(r["missing"]>0 for r in rows))
                        samples[key].append(np.column_stack((pe[issued],h[issued])))
                        compare[method]=(h,pe,clock<=AL)
                        if [seed,scene]==PLAN['plot'] and method=='selective' and risk==risks[0]:
                            if robot==1:
                                fig,axes=plt.subplots(2,1,figsize=(9,6),sharex=True)
                            ax=axes[robot-1]
                            ax.plot(TIMES,np.where(issued,pe,np.nan),label='PE at issue',color='#036275')
                            ax.plot(TIMES,h,label='HPL',color='#c24a24')
                            ax.axhline(AL,linestyle='--',color='black',label='AL 0.5 m')
                            ax.axvspan(24,38,color='#df9f56',alpha=.16,label='Peer step [24,38)')
                            detected=next((r['t'] for r in rows if 24<=r['t']<38 and
                                           ('peer' in r['selected'] or r['status']=='ss_alert')),None)
                            recovered=next((r['t'] for r in rows if r['t']>=38 and
                                            r['status']=='accepted' and not r['augmented']),None)
                            for t,style,label in ((detected,':','Detected'),(recovered,'-.','Recovered')):
                                if t is not None:
                                    ax.axvline(t,color='#643678',linestyle=style,label=f'{label} {t} s')
                            resumed=next((r['t'] for r in rows if r['t']>=38 and r['status']=='accepted'),None)
                            if resumed is not None:
                                ax.axvline(resumed,color='#176530',ls='--',label=f'HPL resumes {resumed} s')
                            if recovered is None:
                                ax.text(.99,.03,'No unaugmented recovery by 63 s',transform=ax.transAxes,ha='right',fontsize=8)
                            ax.set_ylabel(f'Robot {robot} (m)')
                            ax.legend(fontsize=8,ncol=3)
                            if robot==2:
                                ax.set_xlabel('Source time (s)')
                                fig.suptitle(f'Selective estimation | seed {seed} | peer step')
                                fig.tight_layout()
                                fig.savefig(out/'fault.png',dpi=160)
                                plt.close(fig)
                    hs,ps,avs=compare['selective']
                    fault=(CLOCK>=24)&(CLOCK<38)&(scene!='nominal')
                    for other in ('nine','none'):
                        ho,po,avo=compare[other]
                        mask=np.isfinite(hs+ho)
                        k=(risk,robot,other)
                        pairs[k].append(np.column_stack((ps[mask]-po[mask],hs[mask]-ho[mask])))
                        service[k].update(fault_ticks=sum(fault),gained=sum(fault&avs&~avo),
                                          lost=sum(fault&~avs&avo))
    summary=[]
    curves=[]
    fields=sorted(set().union(*totals.values()))
    for (risk,robot,m),c in totals.items():
        assert c['total']==12600 and c['clock_ticks']==256000 and c['issued']+c['paused']==c['total']
        tags=dict(risk=risk,robot=robot,method=m)
        summary.append(dict(**tags,**{k:c[k] for k in fields }))
        for al in LIMITS:
            n=c[f'available_ticks_{al:g}m']
            curves.append(dict(**tags,al_m=al,available_ticks=n,clock_ticks=c['clock_ticks'],pct=100*n/c['clock_ticks']))
    paired=[]
    for (risk,robot,other),parts in pairs.items():
        delta=np.concatenate(parts)
        c=service[risk,robot,other]
        paired.append(dict(risk=risk,robot=robot,comparator=other,common=len(delta),
                           median_delta_pe_m=np.median(delta[:,0]),median_delta_hpl_m=np.median(delta[:,1]),
                           fault_s=c['fault_ticks']/20,gained_s=c['gained']/20,lost_s=c['lost']/20))
    write(out,'scene.csv',[dict(risk=k[0],robot=k[1],method=k[2],scene=k[3],**v) for k,v in breakdown.items()])
    write(out,'summary.csv',summary)
    write(out,'availability.csv',curves)
    write(out,'paired.csv',paired)
    write(out,'inputs.csv',inputs)
    figures(out,curves,samples,totals)


def figures(out,curves,samples,totals):
    risks=[PLAN['primary_risk'],PLAN['sensitivity_risk']]
    fig,axes=plt.subplots(4,3,figsize=(11,13),sharex='row',sharey='row')
    for k,risk in enumerate(risks):
        hi=max(np.max(np.concatenate(v)) for key,v in samples.items() if key[0]==risk)*1.03
        for i,r in enumerate((1,2)):
            for j,m in enumerate(PLAN['methods']):
                ax=axes[2*k+i,j]
                xy=np.concatenate(samples[risk,r,m])
                ax.scatter(*xy.T,s=3,alpha=.24,color='#076373')
                breach=xy[xy[:,0]>xy[:,1]]
                ax.scatter(*breach.T,s=10,color='#c73319')
                ax.plot([0,hi],[0,hi],color='black',lw=.8)
                ax.axvline(AL,ls=':',color='#a54120')
                ax.axhline(AL,ls=':',color='#a54120')
                ax.set(xlim=(0,hi),ylim=(0,hi),aspect='equal',
                       title=f'R{r} {m} | {totals[risk,r,m]["paused"]} unissued')
                ax.set_xlabel('PE (m)')
                if j==0: ax.set_ylabel(f'Risk {risk:g} | HPL (m)')
    fig.suptitle('All issued source epochs | red: PE > HPL | dotted guides: 0.5 m')
    fig.tight_layout()
    fig.savefig(out/'stanford.png',dpi=175)
    plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(9,4),sharey=True)
    for robot,ax in enumerate(axes,1):
        for m in PLAN['methods']:
            for risk,style in zip(risks,('.-','x--')):
                rows=[r for r in curves if (r['risk'],r['robot'],r['method'])==(risk,robot,m)]
                ax.plot(LIMITS,[r['pct'] for r in rows],style,label=f'{m} {risk:g}',color=f'C{PLAN["methods"].index(m)}')
        ax.set(xscale='log',ylim=(-2,102),xlabel='Alert limit (m)',title=f'Robot {robot}')
        ax.set_xticks(LIMITS,labels=[f'{v:g}' for v in LIMITS])
        ax.legend()
    axes[0].set_ylabel('Available vehicle clock (%)')
    fig.tight_layout()
    fig.savefig(out/'availability.png',dpi=160)
    plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument("--clock",type=Path,help="Reuse archived first-visible ticks")
    args=p.parse_args()
    main(args.results,args.out,args.clock)
