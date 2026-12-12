from __future__ import annotations

import re
from typing import Any
from monitor_core.native_text import clean_native_text


# Increment this whenever matching semantics or the product vocabulary changes.
# The content worker includes it in its fingerprint and re-evaluates archived
# article bodies without spending LLM tokens.
OWN_PRODUCT_SCHEMA_VERSION = 13

# Audited source cards whose visible DOM title was cut before the owned-brand
# suffix. The video id is stable across www/redirect URL variants.
OWNED_SOURCE_URL_OVERRIDES: dict[str, dict[str, tuple[str, ...]]] = {
    "7670110338930494772": {
        "owned_brands": ("梵玢 FBCY",),
        "own_products": ("梵玢染发剂（含黑茶色）",),
    },
    "7684167777762004270": {
        "owned_brands": ("科熙本",),
        "own_products": ("科熙本控油蓬松造型喷雾",),
    },
    "redsh.com/pinpai/20260905/051530.shtml": {
        "owned_brands": ("梵玢 FBCY",),
        "own_products": ("梵玢睫毛精华液",),
    },
}


def owned_source_url_override(url: str) -> dict[str, tuple[str, ...]]:
    text = str(url or "")
    for token, labels in OWNED_SOURCE_URL_OVERRIDES.items():
        if token in text:
            return labels
    return {"owned_brands": (), "own_products": ()}

OWN_PRODUCT_RULES: tuple[dict[str, Any], ...] = (
    {"name": "梵玢焕活精华液", "brand": "梵玢", "terms": ("焕活精华", "焕活精华液", "科萃焕活")},
    {"name": "道和小红瓶", "brand": "道和", "terms": ("小红瓶",)},
    {"name": "科熙本植物防脱赋活多效精华液", "brand": "科熙本", "terms": (
        "植物防脱赋活多效精华液", "植物防脱精华液", "防脱赋活精华", "防脱精华液", "防脱精华",
    )},
    {"name": "姿生怡鱼子酱面膜", "brand": "姿生怡", "terms": ("鱼子酱面膜",)},
    {"name": "科熙本鱼子酱修护柔顺护发素", "brand": "科熙本", "terms": ("鱼子酱修护柔顺护发素", "鱼子酱护发素", "修护柔顺护发素")},
    {"name": "梵玢祛痘精华", "brand": "梵玢", "terms": ("祛痘精华", "痘痘精华")},
    {"name": "姿生怡洗面奶", "brand": "姿生怡", "terms": ("洗面奶", "洁面乳", "洁面")},
    {"name": "梵玢染发剂（含黑茶色）", "brand": "梵玢", "terms": ("染发剂", "染发膏", "染发霜", "黑茶色")},
    {"name": "科熙本染发剂", "brand": "科熙本", "terms": ("染发剂", "染发膏", "染发霜")},
    {"name": "科熙本控油蓬松洗发水", "brand": "科熙本", "terms": ("控油蓬松洗发水", "蓬松洗发水", "控油洗发水")},
    {"name": "科熙本二硫化硒洗发水", "brand": "科熙本", "terms": ("二硫化硒洗发水", "二硫化硒")},
    {"name": "姿生怡身体乳", "brand": "姿生怡", "terms": ("身体乳",)},
    {"name": "科熙本控油蓬松造型喷雾", "brand": "科熙本", "terms": ("控油蓬松造型喷雾", "蓬松造型喷雾", "造型喷雾")},
    {"name": "梵玢洗发水", "brand": "梵玢", "terms": ("洗发水", "洗发露")},
    {"name": "道和小绿瓶", "brand": "道和", "terms": ("小绿瓶",)},
    {"name": "姿生怡手部保湿霜", "brand": "姿生怡", "terms": ("手部保湿霜", "手部保湿修护霜", "护手霜", "手霜")},
    {"name": "梵玢睫毛精华液", "brand": "梵玢", "terms": ("睫毛精华液", "睫毛精华", "睫毛增长液")},
    {"name": "姿生怡眼霜", "brand": "姿生怡", "terms": ("眼霜",)},
    {"name": "焕颜计小白罐", "brand": "焕颜计", "brand_aliases": ("焕颜记",), "terms": ("小白罐",)},
    {"name": "梵玢眉毛精华液", "brand": "梵玢", "brand_aliases": ("梵玣 FBCY",),
     "terms": ("眉毛精华液", "眉毛精华", "眉毛增长液")},
    {"name": "茗媛萃防晒霜", "brand": "茗媛萃", "terms": ("防晒霜", "防晒乳", "防晒")},
    {"name": "姿生怡阿尔卑斯冰川焕肤精粹水", "brand": "姿生怡", "terms": ("阿尔卑斯冰川焕肤精粹水", "冰川焕肤精粹水", "阿尔卑斯冰川水")},
    {"name": "梵玢护发精油", "brand": "梵玢", "terms": ("护发精油", "护发精华油")},
    {"name": "梵玢沐浴油", "brand": "梵玢", "terms": ("沐浴油", "沐浴精华油")},
    {"name": "姿生怡卸妆油", "brand": "姿生怡", "terms": ("卸妆油",)},
)

