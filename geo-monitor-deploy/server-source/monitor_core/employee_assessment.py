"""Auditable employee cards: supplied traffic/expenses + live GEO observations."""
from __future__ import annotations
import calendar
from collections import defaultdict
from datetime import date,datetime
from fractions import Fraction
from zoneinfo import ZoneInfo
from .performance import OCTOBER_RULES,_actual_rate,_person_result

PEOPLE=('佳佳','杨涛','小美','鑫悦','谭露')
WEIGHTS={'traffic':50,'budget':10,'mention':30,'values':10}
COEFFICIENTS=((70,.5),(80,.8),(90,1),(95,1.5),(100,2),(105,2.5),(110,3),(115,3.5),(120,4),(float('inf'),5))

def coefficient(score):
    if score is None:return None
    return next(value for upper,value in COEFFICIENTS if score<upper)

def load_config(month):
    from .performance_store import month_config
    return month_config(month)

def _mention_summary(rows):
    """Use the exact GEO board aggregation, including raw answer denominators."""
    from .analytics import owned_product_recommendation_summary
    return owned_product_recommendation_summary(rows,['deepseek','doubao','wenxin','yuanbao'])

def _secondary_mention_index(rows, *, question_field="question"):
    """Average valid daily fractions with the precision used for frozen targets."""
    observations = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
    for row in rows:
        samples = observations[row[question_field], row["product"]]
        for model, status in row["models"].items():
            measurements = status.get("surfaces") if model == "wenxin" else None
            measurements = measurements or {model: status}
            for surface, daily in measurements.items():
                runs = int(daily.get("eligible_runs") or 0)
                if runs > 0:
                    mentions = int(daily.get("recommendation_runs") or 0)
                    bucket = samples[surface][row["date"]]
                    bucket[0] += mentions
                    bucket[1] += runs

    index = {}
    for key, samples in observations.items():
        rates = {surface: sum(Fraction(mentions * 100, runs) for mentions, runs in values.values()) / len(values)
                 for surface, values in samples.items()}
        observed_days = {surface: len(values) for surface, values in samples.items()}
        if "wenxin_card" in rates:
            rates["wenxin"] = (rates["wenxin_card"] + rates.get("baidu_card", rates["wenxin_card"])) / 2
            observed_days["wenxin"] = observed_days["wenxin_card"]
        index[key] = {"wenxin_card": float(rates["wenxin_card"]) if "wenxin_card" in rates else None, "models": {
            model: {
                "average_daily_mention_rate": round(float(rates[model]), 6),
                "observed_days": observed_days[model],
            }
            for model in ("doubao", "wenxin", "yuanbao") if model in rates
        }}
    return index


def _missing_baidu_question(question, row, targets, weights, *, primary=False):
    """Split the confirmed-absent Baidu share by headcount among scored channels."""
    baidu_weight = weights.get("wenxin", 0) / 2
    if not baidu_weight or not targets.get("wenxin"):
        return None
    row = row or {}
    if primary:
        surfaces = row.get("models", {}).get("wenxin", {}).get("surfaces", {})
        baidu = surfaces.get("baidu_card", {})
        if baidu.get("raw_eligible_runs") or baidu.get("observed_days"):
            return None
        wenxin = _actual_rate({"models": {"wenxin_card": surfaces.get("wenxin_card")}}, "wenxin_card")
    else:
        wenxin = row.get("wenxin_card")
    candidates = (
        ("doubao", "豆包", weights.get("doubao", 0), targets.get("doubao"), _actual_rate(row, "doubao")),
        ("wenxin_card", "文心卡片", baidu_weight, targets["wenxin"], wenxin),
        ("yuanbao", "元宝", weights.get("yuanbao", 0), targets.get("yuanbao"), _actual_rate(row, "yuanbao")),
    )
    expected = [c for c in candidates if c[2] > 0 and c[3] and c[3] > 0]
    eligible = [c for c in expected if c[4] is not None]
    result = {"question": question, "score": None, "channels": [], "partial": len(eligible) < len(expected)}
    if not eligible:
        return result
    share = baidu_weight / len(eligible)
    denominator = sum(c[2] + share for c in eligible)
    result["channels"] = [
        {"channel": channel, "name": name, "weight": (weight + share) * 100 / denominator,
         "target_rate": target, "actual_rate": rate, "attainment": min(200.0, rate * 100 / target)}
        for channel, name, weight, target, rate in eligible
    ]
    result["score"] = sum(channel["attainment"] * channel["weight"] for channel in result["channels"]) / 100
    return result


