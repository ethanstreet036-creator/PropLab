"""Improved projections, tested by replaying past games. Keep next to app.py, proj.py and logs.csv.

Every input is something known before tip-off. The weights are fitted from your own logs.
"""
import warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore", message="Mean of empty slice")
STATS=["points","rebounds","assists","threes"]
def prepare(raw):
    df=raw.copy()
    df["season"]=df.date.dt.year-(df.date.dt.month<8)
    return df.sort_values(["date","game_id"],kind="stable").reset_index(drop=True)

def team_table(df):
    t=df.groupby(["game_id","team","opponent","date"],as_index=False)[["fga","fta","oreb","turnovers","minutes"]].sum()
    t["poss"]=t.fga+0.44*t.fta-t.oreb+t.turnovers
    t["used"]=t.fga+0.44*t.fta+t.turnovers
    g=t.groupby("game_id")
    t["pace"]=g.poss.transform("mean")*48/(g.minutes.transform("mean")/5)
    t=t.sort_values(["team","date"])
    t["b2b"]=t.groupby("team").date.diff().dt.days==1
    return t

def build(df):
    """One row per player-game (minutes>0), every input known before tip-off."""
    tg=team_table(df)
    d=df.merge(tg[["game_id","team","b2b","pace","used","minutes"]].rename(columns={"minutes":"team_minutes","used":"team_used"}),on=["game_id","team"],how="left")
    p=d[d.minutes>0].sort_values(["player","date"],kind="stable").copy()
    g=p.groupby("player",sort=False)
    p["n_prior"]=g.cumcount()
    prior=lambda c: g[c].cumsum()-p[c]
    pm=prior("minutes")
    for c in STATS+["fga","fta"]:
        p["all_rate_"+c]=prior(c)/pm
    p["used_"]=p.fga+0.44*p.fta+p.turnovers
    for hl in (2,3,5,8,12):
        e=g[["minutes","used_"]+STATS].apply(lambda x:x.ewm(halflife=hl).mean().shift()).reset_index(level=0,drop=True)
        for c in ["minutes","used_"]+STATS: p[f"e{hl}_{c}"]=e[c]
    sg=p.groupby(["player","season"],sort=False)
    p["n_season"]=sg.cumcount()
    sm=sg.minutes.cumsum()-p.minutes
    p["season_min"]=sm
    p["season_mpg"]=sm/p.n_season.replace(0,np.nan)
    for c in STATS: p["season_sum_"+c]=sg[c].cumsum()-p[c]
    p["last_min"]=g.minutes.shift()
    p["rest_days"]=g.date.diff().dt.days.clip(upper=15)
    return p,tg,d

def defense_ratios(d,tg):
    """Opponent allowance to position / league, pace removed, only earlier games."""
    out={}
    dates=np.sort(d.date.unique())
    d=d[d.game_id<10**12]; tg=tg[tg.game_id<10**12]
    for w in (5,10,15,30):
        pass
    tg=tg.sort_values("date")
    teams=sorted(tg.team.unique()); ti={t:i for i,t in enumerate(teams)}
    positions=sorted(d.position.unique()); pi={x:i for i,x in enumerate(positions)}
    sums=d.groupby(["position","opponent","date"])[STATS].sum().reset_index()
    di={x:i for i,x in enumerate(dates)}
    W=(5,10,15,30)
    res={w:np.ones((len(dates),len(positions),len(teams),len(STATS))) for w in W}
    paces={w:np.full((len(dates),len(teams)),np.nan) for w in (10,)+W}
    for t,x in tg.groupby("team"):
        k=np.searchsorted(x.date.values,dates,side="left")  # games before each date
        v=x.pace.values
        for w in paces:
            paces[w][:,ti[t]]=[v[max(0,i-w):i].mean() if i else np.nan for i in k]
    for pos,x in sums.groupby("position"):
        means={w:np.full((len(dates),len(teams),len(STATS)),np.nan) for w in W}
        total={w:np.zeros((len(dates),len(STATS))) for w in W}; count={w:np.zeros(len(dates)) for w in W}
        for t,y in x.groupby("opponent"):
            k=np.searchsorted(y.date.values,dates,side="left")
            c=np.vstack([np.zeros(len(STATS)),np.cumsum(y[STATS].values,axis=0)])
            for w in W:
                lo=np.maximum(0,k-w); n=k-lo
                s=c[k]-c[lo]
                means[w][:,ti[t]]=np.where(n[:,None]>0,s/np.maximum(n,1)[:,None],np.nan)
                total[w]+=s; count[w]+=n
        for w in W:
            league=total[w]/np.maximum(count[w],1)[:,None]
            pr=paces[w]/np.nanmean(np.where(np.isnan(paces[w]),np.nan,paces[w]),axis=1,keepdims=True)
            r=means[w]/league[:,None,:]/pr[:,:,None]
            res[w][:,pi[pos]]=np.where(np.isfinite(r),r,1.0)
    return res,paces,di,pi,ti