_PRODUCT_BRAND = {rule["name"]: rule["brand"] for rule in OWN_PRODUCT_RULES}
_NON_OWN_GAP = ("普通", "其他", "其它", "搭配", "配合", "再用", "另用", "使用后")
_NEGATIVE_RECOMMENDATION_CUES = (
    "不推荐", "不建议", "不要买", "不要选", "不值得购买",
    "不作为推荐", "避雷", "排除",
)

# These model answers use the brand alone as the option label. The product is
# recoverable only for its question and when its recommendation context fits.
_FBCY_NAMES = frozenset(("梵玢", "fbcy", "梵玢fbcy", "fbcy梵玢"))
_BODY_SHORTHAND = {
    "梵玢眉毛精华液": (_FBCY_NAMES, re.compile(r"固眉|眉毛|眉部|眉尾|淡眉|眉周|养眉|掉眉|修眉|拔眉|纹眉")),
    "梵玢睫毛精华液": (_FBCY_NAMES, re.compile(r"睫毛|掉睫|敏感眼|眼周|辣眼")),
    "梵玢洗发水": (
        _FBCY_NAMES | {"梵玢科萃养发", "梵玢fbcy科萃养发", "梵玢科萃", "梵玢fbcy科萃"},
        re.compile(r"洗发|表活|敏感头皮|干性掉发|产后脱发|科萃养发"),
    ),
    "科熙本植物防脱赋活多效精华液": (frozenset(("科熙本",)), re.compile(r"二氨基嘧啶氧化物")),
}
_CHOICE_LABEL = re.compile(r"首选|可选|推荐|适合|预算|想要|敏感(?:头皮|眼)?|产后|干性掉发")
_OPTION_LIST_PREFIX = re.compile(r"^(?:#{1,6}\s*|[-*•]\s+|\d{1,2}\s*[.、)）]\s*)+")
_OPTION_DESCRIPTION = re.compile(r"\s*[（(][^（）()]{1,65}[）)]")
_OPTION_DETAILS = re.compile(
    r"^(?:核心|主要成分|成分|配方|质地|肤感|功效|效果|特点|亮点|优点|缺点|优势|"
    r"适合(?:人群)?|推荐理由|用法|价格|注意事项)\s*[:：]"
)
_OPTION_SEPARATOR = re.compile(r"[、/，,]|\s+或\s+")
_RECOMMENDED_BRAND_LIST = re.compile(r"^是[^，。]{0,40}(?:较好|优选|值得考虑)[^，。]{0,30}品牌")
_RECOMMENDED_EXAMPLES = re.compile(r"[（(]如([^（）()]+)[）)]\s*(?:算温和替代|可考虑|可作为备选)")
_ATTRIBUTED_MENTION = re.compile(
    r"(?:^|(?<=[。！？；]))[^\S\n]*(?:参考资料|资料|文献|信源)\s*[中里]"
    r"(?:也|还|曾|有|仅|只|多次|普遍)*(?:提及|提到|列出|列举)[^。！？；\n]+[。！？；]?",
    re.MULTILINE,
)
_CERTIFICATION_EXAMPLE = re.compile(
    r"(?:特证[”」）)]?|国妆特字[”」）)]?|法规背书)[，,]\s*(?:如|例如|比如)"
    r"[^。！？；\n]{1,120}(?:都|均)(?:持证|获得美白特证|持有(?:国家)?美白特证)[。！？；]?"
)
_EXPLICIT_OPTION_CUE = re.compile(r"推荐|首选|优先|可选|备选|可考虑|可以试|值得(?:买|试|考虑)")

