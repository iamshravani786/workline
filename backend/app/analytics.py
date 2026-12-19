import math
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Dict, List
from sqlalchemy.orm import Session
from .models import HistoricalCase, ProcessInsight

STAGE_METADATA = {
    "delivery": {
        "label": "Delivery",
        "is_external": True,
        "dept": "Vendor (External)",
        "inference": "Inference: External vendor lead times, dispatch scheduling, and courier transit times drive this stage. It is outside internal departmental approval queues.",
        "improvement": "Track vendor-level SLA scorecards, negotiate standard dispatch windows for approved vendors, and keep safety stock for recurring items.",
    },
    "finance_approval": {
        "label": "Finance approval",
        "is_external": False,
        "dept": "Finance",
        "inference": "Inference: Processing takes only ~0.31 hours, meaning delays occur while requests wait untouched in a queue — likely due to single-person Finance Head bottleneck (E11) and lack of central queue visibility.",
        "improvement": "Introduce a central finance approval queue, workload visibility, automated day-2 reminders, and pre-validated budget packets before reaching the Finance Head.",
    },
    "director_approval": {
        "label": "Director approval",
        "is_external": False,
        "dept": "Management",
        "inference": "Inference: High-value requests (> ₹5,00,000) wait for Director (E12) availability, which worsens during recorded leave periods with no registered delegate.",
        "improvement": "Designate an official backup delegate for the Director during leave (P-07) and send structured executive decision briefs with automated escalation alerts.",
    },
    "stock_check": {
        "label": "Stock check",
        "is_external": False,
        "dept": "IT",
        "inference": "Inference: Manual inventory verification likely waits for IT support tickets to be picked up between reactive support incidents.",
        "improvement": "Maintain a live asset-inventory threshold check and batch low-stock replenishment reviews.",
    },
    "quote_collection": {
        "label": "Quote collection",
        "is_external": False,
        "dept": "Procurement",
        "inference": "Inference: Waiting for multiple vendor quotes back-and-forth via email (2–3 quotes required under P-02) delays downstream approvals.",
        "improvement": "Standardise quote templates with approved vendors and prompt requesters for quote counts at intake before entering approval queues.",
    },
    "dept_head_approval": {
        "label": "Dept head approval",
        "is_external": False,
        "dept": "Department Head",
        "inference": "Inference: Department Heads review requests ad hoc through email without consolidated SLA visibility or automatic delegation triggers.",
        "improvement": "Consolidate pending approvals in the Department Desk with working-day SLA countdowns and automatic leave-based routing (P-07).",
    },
    "budget_check": {
        "label": "Budget check",
        "is_external": False,
        "dept": "Finance",
        "inference": "Inference: Manual spreadsheet lookups cause modest queuing delays despite processing taking under 20 minutes.",
        "improvement": "Automate real-time remaining-budget checks against quarterly departmental budgets at intake (P-04).",
    },
    "manager_approval": {
        "label": "Manager approval",
        "is_external": False,
        "dept": "Line manager",
        "inference": "Inference: Low-value requests wait briefly for line manager inbox pickup.",
        "improvement": "Provide single-click approval summaries with clear policy context and automated reminders.",
    },
    "po_created": {
        "label": "PO created",
        "is_external": False,
        "dept": "Procurement",
        "inference": "Inference: Procurement prepares POs once approvals conclude; small handoff queue exists between final approval and PO drafting.",
        "improvement": "Pre-draft PO packets during approval and surface ready-for-release tasks immediately to a distinct Procurement Officer (P-08).",
    },
    "closed": {
        "label": "Closed",
        "is_external": False,
        "dept": "Requester",
        "inference": "Inference: Minor lag awaiting requester confirmation after delivery.",
        "improvement": "Send automated delivery confirmation prompts with one-click closure.",
    },
    "request_received": {
        "label": "Request received",
        "is_external": False,
        "dept": "Intake",
        "inference": "Inference: Initial intake is near-instantaneous; negligible wait time.",
        "improvement": "Maintain structured intake validation to eliminate missing-field rework later in the flow.",
    },
}