def _secondary_baidu_inputs(rows):
    evidence = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        key = row["monitored_question"], row["product"]
        baidu = row["models"]["wenxin"]["surfaces"]["baidu_card"]
        evidence[key][0] += baidu.get("card_absent", 0)
        evidence[key][1] += baidu.get("eligible_runs", 0)
        evidence[key][2] += baidu.get("pending_runs", 0)
    missing = {key for key, (absences, observed, pending) in evidence.items() if absences and not (observed or pending)}
    pending_review = {product for (_, product), (absences, observed, pending) in evidence.items()
                      if absences and not observed and pending}
    adjusted, ordinary = [], []
    ordinary_questions = defaultdict(set)
    for row in rows:
        key = row["monitored_question"], row["product"]
        if key in missing:
            adjusted.append(row)
        else:
            ordinary.append(row)
            if any(model.get("eligible_runs") for model in row["models"].values()):
                ordinary_questions[row["product"]].add(row["monitored_question"])
    return (_secondary_mention_index(adjusted, question_field="monitored_question"),
            _secondary_mention_index(ordinary), ordinary_questions, pending_review)


def _secondary_baidu_overrides(rules, weights, adjusted, ordinary, ordinary_questions, model_order):
    result = {}
    by_product = defaultdict(list)
    for (prompt, product), row in adjusted.items():
        by_product[product].append((prompt, row))
    for rule in rules:
        product = rule["product"]
        targets = rule["secondary_targets"]
        questions = [
            value for prompt, row in by_product[product]
            if (value := _missing_baidu_question(prompt, row, targets, weights)) is not None
        ]
        if not questions:
            continue
        values = [q["score"] for q in questions if q["score"] is not None]
        normal_count = len(ordinary_questions[product])
        if normal_count:
            normal = _person_result("", "", weights, [{**rule, "targets": targets}], ordinary, model_order, round_scores=False)
            if normal["score"] is not None:
                values.extend([normal["score"]] * normal_count)
        result[product] = {"score": sum(values) / len(values) if values else None, "questions": questions}
    return result