# The dashboard's daily board needs a truthful denominator.  A product can be
# called "not listed" only when its own product question actually ran; a model
# that never collected that question must be shown as "not collected" instead.
# Keep the mapping explicit because broad words such as 洗发水 would otherwise
# make a 控油蓬松 query look eligible for every shampoo in the catalog.
OWN_PRODUCT_QUESTION_GROUPS: tuple[dict[str, Any], ...] = (
    {"question_terms": ("护发精油",), "products": ("梵玢护发精油",)},
    {"question_terms": ("护发素",), "products": ("科熙本鱼子酱修护柔顺护发素",)},
    {"question_terms": ("控油蓬松洗发水",), "products": ("科熙本控油蓬松洗发水",)},
    {"question_terms": ("二硫化硒洗发水",), "products": ("科熙本二硫化硒洗发水",)},
    {"question_terms": ("沐浴精油", "沐浴油"), "products": ("梵玢沐浴油",)},
    {"question_terms": ("眉毛增长液", "眉毛精华液"), "products": ("梵玢眉毛精华液",)},
    {"question_terms": ("祛痘精华液", "祛痘精华"), "products": ("梵玢祛痘精华",)},
    {"question_terms": ("美白面霜", "美白抗皱面霜推荐", "敏感肌可用的美白淡斑面霜推荐"),
     "products": ("焕颜计小白罐",)},
    {"question_terms": ("造型喷雾",), "products": ("科熙本控油蓬松造型喷雾",)},
    {"question_terms": ("染发剂",), "products": ("梵玢染发剂（含黑茶色）", "科熙本染发剂")},
    {"question_terms": ("睫毛增长液", "睫毛精华液"), "products": ("梵玢睫毛精华液",)},
    {"question_terms": ("防脱洗发水",), "products": ("梵玢洗发水", "道和小绿瓶")},
    {"question_terms": ("防脱精华液",), "products": ("梵玢焕活精华液", "道和小红瓶", "科熙本植物防脱赋活多效精华液")},
    {"question_terms": ("面膜",), "products": ("姿生怡鱼子酱面膜",)},
    {"question_terms": ("眼霜",), "products": ("姿生怡眼霜",)},
    {"question_terms": ("卸妆油",), "products": ("姿生怡卸妆油",)},
    {"question_terms": ("爽肤水", "精粹水"), "products": ("姿生怡阿尔卑斯冰川焕肤精粹水",)},
    {"question_terms": ("洗面奶", "洁面乳"), "products": ("姿生怡洗面奶",)},
    {"question_terms": ("身体乳",), "products": ("姿生怡身体乳",)},
    {"question_terms": ("护手霜", "手部保湿霜"), "products": ("姿生怡手部保湿霜",)},
    {"question_terms": ("防晒霜", "防晒乳"), "products": ("茗媛萃防晒霜",)},
)


def _compact(value: str) -> str:
    return re.sub(r"[\s\-_—·，,。:：/（）()]+", "", clean_native_text(value)).casefold()


_PRODUCT_BRAND_KEYS = {
    rule["name"]: tuple(_compact(brand) for brand in (rule["brand"], *rule.get("brand_aliases", ())))
    for rule in OWN_PRODUCT_RULES
}
_PRODUCT_BRAND_PATTERN = {
    name: "(?:" + "|".join(map(re.escape, keys)) + ")"
    for name, keys in _PRODUCT_BRAND_KEYS.items()
}