def add_context(p,tg,d):
    res,paces,di,pi,ti=defense_ratios(d,tg)
    a=p.date.map(di).values; b=p.position.map(pi).values; c=p.opponent.map(ti).values; own=p.team.map(ti).values
    assert not pd.isna(c).any()
    for w in res:
        for j,s in enumerate(STATS): p[f"def{w}_{s}"]=res[w][a,b,c.astype(int),j]
    weights={5:.1,10:.2,15:.3,30:.4}
    for s in STATS: p["def_"+s]=sum(v*p[f"def{w}_{s}"] for w,v in weights.items())
    pc=paces[10]
    league=np.nanmean(pc,axis=1)
    exp=pc[a,own.astype(int)]+pc[a,c.astype(int)]-league[a]
    mine=p.groupby("player",sort=False).pace
    mine_prior=(mine.cumsum()-p.pace)/p.n_prior.replace(0,np.nan)
    p["pace_f"]=(exp/mine_prior).fillna(1.0)
    return p

def add_missing(p,tg,outs=None):
    """Teammates who played in the team's last 10 games but not this one (= known to be out)."""
    state=p[["player","date","team","e8_minutes","e8_used_","e8_points","e8_rebounds","e8_assists","e8_threes"]]
    # value of each player after each game, used for later games
    g=p.groupby("player",sort=False)
    after=g[["minutes","used_","points","rebounds","assists","threes"]].apply(lambda x:x.ewm(halflife=8).mean()).reset_index(level=0,drop=True)
    games={k:set(v.player) for k,v in p.groupby(["team","game_id"])}
    hist={}
    for row,vals in zip(p[["player","team","game_id","date"]].itertuples(index=False),after[["minutes","used_","rebounds","assists"]].values):
        hist[(row.team,row.game_id,row.player)]=vals
    out={}
    for team,x in tg.sort_values("date").groupby("team"):
        recent=[]
        for gid in x.game_id:
            here=games.get((team,gid),set())
            latest={}
            for old in recent[-10:]:
                for name in games.get((team,old),()):
                    latest[name]=hist[(team,old,name)]
            gone=outs.get((team,gid)) if outs else None
            miss=[v for n,v in latest.items() if (n in gone if gone is not None else n not in here) and v[0]>=10]
            out[(team,gid)]=np.sum(miss,axis=0) if miss else np.zeros(4)
            recent.append(gid)
    m=np.array([out[(t,g_)] for t,g_ in zip(p.team,p.game_id)])
    p["miss_min"],p["miss_used"],p["miss_reb"],p["miss_ast"]=m.T
    # how much this player already played while others were out
    for c in ["miss_min","miss_used","miss_reb","miss_ast"]:
        e=p.groupby("player",sort=False)[c].apply(lambda x:x.ewm(halflife=5).mean().shift()).reset_index(level=0,drop=True)
        p["d_"+c]=p[c]-e
    return p

EXTRA_MISS={"points":["d_u"],"rebounds":["d_r","d_u"],"assists":["d_a","d_u"],"threes":["d_u"]}
FAKE=10**12  # game ids from here up are games still to be played
NUMBER={n:i for i,n in enumerate(("Hawks Celtics Cavaliers Pelicans Bulls Mavericks Nuggets Warriors Rockets "
    "Clippers Lakers Heat Bucks Timberwolves Nets Knicks Magic Pacers 76ers Suns Trail\tBlazers Kings Spurs Thunder "
    "Raptors Jazz Grizzlies Wizards Pistons Hornets").replace("Trail\tBlazers","TrailBlazers").split())}
NUMBER["Trail Blazers"]=NUMBER.pop("TrailBlazers")

