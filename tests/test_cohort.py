import numpy as np
import pandas as pd
import pytest
from lifelines import AalenJohansenFitter, KaplanMeierFitter

from sobrevida import config
from sobrevida.data.cohort import (
    BINARY_COLUMNS,
    DOSE_COLUMNS,
    FLOW_STEPS,
    RAW_COLUMNS,
    build_cohort,
    to_subdistribution,
)


def test_to_subdistribution_basic():
    t = np.array([3.5, 10.5, 20.5, config.TAU, 5.5])
    e = np.array([1, 2, 1, 0, 2])
    ts, es = to_subdistribution(t, e, config.TAU)
    assert ts.tolist() == [3.5, config.TAU, 20.5, config.TAU, config.TAU]
    assert es.tolist() == [1, 0, 1, 0, 0]


def test_km_on_subdistribution_equals_one_minus_aalen_johansen():
    rng = np.random.default_rng(0)
    n, tau = 3000, 60.0
    t_death = rng.exponential(25, n)
    t_disch = rng.exponential(12, n)
    raw = np.minimum(t_death, t_disch)
    event = np.where(t_death <= t_disch, 1, 2)
    event = np.where(raw > tau, 0, event)
    time = np.minimum(raw, tau)
    ts, es = to_subdistribution(time, event, tau)
    km = KaplanMeierFitter().fit(ts, es)
    aj = AalenJohansenFitter(calculate_variance=False, seed=1).fit(time, event, event_of_interest=1)
    grid = np.linspace(0.5, 59.5, 40)
    f_km = 1 - km.survival_function_at_times(grid).to_numpy()
    cif = aj.cumulative_density_.iloc[:, 0]
    f_aj = np.array([cif[cif.index <= g].iloc[-1] if (cif.index <= g).any() else 0 for g in grid])
    assert np.max(np.abs(f_km - f_aj)) < 1e-8


def _row(**kw):
    row = {c: "2" for c in BINARY_COLUMNS}
    row.update(
        NU_NOTIFIC="1", DT_UT_DOSE=pd.NaT, HOSPITAL="1", DT_INTERNA=pd.Timestamp("2020-05-10"),
        DT_SIN_PRI=pd.Timestamp("2020-05-06"), TP_IDADE="3", NU_IDADE_N=50.0,
        EVOLUCAO="1", DT_EVOLUCA=pd.Timestamp("2020-05-15"), CS_SEXO="F", CS_RACA="1",
        CS_ZONA="1", CS_GESTANT=6.0, SG_UF_INTE="SP", SG_UF_NOT="RJ",
    )  # fmt: skip
    row.update({c: None for c in DOSE_COLUMNS})
    row["VACINA_COV"] = None
    row.update(kw)
    return row


@pytest.fixture
def synthetic(tmp_path):
    d = pd.Timestamp
    rows = [
        _row(NU_NOTIFIC="ok_discharge"),
        _row(NU_NOTIFIC="ok_death2", EVOLUCAO="2", DT_EVOLUCA=d("2020-05-12")),
        _row(NU_NOTIFIC="ok_death3", EVOLUCAO="3", DT_EVOLUCA=d("2020-05-11")),
        _row(NU_NOTIFIC="long", DT_EVOLUCA=d("2020-08-20")),  # los 102, censored at 60
        _row(NU_NOTIFIC="not_hosp", HOSPITAL="2"),
        _row(NU_NOTIFIC="no_admit_date", DT_INTERNA=pd.NaT),
        _row(NU_NOTIFIC="child", TP_IDADE="2", NU_IDADE_N=11.0),
        _row(NU_NOTIFIC="age17", NU_IDADE_N=17.0),
        _row(NU_NOTIFIC="age111", NU_IDADE_N=111.0),
        _row(NU_NOTIFIC="adm_before_symptom", DT_SIN_PRI=d("2020-05-12")),
        _row(NU_NOTIFIC="adm_31d_after", DT_SIN_PRI=d("2020-04-09")),
        _row(NU_NOTIFIC="outcome9", EVOLUCAO="9"),
        _row(NU_NOTIFIC="outcome_null", EVOLUCAO=None),
        _row(NU_NOTIFIC="no_outcome_date", DT_EVOLUCA=pd.NaT),
        _row(NU_NOTIFIC="outcome_before_admit", DT_EVOLUCA=d("2020-05-09")),
        _row(NU_NOTIFIC="dup"),
        _row(NU_NOTIFIC="dup", EVOLUCAO="2", DT_EVOLUCA=d("2020-05-20")),
    ]
    df = pd.DataFrame(rows)[list(RAW_COLUMNS)]
    path = tmp_path / "INFLUD20.parquet"
    df.to_parquet(path, index=False)
    out = tmp_path / "out" / "cohort.parquet"
    flow = build_cohort(
        files={2020: path},
        out_path=out,
        flow_path=tmp_path / "flow.csv",
        summary_path=tmp_path / "summary.csv",
    )
    return flow, pd.read_parquet(out), tmp_path


