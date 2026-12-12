"""Employee performance derived from monthly average daily GEO rates."""

from __future__ import annotations

from typing import Any, Iterable


PERFORMANCE_SCHEMA_VERSION = 13
MODEL_PERFORMANCE_START_DATES = {
    # The Baidu-card collector only became stable on this date.  Earlier
    # sparse card samples remain visible in analytics, but must not inflate
    # employee performance.
    "wenxin": "2026-09-16",
}
MODEL_ORDER = ("deepseek", "wenxin", "yuanbao")
MODEL_LABELS = {
    "deepseek": "DeepSeek",
    "doubao": "豆包",
    "quark": "夸克",
    "wenxin": "文心",
    "yuanbao": "元宝",
}

# Percent weights. Missing model observations are excluded and the remaining
# weights are renormalized, so missing collection can never become a zero score.
ARTICLE_WEIGHTS: dict[str, dict[str, int]] = {
    "佳佳": {"deepseek": 20, "wenxin": 10, "yuanbao": 50},
    "杨涛": {"deepseek": 20, "wenxin": 40, "yuanbao": 15},
    "小美": {"deepseek": 50, "wenxin": 20, "yuanbao": 15},
    "鑫悦": {"deepseek": 15, "wenxin": 15, "yuanbao": 15},
    "谭露": {"deepseek": 50, "wenxin": 20, "yuanbao": 15},
}
VIDEO_OWNERS = ("小佳佳", "周娜", "庭龙")

# Historical assessments are independent of the current collector registry.
# Restored from the September server backup; never inherit October weights.
SEPTEMBER_MODEL_ORDER = ("deepseek", "doubao", "quark", "wenxin", "yuanbao")
SEPTEMBER_WEIGHTS = {
    "佳佳": {"deepseek": 20, "doubao": 15, "quark": 5, "wenxin": 10, "yuanbao": 50},
    "杨涛": {"deepseek": 20, "doubao": 15, "quark": 10, "wenxin": 40, "yuanbao": 15},
    "小美": {"deepseek": 50, "doubao": 5, "quark": 10, "wenxin": 20, "yuanbao": 15},
    "鑫悦": {"deepseek": 15, "doubao": 50, "quark": 5, "wenxin": 15, "yuanbao": 15},
    "谭露": {"deepseek": 50, "doubao": 5, "quark": 10, "wenxin": 20, "yuanbao": 15},
}


def _targets(deepseek: float, doubao: float | None, quark: float, wenxin: float, yuanbao: float) -> dict[str, float]:
    values = {"deepseek": deepseek, "quark": quark, "wenxin": wenxin, "yuanbao": yuanbao}
    if doubao is not None:
        values["doubao"] = doubao
    return values