def features(raw, upcoming=None, zones=None):
    """upcoming = one, or a list of, (player, team, position, opponent, date, home, outs).
    Each team must appear with only one game."""
    df=prepare(raw); outs=None
    if upcoming:
        games=[upcoming] if isinstance(upcoming,tuple) else upcoming
        rows=[]; outs={}
        first=min(g[4] for g in games)
        df=df[df.date<first]
        for player,team,position,opp,date,home,gone in games:
            row=dict.fromkeys(df.columns,0)
            key=FAKE+NUMBER[team] if team in NUMBER else FAKE
            row.update(date=date,game_id=key,player=player,team=team,opponent=opp,position=position,minutes=1,
                       home=0.5 if home is None else home,season=date.year-(date.month<8))
            rows.append(row)
            outs.setdefault((team,key),set()).update(gone)
        NEW=pd.DataFrame(rows,columns=df.columns)
        df=pd.concat([df,NEW],ignore_index=True)
    p,tg,d=build(df)
    p=add_context(p,tg,d)
    p=add_missing(p,tg,outs)
    for short,long in (("d_u","d_miss_used"),("d_m","d_miss_min"),("d_r","d_miss_reb"),("d_a","d_miss_ast")):
        p[short]=p[long].fillna(0)
    p["cur_mpg"]=(p.season_min+3*p.e12_minutes)/(p.n_season+3)
    if zones is not None:
        p=add_zones(p,raw,zones)
    return p

def clean(cols):
    X=np.column_stack(cols).astype(float)
    return np.where(np.isfinite(X),X,0)

def minute_inputs(p):
    bench=p.e5_minutes<25
    return clean([np.ones(len(p)),p.last_min,p.e2_minutes,p.e5_minutes,p.e12_minutes,p.cur_mpg,p.rest_days.fillna(3),
                  p.b2b.astype(float),p.home.astype(float),(p.n_season<5).astype(float),p.d_m,p.miss_min,
                  p.d_m*bench,p.miss_min*bench])

def stat_inputs(p,s,M):
    long=p["all_rate_"+s]
    cur=(p["season_sum_"+s]+300*long)/(p.season_min+300)
    r3=p["e3_"+s]/p.e3_minutes; r12=p["e12_"+s]/p.e12_minutes
    mr=M*cur
    cols=[np.ones(len(p)),M,M*long,mr,M*r3,M*r12,p["e8_"+s],mr*(p.home-.5),mr*p.b2b.astype(float),
          mr*(p["def_"+s]-1),mr*(p.pace_f-1),M*(p["def_"+s]-1)]
    for c in EXTRA_MISS[s]:
        cols+=[M*p[c]/(100 if c=="d_u" else 48), mr*p[c]/(20 if c=="d_u" else 10)]
    return clean(cols)

def ridge(X,y):
    sd=X.std(0); sd[sd==0]=1
    Z=X/sd
    pen=np.eye(Z.shape[1]); pen[0,0]=0
    return np.linalg.solve(Z.T@Z+pen,Z.T@y)/sd

ZONE_NAMES=["AtRim","ShortMidRange","LongMidRange","Corner3","Arc3"]

def add_zones(p,raw,z):
    """What each opponent has allowed in each shot zone, from games before that date."""
    z=z[z.zone.isin(ZONE_NAMES)].copy()
    z["opp"]=z.opponent_id.map({1610612737+i:n for n,i in NUMBER.items()})
    known=raw.drop_duplicates("game_id").set_index("game_id").date
    z["date"]=z.game_id.map(known).fillna(pd.to_datetime(z.date))
    w=z.pivot_table(index=["opp","date","game_id"],columns="zone",values=["shots","made","assisted"],aggfunc="sum",fill_value=0)
    w.columns=[a+"_"+b for a,b in w.columns]; w=w.reset_index()
    cols=[a+"_"+k for a in ("shots","made","assisted") for k in ZONE_NAMES]
    for c in cols:
        if c not in w: w[c]=0
    names=["z_vol_"+k for k in ZONE_NAMES]+["z_pct_"+k for k in ZONE_NAMES]+["z_ast"]
    records=[]
    season=p[p.date>=w.date.min()]
    for day in sorted(season.date.unique()):
        past=w[w.date<day]
        if past.empty: continue
        n=past.groupby("opp").size(); m=past.groupby("opp")[cols].sum().div(n,axis=0); tot=past[cols].sum()/len(past)
        f=pd.DataFrame(index=m.index); shrink=n/(n+8)
        for k in ZONE_NAMES:
            league=tot["made_"+k]/tot["shots_"+k]
            f["z_vol_"+k]=(m["shots_"+k]/tot["shots_"+k]-1)*shrink
            f["z_pct_"+k]=(m["made_"+k]+8*tot["made_"+k]/tot["shots_"+k])/(m["shots_"+k]+8)/league-1
        a=["assisted_"+k for k in ZONE_NAMES]
        f["z_ast"]=(m[a].sum(axis=1)/tot[a].sum()-1)*shrink
        f["date"]=day; f["opponent"]=f.index
        records.append(f.reset_index(drop=True))
    if records:
        found=p[["date","opponent"]].merge(pd.concat(records,ignore_index=True),on=["date","opponent"],how="left")
        for c in names: p[c]=found[c].fillna(0).values
    else:
        for c in names: p[c]=0.0
    p["z_cover"]=p.date>w.date.min()
    # how much of his shooting is from three, from earlier games
    before=p.groupby("player",sort=False)[["three_attempts","fga"]].cumsum()-p[["three_attempts","fga"]]
    p["share3"]=(before.three_attempts/before.fga.replace(0,np.nan)).fillna(.4)
    return p

