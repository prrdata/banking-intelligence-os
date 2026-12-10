"""Phase 2: Churn Intelligence Engine (Who, Why, When, Value-at-Risk).

Enterprise Design Decisions:
    1. LightGBM + Exact TreeSHAP: Tabular banking gold standard. Fast, handles
       missing values/non-linearities naturally, and produces exact per-customer
       SHAP attributions required for CBUAE Model Risk Management (MRM) and RM trust.
    2. Zero Train/Serve Skew: Trains strictly on `gold.historical_customer_360`
       and scores `gold.customer_360` using the exact same feature columns.
    3. Actionable Outputs: Every prediction produces WHO (calibrated probability +
       risk tier + AED value-at-risk), WHY (top 3 human-readable UAE banking SHAP
       drivers), WHEN (urgency window), and SO WHAT (retention playbook).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import train_test_split

from banking_os.config import settings
from banking_os.data.warehouse import get_connection

CHURN_FEATURES = [
    "monthly_income_aed",
    "aecb_score",
    "tenure_months",
    "visa_eid_days_to_expiry",
    "eid_expiry_risk_flag",
    "casa_balance_aed",
    "casa_delta_30d_pct",
    "casa_delta_90d_pct",
    "fd_balance_aed",
    "nearest_fd_maturity_days",
    "fd_auto_renew_flag",
    "wps_salary_flag",
    "wps_salary_missed_months",
    "product_count",
    "cbuae_dbr_pct",
    "card_spend_delta_pct",
    "external_outflow_ratio",
    "remittance_outflow_ratio",
    "digital_login_delta_pct",
    "days_since_last_login",
    "session_drop_off_rate",
    "open_sla_breached_complaints",
    "max_complaint_days_open",
    "min_csat_score",
]


def _format_driver_reason(feature: str, row: pd.Series) -> str:
    """Translate raw ML feature + customer value into RM-ready UAE banking English."""
    if feature == "wps_salary_missed_months" and row["wps_salary_missed_months"] > 0:
        return f"WPS salary transfer missed ({int(row['wps_salary_missed_months'])} mo)"
    if feature == "casa_delta_90d_pct" and row["casa_delta_90d_pct"] < -0.05:
        return f"CASA balance dropped {abs(row['casa_delta_90d_pct']) * 100:.0f}% over 90d"
    if feature == "casa_delta_30d_pct" and row["casa_delta_30d_pct"] < -0.05:
        return f"CASA balance dropped {abs(row['casa_delta_30d_pct']) * 100:.0f}% in last 30d"
    if feature == "open_sla_breached_complaints" and row["open_sla_breached_complaints"] > 0:
        return f"{int(row['open_sla_breached_complaints'])} open complaint(s) > CBUAE 5d SLA"
    if feature == "max_complaint_days_open" and row["max_complaint_days_open"] > 5:
        return f"Unresolved complaint open for {int(row['max_complaint_days_open'])} days"
    if feature == "min_csat_score" and row["min_csat_score"] <= 2:
        return f"Low service CSAT score ({int(row['min_csat_score'])}/5)"
    if feature == "external_outflow_ratio" and row["external_outflow_ratio"] >= 0.20:
        return f"{row['external_outflow_ratio'] * 100:.0f}% of outflows sent to rival banks"
    if feature == "nearest_fd_maturity_days" and row["nearest_fd_maturity_days"] <= 60:
        return f"FD/Wakala maturing in {int(row['nearest_fd_maturity_days'])} days"
    if feature == "fd_auto_renew_flag" and row["fd_balance_aed"] > 0 and row["fd_auto_renew_flag"] == 0:
        return "Fixed/Wakala deposit set to non-auto-renew"
    if feature in ("eid_expiry_risk_flag", "visa_eid_days_to_expiry") and row["visa_eid_days_to_expiry"] <= 60:
        return f"Expat Visa/Emirates ID expiring in {int(row['visa_eid_days_to_expiry'])} days"
    if feature == "remittance_outflow_ratio" and row["remittance_outflow_ratio"] >= 0.25:
        return f"High international remittance outflow ({row['remittance_outflow_ratio'] * 100:.0f}%)"
    if feature == "digital_login_delta_pct" and row["digital_login_delta_pct"] < -0.15:
        return f"Mobile app logins fell {abs(row['digital_login_delta_pct']) * 100:.0f}% vs 90d avg"
    if feature == "days_since_last_login" and row["days_since_last_login"] >= 14:
        return f"No mobile banking login for {int(row['days_since_last_login'])} days"
    if feature == "session_drop_off_rate" and row["session_drop_off_rate"] >= 0.30:
        return f"High mobile app drop-off rate ({row['session_drop_off_rate'] * 100:.0f}%)"
    if feature == "card_spend_delta_pct" and row["card_spend_delta_pct"] < -0.15:
        return f"Card spend declined {abs(row['card_spend_delta_pct']) * 100:.0f}% vs 90d avg"
    if feature == "product_count" and row["product_count"] <= 2:
        return f"Shallow relationship ({int(row['product_count'])} active product(s))"
    return f"{feature.replace('_', ' ').title()} signal"


def _assign_urgency_window(prob: float, row: pd.Series) -> str:
    """Determine WHEN churn is likely to materialize so RMs prioritize today's calls."""
    acute_trigger = (
        row["wps_salary_missed_months"] >= 2
        or row["open_sla_breached_complaints"] >= 1
        or (row["fd_balance_aed"] > 0 and row["nearest_fd_maturity_days"] <= 30)
        or row["eid_expiry_risk_flag"] == 1
    )
    if prob >= 0.65 or (prob >= 0.45 and acute_trigger):
        return "Immediate (<30d)"
    if prob >= 0.40 or (prob >= 0.25 and (row["wps_salary_missed_months"] >= 1 or row["nearest_fd_maturity_days"] <= 45)):
        return "Near-Term (30-60d)"
    if prob >= 0.22:
        return "Watchlist (60-90d)"
    return "Stable (>90d)"