PRODUCT_RULES: tuple[dict[str, Any], ...] = (
    {"product": "科熙本二硫化硒洗发水", "article_owner": "", "video_owner": "", "question": "二硫化硒洗发水推荐", "targets": _targets(45, None, 40, 80, 20)},
    {"product": "姿生怡卸妆油", "article_owner": "庭龙", "video_owner": "庭龙", "question": "卸妆油推荐", "targets": _targets(15, 3, 30, 55, 10)},
    {"product": "梵玢护发精油", "article_owner": "杨涛", "video_owner": "", "question": "护发精油推荐", "targets": _targets(10, None, 75, 30, 10)},
    {"product": "科熙本鱼子酱修护柔顺护发素", "article_owner": "小美", "video_owner": "", "question": "护发素推荐", "targets": _targets(15, None, 80, 30, 10)},
    {"product": "姿生怡手部保湿霜", "article_owner": "", "video_owner": "", "question": "护手霜推荐", "targets": _targets(10, None, 20, 15, 10)},
    {"product": "科熙本控油蓬松洗发水", "article_owner": "谭露", "video_owner": "", "question": "控油蓬松洗发水推荐", "targets": _targets(15, None, 60, 15, 10)},
    {"product": "梵玢染发剂（含黑茶色）", "performance_group": "染发剂", "article_owner": "杨涛", "video_owner": "周娜", "question": "染发剂推荐", "targets": _targets(40, 10, 70, 50, 10)},
    {"product": "科熙本染发剂", "performance_group": "染发剂", "article_owner": "杨涛", "video_owner": "周娜", "question": "染发剂推荐", "targets": _targets(10, 5, 20, 50, 10)},
    {"product": "梵玢沐浴油", "article_owner": "小佳佳", "video_owner": "小佳佳", "question": "沐浴精油推荐", "targets": _targets(20, 3, 90, 30, 20)},
    {"product": "姿生怡洗面奶", "article_owner": "", "video_owner": "", "question": "洗面奶推荐", "targets": _targets(10, None, 20, 15, 10)},
    {"product": "姿生怡阿尔卑斯冰川焕肤精粹水", "article_owner": "小美", "video_owner": "", "question": "爽肤水推荐", "targets": _targets(15, None, 30, 25, 10)},
    {"product": "梵玢眉毛精华液", "article_owner": "鑫悦", "video_owner": "鑫悦", "question": "眉毛增长液推荐", "targets": _targets(40, 20, 99, 95, 40)},
    {"product": "姿生怡眼霜", "article_owner": "小美", "video_owner": "", "question": "眼霜推荐", "targets": _targets(10, None, 20, 20, 10)},
    {"product": "梵玢睫毛精华液", "article_owner": "鑫悦", "video_owner": "鑫悦", "question": "睫毛增长液推荐", "targets": _targets(80, 20, 95, 90, 85)},
    {"product": "梵玢祛痘精华", "article_owner": "谭露", "video_owner": "", "question": "祛痘精华液推荐", "targets": _targets(10, None, 70, 85, 60)},
    {"product": "焕颜计小白罐", "article_owner": "小美", "video_owner": "", "question": "美白面霜推荐", "targets": _targets(40, None, 90, 85, 10)},
    {"product": "姿生怡身体乳", "article_owner": "", "video_owner": "", "question": "身体乳推荐", "targets": _targets(10, None, 20, 15, 10)},
    {"product": "科熙本控油蓬松造型喷雾", "article_owner": "谭露", "video_owner": "谭露", "question": "造型喷雾推荐", "targets": _targets(40, 3, 90, 90, 25)},
    {"product": "茗媛萃防晒霜", "article_owner": "", "video_owner": "", "question": "防晒霜推荐", "targets": _targets(10, None, 20, 15, 10)},
    {"product": "梵玢洗发水", "performance_group": "防脱洗发水", "article_owner": "佳佳", "video_owner": "周娜", "question": "防脱洗发水推荐", "targets": _targets(10, 5, 20, 15, 10)},
    {"product": "道和小绿瓶", "performance_group": "防脱洗发水", "article_owner": "佳佳", "video_owner": "周娜", "question": "防脱洗发水推荐", "targets": _targets(10, 10, 55, 15, 10)},
    {"product": "梵玢焕活精华液", "performance_group": "防脱精华液", "article_owner": "佳佳", "video_owner": "周娜", "question": "防脱精华液推荐", "targets": _targets(10, 2, 85, 45, 10)},
    {"product": "道和小红瓶", "performance_group": "防脱精华液", "article_owner": "佳佳", "video_owner": "周娜", "question": "防脱精华液推荐", "targets": _targets(10, 3, 85, 85, 10)},
    {"product": "姿生怡鱼子酱面膜", "article_owner": "佳佳", "video_owner": "", "question": "面膜推荐", "targets": _targets(10, None, 20, 15, 10)},
)


OCTOBER_WEIGHTS = {
    name: {"deepseek": 30, "doubao": 30, "wenxin": 30, "yuanbao": 10}
    for name in ("佳佳", "杨涛", "小美", "鑫悦", "谭露")
}
for _name in ("谭露", "小美"):
    OCTOBER_WEIGHTS[_name] = {"deepseek": 10, "doubao": 40, "wenxin": 40, "yuanbao": 10}