def test_each_rule_removes_the_right_case(synthetic):
    flow, cohort, _ = synthetic
    n = dict(zip(flow["step"], flow["n_remaining"], strict=True))
    assert n[FLOW_STEPS[0]] == 17
    assert n[FLOW_STEPS[1]] == 15  # not_hosp, no_admit_date
    assert n[FLOW_STEPS[2]] == 12  # child, age17, age111
    assert n[FLOW_STEPS[3]] == 10  # adm_before_symptom, adm_31d_after
    assert n[FLOW_STEPS[4]] == 6  # outcome9, outcome_null, no_outcome_date, outcome_before
    assert n[FLOW_STEPS[5]] == 5  # one duplicate dropped
    assert sorted(cohort["nu_notific"]) == sorted(
        ["ok_discharge", "ok_death2", "ok_death3", "long", "dup"]
    )


def test_outcome_coding_and_administrative_censoring(synthetic):
    _, cohort, tmp = synthetic
    c = cohort.set_index("nu_notific")
    assert c.loc["ok_discharge", "event"] == config.EVENT_DISCHARGE
    assert c.loc["ok_death2", "event"] == config.EVENT_DEATH
    assert c.loc["ok_death3", "event"] == config.EVENT_DEATH
    assert c.loc["ok_death3", "time"] == 1.5
    assert c.loc["long", "event"] == config.EVENT_CENSORED
    assert c.loc["long", "time"] == config.TAU
    assert c.loc["long", "los"] == 102
    assert c.loc["dup", "event"] == config.EVENT_DISCHARGE  # first record kept
    assert (cohort["time"] > 0).all() and (cohort["time"] <= config.TAU).all()
    summary = pd.read_csv(tmp / "summary.csv").iloc[0]
    assert summary["n"] == 5
    assert summary["pct_censored_60"] == pytest.approx(20.0)
    assert summary["pct_excluded_step5"] == pytest.approx(100 * 4 / 10)


def _cohort_from(rows, tmp_path, year=2020):
    df = pd.DataFrame(rows)[list(RAW_COLUMNS)]
    path = tmp_path / "in.parquet"
    df.to_parquet(path, index=False)
    out = tmp_path / "o" / "cohort.parquet"
    build_cohort(
        files={year: path},
        out_path=out,
        flow_path=tmp_path / "f.csv",
        summary_path=tmp_path / "s.csv",
    )
    return pd.read_parquet(out).set_index("nu_notific"), tmp_path