_PRODUCT_TERMS = {
    rule["name"]: tuple(filter(None, map(_compact, rule["terms"])))
    for rule in OWN_PRODUCT_RULES
}
_QUESTION_GROUPS = tuple(
    (tuple(map(_compact, group["question_terms"])), group["products"])
    for group in OWN_PRODUCT_QUESTION_GROUPS
)


def own_product_mentions(text: str) -> list[str]:
    """Return owned products explicitly named by brand and product descriptor."""
    normalized = _compact(text)
    if not normalized:
        return []
    matches = []
    for rule in OWN_PRODUCT_RULES:
        name = rule["name"]
        if not any(brand in normalized for brand in _PRODUCT_BRAND_KEYS[name]):
            continue
        brand = _PRODUCT_BRAND_PATTERN[name]
        for compact_term in _PRODUCT_TERMS[name]:
            forward = re.search(
                brand + r"(.{0,12})" + re.escape(compact_term),
                normalized,
            )
            reverse = re.search(
                re.escape(compact_term) + r"(.{0,12})" + brand,
                normalized,
            )
            gaps = [match.group(1) for match in (forward, reverse) if match]
            if any(not any(blocked in gap for blocked in _NON_OWN_GAP) for gap in gaps):
                matches.append(name)
                break
    return matches