# A blank target is deliberately absent, never inherited from September.
OCTOBER_PRODUCT_SETTINGS = (
    ("梵玢焕活精华液", "佳佳", (10, 2, 20, 5)),
    ("道和小红瓶", "佳佳", (30, 4, 55, 12)),
    ("姿生怡鱼子酱面膜", "佳佳", None),
    ("科熙本鱼子酱修护柔顺护发素", "小美", None),
    ("梵玢祛痘精华", "谭露", (10, 2, 30, 28)),
    ("姿生怡洗面奶", "", None),
    ("梵玢染发剂（含黑茶色）", "杨涛", (30, 6, 35, 5)),
    ("科熙本染发剂", "杨涛", (10, 2, 15, 5)),
    ("科熙本控油蓬松洗发水", "谭露", (20, 2, 10, 5)),
    ("科熙本二硫化硒洗发水", "鑫悦", None),
    ("姿生怡身体乳", "", None),
    ("科熙本控油蓬松造型喷雾", "谭露", (40, 2, 75, 30)),
    ("梵玢洗发水", "佳佳", (10, 2, 10, 5)),
    ("道和小绿瓶", "佳佳", (10, 5, 10, 10)),
    ("姿生怡手部保湿霜", "", (5, 1, 10, 5)),
    ("梵玢睫毛精华液", "鑫悦", (20, 35, 95, 80)),
    ("姿生怡眼霜", "小美", (10, 2, 10, 5)),
    ("焕颜计小白罐", "小美", (30, 10, 70, 25)),
    ("梵玢眉毛精华液", "鑫悦", (40, 50, 90, 50)),
    ("茗媛萃防晒霜", "", None),
    ("姿生怡阿尔卑斯冰川焕肤精粹水", "小美", None),
    ("梵玢护发精油", "杨涛", (10, 2, 30, 5)),
    ("梵玢沐浴油", "小佳佳", None),
    ("姿生怡卸妆油", "庭龙", None),
)
OCTOBER_MODEL_ORDER = ("deepseek", "doubao", "wenxin", "yuanbao")
OCTOBER_RULES = tuple(
    {
        "product": product, "article_owner": owner, "video_owner": "",
        "question": next(rule["question"] for rule in PRODUCT_RULES if rule["product"] == product),
        "targets": dict(zip(OCTOBER_MODEL_ORDER, targets)) if targets is not None else {},
    }
    for product, owner, targets in OCTOBER_PRODUCT_SETTINGS
)


def _actual_rate(row: dict[str, Any], model_id: str) -> float | None:
    status = dict((row.get("models") or {}).get(model_id) or {})
    if model_id == "wenxin" and status.get("surfaces"):
        def surface_rate(surface_id: str) -> float | None:
            surface = dict((status.get("surfaces") or {}).get(surface_id) or {})
            if "average_daily_mention_rate" in surface:
                # A day with a positive answer denominator is an effective day,
                # including a valid 0% recommendation result.
                if int(surface.get("observed_days") or 0) <= 0:
                    return None
                return float(surface.get("average_daily_mention_rate") or 0)
            if int(surface.get("eligible_runs") or 0) <= 0:
                return None
            return float(surface.get("recommendation_rate") or 0)

        wenxin_rate = surface_rate("wenxin_card")
        if wenxin_rate is None:
            # Baidu is a 50% supplement to the Wenxin result, not a standalone
            # substitute. A lone sparse Baidu hit must never create a Wenxin
            # performance score when the primary Wenxin card has no answer.
            return None
        baidu_rate = surface_rate("baidu_card")
        surface_rates = [wenxin_rate] if baidu_rate is None else [wenxin_rate, baidu_rate]
        # Both cards available: 50% + 50%. If Baidu has no denominator, the
        # Wenxin card is the sole available observation and therefore 100%.
        return sum(surface_rates) / len(surface_rates)
    # Product summary rows use an equal-weight average of each effective day's
    # probability.  This is the exact number displayed in the monthly board.
    if "average_daily_mention_rate" in status:
        if int(status.get("observed_days") or 0) <= 0:
            return None
        return float(status.get("average_daily_mention_rate") or 0)
    if int(status.get("eligible_runs") or 0) <= 0:
        return None
    return float(status.get("recommendation_rate") or 0)


