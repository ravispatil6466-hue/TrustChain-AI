import numpy as np

from app.engines.calibration import (apply_isotonic, calibration_metrics, classification_metrics, cross_validated_predictions, fit_isotonic)
from tests.helpers import approved_decision, role_user, seed_labelled, verify


# ---------- pure metric maths (hand-computed expectations) ----------
def test_classification_metrics_exact():
    pred = [1, 1, 1, 1, 0, 0, 0, 0, 0, 0]
    act = [1, 1, 1, 0, 1, 1, 0, 0, 0, 0]
    m = classification_metrics([bool(x) for x in pred], [bool(x) for x in act])
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (3, 1, 2, 4)
    assert m["accuracy"] == 0.7 and m["precision"] == 0.75 and m["recall"] == 0.6
    assert m["f1"] == round(2 * 0.75 * 0.6 / 1.35, 4) and m["false_positive_rate"] == 0.2


def test_classification_metrics_undefined_cases_are_none_not_zero():
    m = classification_metrics([False, False], [False, False])
    assert m["accuracy"] == 1.0 and m["precision"] is None and m["recall"] is None and m["f1"] is None and m["false_positive_rate"] == 0.0
    assert classification_metrics([], [])["accuracy"] is None


def test_brier_and_ece_exact():
    conf, correct = [0.9, 0.9, 0.9, 0.9, 0.2, 0.2], [True, True, True, False, False, True]
    m = calibration_metrics(conf, correct, bins=10)
    assert m["brier"] == round((3 * 0.01 + 1 * 0.81 + 0.04 + 0.64) / 6, 6)
    # bin 0.9-1.0: 4 items, mean conf .9, accuracy .75 -> .15 ; bin 0.2-0.3: 2 items, mean conf .2, accuracy .5 -> .3
    assert m["ece"] == round(0.15 * 4 / 6 + 0.3 * 2 / 6, 6)
    assert {b["bin_low"] for b in m["bins"]} == {0.2, 0.9} and sum(b["n"] for b in m["bins"]) == 6
    assert calibration_metrics([1.0, 1.0], [True, True])["ece"] == 0.0  # confidence 1.0 lands in the top bin
    assert calibration_metrics([], [])["brier"] is None


def test_isotonic_pools_violators_and_is_monotone():
    p = fit_isotonic([0.1, 0.2, 0.3, 0.4], [True, False, True, True])
    assert p["xs"] == [0.1, 0.2, 0.3, 0.4] and p["ys"] == [0.5, 0.5, 1.0, 1.0]
    rng = np.random.default_rng(7)
    x = rng.random(200)
    y = rng.random(200) < x * 0.6
    ys = apply_isotonic(fit_isotonic(x.tolist(), y.tolist()), np.linspace(0, 1, 50))
    assert np.all(np.diff(ys) >= -1e-12) and ys.min() >= 0 and ys.max() <= 1
    assert apply_isotonic({"xs": [0.5, 0.6], "ys": [0.3, 0.4]}, [0.0, 1.0]).tolist() == [0.3, 0.4]  # clamps outside the fitted range


def test_tied_confidences_get_one_pooled_value():
    p = fit_isotonic([0.9] * 10, [True] * 8 + [False] * 2)
    assert p["xs"] == [0.9] and p["ys"] == [0.8]
    assert apply_isotonic(p, [0.9, 0.5, 1.0]).tolist() == [0.8, 0.8, 0.8]


def test_cross_validation_is_out_of_sample():
    conf = [0.9] * 40
    correct = [i % 5 != 0 for i in range(40)]  # 80% right
    cv = cross_validated_predictions(conf, correct, 5)
    assert len(cv) == 40 and all(abs(v - 0.8) < 0.1 for v in cv)


# ---------- API behaviour ----------
def calib(client, h):
    return client.get("/api/analytics/calibration", headers=h).json()