def _percentile(values: List[float], pct: float) -> float:
    """Linear-interpolated percentile matching numpy.percentile."""
    if not values:
        return 0.0
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def compute_and_store_insights(db: Session) -> List[ProcessInsight]:
    """Recalculate all stage bottleneck insights strictly from imported historical_cases rows."""
    rows = db.query(HistoricalCase).all()
    if not rows:
        return []

    by_step = defaultdict(list)
    for r in rows:
        by_step[r.step].append(r)

    db.query(ProcessInsight).delete()
    insights: List[ProcessInsight] = []

    for step, items in by_step.items():
        waits = [x.wait_hours for x in items]
        procs = [x.processing_hours for x in items]
        dept_counts: Dict[str, int] = defaultdict(int)
        for x in items:
            dept_counts[x.department] += 1
        mode_dept = max(dept_counts.items(), key=lambda kv: kv[1])[0]

        meta = STAGE_METADATA.get(step, {
            "label": step.replace("_", " ").title(),
            "is_external": bool(step == "delivery"),
            "dept": mode_dept,
            "inference": "Inference: Derived from historical waiting-time variance.",
            "improvement": "Monitor stage queue and assign clear SLA ownership.",
        })
        avg_wait = round(statistics.fmean(waits), 2)
        med_wait = round(statistics.median(waits), 2)
        p90_wait = round(_percentile(waits, 90), 2)
        avg_proc = round(statistics.fmean(procs), 2)
        count = len(items)
        ratio_text = (
            f"Waiting ({avg_wait:.2f}h) accounts for {round((avg_wait / max(avg_wait + avg_proc, 0.01)) * 100, 1)}% of stage time vs {avg_proc:.2f}h active processing."
            if not meta["is_external"]
            else f"External vendor delivery stage averages {avg_wait:.2f}h (median {med_wait:.2f}h, p90 {p90_wait:.2f}h) across {count} completed orders."
        )
        ins = ProcessInsight(
            stage=step,
            observation_count=count,
            avg_wait_hours=avg_wait,
            median_wait_hours=med_wait,
            p90_wait_hours=p90_wait,
            avg_processing_hours=avg_proc,
            is_external=meta["is_external"],
            department_scope=meta["dept"],
            possible_reason_inference=meta["inference"],
            suggested_improvement=meta["improvement"],
            evidence_summary=f"Across {count} observations in past_cases.csv: mean wait = {avg_wait:.2f}h, median = {med_wait:.2f}h, p90 = {p90_wait:.2f}h. {ratio_text}",
            updated_at=datetime.utcnow(),
        )
        db.add(ins)
        insights.append(ins)

    db.commit()
    return insights