def snapshot(person,products,day,mention,config):
    days=[f'{day[:7]}-{d:02d}' for d in range(1,int(day[-2:])+1)]
    traffic_products=[p for p in products if p['daily_traffic_target'] is not None]
    observed=[d for d in days if all(p['traffic'].get(d) is not None for p in traffic_products)] if traffic_products else []
    target=sum(p['daily_traffic_target'] for p in traffic_products)
    actual=sum(p['traffic'][d] for p in traffic_products for d in observed)
    traffic_score=actual/(target*len(observed))*100 if target and observed else None
    budget_products=[p for p in products if p['monthly_budget'] is not None]
    checkpoints=sorted(set.intersection(*(set(p['cumulative_expenses']) for p in budget_products))) if budget_products else []
    eligible=[d for d in checkpoints if d<=day]
    expense_day=eligible[-1] if eligible else None
    budget=sum(p['monthly_budget'] for p in budget_products)
    expense=sum(p['cumulative_expenses'][expense_day] for p in budget_products) if expense_day else None
    month_days=calendar.monthrange(int(day[:4]),int(day[5:7]))[1]
    planned=budget*int(expense_day[-2:])/month_days if expense_day else None
    raw_budget=planned/expense*100 if expense and planned is not None else None
    budget_score=max(config['budget_floor'],min(config['budget_cap'],raw_budget)) if raw_budget is not None else None
    scores={'traffic':traffic_score,'budget':budget_score,'mention':mention['score'],'values':config['values_score']}
    weights=config.get('component_weights',WEIGHTS)
    contribution={k:round(v*weights[k]/100,4) if v is not None else None for k,v in scores.items()}
    total=sum(contribution.values()) if all(v is not None for v in contribution.values()) else None
    traffic_day=observed[-1] if observed else None
    redistributed = [*mention.get("baidu_redistribution", ()), *mention.get("secondary_baidu_redistribution", ())]
    partial=bool(len(observed)!=len(days) or expense_day!=day or mention['observed_items']<mention['target_items']
                 or any(q["partial"] for q in redistributed) or mention.get("baidu_review_pending")
                 or not config.get('targets_confirmed',True))
    return {'date':day,'score':round(total,2) if total is not None else None,'coefficient':coefficient(total),
        'provisional':partial,'scores':{k:round(v,4) if v is not None else None for k,v in scores.items()},'contributions':contribution,
        'traffic':{'actual':actual,'target':target*len(observed),'daily_target':target,'observed_days':len(observed),'missing_days':[d for d in days if d not in observed],
                   'latest_date':traffic_day,'today_actual':sum(p['traffic'][day] for p in traffic_products) if day in observed else None},
        'budget':{'monthly':budget,'planned':round(planned,4) if planned is not None else None,'actual':expense,'latest_date':expense_day,
                  'raw_score':round(raw_budget,4) if raw_budget is not None else None,'floor':config['budget_floor'],'cap':config['budget_cap'],
                  'checkpoint_days':int(expense_day[-2:]) if expense_day else None,'month_days':month_days,'daily_expense':None},
        'mention':mention,'products':[{'product':p['product'],'priority':p['priority'],'traffic_today':p['traffic'].get(day),
          'traffic_total':sum(p['traffic'][d] for d in observed) if p['daily_traffic_target'] is not None else
            sum(value for d,value in p['traffic'].items() if d<=day and value is not None),
          'daily_target':p['daily_traffic_target'],'monthly_budget':p['monthly_budget'],
          'expense_total':p['cumulative_expenses'].get(expense_day) if expense_day else None,'expense_checkpoints':{d:v for d,v in p['cumulative_expenses'].items() if d<=day}}
          for p in products]}

