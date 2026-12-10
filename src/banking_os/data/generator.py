"""UAE Retail & Wealth Banking Synthetic Data Generator.

Generates 9 core banking source tables (landed as Parquet files) that mirror
real UAE Tier-1/Tier-2 banking systems (Temenos T24 / Finacle + CRM + Digital
Telemetry + Complaint Desk) plus a leakage-free historical training snapshot
for Phase 2 churn modeling.

Embedded Real-World UAE Banking Signals:
    1. WPS Salary Transfer continuity (missed salary credits = #1 churn trigger).
    2. Fixed Deposit / Wakala maturity outflow to rival high-yield UAE digital banks.
    3. Unresolved complaints breaching CBUAE 5-business-day Consumer Protection SLA.
    4. Expat Visa / Emirates ID expiry (<45 days) paired with remittance spikes.
    5. CBUAE Debt Burden Ratio (DBR = [EMIs + 5% of Card Limits] / Monthly Income).
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from banking_os.config import settings

# Reference snapshot date for reproducible point-in-time analytics
AS_OF_DATE = date(2026, 12, 10)

UAE_BRANCHES = [
    ("DIFC Premier Center", "Dubai"),
    ("Dubai Marina Branch", "Dubai"),
    ("Sheikh Zayed Road Main", "Dubai"),
    ("Abu Dhabi Corniche", "Abu Dhabi"),
    ("Al Maryah Island Wealth", "Abu Dhabi"),
    ("Sharjah Al Majaz", "Sharjah"),
    ("Al Ain Oasis", "Abu Dhabi"),
    ("Ras Al Khaimah Central", "Northern Emirates"),
]

FIRST_NAMES_EMIRATI = [
    "Mohammed", "Ahmed", "Khalid", "Rashid", "Saeed", "Hamdan", "Sultan", "Omar",
    "Fatima", "Mariam", "Aisha", "Noura", "Maitha", "Latifa", "Sheikha", "Hessa",
]
LAST_NAMES_EMIRATI = [
    "Al Maktoum", "Al Nahyan", "Al Mansoori", "Al Shamsi", "Al Nuaimi",
    "Al Falasi", "Al Suwaidi", "Al Dhaheri", "Al Ketbi", "Al Mazrouei",
]
FIRST_NAMES_EXPAT = [
    "Rajesh", "Priya", "Vikram", "Ananya", "Arjun", "Tariq", "Layla", "Karim",
    "Nadia", "James", "Sarah", "Oliver", "Elena", "Marcus", "Mei", "Daniel",
    "Hassan", "Zainab", "Rohan", "Claire",
]
LAST_NAMES_EXPAT = [
    "Sharma", "Patel", "Menon", "Nair", "Kapoor", "Haddad", "Khoury", "Mansour",
    "Smith", "Bennett", "Williams", "Chen", "Al-Masri", "Fernandes", "Qureshi", "Ibrahim",
]

RM_NAMES = [
    "Faisal Al Hashimi", "Reem Al Suwaidi", "Nikhil Verma", "Sanaa Haddad",
    "Tariq Al Mazrouei", "Meera Nair", "Claire Bennett", "Youssef Khoury",
    "Amna Al Dhaheri", "Rohan Kapoor", "Huda Al Shamsi", "David Mercer",
    "Khalifa Al Ketbi", "Anjali Menon", "Samir Mansour", "Moza Al Falasi",
    "Aditya Sharma", "Nadia Qureshi", "Obaid Al Nuaimi", "Hannah Clarke",
    "Zayed Al Mansoori", "Deepak Iyer", "Salma Al-Masri", "Pauline Laurent",
    "Majid Al Zaabi",
]

SEGMENT_CONFIG = {
    "Mass Salaried": {
        "weight": 0.42,
        "income_range": (6_000, 15_000),
        "casa_mult": (0.8, 3.5),
        "fd_prob": 0.12,
        "fd_range": (25_000, 100_000),
        "loan_prob": 0.45,
        "card_prob": 0.65,
        "wps_prob": 0.88,
    },
    "Emerging Affluent": {
        "weight": 0.28,
        "income_range": (15_000, 35_000),
        "casa_mult": (1.5, 5.5),
        "fd_prob": 0.30,
        "fd_range": (75_000, 350_000),
        "loan_prob": 0.52,
        "card_prob": 0.85,
        "wps_prob": 0.82,
    },
    "Priority": {
        "weight": 0.16,
        "income_range": (35_000, 80_000),
        "casa_mult": (2.5, 8.0),
        "fd_prob": 0.55,
        "fd_range": (250_000, 1_500_000),
        "loan_prob": 0.48,
        "card_prob": 0.92,
        "wps_prob": 0.70,
    },
    "Private": {
        "weight": 0.05,
        "income_range": (85_000, 260_000),
        "casa_mult": (4.0, 14.0),
        "fd_prob": 0.78,
        "fd_range": (1_000_000, 6_000_000),
        "loan_prob": 0.35,
        "card_prob": 0.95,
        "wps_prob": 0.35,
    },
    "SME Owner": {
        "weight": 0.09,
        "income_range": (25_000, 110_000),
        "casa_mult": (2.0, 7.0),
        "fd_prob": 0.42,
        "fd_range": (150_000, 1_200_000),
        "loan_prob": 0.58,
        "card_prob": 0.82,
        "wps_prob": 0.15,
    },
}


def _generate_rms(rng: np.random.Generator) -> pd.DataFrame:
    segments = ["Mass Salaried", "Emerging Affluent", "Priority", "Private", "SME Owner"]
    seg_counts = [6, 7, 6, 3, 3]
    rm_segments = []
    for seg, cnt in zip(segments, seg_counts):
        rm_segments.extend([seg] * cnt)

    rows = []
    for i, (rm_name, seg_focus) in enumerate(zip(RM_NAMES, rm_segments), start=1):
        branch_name, region = UAE_BRANCHES[(i - 1) % len(UAE_BRANCHES)]
        target_map = {
            "Mass Salaried": 180_000,
            "Emerging Affluent": 420_000,
            "Priority": 950_000,
            "Private": 2_200_000,
            "SME Owner": 780_000,
        }
        rows.append(
            {
                "rm_id": f"RM{i:03d}",
                "rm_name": rm_name,
                "branch_name": branch_name,
                "region": region,
                "segment_focus": seg_focus,
                "monthly_revenue_target_aed": float(target_map[seg_focus]),
                "monthly_cross_sell_target": int(rng.integers(8, 18)),
                "tenure_years": round(float(rng.uniform(1.2, 11.5)), 1),
            }
        )
    return pd.DataFrame(rows)


def _generate_banking_snapshot(
    n_customers: int,
    seed: int,
    rm_df: pd.DataFrame,
    include_future_churn_label: bool = False,
    cif_prefix: str = "CIF",
) -> dict[str, pd.DataFrame]:
    """Generate a coherent point-in-time snapshot of UAE banking customers & products.

    When `include_future_churn_label=True`, generates a realistic forward 90-day
    churn outcome based on observable behavioral signals + realistic stochastic
    noise (used exclusively as a historical cohort to train the Phase 2 ML model
    without target leakage).
    """
    rng = np.random.default_rng(seed)

    segments = list(SEGMENT_CONFIG.keys())
    weights = [SEGMENT_CONFIG[s]["weight"] for s in segments]
    cust_segments = rng.choice(segments, size=n_customers, p=weights)

    rm_by_seg = {
        seg: rm_df[rm_df["segment_focus"] == seg]["rm_id"].tolist()
        for seg in segments
    }
    rm_region_map = dict(zip(rm_df["rm_id"], rm_df["region"]))

    # Latent stress factor (represents real-world propensity toward attrition behaviors)
    # Deliberately correlated across segments so Priority/Emerging Affluent show
    # realistic competitive FD/CASA pressure for Executive Copilot diagnostics.
    seg_stress_boost = {
        "Mass Salaried": 0.04,
        "Emerging Affluent": 0.07,
        "Priority": 0.09,  # Rate-sensitive competition from UAE digital banks
        "Private": 0.02,
        "SME Owner": 0.05,
    }

    customers_rows = []
    accounts_rows = []
    deposits_rows = []
    loans_rows = []
    cards_rows = []
    txns_rows = []
    digital_rows = []
    complaints_rows = []
    labels_rows = []

    acct_seq = 1
    dep_seq = 1
    loan_seq = 1
    card_seq = 1
    comp_seq = 1

    for idx in range(1, n_customers + 1):
        cif_id = f"{cif_prefix}{100000 + idx}"
        seg = str(cust_segments[idx - 1])
        cfg = SEGMENT_CONFIG[seg]

        # Assign RM matching segment focus
        rm_id = str(rng.choice(rm_by_seg[seg]))
        emirate = rm_region_map[rm_id]

        # Residency & Demographics (UAE realistic ~18% Emirati, ~82% Expat)
        emirati_prob = 0.28 if seg in ("Priority", "Private") else 0.16
        is_emirati = bool(rng.random() < emirati_prob)
        residency = "UAE National" if is_emirati else "Expat Resident"

        if is_emirati:
            nationality = "UAE National"
            full_name = f"{rng.choice(FIRST_NAMES_EMIRATI)} {rng.choice(LAST_NAMES_EMIRATI)}"
            banking_pref = "Islamic" if rng.random() < 0.62 else "Conventional"
            visa_days_to_expiry = 999  # Citizens do not have visa expiry risk
        else:
            nationality = str(
                rng.choice(
                    ["South Asian", "MENA", "Western", "GCC", "East Asian"],
                    p=[0.44, 0.24, 0.15, 0.08, 0.09],
                )
            )
            full_name = f"{rng.choice(FIRST_NAMES_EXPAT)} {rng.choice(LAST_NAMES_EXPAT)}"
            banking_pref = "Islamic" if rng.random() < 0.30 else "Conventional"
            # ~9% of expats have upcoming EID/visa expiry within 60 days
            if rng.random() < 0.09:
                visa_days_to_expiry = int(rng.integers(5, 60))
            else:
                visa_days_to_expiry = int(rng.integers(61, 730))

        age = int(rng.integers(23, 66))
        if age >= 60 and is_emirati:
            employment_status = "Pensioner"
        elif seg == "SME Owner":
            employment_status = "Self-Employed"
        else:
            employment_status = "Salaried"

        inc_lo, inc_hi = cfg["income_range"]
        monthly_income = round(float(rng.uniform(inc_lo, inc_hi)), -2)
        tenure_months = int(rng.integers(4, 132))
        onboarding_date = AS_OF_DATE - timedelta(days=tenure_months * 30)

        # AECB Credit Score (300 - 900, realistic UAE retail distribution)
        base_aecb = {
            "Mass Salaried": 640,
            "Emerging Affluent": 705,
            "Priority": 755,
            "Private": 795,
            "SME Owner": 690,
        }[seg]
        aecb_score = int(np.clip(rng.normal(base_aecb, 65), 350, 895))

        # Latent attrition driver archetype (makes downstream churn & exec insights rich)
        is_at_risk_behavior = rng.random() < (0.14 + seg_stress_boost[seg])
        risk_archetype = "healthy"
        if is_at_risk_behavior:
            archetype_probs = [0.30, 0.28, 0.24, 0.18]
            risk_archetype = str(
                rng.choice(
                    ["salary_stop", "rate_shopper", "service_friction", "relocation"],
                    p=archetype_probs,
                )
            )
            if risk_archetype == "relocation" and is_emirati:
                risk_archetype = "rate_shopper"
            if risk_archetype == "relocation":
                visa_days_to_expiry = int(rng.integers(8, 45))

        birth_year = AS_OF_DATE.year - age
        eid_masked = f"784-{birth_year}-{int(rng.integers(1000000, 9999999))}-{int(rng.integers(1, 9))}"
        email_slug = full_name.lower().replace(" ", ".").replace("-", "")
        phone_uae = f"+971-5{int(rng.choice([0, 2, 4, 5, 6, 8]))}-{int(rng.integers(1000000, 9999999))}"

        customers_rows.append(
            {
                "cif_id": cif_id,
                "full_name": full_name,
                "emirates_id_masked": eid_masked,
                "email": f"{email_slug}.{idx}@example.ae",
                "phone_uae": phone_uae,
                "nationality_group": nationality,
                "residency_status": residency,
                "emirate": emirate,
                "age": age,
                "segment": seg,
                "banking_preference": banking_pref,
                "employment_status": employment_status,
                "monthly_income_aed": monthly_income,
                "aecb_score": aecb_score,
                "tenure_months": tenure_months,
                "visa_eid_days_to_expiry": visa_days_to_expiry,
                "rm_id": rm_id,
                "onboarding_date": onboarding_date.isoformat(),
                "is_active": True,
            }
        )

        # --- 2. ACCOUNTS (CASA) ---
        wps_flag = bool(employment_status == "Salaried" and rng.random() < cfg["wps_prob"])
        wps_missed = 0
        if wps_flag:
            if risk_archetype == "salary_stop":
                wps_missed = int(rng.choice([1, 2, 3], p=[0.45, 0.35, 0.20]))
            elif rng.random() < 0.03:
                wps_missed = 1

        casa_lo, casa_hi = cfg["casa_mult"]
        bal_90d = round(monthly_income * float(rng.uniform(casa_lo, casa_hi)), 2)

        if risk_archetype == "salary_stop":
            bal_60d = bal_90d * float(rng.uniform(0.68, 0.90))
            bal_30d = bal_60d * float(rng.uniform(0.55, 0.85))
            bal_cur = bal_30d * float(rng.uniform(0.45, 0.82))
        elif risk_archetype == "rate_shopper":
            bal_60d = bal_90d * float(rng.uniform(0.82, 0.96))
            bal_30d = bal_60d * float(rng.uniform(0.60, 0.85))
            bal_cur = bal_30d * float(rng.uniform(0.55, 0.80))
        elif risk_archetype == "relocation":
            bal_60d = bal_90d * float(rng.uniform(0.75, 0.95))
            bal_30d = bal_60d * float(rng.uniform(0.50, 0.78))
            bal_cur = bal_30d * float(rng.uniform(0.35, 0.72))
        elif risk_archetype == "service_friction":
            bal_60d = bal_90d * float(rng.uniform(0.85, 1.00))
            bal_30d = bal_60d * float(rng.uniform(0.72, 0.92))
            bal_cur = bal_30d * float(rng.uniform(0.65, 0.90))
        else:
            # Healthy customers slightly grow or fluctuate normally
            bal_60d = bal_90d * float(rng.uniform(0.94, 1.08))
            bal_30d = bal_60d * float(rng.uniform(0.95, 1.09))
            bal_cur = bal_30d * float(rng.uniform(0.95, 1.10))

        bal_cur = round(max(bal_cur, 500.0), 2)
        bal_30d = round(max(bal_30d, 500.0), 2)
        bal_60d = round(max(bal_60d, 500.0), 2)
        avg_bal = round((bal_cur + bal_30d + bal_60d + bal_90d) / 4.0, 2)

        acct_type = (
            "Islamic Mudaraba Savings"
            if banking_pref == "Islamic" and not wps_flag
            else ("Salary Account" if wps_flag else "Current")
        )
        last_sal_days = 15 + (wps_missed * 30) if wps_flag else 999
        last_sal_date = (AS_OF_DATE - timedelta(days=last_sal_days)).isoformat() if wps_flag else None

        accounts_rows.append(
            {
                "account_id": f"ACC{acct_seq:07d}",
                "cif_id": cif_id,
                "account_type": acct_type,
                "currency": "AED",
                "current_balance_aed": bal_cur,
                "balance_30d_ago_aed": bal_30d,
                "balance_60d_ago_aed": bal_60d,
                "balance_90d_ago_aed": bal_90d,
                "avg_monthly_balance_aed": avg_bal,
                "wps_salary_flag": wps_flag,
                "wps_salary_missed_months": wps_missed,
                "last_salary_credit_date": last_sal_date,
                "account_status": "Active",
            }
        )
        acct_seq += 1

        # --- 3. DEPOSITS (Fixed Deposit / Islamic Wakala) ---
        has_fd = bool(rng.random() < cfg["fd_prob"] or (risk_archetype == "rate_shopper" and seg in ("Emerging Affluent", "Priority", "Private")))
        fd_principal = 0.0
        nearest_fd_maturity = 999
        if has_fd:
            fd_lo, fd_hi = cfg["fd_range"]
            fd_principal = round(float(rng.uniform(fd_lo, fd_hi)), -3)
            if risk_archetype == "rate_shopper":
                days_to_mat = int(rng.integers(5, 40))
                auto_renew = False
                rate_pct = round(float(rng.uniform(2.8, 3.6)), 2)  # Below-market legacy rate!
            else:
                days_to_mat = int(rng.integers(15, 365))
                auto_renew = bool(rng.random() < 0.72)
                rate_pct = round(float(rng.uniform(3.9, 4.9)), 2)
            nearest_fd_maturity = days_to_mat

            deposits_rows.append(
                {
                    "deposit_id": f"DEP{dep_seq:06d}",
                    "cif_id": cif_id,
                    "product_name": "Islamic Wakala Deposit" if banking_pref == "Islamic" else "Fixed Deposit AED",
                    "principal_aed": fd_principal,
                    "profit_or_interest_rate_pct": rate_pct,
                    "days_to_maturity": days_to_mat,
                    "auto_renew_flag": auto_renew,
                    "is_active": True,
                }
            )
            dep_seq += 1

        # --- 4. LOANS / ISLAMIC FINANCE ---
        total_emi = 0.0
        max_dpd = 0
        if rng.random() < cfg["loan_prob"]:
            if banking_pref == "Islamic":
                loan_type = str(rng.choice(["Murabaha Personal Finance", "Auto Loan", "Ijara Home Finance"], p=[0.55, 0.25, 0.20]))
            else:
                loan_type = str(rng.choice(["Personal Loan", "Auto Loan", "Home Mortgage"], p=[0.55, 0.25, 0.20]))

            if "Home" in loan_type:
                orig_amt = round(monthly_income * float(rng.uniform(28, 65)), -3)
                rate = round(float(rng.uniform(4.2, 5.8)), 2)
                rem_months = int(rng.integers(48, 240))
            elif "Auto" in loan_type:
                orig_amt = round(monthly_income * float(rng.uniform(4, 10)), -3)
                rate = round(float(rng.uniform(3.5, 5.2)), 2)
                rem_months = int(rng.integers(12, 54))
            else:
                orig_amt = round(monthly_income * float(rng.uniform(5, 16)), -3)
                rate = round(float(rng.uniform(5.2, 8.9)), 2)
                rem_months = int(rng.integers(12, 48))

            outstanding = round(orig_amt * float(rng.uniform(0.30, 0.92)), 2)
            # Cap realistic EMI so most customers sit below 45% DBR, with a small stressed tail
            raw_emi = (outstanding / max(rem_months, 6)) * (1 + (rate / 100.0) / 2.0)
            emi = round(min(raw_emi, monthly_income * float(rng.uniform(0.22, 0.44))), 2)
            total_emi += emi

            dpd_prob = 0.14 if aecb_score < 620 else 0.03
            dpd = int(rng.choice([15, 30, 60, 90], p=[0.45, 0.30, 0.15, 0.10])) if rng.random() < dpd_prob else 0
            max_dpd = max(max_dpd, dpd)

            loans_rows.append(
                {
                    "loan_id": f"LN{loan_seq:06d}",
                    "cif_id": cif_id,
                    "loan_type": loan_type,
                    "original_amount_aed": orig_amt,
                    "outstanding_balance_aed": outstanding,
                    "monthly_emi_aed": emi,
                    "interest_or_profit_rate_pct": rate,
                    "dpd_days": dpd,
                    "remaining_tenure_months": rem_months,
                }
            )
            loan_seq += 1

        # --- 5. CREDIT / COVERED CARDS ---
        card_spend_cur = 0.0
        if rng.random() < cfg["card_prob"]:
            tier_map = {
                "Mass Salaried": "Titanium",
                "Emerging Affluent": "Platinum",
                "Priority": "Signature",
                "Private": "Infinite",
                "SME Owner": "Signature",
            }
            card_tier = f"Islamic Covered {tier_map[seg]}" if banking_pref == "Islamic" else tier_map[seg]
            credit_limit = round(monthly_income * float(rng.uniform(1.5, 3.2)), -2)
            util = float(rng.uniform(0.10, 0.82))
            outstanding_card = round(credit_limit * util, 2)
            spend_90d = round(monthly_income * float(rng.uniform(0.18, 0.55)), 2)
            if is_at_risk_behavior:
                spend_cur = round(spend_90d * float(rng.uniform(0.25, 0.72)), 2)
            else:
                spend_cur = round(spend_90d * float(rng.uniform(0.85, 1.20)), 2)
            card_spend_cur = spend_cur

            cards_rows.append(
                {
                    "card_id": f"CRD{card_seq:06d}",
                    "cif_id": cif_id,
                    "card_tier": card_tier,
                    "credit_limit_aed": credit_limit,
                    "current_outstanding_aed": outstanding_card,
                    "utilization_pct": round(util * 100.0, 1),
                    "monthly_spend_current_aed": spend_cur,
                    "monthly_spend_90d_avg_aed": spend_90d,
                    "revolving_flag": bool(util > 0.45 and rng.random() < 0.6),
                    "annual_fee_disputed_flag": bool(risk_archetype == "service_friction" and rng.random() < 0.55),
                }
            )
            card_seq += 1

        # --- 6. TRANSACTIONS (Last 3 Months Aggregated Flows) ---
        ext_outflow_ratio_cur = 0.08
        for m_off in (0, -1, -2):
            sal_credit = monthly_income if (wps_flag and (m_off < -wps_missed or wps_missed == 0)) else 0.0
            other_inflow = monthly_income * float(rng.uniform(0.10, 0.65))
            inflow = round(sal_credit + other_inflow, 2)

            if risk_archetype == "rate_shopper" and m_off == 0:
                ext_transfer = round((bal_90d * float(rng.uniform(0.20, 0.45))) + monthly_income * 0.4, 2)
                remittance = round(monthly_income * float(rng.uniform(0.05, 0.20)), 2)
            elif risk_archetype == "relocation" and m_off == 0:
                ext_transfer = round(monthly_income * float(rng.uniform(0.15, 0.35)), 2)
                remittance = round(bal_90d * float(rng.uniform(0.30, 0.60)), 2)
            elif risk_archetype == "salary_stop" and m_off == 0:
                ext_transfer = round(monthly_income * float(rng.uniform(0.35, 0.70)), 2)
                remittance = round(monthly_income * float(rng.uniform(0.10, 0.30)), 2)
            else:
                ext_transfer = round(monthly_income * float(rng.uniform(0.03, 0.16)), 2)
                remittance = round(monthly_income * float(rng.uniform(0.05, 0.25 if not is_emirati else 0.08)), 2)

            pos_spend = round(card_spend_cur * 0.8 + monthly_income * float(rng.uniform(0.10, 0.25)), 2)
            outflow = round(ext_transfer + remittance + pos_spend + total_emi, 2)
            if m_off == 0:
                ext_outflow_ratio_cur = ext_transfer / max(outflow, 1.0)

            txns_rows.append(
                {
                    "cif_id": cif_id,
                    "month_offset": m_off,
                    "total_inflow_aed": inflow,
                    "total_outflow_aed": outflow,
                    "salary_credit_aed": round(sal_credit, 2),
                    "international_remittance_aed": remittance,
                    "pos_ecomm_spend_aed": pos_spend,
                    "external_bank_transfer_out_aed": ext_transfer,
                    "txn_count": int(rng.integers(8, 65)),
                }
            )

        # --- 7. DIGITAL ACTIVITY ---
        logins_90d_avg = float(rng.uniform(10, 34))
        if is_at_risk_behavior:
            logins_prev_30 = int(max(1, logins_90d_avg * float(rng.uniform(0.55, 0.90))))
            logins_30d = int(max(0, logins_prev_30 * float(rng.uniform(0.15, 0.65))))
            days_last_login = int(rng.integers(10, 48))
            drop_off = round(float(rng.uniform(0.28, 0.62)), 2)
        else:
            logins_prev_30 = int(max(3, logins_90d_avg * float(rng.uniform(0.88, 1.15))))
            logins_30d = int(max(3, logins_prev_30 * float(rng.uniform(0.90, 1.20))))
            days_last_login = int(rng.integers(0, 10))
            drop_off = round(float(rng.uniform(0.04, 0.22)), 2)

        digital_rows.append(
            {
                "cif_id": cif_id,
                "app_logins_30d": logins_30d,
                "app_logins_prev_30d": logins_prev_30,
                "app_logins_90d_avg": round(logins_90d_avg, 1),
                "days_since_last_login": days_last_login,
                "mobile_registered": True,
                "whatsapp_banking_active": bool(rng.random() < 0.62),
                "push_open_rate": round(float(rng.uniform(0.05, 0.35 if is_at_risk_behavior else 0.72)), 2),
                "session_drop_off_rate": drop_off,
            }
        )

        # --- 8. COMPLAINTS ---
        open_sla_breach_count = 0
        has_complaint = (risk_archetype == "service_friction") or (rng.random() < 0.14)
        if has_complaint:
            n_comp = int(rng.choice([1, 2], p=[0.65, 0.35])) if risk_archetype == "service_friction" else 1
            for _ in range(n_comp):
                if risk_archetype == "service_friction":
                    cat = str(
                        rng.choice(
                            ["Card Fee Dispute", "Account Block / KYC", "RM Service Quality", "FX / Remittance Charge"],
                            p=[0.35, 0.25, 0.25, 0.15],
                        )
                    )
                    sev = str(rng.choice(["High", "Critical"], p=[0.6, 0.4]))
                    days_open = int(rng.integers(6, 22))  # Breaches CBUAE 5-day SLA!
                    is_resolved = bool(rng.random() < 0.20)
                    csat = int(rng.choice([1, 2], p=[0.65, 0.35]))
                else:
                    cat = str(
                        rng.choice(
                            ["Card Fee Dispute", "Loan Processing Delay", "Digital App Crash", "FX / Remittance Charge"]
                        )
                    )
                    sev = str(rng.choice(["Low", "Medium"], p=[0.65, 0.35]))
                    days_open = int(rng.integers(1, 6))
                    is_resolved = bool(rng.random() < 0.85)
                    csat = int(rng.choice([3, 4, 5], p=[0.25, 0.45, 0.30]))

                sla_breached = bool(days_open > settings.cbuae_complaint_sla_days)
                if sla_breached and not is_resolved:
                    open_sla_breach_count += 1

                complaints_rows.append(
                    {
                        "complaint_id": f"CMP{comp_seq:06d}",
                        "cif_id": cif_id,
                        "category": cat,
                        "severity": sev,
                        "days_open": days_open,
                        "is_resolved": is_resolved,
                        "sla_breached_flag": sla_breached,
                        "csat_score": csat,
                        "created_days_ago": days_open + int(rng.integers(0, 15)),
                    }
                )
                comp_seq += 1

        # --- OPTIONAL HISTORICAL FORWARD CHURN LABEL (for Phase 2 non-leaked training) ---
        if include_future_churn_label:
            casa_drop_90d = (bal_cur - bal_90d) / max(bal_90d, 1.0)
            login_drop = (logins_30d - logins_90d_avg) / max(logins_90d_avg, 1.0)

            # Log-odds driven ONLY by observable banking signals + realistic noise
            # (calibrated so ROC-AUC lands in a realistic enterprise range ~0.85-0.90)
            logit = -3.15
            logit += 1.45 * min(wps_missed, 2)
            logit += 2.35 * max(0.0, -casa_drop_90d)
            logit += 1.35 * min(open_sla_breach_count, 2)
            logit += 1.60 * max(0.0, ext_outflow_ratio_cur - 0.18)
            logit += 0.95 * (1.0 if (has_fd and nearest_fd_maturity <= 45) else 0.0)
            logit += 1.05 * (1.0 if (not is_emirati and visa_days_to_expiry <= 45) else 0.0)
            logit += 0.85 * max(0.0, -login_drop)
            logit -= 0.25 * (1.0 if total_emi > 0 else 0.0)  # Loans create switching friction
            logit += float(rng.normal(0.0, 0.95))  # Realistic irreducible human noise

            churn_prob_true = 1.0 / (1.0 + np.exp(-logit))
            churned_next_90d = int(rng.random() < churn_prob_true)
            labels_rows.append(
                {
                    "cif_id": cif_id,
                    "churned_next_90d": churned_next_90d,
                }
            )

    result = {
        "customers": pd.DataFrame(customers_rows),
        "accounts": pd.DataFrame(accounts_rows),
        "deposits": pd.DataFrame(deposits_rows),
        "loans": pd.DataFrame(loans_rows),
        "cards": pd.DataFrame(cards_rows),
        "transactions_monthly": pd.DataFrame(txns_rows),
        "digital_activity": pd.DataFrame(digital_rows),
        "complaints": pd.DataFrame(complaints_rows),
    }
    if include_future_churn_label:
        result["churn_labels"] = pd.DataFrame(labels_rows)
    return result


def generate_all_raw_data(
    n_active_customers: int = 2_500,
    n_historical_customers: int = 4_000,
    output_dir: Path | None = None,
) -> dict[str, int]:
    """Generate both the live current UAE banking snapshot and a separate
    historical cohort (T-90d) for leakage-free ML churn training.

    Returns row counts per generated Parquet dataset.
    """
    out = output_dir or settings.raw_data_dir
    out.mkdir(parents=True, exist_ok=True)
    hist_dir = out / "historical"
    hist_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(42)
    rm_df = _generate_rms(rng)
    rm_df.to_parquet(out / "rm_hierarchy.parquet", index=False)

    # Current live banking portfolio (scored in production)
    live_tables = _generate_banking_snapshot(
        n_customers=n_active_customers,
        seed=42,
        rm_df=rm_df,
        include_future_churn_label=False,
        cif_prefix="CIF",
    )

    counts = {"rm_hierarchy": len(rm_df)}
    for name, df in live_tables.items():
        df.to_parquet(out / f"{name}.parquet", index=False)
        counts[name] = len(df)

    # Separate historical cohort (T-90d features + observed 90d churn outcome)
    # Using a distinct seed & CIF prefix enforces strict train/live separation
    hist_tables = _generate_banking_snapshot(
        n_customers=n_historical_customers,
        seed=2026,
        rm_df=rm_df,
        include_future_churn_label=True,
        cif_prefix="HCIF",
    )
    for name, df in hist_tables.items():
        df.to_parquet(hist_dir / f"{name}.parquet", index=False)
        counts[f"historical_{name}"] = len(df)

    return counts