def test_insufficient_data_is_reported_honestly_and_nothing_is_fitted(client, admin):
    seed_labelled([(0.9, i % 2 == 0) for i in range(10)])
    c = calib(client, admin)
    assert c["status"] == "INSUFFICIENT_DATA" and c["sufficient_data"] is False and c["n_outcomes"] == 10 and c["min_samples"] == 20
    assert "has not learned from feedback" in c["learning_claim"] and c["active_calibration"] is None and c["history"] == []
    r = client.post("/api/analytics/calibration/update", headers=admin)
    assert r.status_code == 409 and r.json()["code"] == "insufficient_data" and "20" in r.json()["detail"]
    assert calib(client, admin)["history"] == []


def test_needs_both_correct_and_incorrect_examples(client, admin):
    seed_labelled([(0.9, True)] * 25)
    r = client.post("/api/analytics/calibration/update", headers=admin)
    assert r.status_code == 409 and "incorrect" in r.json()["detail"]
    assert calib(client, admin)["status"] == "INSUFFICIENT_DATA"


def test_overconfident_model_gets_calibrated_and_improvement_is_measured_out_of_sample(client, admin):
    cycle = [0.86, 0.90, 0.94]
    seed_labelled([(cycle[i % 3], i % 5 < 3) for i in range(60)])  # says ~90% but is right 60% of the time
    c0 = calib(client, admin)
    assert c0["status"] == "READY_TO_CALIBRATE" and c0["calibration_raw"]["brier"] > 0.3
    assert c0["classification"]["n"] == 60 and c0["calibration_raw"]["ece"] > 0.25
    r = client.post("/api/analytics/calibration/update", headers=admin)
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["applied"] is True and m["version"] == 1 and m["method"] == "isotonic_pav" and m["n_samples"] == 60
    mm = m["metrics"]
    assert mm["improved"] is True and mm["after_cross_validated"]["brier"] < mm["before"]["brier"] - 0.05
    assert mm["after_cross_validated"]["ece"] < mm["before"]["ece"]
    c = calib(client, admin)
    assert c["status"] == "CALIBRATED" and c["active_calibration"]["version"] == 1 and "out-of-sample" in c["message"]
    assert "calibration update (v1) was applied" in c["learning_claim"]
    ev = client.get("/api/audit?event_type=CALIBRATION_UPDATED", headers=admin).json()["items"][0]
    assert ev["decision_id"] == "SYSTEM" and ev["data"]["applied"] is True and ev["data"]["brier_after_cross_validated"] == mm["after_cross_validated"]["brier"]
    assert verify(client, admin)["valid"]


def test_calibration_changes_future_confidence_only(client, admin):
    seed_labelled([([0.86, 0.90, 0.94][i % 3], i % 5 < 3) for i in range(60)])
    old = approved_decision(client, admin)
    assert old["confidence_breakdown"]["calibration_version"] == "uncalibrated" and old["confidence"] == old["confidence_raw"]
    client.post("/api/analytics/calibration/update", headers=admin)
    stored = client.get(f"/api/decisions/{old['decision_id']}", headers=admin).json()
    assert stored["confidence"] == old["confidence"] and stored["confidence_breakdown"]["calibration_version"] == "uncalibrated"  # history untouched
    from tests.helpers import full_set, analyze
    new = analyze(client, admin, full_set(client, admin)["id"])
    assert new["confidence_breakdown"]["calibration_version"] == "v1"
    assert new["confidence"] < new["confidence_raw"] and abs(new["confidence"] - 0.6) < 0.05  # pulled toward the measured 60%
    assert new["confidence_breakdown"]["raw_value"] == new["confidence_raw"]
    assert new["decision"] == old["decision"]  # calibration never changes the decision itself