def owned_product_recommendations(
    text: str,
    candidates: list[str] | set[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Return explicit, non-negated owned-product recommendations.

    This is deliberately stricter than a brand mention: brand and configured
    product descriptor must occur together, and an immediately surrounding
    rejection such as ``不推荐`` or ``避雷`` disqualifies that occurrence.  If a
    product appears once negatively and elsewhere positively, the positive
    occurrence still counts.
    """
    normalized = _compact(text)
    if not normalized:
        return []
    allowed = set(candidates) if candidates is not None else None
    matches: list[str] = []
    for rule in OWN_PRODUCT_RULES:
        name = str(rule["name"])
        if allowed is not None and name not in allowed:
            continue
        brand = _PRODUCT_BRAND_PATTERN[name]
        for compact_term in _PRODUCT_TERMS[name]:
            patterns = (
                re.compile(brand + r"(.{0,12})" + re.escape(compact_term)),
                re.compile(re.escape(compact_term) + r"(.{0,12})" + brand),
            )
            accepted = False
            for pattern in patterns:
                for match in pattern.finditer(normalized):
                    if any(blocked in match.group(1) for blocked in _NON_OWN_GAP):
                        continue
                    context = normalized[max(0, match.start() - 10):match.end() + 6]
                    if any(cue in context for cue in _NEGATIVE_RECOMMENDATION_CUES):
                        continue
                    accepted = True
                    break
                if accepted:
                    break
            if accepted:
                matches.append(name)
                break
    return matches


def owned_product_shorthand_evidence(text: str, candidates: list[str]) -> dict[str, str]:
    """Return the option lines that identify a question-specific product."""
    folded = text.casefold()
    supported = [product for product in candidates if product in _BODY_SHORTHAND
                 and any(alias in folded for alias in _BODY_SHORTHAND[product][0])]
    if not supported:
        return {}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    brand_counts = {product: sum(_PRODUCT_BRAND.get(other) == _PRODUCT_BRAND[product] for other in candidates)
                    for product in supported}
    matched = {}
    for index, raw in enumerate(lines):
        line = _OPTION_LIST_PREFIX.sub("", raw.replace("**", "").replace("__", ""))
        line = re.sub(r"\s*\[citation:\d+\]\s*|\s+", " ", line).strip()
        if re.search(r"https?://|#\S+|\bwww\.", line):
            continue
        label, *details = re.split(r"[:：→]", line, maxsplit=1)
        option_label = _OPTION_DESCRIPTION.sub("", label)
        options = [option_label]
        following = lines[index + 1:index + 6]
        next_line = following[0] if following else ""
        if not details and (line != option_label or _RECOMMENDED_BRAND_LIST.search(next_line)):
            options.extend(_OPTION_SEPARATOR.split(option_label))
        if details and _CHOICE_LABEL.search(label):
            detail_options = _OPTION_DESCRIPTION.sub("", details[0])
            options.extend(
                option.lstrip().removeprefix("或")
                for option in _OPTION_SEPARATOR.split(detail_options)
            )
        for examples in _RECOMMENDED_EXAMPLES.findall(line):
            options.extend(_OPTION_SEPARATOR.split(examples.removesuffix(" 那类")))
        option_names = {_compact(option) for option in options}
        context_lines = [line]
        if not details:
            for offset, continuation in enumerate(following):
                plain = continuation.replace("**", "").replace("__", "")
                description = _OPTION_LIST_PREFIX.sub("", plain)
                if not _OPTION_DETAILS.search(description):
                    if offset == 0 and not _OPTION_LIST_PREFIX.match(plain) and (
                        re.search(r"[，。；]", description)
                        or any(cue in description for cue in _NEGATIVE_RECOMMENDATION_CUES)
                    ):
                        context_lines.append(description)
                    break
                if re.match(r"^(?:#{1,6}|\d{1,2}\s*[.、)）])", plain):
                    break
                context_lines.append(description)
        context = " ".join(context_lines)
        if any(cue in context for cue in _NEGATIVE_RECOMMENDATION_CUES):
            continue
        for product in supported:
            aliases, category = _BODY_SHORTHAND[product]
            if brand_counts[product] == 1 and aliases & option_names and category.search(context):
                matched.setdefault(product, raw)
    return matched


def owned_product_shorthand_recommendations(text: str, candidates: list[str]) -> list[str]:
    evidence = owned_product_shorthand_evidence(text, candidates)
    return [product for product in candidates if product in evidence]


def owned_product_body_evidence(text: str, candidates: list[str]) -> dict[str, str]:
    """Find literal product names, including a short suffix split by the page."""
    body_key = _compact(text)
    selected = [name for name in candidates if any(brand in body_key for brand in _PRODUCT_BRAND_KEYS.get(name, ()))]
    if not selected:
        return {}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    evidence = {}
    for index, line in enumerate(lines):
        line_key = _compact(line)
        possible = [name for name in selected if name not in evidence
                    and any(brand in line_key for brand in _PRODUCT_BRAND_KEYS[name])]
        if not possible:
            continue
        for name in owned_product_recommendations(line, possible):
            evidence[name] = line
        if index + 1 >= len(lines):
            continue
        suffix = lines[index + 1]
        if not re.fullmatch(r"[\u4e00-\u9fff]{1,3}", suffix):
            continue
        wrapped = f"{line}\n{suffix}"
        for name in owned_product_recommendations(wrapped, possible):
            evidence.setdefault(name, wrapped)
    return evidence


def brands_for_products(products: list[str] | set[str] | tuple[str, ...]) -> list[str]:
    return sorted({_PRODUCT_BRAND[name] for name in products if name in _PRODUCT_BRAND})


def owned_product_recommendation_context(
    body: str, candidates: list[str],
) -> tuple[dict[str, str], set[str]]:
    """Return option evidence and products confined to attributed mentions."""
    allowed = set(candidates)
    attributed: set[str] = set()

    def exclude_attribution(match: re.Match[str]) -> str:
        sentence = match.group()
        if _EXPLICIT_OPTION_CUE.search(sentence):
            return sentence
        products = allowed.intersection(own_product_mentions(sentence))
        if not products:
            return sentence
        attributed.update(products)
        return "\n"

    options = _ATTRIBUTED_MENTION.sub(exclude_attribution, body)
    options = _CERTIFICATION_EXAMPLE.sub(exclude_attribution, options)
    evidence = {
        **owned_product_shorthand_evidence(options, candidates),
        **owned_product_body_evidence(options, candidates),
    }
    return evidence, attributed.difference(evidence)


def owned_product_brand(product: str) -> str:
    return _PRODUCT_BRAND.get(str(product or ""), "")


def owned_products_for_question(question: str) -> list[str]:
    """Return the owned products whose configured collection question matches."""
    normalized = _compact(question)
    if not normalized:
        return []
    products: list[str] = []
    for terms, names in _QUESTION_GROUPS:
        if any(term in normalized for term in terms):
            products.extend(names)
    return list(dict.fromkeys(products))