def test_covid_vaccine_rule_and_flu_date_rule(tmp_path):
    d = pd.Timestamp
    base = dict(DT_SIN_PRI=d("2021-06-10"), DT_INTERNA=d("2021-06-12"), DT_EVOLUCA=d("2021-06-15"))
    rows = [
        _row(NU_NOTIFIC="plain", **base),
        _row(NU_NOTIFIC="raw1_late_dose", DOSE_1_COV="20/06/2021", VACINA_COV="1", **base),
        _row(NU_NOTIFIC="raw1_no_dates", VACINA_COV="1", **base),
        _row(NU_NOTIFIC="dose_20d_before", DOSE_1_COV="21/05/2021", **base),
        _row(NU_NOTIFIC="dose_14d_before", DOSE_1_COV="27/05/2021", **base),
        _row(NU_NOTIFIC="dose_5d_before", DOSE_1_COV="05/06/2021", **base),
        _row(NU_NOTIFIC="two_doses", DOSE_1_COV="01/03/2021", DOSE_2_COV="25/05/2021", **base),
        _row(
            NU_NOTIFIC="dose_2020_12_01",
            DOSE_1_COV="01/12/2020",
            DT_SIN_PRI=d("2021-02-01"),
            DT_INTERNA=d("2021-02-03"),
            DT_EVOLUCA=d("2021-02-06"),
        ),
        _row(NU_NOTIFIC="y2020_blank"),
        _row(NU_NOTIFIC="flu_late", VACINA="1", DT_UT_DOSE=d("2021-06-11"), **base),
        _row(NU_NOTIFIC="flu_early", VACINA="1", DT_UT_DOSE=d("2021-05-01"), **base),
        _row(NU_NOTIFIC="flu_nodate", VACINA="1", **base),
    ]
    c, tmp = _cohort_from(rows, tmp_path, 2021)
    status = c[["n_doses", "covid_vax"]]
    # raw VACINA_COV and a dose after the symptom onset change nothing
    assert status.loc["raw1_late_dose"].tolist() == status.loc["plain"].tolist() == [0, 2]
    assert status.loc["raw1_no_dates"].tolist() == [0, 2]
    assert status.loc["dose_20d_before"].tolist() == [1, 1]
    assert status.loc["dose_14d_before"].tolist() == [1, 1]
    assert status.loc["dose_5d_before"].tolist() == [0, 2]
    assert status.loc["two_doses", "n_doses"] == 2
    assert status.loc["dose_2020_12_01"].tolist() == [0, 2]
    assert c.loc["dose_2020_12_01", "n_doses_discarded_early"] == 1
    assert c.loc["raw1_late_dose", "n_doses_discarded_late"] == 1
    assert status.loc["y2020_blank"].tolist() == [0, 2]
    assert c.loc["flu_late", "VACINA"] == 2
    assert c.loc["flu_early", "VACINA"] == 1
    assert c.loc["flu_nodate", "VACINA"] == 1
    rec = pd.read_csv(tmp / "vaccine_recoding.csv").iloc[0]
    assert rec["n_raw_vacina_cov_1"] == 2 and rec["n_covid_yes"] == 3
    assert rec["n_doses_discarded_late"] == 2  # raw1_late_dose and dose_5d_before
    assert rec["n_doses_discarded_before_2021_01_17"] == 1
    leth = pd.read_csv(tmp / "vaccine_lethality.csv")
    assert set(leth["vaccine"]) == {"covid", "flu"}
    assert set(leth.loc[leth["vaccine"] == "covid", "status"]) == {"yes", "no"}


def test_time_dtype_and_region_fallback(tmp_path):
    rows = [
        _row(NU_NOTIFIC="inte", SG_UF_INTE="BA", SG_UF_NOT="SP"),
        _row(NU_NOTIFIC="blank_inte", SG_UF_INTE="", SG_UF_NOT="RS"),
        _row(NU_NOTIFIC="null_inte", SG_UF_INTE=None, SG_UF_NOT="AM"),
        _row(NU_NOTIFIC="both_null", SG_UF_INTE=None, SG_UF_NOT=None),
    ]
    c, _ = _cohort_from(rows, tmp_path)
    assert c["time"].dtype == np.float64
    assert c["region"].to_dict() == {
        "inte": "NE", "blank_inte": "S", "null_inte": "N", "both_null": "UNK"
    }  # fmt: skip


def test_km_equals_hand_computed_aalen_johansen_with_massive_ties():
    rng = np.random.default_rng(3)
    n, tau = 5000, 60.0
    days = np.minimum(rng.geometric(0.12, n) - 1, 70)  # many ties
    event = rng.choice([1, 2], n, p=[0.3, 0.7])
    time = days + 0.5
    event = np.where(time > tau, 0, event)
    time = np.minimum(time, tau)
    ts, es = to_subdistribution(time, event, tau)
    km = KaplanMeierFitter().fit(ts, es)
    # hand Aalen-Johansen for cause 1 (censoring only at tau, after every event time)
    f1, surv = 0.0, 1.0
    grid, cif = [], []
    for t in np.unique(time[time < tau]):
        at_risk = (time >= t).sum()
        d1 = ((time == t) & (event == 1)).sum()
        d_all = ((time == t) & (event > 0)).sum()
        f1 += surv * d1 / at_risk
        surv *= 1 - d_all / at_risk
        grid.append(t)
        cif.append(f1)
    f_km = 1 - km.survival_function_at_times(grid).to_numpy()
    assert np.max(np.abs(f_km - np.array(cif))) < 1e-8