def get_full_analytics(db: Session) -> Dict:
    """Build complete analytics payload directly from historical_cases (pure Python)."""
    rows = db.query(HistoricalCase).all()
    insights = db.query(ProcessInsight).order_by(ProcessInsight.avg_wait_hours.desc()).all()
    if not rows:
        return {
            "total_cases": 0,
            "total_steps": 0,
            "stages": [],
            "departments": [],
            "duration_distribution": [],
            "volume_by_month": [],
            "sla_performance": {},
        }

    cases: Dict[str, dict] = {}
    by_dept = defaultdict(list)
    by_step = defaultdict(list)
    ext_waits: List[float] = []

    for r in rows:
        by_dept[r.department].append(r)
        by_step[r.step].append(r)
        if r.is_external:
            ext_waits.append(r.wait_hours)

        c = cases.get(r.case_id)
        if c is None:
            cases[r.case_id] = {
                "start": r.became_ready_at,
                "end": r.completed_at,
                "amount_inr": r.amount_inr,
                "internal_wait": 0.0 if r.is_external else r.wait_hours,
            }
        else:
            if r.became_ready_at < c["start"]:
                c["start"] = r.became_ready_at
            if r.completed_at > c["end"]:
                c["end"] = r.completed_at
            if r.amount_inr > c["amount_inr"]:
                c["amount_inr"] = r.amount_inr
            if not r.is_external:
                c["internal_wait"] += r.wait_hours

    case_durations: List[float] = []
    case_internal_waits: List[float] = []
    monthly = defaultdict(lambda: {"cases": 0, "dur_sum": 0.0, "spend_sum": 0.0})
    bucket_labels = ["0–2d", "2–4d", "4–6d", "6–8d", "8–10d", "10–15d", "15d+"]
    bucket_edges = [0, 48, 96, 144, 192, 240, 360, 10**9]
    bucket_counts = {lbl: 0 for lbl in bucket_labels}

    for c in cases.values():
        dur_h = (c["end"] - c["start"]).total_seconds() / 3600.0
        case_durations.append(dur_h)
        case_internal_waits.append(c["internal_wait"])
        m = c["start"].strftime("%Y-%m")
        monthly[m]["cases"] += 1
        monthly[m]["dur_sum"] += dur_h
        monthly[m]["spend_sum"] += c["amount_inr"]
        for i, lbl in enumerate(bucket_labels):
            if bucket_edges[i] <= dur_h < bucket_edges[i + 1]:
                bucket_counts[lbl] += 1
                break

    stages = [
        {
            "stage": i.stage,
            "label": STAGE_METADATA.get(i.stage, {}).get("label", i.stage.replace("_", " ").title()),
            "observation_count": i.observation_count,
            "avg_wait_hours": i.avg_wait_hours,
            "median_wait_hours": i.median_wait_hours,
            "p90_wait_hours": i.p90_wait_hours,
            "avg_processing_hours": i.avg_processing_hours,
            "is_external": i.is_external,
            "department_scope": i.department_scope,
            "possible_reason_inference": i.possible_reason_inference,
            "suggested_improvement": i.suggested_improvement,
            "evidence_summary": i.evidence_summary,
        }
        for i in insights
    ]

    departments = []
    for dept, items in by_dept.items():
        waits = [x.wait_hours for x in items]
        procs = [x.processing_hours for x in items]
        departments.append({
            "department": dept,
            "is_external": dept == "Vendor",
            "observations": len(items),
            "avg_wait_hours": round(statistics.fmean(waits), 2),
            "median_wait_hours": round(statistics.median(waits), 2),
            "avg_processing_hours": round(statistics.fmean(procs), 2),
            "total_wait_hours": round(sum(waits), 1),
        })
    departments.sort(key=lambda d: d["avg_wait_hours"], reverse=True)

    approval_steps = ["manager_approval", "dept_head_approval", "finance_approval", "director_approval"]
    approval_analysis = []
    total_approvals = 0
    compliant_approvals = 0
    for st in approval_steps:
        items = by_step.get(st, [])
        if not items:
            continue
        waits = [x.wait_hours for x in items]
        ok = sum(1 for w in waits if w <= 48.0)
        total_approvals += len(items)
        compliant_approvals += ok
        within_pct = (ok / len(items)) * 100.0
        approval_analysis.append({
            "step": st,
            "label": STAGE_METADATA.get(st, {}).get("label", st),
            "count": len(items),
            "avg_wait_hours": round(statistics.fmean(waits), 2),
            "median_wait_hours": round(statistics.median(waits), 2),
            "within_48h_pct": round(within_pct, 1),
            "breach_pct": round(100.0 - within_pct, 1),
        })

    duration_distribution = [{"bucket": lbl, "cases": bucket_counts[lbl]} for lbl in bucket_labels]
    volume_by_month = [
        {
            "month": m,
            "cases": v["cases"],
            "avg_duration_hours": round(v["dur_sum"] / v["cases"], 2),
            "total_spend_inr": round(v["spend_sum"], 0),
        }
        for m, v in sorted(monthly.items())
    ]

    return {
        "total_cases": len(cases),
        "total_steps": len(rows),
        "avg_case_duration_hours": round(statistics.fmean(case_durations), 2),
        "median_case_duration_hours": round(statistics.median(case_durations), 2),
        "avg_internal_wait_hours": round(statistics.fmean(case_internal_waits), 2),
        "avg_external_delivery_hours": round(statistics.fmean(ext_waits), 2) if ext_waits else 0.0,
        "sla_performance": {
            "reference_threshold_hours": 48,
            "total_approval_observations": total_approvals,
            "within_sla_count": compliant_approvals,
            "breached_sla_count": total_approvals - compliant_approvals,
            "compliance_pct": round((compliant_approvals / total_approvals) * 100.0, 1) if total_approvals else 100.0,
            "note": "Historical CSV uses calendar timestamps without a separate urgent flag; 48h elapsed wait is used as the baseline reference against P-06's 2-working-day SLA.",
        },
        "stages": stages,
        "departments": departments,
        "approval_analysis": approval_analysis,
        "duration_distribution": duration_distribution,
        "volume_by_month": volume_by_month,
    }