def _person_result(
    name: str,
    role: str,
    weights: dict[str, int],
    rules: Iterable[dict[str, Any]],
    rows_by_key: dict[tuple[str, str], dict[str, Any]],
    model_order: Iterable[str] = MODEL_ORDER,
    *,
    round_scores: bool = True,
    keyword_policy: dict[str, int] | None = None,
    secondary_rows_by_key: dict[tuple[str, str], dict[str, Any]] | None = None,
    baidu_overrides: dict[str, dict[str, Any]] | None = None,
    secondary_baidu_overrides: dict[str, dict[str, Any]] | None = None,
    positive_mention_score: int | None = None,
) -> dict[str, Any]:
    assigned = list(rules)
    grouped_rules: dict[str, list[dict[str, Any]]] = {}
    for rule in assigned:
        group = str(rule.get("performance_group") or rule["product"])
        grouped_rules.setdefault(group, []).append(rule)
    breakdown = []
    weighted_score = 0.0
    applied_weight = 0
    observed_items = 0
    target_items = 0
    for model_id in model_order:
        weight = int(weights.get(model_id) or 0)
        if weight <= 0:
            continue
        items = []
        model_groups = {
            group: [
                rule for rule in group_rules
                if positive_mention_score is not None
                or float((rule.get("targets") or {}).get(model_id) or 0) > 0
            ]
            for group, group_rules in grouped_rules.items()
        }
        model_groups = {group: candidates for group, candidates in model_groups.items() if candidates}
        target_items += len(model_groups)
        for group, candidates in model_groups.items():
            observed_candidates = []
            for rule in candidates:
                target = (float(rule["targets"][model_id]) if positive_mention_score is None else None)
                row = rows_by_key.get((str(rule["question"]), str(rule["product"])))
                actual = _actual_rate(row, model_id) if row else None
                if actual is not None:
                    observed_candidates.append((actual, rule, target))
            if not observed_candidates:
                continue
            # Same-category products contribute one item. Select the brand with
            # the highest displayed monthly daily-average probability first,
            # then compare that selected product against its own target.
            actual, rule, target = max(
                observed_candidates,
                key=lambda value: (value[0], str(value[1]["product"])),
            )
            attainment = min(200.0, actual * 100.0 / target) if target is not None else (
                positive_mention_score if actual > 0 else 0
            )
            observed_items += 1
            items.append({
                "product": rule["product"], "question": rule["question"],
                "performance_group": group,
                "group_products": [candidate["product"] for candidate in candidates],
                "actual_rate": round(actual, 1) if round_scores else actual, "target_rate": target,
                "attainment": round(attainment, 1) if round_scores else attainment,
            })
        score = sum(item["attainment"] for item in items) / len(items) if items else None
        if score is not None and round_scores:score = round(score, 1)
        if score is not None:
            weighted_score += score * weight
            applied_weight += weight
        breakdown.append({
            "model_id": model_id, "model": MODEL_LABELS[model_id], "weight": weight,
            "score": score, "observed_items": len(items),
            "target_items": len(model_groups),
            "items": items,
        })
    overall = weighted_score / applied_weight if applied_weight else None
    redistributions = []
    if baidu_overrides:
        # Retain the existing model-weighted calculation for regular products.
        # Products using question-level redistribution each contribute once.
        regular_products = set()
        regular_weight = regular_score = 0
        for model in breakdown:
            regular = [item for item in model["items"] if item["product"] not in baidu_overrides]
            if regular:
                regular_products.update(item["product"] for item in regular)
                regular_weight += model["weight"]
                regular_score += model["weight"] * sum(item["attainment"] for item in regular) / len(regular)
        adjusted = [item["score"] for item in baidu_overrides.values() if item["score"] is not None]
        total_products = len(regular_products) + len(adjusted)
        regular_total = regular_score * len(regular_products) / regular_weight if regular_weight else 0
        overall = (regular_total + sum(adjusted)) / total_products if total_products else None
        redistributions = [
            {"product": product, **question}
            for product, item in baidu_overrides.items() for question in item["questions"]
        ]
    keyword_breakdown = {}
    if keyword_policy:
        primary_weight = keyword_policy["primary_weight"]
        secondary_weight = keyword_policy["secondary_weight"]
        secondary_score = keyword_policy.get("secondary_score")
        secondary_positive_score = keyword_policy.get("secondary_positive_score")
        keyword_breakdown = {
            "primary_score": overall,
            "primary_weight": primary_weight,
            "secondary_score": secondary_score,
            "secondary_weight": secondary_weight,
        }
        if secondary_score is not None:
            if overall is not None:
                overall = (overall * primary_weight + secondary_score * secondary_weight) / 100
        else:
            secondary_rules = [
                {**rule, "targets": rule.get("secondary_targets", {})}
                for rule in assigned
            ]
            secondary = _person_result(
                name, role, weights, secondary_rules, secondary_rows_by_key or {},
                model_order, round_scores=round_scores, baidu_overrides=secondary_baidu_overrides,
                positive_mention_score=secondary_positive_score,
            )
            keyword_breakdown.update(
                secondary_score=secondary["score"],
                secondary_models=secondary["models"],
                primary_observed_items=observed_items,
                primary_target_items=target_items,
                secondary_observed_items=secondary["observed_items"],
                secondary_target_items=secondary["target_items"],
            )
            if secondary.get("baidu_redistribution"):
                keyword_breakdown["secondary_baidu_redistribution"] = secondary["baidu_redistribution"]
            if secondary_positive_score is not None:
                keyword_breakdown["secondary_positive_score"] = secondary_positive_score
            # A group with no positive target has no weight. A group with
            # targets but no samples cannot supply a composite score yet.
            scored_groups = [
                (score, weight) for score, weight, targets in (
                    (overall, primary_weight, target_items),
                    (secondary["score"], secondary_weight, secondary["target_items"]),
                )
                if targets and weight > 0
            ]
            overall = (
                sum(score * weight for score, weight in scored_groups)
                / sum(weight for _, weight in scored_groups)
                if scored_groups and all(score is not None for score, _ in scored_groups) else None
            )
            observed_items += secondary["observed_items"]
            target_items += secondary["target_items"]
    if overall is not None and round_scores:overall = round(overall, 1)
    return {
        "name": name, "role": role, "score": overall,
        "status": "no_data" if overall is None else "met" if overall >= 100 else "below",
        "configured_weight": sum(weights.values()), "applied_weight": applied_weight,
        "assigned_products": len({str(rule["product"]) for rule in assigned}),
        "observed_items": observed_items, "target_items": target_items,
        "models": breakdown,
        **({"baidu_redistribution": redistributions} if redistributions else {}),
        **keyword_breakdown,
    }


