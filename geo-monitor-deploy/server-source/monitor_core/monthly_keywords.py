"""Versioned monthly GEO question lists and statistics from ingested runs."""
import json
import re
import sqlite3
import unicodedata
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from . import database
from .analytics import _product_fields, recommendation_body
from .owned_products import (
    OWN_PRODUCT_RULES,
    own_product_mentions,
    owned_product_brand,
    owned_product_recommendation_context,
    owned_products_for_question,
)
from .product_analysis import compact


ZONE = ZoneInfo("Asia/Shanghai")
PRODUCTS = tuple(rule["name"] for rule in OWN_PRODUCT_RULES)
MODELS = {"deepseek": "DeepSeek", "doubao": "豆包", "yuanbao": "元宝", "wenxin": "文心", "baidu": "百度", "wenxin_all": "百度 / 文心（合并）"}
MATRIX_MODELS = {model: MODELS[model] for model in ("deepseek", "doubao", "wenxin", "baidu", "yuanbao")}
DEEPSEEK_DISABLED = Path(__file__).resolve().parents[1] / "geo-capture" / "deepseek-monitoring-disabled"
CAPTURE_BATCHES = DEEPSEEK_DISABLED.parent / "batches"
EDITORS = {"geo_admin", "superadmin"}
FIRST = re.compile(r"^\s*[*#\s]*(?:首推|首选|第一名|第\s*1\s*名|TOP\s*1\b)[：:\s·、.\-]", re.I)
DDL = """CREATE TABLE IF NOT EXISTS geo_monthly_keywords (
    product text NOT NULL, month date NOT NULL, revision integer NOT NULL DEFAULT 0,
    terms jsonb NOT NULL DEFAULT '[]'::jsonb, PRIMARY KEY(product, month)
)"""


class Conflict(ValueError):
    pass


def today_month():
    return datetime.now(ZONE).strftime("%Y-%m")


def scope(product, month):
    if product not in PRODUCTS or not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise ValueError("请选择有效产品和月份")
    start = date.fromisoformat(month + "-01")
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return start, end


