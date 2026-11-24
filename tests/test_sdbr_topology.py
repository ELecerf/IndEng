from collections import defaultdict
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sdbr-mini-usine"/"scripts"))
from indicators import indicators
from line_config import resolve_line
from policies import select_batch
from run_congestion import simulate


@pytest.mark.parametrize("count,position",[(1,0),(2,0),(2,1),(5,0),(5,2),(5,4),(8,7)])
def test_route_and_bottleneck(count,position):
    c=resolve_line(dict(line=dict(stationCount=count,bottleneckIndex=position,
        families={"A":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=100,maxBatchWaitHours=0))
    trace=defaultdict(list)
    simulate(c,[(0,90,"A",c["processingHours"]["A"])],100,[float("inf")]*(count-1),1,"bloc",[(0,100)],trace)
    assert trace["shipped"][0]==count+4
    assert [e[1] for e in trace["starts"]]==list(range(count))
    assert trace["starts"][position][3]-trace["starts"][position][0]==5


def test_lot_a_taille_par_poste():
    c=resolve_line(dict(line=dict(stationCount=3,bottleneckIndex=2,
        families={"A":dict(regularHours=1,bottleneckHours=2)}),
        warmup=0,arrivalEnd=100,maxBatchWaitHours=0,dispatchRule="family_fifo"))
    jobs=[(0,90,"A",c["processingHours"]["A"]) for _ in range(4)]
    trace=defaultdict(list)
    simulate(c,jobs,100,[float("inf")]*2,[4,1,1],"unitaire",[(0,100)],trace)
    lots={p:[l for l in trace["lots"] if l[1]==p] for p in range(3)}
    assert any(l[2]>1 for l in lots[0])
    assert all(l[2]==1 for p in (1,2) for l in lots[p])


def test_train_logistique_par_enoirs_sans_famille():
    c=resolve_line(dict(line=dict(stationCount=2,bottleneckIndex=1,
        families={"A":dict(regularHours=1,bottleneckHours=5),"B":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=100,maxBatchWaitHours=0))
    jobs=[(0,50,f,c["processingHours"][f]) for f in "ABABAB"]
    trace=defaultdict(list)
    simulate(c,jobs,100,[float("inf")],1,3,[(0,100)],trace)
    assert list(trace["shipped"].values())==[18,18,18,33,33,33]
    trace2=defaultdict(list)
    simulate(c,jobs,100,[float("inf")],1,1,[(0,100)],trace2)
    assert list(trace2["shipped"].values())==[6,11,16,21,26,31]


def test_train_vidange_optionnelle_sauf_fin():
    base=dict(line=dict(stationCount=2,bottleneckIndex=1,
        families={"A":dict(regularHours=1,bottleneckHours=5),"B":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=100,maxBatchWaitHours=0)
    jobs=[(t,t+50,f,[1,5]) for t,f in [(0,"A"),(30,"B"),(60,"A")]]
    strict=defaultdict(list)
    simulate(resolve_line(base),jobs,100,[float("inf")],2,2,[(0,100)],strict)
    assert list(strict["shipped"].values())==[41,41,66]
    vidange=defaultdict(list)
    simulate(resolve_line(base|{"trainVidange":True}),jobs,100,[float("inf")],2,2,[(0,100)],vidange)
    assert list(vidange["shipped"].values())==[6,36,66]


def test_echelles_relatilles_somme_temps_operatoires():
    base=dict(line=dict(stationCount=3,bottleneckIndex=1,
        families={"A":dict(regularHours=2,bottleneckHours=6),"B":dict(regularHours=2,bottleneckHours=6)}),
        familyWeights=[1,1],requestedLeadWorkMultiple=[2,4],windowsWorkMultiple=[1,2],
        warmup=0,arrivalEnd=100,maxBatchWaitHours=0)
    c=resolve_line(base)
    assert c["workContentHours"]==10.0
    assert c["requestedLead"]==[20.0,40.0]
    assert c["windows"]==[10.0,20.0]
    assert "requestedLeadWorkMultiple" not in c and "windowsWorkMultiple" not in c
    assert resolve_line(c)==c
    base2=dict(base)
    base2.pop("windowsWorkMultiple")
    base2["windowsLeadFraction"]=[0.5,1.0]
    c2=resolve_line(base2)
    assert c2["windows"]==[15.0,30.0]


def test_delai_client_lognormal_moyenne_preservee():
    import statistics
    from demand import orders
    c=resolve_line(dict(line=dict(stationCount=1,bottleneckIndex=0,
        families={"A":dict(regularHours=1,bottleneckHours=1)}),
        familyWeights=[1],requestedLead=[50],requestedLeadDistribution="lognormal",requestedLeadCV=1.0,
        processingDistribution="lognormal",processingCV=0.3,
        warmup=0,arrivalEnd=200000,maxBatchWaitHours=0))
    leads=[j[1]-j[0] for j in orders(c,0.01,7)]
    assert len(leads)>500
    assert abs(statistics.mean(leads)-50)/50 < 0.1
    assert statistics.median(leads) < 40


def test_compteurs_ruptures_et_changements():
    c=resolve_line(dict(line=dict(stationCount=2,bottleneckIndex=1,
        families={"A":dict(regularHours=1,bottleneckHours=5),"B":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=300,maxBatchWaitHours=0,requestedLead=[100,100]))
    jobs=[(0,100,"A",c["processingHours"]["A"]),(0,200,"B",c["processingHours"]["B"])]
    court=simulate(c,jobs,36,[float("inf")],1,1,[(0,300)])
    long=simulate(c,jobs,200,[float("inf")],1,1,[(0,300)])
    assert court[0]["ruptures"]>long[0]["ruptures"]
    assert court[0]["ruptures_carnet"]>=1
    assert long[0]["ruptures_carnet"]==0
    assert court[0]["changements"]>=1 and long[0]["changements"]>=1


def test_compteur_opportunites_et_file():
    c=resolve_line(dict(line=dict(stationCount=2,bottleneckIndex=1,
        families={"A":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=300,maxBatchWaitHours=0,requestedLead=[100,100]))
    jobs=[(0,150,"A",c["processingHours"]["A"]) for _ in range(4)]
    trace=defaultdict(list)
    res=simulate(c,jobs,200,[float("inf")],1,1,[(0,300)],trace)
    assert any(n>=1 for _,_,n in trace["opportunites2"])
    assert res[0]["file"]>0


def test_taille_lot_pratiquee_borne_par_size_et_file():
    c=resolve_line(dict(line=dict(stationCount=2,bottleneckIndex=1,
        families={"A":dict(regularHours=1,bottleneckHours=5),"B":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=300,maxBatchWaitHours=0,requestedLead=[100,100]))
    jobs=[(0,150,"A",c["processingHours"]["A"]) for _ in range(4)]
    trace=defaultdict(list)
    res=simulate(c,jobs,200,[float("inf")],4,1,[(0,300)],trace)
    ind=indicators(trace,jobs,0,300,c["stations"])
    assert 1 < ind["taille_lot_moy"] <= 4
    assert ind["taille_lot_max"] <= 4
    assert ind["taille_lot_moy_poste_1"] <= 4


def test_lot_sans_attente_plafonne_a_size():
    # 6 OF famille A, size=4 : pas d'attente, séries [4, 2], plafond = size
    c=resolve_line(dict(line=dict(stationCount=2,bottleneckIndex=1,
        families={"A":dict(regularHours=1,bottleneckHours=5)}),
        warmup=0,arrivalEnd=300,maxBatchWaitHours=1000,requestedLead=[100,100]))
    jobs=[(0,150,"A",c["processingHours"]["A"]) for _ in range(6)]
    trace=defaultdict(list)
    simulate(c,jobs,200,[float("inf")],4,1,[(0,300)],trace)
    ind=indicators(trace,jobs,0,300,c["stations"])
    assert trace["lots"][0][0]==0 and trace["lots"][0][2]==4  # décision immédiate, lot de 4
    assert ind["taille_lot_moy_poste_1"]==3 and ind["taille_lot_max"]==4  # séries [4, 2] au poste 1


def test_arrivee_rejoint_la_serie_en_cours_jusqu_a_size():
    # 1 poste, 5 OF A arrivant à t=0,0,1,2,3 : une seule série de 5 (size=8)
    c=resolve_line(dict(line=dict(stationCount=1,bottleneckIndex=0,
        families={"A":dict(regularHours=1,bottleneckHours=1)}),
        warmup=0,arrivalEnd=300,maxBatchWaitHours=0,requestedLead=[100,100]))
    jobs=[(0,150,"A",c["processingHours"]["A"]) for _ in range(2)] \
        +[(t,150,"A",c["processingHours"]["A"]) for t in (1,2,3)]
    trace=defaultdict(list)
    simulate(c,jobs,200,[],8,1,[(0,300)],trace)
    ind=indicators(trace,jobs,0,300,c["stations"])
    assert ind["taille_lot_moy_poste_1"]==5 and ind["taille_lot_max"]==5
    # avec size=3 la série est plafonnée : séries [3, 2]
    trace=defaultdict(list)
    simulate(c,jobs,200,[],3,1,[(0,300)],trace)
    ind=indicators(trace,jobs,0,300,c["stations"])
    assert ind["taille_lot_max"]==3 and ind["taille_lot_moy_poste_1"]==2.5


def test_taille_lot_minimum_avec_attente():
    # minLotSize=3, 2 OF présents, wait=10 : pas de départ avant t=10 (borne d'attente)
    queue=[(0,0),(0,1)]
    fam=lambda j: "A"
    assert select_batch(queue,fam,lambda j:j,None,8,3,10,5,"family_fifo")==[]
    assert len(select_batch(queue,fam,lambda j:j,None,8,3,10,10,"family_fifo"))==2


def test_simulation_attend_la_taille_minimale():
    c=resolve_line(dict(line=dict(stationCount=1,bottleneckIndex=0,
        families={"A":dict(regularHours=1,bottleneckHours=1)}),
        warmup=0,arrivalEnd=300,maxBatchWaitHours=50,minLotSize=4,requestedLead=[100,100]))
    jobs=[(0,150,"A",c["processingHours"]["A"]) for _ in range(3)]
    trace=defaultdict(list)
    phases = simulate(c,jobs,200,[],8,1,[(0,300)],trace)
    assert phases[0]["attente_lot_goulot_h"] == 50
    ind=indicators(trace,jobs,0,300,c["stations"])
    assert trace["lots"][0][0]==50          # départ à l'expiration de l'attente
    assert ind["taille_lot_moy_poste_1"]==3  # lot incomplet (3 < minLotSize=4)


def test_family_count_et_overcapacity():
    c=resolve_line(dict(line=dict(stationCount=3,bottleneckIndex=1,familyCount=8,
        bottleneckHours=[5,7],overCapacity=1.25,regularSetupHours=1,bottleneckSetupHours=2),
        warmup=0,arrivalEnd=100))
    fams=list(c["processingHours"])
    assert len(fams)==8 and all(f.startswith("F") for f in fams)
    # regularHours visé = (6+2)/1.25 - 1 = 5.4 pour toutes les familles
    assert all(abs(c["processingHours"][f][0]-5.4)<1e-9 for f in fams)
    assert all(c["processingHours"][f][1] >= c["processingHours"][f][0] for f in fams)


def test_size_from_window():
    from run_hypotheses import effective_lot_sizes
    c={"size":16,"minLotSize":1,"workContentHours":42,"sizeFromWindow":{"coef":1,"max":16}}
    assert effective_lot_sizes(c,84)==(2,2)     # 2xW -> lot 2
    assert effective_lot_sizes(c,336)==(8,8)    # 8xW -> lot 8
    assert effective_lot_sizes(c,1470)==(16,16) # 35xW -> plafonné à 16


@pytest.mark.parametrize("cv", [0, 0.5, 1, 1.5])
def test_arrival_cv_preserves_mean_interval(cv):
    from statistics import mean, stdev
    from demand import orders

    config = dict(line=dict(stationCount=1, bottleneckIndex=0,
                            families={"A": dict(regularHours=1, bottleneckHours=1)}),
                  familyWeights=[1], requestedLead=[50], arrivalEnd=10000,
                  processingDistribution="lognormal", processingCV=0, arrivalCV=cv)
    times = [job[0] for job in orders(config, 1, 42)]
    intervals = [b - a for a, b in zip(times, times[1:])]
    assert mean(intervals) == pytest.approx(1, abs=0.05)
    assert stdev(intervals) / mean(intervals) == pytest.approx(cv, abs=0.06)

def test_minimum_variable_a_plafond_constant():
    from run_hypotheses import effective_lot_sizes
    config = {"size": 16, "workContentHours": 50,
              "sizeFromWindow": {"coef": 0.25, "max": 16, "minimumOnly": True}}
    assert effective_lot_sizes(config, 400) == (16, 2)
    assert effective_lot_sizes(config, 4000) == (16, 16)


def test_zone_couleur_quatre_tiers():
    from zones_couleur import zone_couleur
    assert zone_couleur(0.0)=="vert" and zone_couleur(1/3)=="vert"
    assert zone_couleur(0.5)=="jaune" and zone_couleur(2/3)=="jaune"
    assert zone_couleur(0.9)=="rouge" and zone_couleur(1.0)=="rouge"
    assert zone_couleur(1.5)=="noir"


def test_review_after_counts_across_batches_only_when_another_family_waits():
    cfg = resolve_line(dict(line=dict(stationCount=1, bottleneckIndex=0,
        families={f:dict(regularHours=1,bottleneckHours=1) for f in "AB"}),
        warmup=0,arrivalEnd=40,maxBatchWaitHours=168,dispatchRule="family_fifo"))
    jobs = [(0,30,f,[1]) for f in "AAAAAAB"]
    for review, expected in [(0, "AAAAAAB"), (2, "AABAAAA"), (4, "AAAABAA")]:
        trace = defaultdict(list)
        simulate(dict(cfg, reviewAfter=review),jobs,40,[],3,1,[(0,40)],trace)
        assert "".join(jobs[i][2] for _,_,i,*_ in trace["starts"]) == expected


def test_coverage_percentage_exceeds_old_lot_cap():
    from policies import coverage_minimums
    jobs = [(0, 1000, "A", [1])] * 40
    assert coverage_minimums(jobs, [1000]*40, {"A": .04}, 100) == [40]*40
    assert coverage_minimums(jobs, [1000]*40, {"A": .04}, 50) == [20]*40
    cfg = dict(stations=["P1"], bottleneck=0, setupHours=[0],
               warmup=0, arrivalEnd=1000, maxBatchWaitHours=168,
               dispatchRule="family_fifo", coveragePercent=100,
               familyDemandRates={"A": .04})
    trace = defaultdict(list)
    simulate(cfg,jobs,1000,[],16,1,[(0,1000)],trace)
    assert trace["lots"][0][2] == 40
    assert len(trace["shipped"]) == 40


def test_trace_distinguishes_spontaneous_batch_from_batch_after_waiting():
    cfg = resolve_line(dict(line=dict(stationCount=1, bottleneckIndex=0,
        families={"A":dict(regularHours=1, bottleneckHours=1)}),
        warmup=0, arrivalEnd=20, maxBatchWaitHours=float("inf"),
        dispatchRule="family_fifo", minLotSize=2))

    spontaneous = defaultdict(list)
    simulate(cfg, [(0, 20, "A", [1]), (0, 20, "A", [1])], 20, [], 2, 1,
             [(0, 20)], spontaneous)
    assert spontaneous["lot_origins"] == [(0, 0, 2, 2, 0, "spontane")]

    after_waiting = defaultdict(list)
    simulate(cfg, [(0, 20, "A", [1]), (5, 20, "A", [1])], 20, [], 2, 1,
             [(0, 20)], after_waiting)
    assert after_waiting["lot_origins"] == [(5, 0, 2, 2, 5, "apres_attente")]