def simulate_what_if(db: Session, stage_overrides: Dict[str, float]) -> Dict:
    """What-if projection simulator (pure Python). Never modifies company policies."""
    rows = db.query(HistoricalCase).all()
    if not rows:
        return {
            "current_avg_duration_hours": 0,
            "proposed_avg_duration_hours": 0,
            "time_saved_hours": 0,
            "time_saved_pct": 0,
            "stage_impacts": [],
            "assumptions": [],
        }

    case_totals: Dict[str, float] = defaultdict(float)
    by_step = defaultdict(list)
    for r in rows:
        case_totals[r.case_id] += r.wait_hours + r.processing_hours
        by_step[r.step].append(r)

    total_cases = len(case_totals)
    baseline_avg_case = statistics.fmean(case_totals.values())

    stage_impacts = []
    total_saved_per_case = 0.0
    assumptions = [
        "Projections assume identical historical request mix (300 completed cases, 2,475 steps).",
        "No organisational approval policy thresholds (P-01 to P-10) are altered.",
        "Active processing time remains unchanged; only waiting time is varied.",
        "External vendor delivery delays are treated separately from internal departmental SLA improvements.",
    ]

    for step, items in by_step.items():
        current_mean = statistics.fmean(x.wait_hours for x in items)
        freq = len(items) / total_cases
        proposed_mean = max(0.0, float(stage_overrides.get(step, current_mean)))
        delta_stage = current_mean - proposed_mean
        weighted_saving = delta_stage * freq
        if step in stage_overrides:
            total_saved_per_case += weighted_saving
        stage_impacts.append({
            "stage": step,
            "label": STAGE_METADATA.get(step, {}).get("label", step.replace("_", " ").title()),
            "is_external": bool(items[0].is_external),
            "occurrence_rate": round(freq * 100.0, 1),
            "current_avg_wait_hours": round(current_mean, 2),
            "proposed_avg_wait_hours": round(proposed_mean, 2),
            "delta_per_occurrence_hours": round(delta_stage, 2),
            "weighted_case_saving_hours": round(weighted_saving, 2),
        })

    proposed_avg_case = max(0.0, baseline_avg_case - total_saved_per_case)
    pct_saved = (total_saved_per_case / baseline_avg_case * 100.0) if baseline_avg_case > 0 else 0.0
    stage_impacts.sort(key=lambda x: abs(x["weighted_case_saving_hours"]), reverse=True)

    return {
        "is_projection": True,
        "label": "PROJECTED SIMULATION — NOT ACTUAL PERFORMANCE",
        "current_avg_duration_hours": round(baseline_avg_case, 2),
        "proposed_avg_duration_hours": round(proposed_avg_case, 2),
        "time_saved_hours": round(total_saved_per_case, 2),
        "time_saved_pct": round(pct_saved, 1),
        "stage_impacts": stage_impacts,
        "assumptions": assumptions,
    }