def question_key(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def configured_question(prompt, day):
    """Match an actual monthly keyword, independent of the broad-term aliases."""
    target = question_key(prompt)
    if not target or not database.enabled():
        return False
    try:
        month = date.fromisoformat(day).replace(day=1)
    except ValueError:
        return False
    with database.connection() as conn:
        if not conn.execute("SELECT to_regclass('geo_monthly_keywords') AS table_name").fetchone()["table_name"]:
            return False
        for row in conn.execute("SELECT terms FROM geo_monthly_keywords WHERE month=%s", (month,)):
            if any(question_key(question) == target
                   for term in row["terms"] for version in term["versions"]
                   for question in version["questions"]):
                return True
    return False


def read_config(conn, product, start, *, lock=False):
    row = conn.execute(
        "SELECT revision,terms FROM geo_monthly_keywords WHERE product=%s AND month=%s"
        + (" FOR UPDATE" if lock else ""), (product, start),
    ).fetchone()
    return (row["revision"], row["terms"]) if row else (0, [])


def save(payload):
    product, month = str(payload.get("product", "")), str(payload.get("month", ""))
    start, _ = scope(product, month)
    if month < today_month():
        raise ValueError("历史月份仅供查看")
    action, term_id = payload.get("action"), payload.get("id")
    if action not in ("save", "pause", "resume"):
        raise ValueError("无效操作")
    with database.connection() as conn:
        conn.execute(DDL)
        conn.execute("INSERT INTO geo_monthly_keywords(product,month) VALUES(%s,%s) ON CONFLICT DO NOTHING", (product, start))
        revision, terms = read_config(conn, product, start, lock=True)
        if type(payload.get("revision")) is not int or payload["revision"] != revision:
            raise Conflict("词表已被更新，请重新加载后编辑")
        term = next((item for item in terms if item["id"] == term_id), None)
        if term_id and term is None or action != "save" and term is None:
            raise ValueError("二级词不存在")
        now = max(datetime.now(ZONE), datetime.combine(start, time(), ZONE)).timestamp()
        if action == "save":
            name = str(payload.get("name") or "").strip()
            supplied = payload.get("questions")
            if not 1 <= len(name) <= 40 or not isinstance(supplied, list) or not 1 <= len(supplied) <= 30:
                raise ValueError("请填写二级词名称及 1–30 条问句")
            if any(not isinstance(q, str) or not 1 <= len(q.strip()) <= 300 for q in supplied):
                raise ValueError("每条问句须为 1–300 字符")
            questions = list({question_key(q): q.strip() for q in supplied}.values())
            keys = {question_key(q) for q in questions}
            for other in terms:
                if other is term:
                    continue
                if question_key(other["name"]) == question_key(name):
                    raise ValueError("本月已有同名二级词")
                if keys.intersection(question_key(q) for version in other["versions"] for q in version["questions"]):
                    raise ValueError("同一产品当月的问句只能归入一个二级词")
            if term is None:
                if len(terms) >= 60:
                    raise ValueError("每个产品每月最多配置 60 个二级词")
                term = {"id": uuid4().hex, "name": name, "active": True, "versions": []}
                terms.append(term)
                # An initial list can classify exact prompts already received this month.
                now = datetime.combine(start, time(), ZONE).timestamp()
            term["name"] = name
            versions = term["versions"]
            if not versions or keys != {question_key(q) for q in versions[-1]["questions"]}:
                if len(versions) >= 30:
                    raise ValueError("该二级词本月已达到 30 个问句版本")
                if versions and term["active"]:
                    versions[-1]["windows"][-1][1] = now
                versions.append({"number": len(versions) + 1, "questions": questions,
                                 "windows": [[now, None]] if term["active"] else []})
        elif action == "pause" and term["active"]:
            term["versions"][-1]["windows"][-1][1] = now
            term["active"] = False
        elif action == "resume" and not term["active"]:
            term["versions"][-1]["windows"].append([now, None])
            term["active"] = True
        conn.execute("UPDATE geo_monthly_keywords SET terms=%s::jsonb,revision=revision+1 WHERE product=%s AND month=%s",
                     (json.dumps(terms, ensure_ascii=False), product, start))
    return {"ok": True, "revision": revision + 1, "term": term}


def samples(conn, start, end, model, questions):
    storage_model = "wenxin" if model in {"baidu", "wenxin_all"} else model
    return conn.execute("""
        WITH originals AS MATERIALIZED (
            SELECT DISTINCT ON (e.run_id) e.run_id,e.received_at,
                   COALESCE(e.record->>'wire_question',e.record->>'prompt',e.record->>'question') AS prompt
            FROM monitor_ingest_events e
            WHERE e.model_id=%s AND e.run_id<>''
            ORDER BY e.run_id,e.received_at,e.request_id
        )
        SELECT r.run_id,r.day,r.answer,r.payload->>'product_review_status' AS review,
               e.prompt,
               extract(epoch FROM e.received_at) AS observed,
               (SELECT jsonb_agg(p.payload) FROM monitor_products p
                WHERE p.model_id=r.model_id AND p.run_id=r.run_id) AS products
        FROM originals e JOIN monitor_runs r ON r.run_id=e.run_id
        WHERE r.model_id=%s AND r.day >= %s AND r.day < %s
          AND r.status='success' AND r.answer <> ''
          AND (%s NOT IN ('baidu','wenxin')
               OR (%s='baidu' AND r.payload->>'capture_mode'='baidu_search_ai')
               OR (%s='wenxin' AND COALESCE(r.payload->>'capture_mode','')<>'baidu_search_ai'))
          AND r.payload->>'body_capture_complete' IS DISTINCT FROM 'false'
          AND btrim(regexp_replace(normalize(e.prompt, NFKC), '[[:space:]]+', ' ', 'g')) = ANY(%s)
    """, (storage_model, storage_model, start, end, model, model, model, sorted(questions)))


def empty_stats():
    return dict(valid=0, pending=0, mention=0, recommend=0, first=0, evidence=[], last_received_at=None)


def measure(version, runs, product, *, days=None, evidence_details=True, mentions_only=False):
    result = empty_stats()
    for question in version["questions"]:
        for row in runs.get(question_key(question), ()):
            observed = row["observed"]
            if observed is None or not any(start <= observed and (end is None or observed < end)
                                          for start, end in version["windows"]):
                continue
            day = str(row["day"])
            totals = [result] if days is None else [result, days.setdefault(day, empty_stats())]
            observed = float(observed)
            if row.get("card_absent"):
                for stats in totals:
                    stats["card_absent"] = stats.get("card_absent", 0) + 1
                continue
            reviewed = row["review"] in ("ai_verified", "verified_no_products")
            for stats in totals:
                stats["last_received_at"] = max(stats["last_received_at"] or 0, observed)
                stats["valid" if reviewed else "pending"] += 1
            if not reviewed:
                continue
            body = recommendation_body(row["answer"])
            candidates = list(dict.fromkeys([product, *owned_products_for_question(row["prompt"])]))
            recommendations, attributed = owned_product_recommendation_context(body, candidates)
            body_evidence = recommendations.get(product)
            mentioned = body_evidence or product in own_product_mentions(body)
            if not mentioned:
                continue
            if mentions_only:
                for stats in totals:
                    stats["mention"] += 1
                continue
            body_key = compact(body)
            evidence = ""
            verified_products = () if product in attributed else row["products"] or ()
            for item in verified_products:
                brand, name, _ = _product_fields(item)
                quote = str(item.get("evidence") or "").strip()
                evidence_key = compact(quote)
                if (product not in own_product_mentions(f"{brand} {name}")
                        or not evidence_key or evidence_key not in body_key):
                    continue
                evidence = quote
                break
            evidence = evidence or body_evidence
            first = bool(evidence and any(FIRST.search(line) and evidence in line for line in body.splitlines()))
            for stats in totals:
                stats["mention"] += 1
                if evidence:
                    stats["recommend"] += 1
                    stats["first"] += int(first)
                    if evidence_details and len(stats["evidence"]) < 8:
                        stats["evidence"].append({"day": day, "question": row["prompt"], "text": evidence})
    return result


def matrix_samples(conn, start, end, questions, *, mentions_only=False):
    # Assessment consumes verified body mentions, never product quotes/rank.
    products_sql = "NULL::jsonb" if mentions_only else """(
        SELECT jsonb_agg(p.payload) FROM monitor_products p
        WHERE p.model_id=r.model_id AND p.run_id=r.run_id)"""
    # The prompt index narrows the candidate runs. Still verify the first
    # receipt: a later replay may carry a different prompt for the same run.
    return conn.execute(f"""
        WITH candidates AS MATERIALIZED (
            SELECT DISTINCT e.model_id,e.run_id
            FROM monitor_ingest_events e
            WHERE e.model_id=ANY(%s) AND e.run_id<>''
              AND md5(btrim(regexp_replace(normalize(
                  COALESCE(e.record->>'wire_question',e.record->>'prompt',e.record->>'question'), NFKC),
                  '[[:space:]]+', ' ', 'g'))) = ANY(ARRAY(SELECT md5(q) FROM unnest(%s::text[]) AS q))
        ), matched AS MATERIALIZED (
            SELECT r.run_id,r.model_id,r.day,r.answer,r.payload,e.prompt,e.received_at
            FROM candidates c JOIN monitor_runs r USING (model_id,run_id)
            JOIN LATERAL (
                SELECT COALESCE(e.record->>'wire_question',e.record->>'prompt',e.record->>'question') AS prompt,
                       e.received_at
                FROM monitor_ingest_events e
                WHERE e.model_id=r.model_id AND e.run_id=r.run_id AND e.run_id<>''
                ORDER BY e.received_at,e.request_id LIMIT 1
            ) e ON true
            WHERE r.day >= %s AND r.day < %s
              AND r.status='success' AND r.answer <> ''
              AND r.payload->>'body_capture_complete' IS DISTINCT FROM 'false'
              AND btrim(regexp_replace(normalize(e.prompt, NFKC), '[[:space:]]+', ' ', 'g')) = ANY(%s)
        )
        SELECT r.run_id,r.day,r.answer,r.payload->>'product_review_status' AS review,r.prompt,
               CASE WHEN r.model_id='wenxin' AND r.payload->>'capture_mode'='baidu_search_ai'
                    THEN 'baidu' ELSE r.model_id END AS platform,
               extract(epoch FROM r.received_at) AS observed,
               {products_sql} AS products
        FROM matched r
    """, (["deepseek", "doubao", "wenxin", "yuanbao"], sorted(questions), start, end, sorted(questions)))


def _matrix_inputs(conn, start, end, products, *, mentions_only=False):
    grouped = {model: {} for model in MATRIX_MODELS}
    catalog = [(row["product"], term) for row in conn.execute(
        "SELECT product,terms FROM geo_monthly_keywords WHERE month=%s AND product=ANY(%s) "
        "ORDER BY product", (start, list(products))
    ) for term in row["terms"] if term["versions"]]
    questions = {question_key(q) for _, term in catalog for q in term["versions"][-1]["questions"]}
    if questions:
        for row in matrix_samples(conn, start, end, questions, mentions_only=mentions_only):
            grouped[row["platform"]].setdefault(question_key(row["prompt"]), []).append(row)
    return catalog, grouped


def load_assessment_rows(month, products, *, as_of=None, by_question=False):
    """Return reviewed body mentions in the daily GEO shape used for assessment."""
    start, end = scope(PRODUCTS[0], month)
    if as_of is not None:
        cutoff = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
        if not start <= cutoff < end:
            raise ValueError("请选择考核月内的截止日期")
        end = cutoff + timedelta(days=1)

    questions_by_product = {p["product"]: p["question"] for p in products if p["product"] in PRODUCTS}
    if not questions_by_product:
        return []
    with database.connection() as conn:
        if not conn.execute("SELECT to_regclass('geo_monthly_keywords') AS table_name").fetchone()["table_name"]:
            return []
        catalog, grouped = _matrix_inputs(conn, start, end, questions_by_product, mentions_only=True)

    if by_question:
        questions = {question_key(q) for _, term in catalog for q in term["versions"][-1]["questions"]}
        for key, sample in baidu_card_absences(start, end, questions):
            grouped["baidu"].setdefault(key, []).append(sample)

    # Combine reviewed samples from all configured terms for the product and
    # date. The assessment then averages the valid dates equally by surface.
    platform_ids = ("doubao", "wenxin", "baidu", "yuanbao")
    daily = defaultdict(lambda: {platform: {"eligible_runs": 0, "recommendation_runs": 0}
                                 for platform in platform_ids})
    for product, term in catalog:
        version = term["versions"][-1]
        prompts = version["questions"] if by_question else [None]
        for prompt in prompts:
            sample_version = {**version, "questions": [prompt]} if prompt else version
            for platform in platform_ids:
                details = {}
                measure(sample_version, grouped[platform], product, days=details, mentions_only=True)
                for day, counts in details.items():
                    evidence = platform == "baidu" and by_question
                    if not (counts["valid"] or evidence and (counts["pending"] or counts.get("card_absent"))):
                        continue
                    bucket = daily[day, product, prompt or ""][platform]
                    bucket["eligible_runs"] += counts["valid"]
                    bucket["recommendation_runs"] += counts["mention"]
                    if evidence:
                        bucket["pending_runs"] = counts["pending"]
                        bucket["card_absent"] = counts.get("card_absent", 0)

    rows = []
    for (day, product, prompt), platforms in sorted(daily.items()):
        wenxin = {
            key: platforms["wenxin"][key] + platforms["baidu"][key]
            for key in ("eligible_runs", "recommendation_runs")
        }
        wenxin["surfaces"] = {
            "wenxin_card": platforms["wenxin"],
            "baidu_card": platforms["baidu"],
        }
        rows.append({
            "date": day,
            "question": questions_by_product[product],
            "product": product,
            "brand": owned_product_brand(product),
            "models": {"doubao": platforms["doubao"], "wenxin": wenxin, "yuanbao": platforms["yuanbao"]},
            **({"monitored_question": prompt} if by_question else {}),
        })
    return rows


def baidu_card_absences(start, end, questions, batch_root=CAPTURE_BATCHES):
    """Expose completed rounds backed by two observations of a missing card."""
    if not questions:
        return
    for batch in batch_root.glob(f"geo-panel-baidu-ai-{start:%Y%m}??-*"):
        journal = batch / "collector" / "tasks.sqlite"
        if not journal.is_file():
            continue
        try:
            with closing(sqlite3.connect(journal.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                rows = db.execute("""
                    SELECT c.question, MIN(a.epoch), MAX(a.epoch)
                    FROM captures c JOIN search_recovery_attempts a USING (task_id)
                    WHERE c.model='baidu_ai' AND c.state='completed'
                      AND json_extract(c.result,'$.availability')='supplement_unavailable'
                      AND json_extract(c.result,'$.terminal_reason')='card_unavailable'
                      AND CASE WHEN json_valid(a.previous_result) THEN
                          json_extract(a.previous_result,'$.availability')='no_card'
                          AND json_extract(a.previous_result,'$.capture_mode')='baidu_search_ai'
                          AND json_extract(a.previous_result,'$.absence_evidence.cardPresent')=0
                          AND json_extract(a.previous_result,'$.absence_evidence.searchResultsCount')>0
                      ELSE 0 END
                    GROUP BY c.task_id
                    HAVING COUNT(*) >= 2
                """).fetchall()
        except sqlite3.Error:
            continue  # Older journals can lack terminal observation evidence.
        for question, first_seen, last_seen in rows:
            key = question_key(question)
            day = datetime.fromtimestamp(last_seen, ZONE).date()
            if key in questions and start <= day < end:
                yield key, {"day": day.isoformat(), "observed": first_seen, "card_absent": True}


def matrix(month):
    start, end = scope(PRODUCTS[0], month)
    with database.connection() as conn:
        conn.execute(DDL)
        catalog, grouped = _matrix_inputs(conn, start, end, PRODUCTS)
    questions = {question_key(q) for _, term in catalog for q in term["versions"][-1]["questions"]}
    for key, sample in baidu_card_absences(start, end, questions):
        grouped["baidu"].setdefault(key, []).append(sample)
    if DEEPSEEK_DISABLED.is_file() and not grouped["deepseek"]:
        del grouped["deepseek"]
    rows = []
    for product, term in catalog:
        version = term["versions"][-1]
        platforms = {}
        for model, runs in grouped.items():
            days = {}
            stats = measure(version, runs, product, days=days, evidence_details=False)
            platforms[model] = {"stats": stats, "days": days}
        rows.append({"product": product, "id": term["id"], "name": term["name"], "active": term["active"],
                     "version": version["number"], "questions": version["questions"], "platforms": platforms})
    return {"month": month, "products": PRODUCTS,
            "models": {model: MATRIX_MODELS[model] for model in grouped}, "rows": rows}


def board(product, month, model):
    if model == "all":
        return matrix(month)
    start, end = scope(product, month)
    if model not in MODELS:
        raise ValueError("请选择有效模型")
    previous = date(start.year - (start.month == 1), (start.month - 2) % 12 + 1, 1)
    with database.connection() as conn:
        conn.execute(DDL)
        revision, terms = read_config(conn, product, start)
        _, last_terms = read_config(conn, product, previous)
        runs, previous_runs = {}, {}
        if terms:
            questions = {question_key(question) for term in terms + last_terms
                         for version in term["versions"] for question in version["questions"]}
            for row in samples(conn, previous, end, model, questions):
                if row["prompt"]:
                    group = runs if row["day"] >= start else previous_runs
                    group.setdefault(question_key(row["prompt"]), []).append(row)
    for term in terms:
        for version in term["versions"]:
            days = {}
            version["stats"] = measure(version, runs, product, days=days)
            version["days"] = days
        current = term["versions"][-1]
        old = next((item["versions"][-1] for item in last_terms
                    if question_key(item["name"]) == question_key(term["name"])), None)
        term["comparison"] = "new"
        if old:
            if {question_key(q) for q in old["questions"]} != {question_key(q) for q in current["questions"]}:
                term["comparison"] = "changed"
            else:
                term["comparison"] = "same"
                term["previous_stats"] = measure(old, previous_runs, product)
    current_names = {question_key(term["name"]) for term in terms}
    previous_only = [term["name"] for term in last_terms if question_key(term["name"]) not in current_names]
    return {"product": product, "products": PRODUCTS, "models": MODELS,
            "revision": revision, "terms": terms, "previous_only": previous_only,
            "previous_month": previous.strftime("%Y-%m")}