def build_assessment(daily_rows,*,month='2026-10',as_of=None,today=None,keyword_daily_rows=(),primary_baidu_absences=()):
    from .performance_store import available_months
    config=load_config(month)
    keyword_policy=config.get('mention_keyword_policy')
    measured_secondary=bool(keyword_policy and 'secondary_score' not in keyword_policy)
    redistribute=bool(keyword_policy and keyword_policy.get('redistribute_missing_baidu'))
    today=today or datetime.now(ZoneInfo('Asia/Shanghai')).date()
    last=date(int(month[:4]),int(month[5:7]),calendar.monthrange(int(month[:4]),int(month[5:7]))[1])
    cutoff=date.fromisoformat(as_of) if as_of else min(today,last)
    if cutoff.strftime('%Y-%m')!=month or cutoff>today:raise ValueError('请选择考核月内、不晚于今天的截止日期')
    products=config['products'];names={p['product'] for p in products}
    first_day, last_day = month+'-01', cutoff.isoformat()
    rows=[r for r in daily_rows if r.get('product') in names and first_day<=str(r.get('date',''))<=last_day]
    secondary_rows=[
        r for r in keyword_daily_rows
        if r.get('product') in names and first_day<=str(r.get('date',''))<=last_day
    ] if measured_secondary else []
    rules=[]
    for p in products:
        question=p.get('question') or next(rule['question'] for rule in OCTOBER_RULES if rule['product']==p['product'])
        rules.append({
            'product':p['product'],'question':question,'article_owner':p['owner'],
            'targets':p['mention_targets'],'secondary_targets':p.get('secondary_mention_targets',{}),
        })
    names=config.get('people',PEOPLE)
    history={name:[] for name in names}
    if redistribute:
        from .monthly_keywords import question_key
    for number in range(1,cutoff.day+1):
        day=f'{month}-{number:02d}'
        summarized=_mention_summary(r for r in rows if r['date']<=day)
        index={(r['question'],r['product']):r for r in summarized}
        keyword_rows=[r for r in secondary_rows if r['date']<=day]
        secondary_index=_secondary_mention_index(keyword_rows)
        if redistribute:
            adjusted, ordinary, ordinary_questions, pending_review = _secondary_baidu_inputs(keyword_rows)
            missing_primary={question for question, date_string in primary_baidu_absences if date_string<=day}
        for name in names:
            owned=[p for p in products if p['owner']==name]
            model_weights=config.get('person_model_weights',{}).get(name,config['model_weights'])
            owned_rules=[r for r in rules if r['article_owner']==name]
            primary_overrides, secondary_overrides = {}, {}
            if redistribute:
                for rule in owned_rules:
                    question, product = rule["question"], rule["product"]
                    if question_key(question) in missing_primary:
                        value = _missing_baidu_question(question, index.get((question, product)), rule["targets"], model_weights, primary=True)
                        if value is not None:
                            primary_overrides[product] = {"score": value["score"], "questions": [value]}
                secondary_overrides = _secondary_baidu_overrides(owned_rules, model_weights, adjusted, ordinary, ordinary_questions, config['model_weights'])
            mention=_person_result(
                name,'文章负责人',model_weights,owned_rules,
                index,config['model_weights'],round_scores=False,keyword_policy=keyword_policy,
                secondary_rows_by_key=secondary_index, baidu_overrides=primary_overrides,
                secondary_baidu_overrides=secondary_overrides,
            )
            if redistribute and pending_review.intersection(p["product"] for p in owned):
                mention["baidu_review_pending"] = True
            history[name].append(snapshot(name,owned,day,mention,config))
    people=[{'name':name,'product_count':len([p for p in products if p['owner']==name]),'current':history[name][-1],'daily':list(reversed(history[name]))} for name in names]
    mention_notes = (
        ['提及达成分＝大词达成分×55%＋二级词达成率100%×45%。11月首次考核二级词，全员固定计满。',
         '大词按文心40%、豆包40%、元宝20%加权，各产品以日均实际提及率÷既有目标计分，单项最高200%。']
        if keyword_policy and not measured_secondary else
        ['提及达成分＝大词达成分×55%＋二级词达成分×45%。',
         '11月二级词按产品和模型汇总。有效样本提及率为0%计0分，有提及计100分。缺样本的组合排除计分。']
        if keyword_policy and "secondary_positive_score" in keyword_policy else
        ['提及达成分＝大词达成分×55%＋二级词达成分×45%。大词与二级词分别计算，单项最高200%。',
         '二级词按当月已设目标计算达成分。整组无有效目标时按有目标的组计算。']
        if measured_secondary else
        ['提及分＝各产品实际提及率÷目标提及率（单项最高200%）；模型权重使用所选月份的员工配置。']
    )
    return {'version':1,'month':month,'as_of':cutoff.isoformat(),'max_as_of':min(today,last).isoformat(),'generated_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
       'available_months':available_months(), 'redistribute_missing_baidu':redistribute,
       'targets_confirmed':config.get('targets_confirmed',True),'manual_data_revision':config.get('manual_data_revision',0),
       'component_weights':config.get('component_weights',WEIGHTS),'people':people,'product_count':len(products),'excluded_products':config['excluded_products'],
       'notes':config['source_notes']+['卡片与每日进展均为截至所选日的月度累计参考绩效，不是将累计费用拆成每日费用。',
          '流量按淘宝产品搜索数、多链接求和；流量分＝有效日期累计流量÷（日目标×有效天数）×100%。',
          '预算分＝（月预算×费用节点已过天数÷当月天数）÷节点累计花费×100%，限制80%～150%。',
          *mention_notes,
          *(['百度确认未生成卡片且该问句没有百度有效回答时，百度的20个百分点平均分给该问句有有效回答的计分渠道。',
            '涉及分摊的二级词按原产品目标计算，使用有效问句汇总到产品。已有百度回答待分析时，暂按待补数据处理。']
            if redistribute else ['文心沿用现有看板口径：文心与百度卡片均有有效数据时各占50%，无文心有效数据时不计分。']),
          '缺采集数据不记为0%，有有效回答且未提及才计0%；缺失模型沿用有效权重归一化。',
          '价值观按用户确认直接计100%；完整精度计算后才显示和划分绩效系数。'],
       'reconciliation':config.get('reconciliation',[])}