def test_calibration_that_does_not_help_is_not_applied(client, admin):
    seed_labelled([(1.0, True)] * 21 + [(0.0, False)] * 9)  # raw confidence is already perfect
    r = client.post("/api/analytics/calibration/update", headers=admin)
    assert r.status_code == 201
    m = r.json()
    assert m["applied"] is False and m["version"] is None and m["metrics"]["improved"] is False
    c = calib(client, admin)
    assert c["status"] == "CALIBRATION_NOT_BENEFICIAL" and c["active_calibration"] is None and len(c["history"]) == 1
    assert "has not learned from feedback" in c["learning_claim"] and "did not improve" in c["learning_claim"]
    from tests.helpers import full_set, analyze
    d = analyze(client, admin, full_set(client, admin)["id"])
    assert d["confidence_breakdown"]["calibration_version"] == "uncalibrated" and d["confidence"] == d["confidence_raw"]


def test_a_calibration_is_applied_only_if_cross_validated_brier_improves(client, admin):
    rng = np.random.default_rng(3)
    conf = np.round(rng.uniform(0.3, 0.95, 80), 2)
    seed_labelled([(float(c), bool(rng.random() < c)) for c in conf])  # roughly calibrated already
    m = client.post("/api/analytics/calibration/update", headers=admin).json()
    assert m["applied"] == (m["metrics"]["after_cross_validated"]["brier"] < m["metrics"]["before"]["brier"] - 1e-9)


def test_versions_increment_and_history_is_kept(client, admin):
    seed_labelled([([0.86, 0.90, 0.94][i % 3], i % 5 < 3) for i in range(60)])
    assert client.post("/api/analytics/calibration/update", headers=admin).json()["version"] == 1
    seed_labelled([([0.86, 0.90, 0.94][i % 3], i % 2 == 0) for i in range(40)])
    second = client.post("/api/analytics/calibration/update", headers=admin).json()
    c = calib(client, admin)
    assert len(c["history"]) == 2 and c["history"][0]["id"] == second["id"]
    if second["applied"]:
        assert second["version"] == 2 and c["active_calibration"]["version"] == 2
    else:
        assert c["active_calibration"]["version"] == 1


def test_calibration_permissions_and_human_override_stats(client, admin, analyst):
    rev = role_user(client, admin, "rev_cal", "reviewer")
    assert client.post("/api/analytics/calibration/update", headers=analyst).status_code == 403
    assert client.post("/api/analytics/calibration/update", headers=rev).status_code == 403
    assert client.post("/api/analytics/calibration/update").status_code == 401
    assert client.get("/api/analytics/calibration").status_code == 401
    assert client.get("/api/analytics/calibration", headers=analyst).status_code == 200
    from tests.helpers import review_decision, reject_decision
    d1, d2 = review_decision(client, admin), reject_decision(client, admin)
    client.post(f"/api/reviews/{d1['decision_id']}/approve", headers=rev, json={})
    client.post(f"/api/reviews/{d2['decision_id']}/override", headers=rev, json={"final_decision": "APPROVE", "reason": "Verified vendor by phone call"})
    h = calib(client, admin)["human_overrides"]
    assert h == {"reviews": 2, "overrides": 1, "override_rate": 0.5}


def test_metrics_come_from_recorded_outcomes_end_to_end(client, admin):
    rev = role_user(client, admin, "rev_m", "reviewer")
    from tests.helpers import review_decision, reject_decision
    d1, d2 = review_decision(client, admin), reject_decision(client, admin)
    a = approved_decision(client, admin)
    for d, t in ((d1, "FRAUD_DETECTED"), (d2, "PAID_SUCCESSFULLY"), (a, "PAID_SUCCESSFULLY")):
        assert client.post("/api/outcomes", headers=rev, json={"decision_id": d["decision_id"], "outcome_type": t}).status_code == 201
    c = calib(client, admin)["classification"]
    assert (c["tp"], c["fp"], c["fn"], c["tn"]) == (1, 1, 0, 1) and c["accuracy"] == 0.6667 and c["precision"] == 0.5 and c["recall"] == 1.0