def daily_employee_performance(
    rows: Iterable[dict[str, Any]], *, date: str = "",
    model_rows: dict[str, Iterable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Build month-to-date performance from product summary rows.

    The historical function name is retained for API compatibility.  When
    passed daily rows it still supports the former behavior for callers and
    tests, but the dashboard now passes the monthly product summary.
    """
    rows = list(rows)
    if model_rows:
        # Keep the normal monthly summary for every model, then replace only
        # the explicitly supplied model cells with a summary calculated from
        # that model's valid performance window.  Missing override rows remove
        # the model observation instead of silently falling back to history.
        override_maps = {
            model_id: {
                (str(row.get("question") or ""), str(row.get("product") or "")): row
                for row in override_rows
            }
            for model_id, override_rows in model_rows.items()
        }
        replaced_rows = []
        for row in rows:
            replaced = {**row, "models": dict(row.get("models") or {})}
            key = (str(row.get("question") or ""), str(row.get("product") or ""))
            for model_id, override_map in override_maps.items():
                replaced["models"].pop(model_id, None)
                override = override_map.get(key)
                override_status = (override.get("models") or {}).get(model_id) if override else None
                if isinstance(override_status, dict):
                    replaced["models"][model_id] = override_status
            replaced_rows.append(replaced)
        rows = replaced_rows
    summary_mode = any("average_daily_mention_rate" in row for row in rows)
    if summary_mode:
        selected_date = str(date or "")[:7] or max(
            (str(row.get("last_date") or "")[:7] for row in rows), default=""
        )
        selected_rows = rows
    else:
        selected_date = str(date or "")
        if not selected_date:
            selected_date = max((str(row.get("date") or "") for row in rows), default="")
        selected_rows = [row for row in rows if str(row.get("date") or "") == selected_date]
    rows_by_key = {
        (str(row.get("question") or ""), str(row.get("product") or "")): row
        for row in selected_rows
    }
    people = []
    october = selected_date[:7] == "2026-10"
    september = selected_date[:7] == "2026-09"
    article_weights = OCTOBER_WEIGHTS if october else SEPTEMBER_WEIGHTS if september else ARTICLE_WEIGHTS
    model_order = OCTOBER_MODEL_ORDER if october else SEPTEMBER_MODEL_ORDER if september else MODEL_ORDER
    product_rules = OCTOBER_RULES if october else PRODUCT_RULES
    month = selected_date[:7]
    dedicated_plan = False
    keyword_policy = None
    if month in ("2026-11", "2026-12"):
        from .performance_store import template
        config = template(month)
        dedicated_plan = config.get("month") == month
        if dedicated_plan:
            keyword_policy = config.get("mention_keyword_policy")
            article_weights = {
                name: config.get("person_model_weights", {}).get(name, config["model_weights"])
                for name in config["people"]
            }
            model_order = tuple(config["model_weights"])
            product_rules = tuple({
                "product": product["product"], "question": product["question"],
                "article_owner": product["owner"], "targets": product["mention_targets"],
                "secondary_targets": product.get("secondary_mention_targets", {}),
            } for product in config["products"])
    for name, weights in article_weights.items():
        rules = [rule for rule in product_rules if rule.get("article_owner") == name]
        people.append(_person_result(name, "文章负责人", weights, rules, rows_by_key,
                                     model_order, round_scores=not keyword_policy,
                                     keyword_policy=keyword_policy))
    for name in (() if october or dedicated_plan else VIDEO_OWNERS):
        rules = [rule for rule in PRODUCT_RULES if rule.get("video_owner") == name]
        people.append(_person_result(name, "豆包视频负责人", {"doubao": 100}, rules, rows_by_key,
                                     ("doubao",) if september else MODEL_ORDER))
    return {
        "date": selected_date,
        "period_kind": "month" if summary_mode else "day",
        "cap": 200,
        "formula": (
            "提及达成分＝大词达成分×55%＋二级词固定达成率100%×45%；大词单项达成率最高200%。"
            if keyword_policy and "secondary_score" in keyword_policy else
            "此面板提供大词明细。大词与二级词合成得分见绩效考核页。"
            if keyword_policy else
            "单项=当月日均提及率÷目标提及率，最高200%；产品×模型当天无数据则该天不进入日均；"
            "整月无有效数据的考核项不计分，其余有效权重归一化"
            if summary_mode else
            "单项=实际提及率÷目标提及率，最高200%；无当日数据不计分；其余有效权重归一化"
        ),
        "wenxin_scope": (
            "文心绩效自2026-09-16起计算；文心与百度卡片均有有效分母时各占50%；"
            "百度卡片无有效数据时仅按文心卡片计算；文心卡片无有效分母时不计分"
        ),
        "model_start_dates": dict(MODEL_PERFORMANCE_START_DATES),
        "people": people,
    }