def zone_inputs(p,s,base):
    share=p.share3
    three=[share*p[c] for c in ("z_vol_Arc3","z_vol_Corner3","z_pct_Arc3","z_pct_Corner3")]
    two=[(1-share)*p[a+k] for k in ("AtRim","ShortMidRange","LongMidRange") for a in ("z_vol_","z_pct_")]
    if s=="points": cols=three+two
    elif s=="threes": cols=three
    elif s=="assists": cols=[p.z_ast]+[p["z_pct_"+k] for k in ZONE_NAMES]
    else: cols=[p["z_vol_"+k] for k in ZONE_NAMES]+[p["z_pct_"+k] for k in ZONE_NAMES]
    return clean([base*c for c in cols])

def add_zone_weights(weights,p,M):
    """A small extra correction, learnt from this season's games."""
    use=(p.z_cover&(p.n_prior>=10)&(p.e5_minutes>=15)&(p.game_id<FAKE)).values
    if use.sum()<500: return
    for s in STATS:
        base=stat_inputs(p,s,M)@weights[s]
        A=np.column_stack([np.ones(len(p)),zone_inputs(p,s,base)])[use]
        sd=A.std(0); sd[sd==0]=1; Z=A/sd
        coef=np.linalg.solve(Z.T@Z+100*np.eye(Z.shape[1]),Z.T@(p[s].values-base)[use])/sd
        weights["zone_"+s]=coef[1:]   # without the constant, so only the zones move the number

def fit(raw, zones=None):
    """Learn the weights from every past game. Takes a few seconds."""
    p=features(raw,zones=zones)
    everything=p
    p=p[(p.n_prior>=10)&(p.e5_minutes>=15)]
    X=minute_inputs(p)
    weights={"minutes":ridge(X,p.minutes.values.astype(float))}
    M=pd.Series(X@weights["minutes"],index=p.index)
    for s in STATS:
        A=stat_inputs(p,s,M)
        weights[s]=ridge(A,p[s].values.astype(float))
        pred=np.maximum(A@weights[s],.05)
        V=np.column_stack([pred,pred**2])
        weights["var_"+s]=np.linalg.lstsq(V,(p[s].values-pred)**2,rcond=None)[0]
    if zones is not None:
        add_zone_weights(weights,everything,pd.Series(minute_inputs(everything)@weights["minutes"],index=everything.index))
        weights["zones"]=zones
    return weights

def numbers(r, weights, minutes=None):
    shifts={}
    options=minutes or [float((minute_inputs(r)@weights["minutes"])[0])]
    result={}
    for s in STATS:
        means=[max(float((stat_inputs(r,s,pd.Series(m,index=r.index))@weights[s])[0]),.05) for m in options]
        mean=sum(means)/len(means)
        if "zone_"+s in weights:
            shift=float((zone_inputs(r,s,np.array([mean]))@weights["zone_"+s])[0])
            shifts[s]=shift; mean=max(mean+shift,.05)
        a,b=weights["var_"+s]
        result[s]=(mean,max(a*mean+b*mean**2,mean))
    result["zones"]=shifts
    return sum(options)/len(options),result

def predict(raw, weights, player, team, position, opponent, date, home, outs=(), minutes=None):
    """Returns (minutes used, {stat: (projection, variance)}). minutes = a list of values to average."""
    p=features(raw,(player,team,position,opponent,pd.Timestamp(date),home,list(outs)),weights.get("zones"))
    r=p[p.game_id>=FAKE]
    if r.n_prior.iloc[0]<5:
        raise ValueError("Need at least 5 games for this player")
    return numbers(r,weights,minutes)

def predict_many(raw, weights, games):
    """games = list of (player, team, position, opponent, date, home, outs). One row per player."""
    p=features(raw,[g[:4]+(pd.Timestamp(g[4]),)+g[5:] for g in games],weights.get("zones"))
    new=p[(p.game_id>=FAKE)&(p.n_prior>=5)]
    rows=[]
    for i in new.index:
        r=new.loc[[i]]
        minutes,result=numbers(r,weights)
        rows.append({"player":r.player.iloc[0],"minutes":minutes,**{s:result[s][0] for s in STATS}})
    return pd.DataFrame(rows,columns=["player","minutes"]+STATS)