def _assign_risk_tier(prob: float) -> str:
    if prob >= 0.65:
        return "Critical"
    if prob >= 0.42:
        return "High"
    if prob >= 0.22:
        return "Medium"
    return "Low"


def _recommend_retention_action(primary_feature: str, row: pd.Series) -> str:
    """Map primary SHAP driver + banking preference (Islamic/Conventional) to concrete RM action."""
    is_islamic = row["banking_preference"] == "Islamic"
    if primary_feature == "wps_salary_missed_months" or row["wps_salary_missed_months"] >= 1:
        return "Call within 24h: confirm employment/WPS change; offer Salary Retention Cashback (up to AED 1,500) & zero-fee salary bridge."
    if primary_feature in ("open_sla_breached_complaints", "max_complaint_days_open", "min_csat_score") or row["open_sla_breached_complaints"] > 0:
        return "Escalate open ticket to Service Recovery Desk (CBUAE SLA breach); authorize fee waiver & executive apology call."
    if primary_feature in ("nearest_fd_maturity_days", "fd_auto_renew_flag", "external_outflow_ratio") and row["fd_balance_aed"] > 0:
        prod = "Islamic Wakala Special Rate (+45 bps)" if is_islamic else "Priority Retention Fixed Deposit (+45 bps)"
        return f"Pre-maturity outreach: quote {prod} to counter rival UAE digital bank yields."
    if primary_feature in ("eid_expiry_risk_flag", "visa_eid_days_to_expiry", "remittance_outflow_ratio") and row["eid_expiry_risk_flag"] == 1:
        return "Proactive KYC/EID renewal assistance via app; if relocating, offer Non-Resident Expat Account & preferential FX corridor."
    if primary_feature in ("casa_delta_90d_pct", "casa_delta_30d_pct", "external_outflow_ratio"):
        return "Liquidity defense call: review balance outflow destination & pitch tiered high-yield savings / relationship fee waiver."
    return "Relationship check-in call: deepen product stickiness via digital onboarding & tailored cross-sell review."


def train_and_score_churn(
    db_path: Path | None = None,
    models_dir: Path | None = None,
) -> dict[str, Any]:
    """Train LightGBM churn model on historical cohort, evaluate, compute SHAP
    explanations, and materialize `gold.churn_predictions` in DuckDB.
    """
    m_dir = models_dir or settings.models_dir
    m_dir.mkdir(parents=True, exist_ok=True)

    con = get_connection(read_only=False, db_path=db_path)
    try:
        hist_df = con.execute("SELECT * FROM gold.historical_customer_360").fetchdf()
        live_df = con.execute("SELECT * FROM gold.customer_360").fetchdf()

        X = hist_df[CHURN_FEATURES].fillna(0.0)
        y = hist_df["churned_next_90d"].astype(int)

        X_train, X_val, y_train, y_val = train_test_split(
            X, y, test_size=0.20, random_state=42, stratify=y
        )

        # Moderate depth + regularization avoids overfitting on tabular banking data
        model = lgb.LGBMClassifier(
            n_estimators=220,
            learning_rate=0.04,
            num_leaves=15,
            max_depth=4,
            min_child_samples=35,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=1.0,
            reg_lambda=2.0,
            random_state=42,
            verbose=-1,
        )
        model.fit(X_train, y_train)

        # Validation metrics (CBUAE Model Risk Management standards)
        val_probs = model.predict_proba(X_val)[:, 1]
        roc_auc = float(roc_auc_score(y_val, val_probs))
        pr_auc = float(average_precision_score(y_val, val_probs))
        brier = float(brier_score_loss(y_val, val_probs))

        # Top-decile lift: how much better is the model than random outreach?
        val_eval = pd.DataFrame({"y": y_val.values, "p": val_probs}).sort_values("p", ascending=False)
        top_10_n = max(1, int(len(val_eval) * 0.10))
        top_10_rate = float(val_eval.head(top_10_n)["y"].mean())
        base_rate = float(y_val.mean())
        top_decile_lift = round(top_10_rate / max(base_rate, 1e-6), 2)
        top_20_capture = float(val_eval.head(max(1, int(len(val_eval) * 0.20)))["y"].sum() / max(val_eval["y"].sum(), 1))

        # Refit on full historical cohort for maximum production accuracy
        model.fit(X, y)

        # Score live active portfolio
        X_live = live_df[CHURN_FEATURES].fillna(0.0)
        live_probs = np.clip(model.predict_proba(X_live)[:, 1], 0.001, 0.999)

        # Exact TreeSHAP attributions for per-customer WHY explanations
        explainer = shap.TreeExplainer(model)
        shap_vals = explainer.shap_values(X_live)
        # Handle LightGBM binary output shape across SHAP versions
        if isinstance(shap_vals, list):
            shap_matrix = np.asarray(shap_vals[1])
        elif shap_vals.ndim == 3:
            shap_matrix = shap_vals[:, :, 1]
        else:
            shap_matrix = np.asarray(shap_vals)

        # Global top feature importance (mean |SHAP|) for Model Card
        mean_abs_shap = np.abs(shap_matrix).mean(axis=0)
        global_importance = sorted(
            [
                {"feature": feat, "mean_abs_shap": round(float(val), 4)}
                for feat, val in zip(CHURN_FEATURES, mean_abs_shap)
            ],
            key=lambda x: x["mean_abs_shap"],
            reverse=True,
        )

        # Build per-customer churn intelligence records
        pred_rows = []
        for i in range(len(live_df)):
            row = live_df.iloc[i]
            prob = float(live_probs[i])
            row_shap = shap_matrix[i]

            # Rank features pushing probability UPWARD (positive SHAP contributions)
            pos_order = np.argsort(row_shap)[::-1]
            top_feats = [CHURN_FEATURES[idx] for idx in pos_order[:3]]
            drivers = []
            for feat in top_feats:
                text = _format_driver_reason(feat, row)
                if text not in drivers:
                    drivers.append(text)
            while len(drivers) < 3:
                drivers.append("Behavioral engagement drift")

            risk_tier = _assign_risk_tier(prob)
            urgency = _assign_urgency_window(prob, row)
            action = _recommend_retention_action(top_feats[0], row)

            pred_rows.append(
                {
                    "cif_id": str(row["cif_id"]),
                    "churn_probability": round(prob, 4),
                    "churn_risk_tier": risk_tier,
                    "churn_urgency_window": urgency,
                    "primary_driver_feature": top_feats[0],
                    "driver_1": drivers[0],
                    "driver_2": drivers[1],
                    "driver_3": drivers[2],
                    "trb_at_risk_aed": round(prob * float(row["trb_aed"]), 2),
                    "revenue_at_risk_aed": round(prob * float(row["est_annual_revenue_aed"]), 2),
                    "recommended_retention_action": action,
                }
            )

        pred_df = pd.DataFrame(pred_rows)
        con.register("tmp_churn_preds", pred_df)
        con.execute("CREATE OR REPLACE TABLE gold.churn_predictions AS SELECT * FROM tmp_churn_preds;")
        con.unregister("tmp_churn_preds")

        # Save model binary & CBUAE-aligned Model Governance Card
        joblib.dump(model, m_dir / "churn_lgbm.joblib")
        model_card = {
            "model_name": "UAE_Retail_Wealth_Churn_LightGBM_v1",
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "training_rows": int(len(hist_df)),
            "live_scored_rows": int(len(live_df)),
            "observed_base_churn_rate": round(base_rate, 4),
            "validation_metrics": {
                "roc_auc": round(roc_auc, 4),
                "pr_auc": round(pr_auc, 4),
                "brier_score": round(brier, 4),
                "top_decile_lift": top_decile_lift,
                "top_20pct_churn_capture": round(top_20_capture, 4),
            },
            "top_global_shap_drivers": global_importance[:8],
            "features": CHURN_FEATURES,
            "portfolio_risk_summary": {
                "critical_count": int((pred_df["churn_risk_tier"] == "Critical").sum()),
                "high_count": int((pred_df["churn_risk_tier"] == "High").sum()),
                "total_trb_at_risk_m_aed": round(float(pred_df["trb_at_risk_aed"].sum()) / 1e6, 2),
                "total_revenue_at_risk_m_aed": round(float(pred_df["revenue_at_risk_aed"].sum()) / 1e6, 2),
            },
        }
        (m_dir / "churn_model_card.json").write_text(json.dumps(model_card, indent=2), encoding="utf-8")
        return model_card
    finally:
        con.close()
