"""Core KhetSetu business logic: crop catalog, cluster matching, virtual pooling, agent routing, and WhatsApp NLP."""

import json
import random
import re
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.orm import Session

_ECOSYSTEM_LOCK = threading.Lock()

from models import (
    AgentAssignment,
    AreaAgent,
    BuyerOrder,
    FarmerPayout,
    FarmerSubmission,
    PoolShipment,
    UserAccount,
    VillageCluster,
    VirtualPool,
    WhatsAppSession,
)

CROPS_CATALOG = {
    "potato": {
        "key": "potato",
        "name_hi": "आलू",
        "name_en": "Potato",
        "emoji": "🥔",
        "price_per_kg": 19.5,
        "local_mandi_price_per_kg": 15.5,
        "default_lot_kg": 5000,
        "image": "/assets/crop-potato.jpg",
        "aliases": ["potato", "potatoes", "aloo", "alu", "aaloo", "आलू", "आलु"],
    },
    "wheat": {
        "key": "wheat",
        "name_hi": "गेहूं",
        "name_en": "Wheat",
        "emoji": "🌾",
        "price_per_kg": 25.0,
        "local_mandi_price_per_kg": 21.25,
        "default_lot_kg": 5000,
        "image": "/assets/crop-wheat.jpg",
        "aliases": ["wheat", "gehu", "gehun", "gehoon", "गेहूं", "गेहूँ", "गेंहू"],
    },
    "onion": {
        "key": "onion",
        "name_hi": "प्याज",
        "name_en": "Red Onion",
        "emoji": "🧅",
        "price_per_kg": 24.0,
        "local_mandi_price_per_kg": 19.0,
        "default_lot_kg": 5000,
        "image": "/assets/crop-harvest.jpg",
        "aliases": ["onion", "onions", "pyaz", "pyaaz", "kanda", "प्याज", "प्याज़", "कांदा"],
    },
    "soybean": {
        "key": "soybean",
        "name_hi": "सोयाबीन",
        "name_en": "Soybean",
        "emoji": "🌱",
        "price_per_kg": 46.0,
        "local_mandi_price_per_kg": 39.5,
        "default_lot_kg": 4000,
        "image": "/assets/crop-harvest.jpg",
        "aliases": ["soybean", "soya", "soyabean", "सोयाबीन", "सोया"],
    },
    "tomato": {
        "key": "tomato",
        "name_hi": "टमाटर",
        "name_en": "Tomato",
        "emoji": "🍅",
        "price_per_kg": 22.0,
        "local_mandi_price_per_kg": 17.0,
        "default_lot_kg": 3000,
        "image": "/assets/crop-harvest.jpg",
        "aliases": ["tomato", "tomatoes", "tamatar", "टमाटर"],
    },
    "paddy": {
        "key": "paddy",
        "name_hi": "धान (चावल)",
        "name_en": "Basmati Paddy",
        "emoji": "🌾",
        "price_per_kg": 34.0,
        "local_mandi_price_per_kg": 28.5,
        "default_lot_kg": 4000,
        "image": "/assets/crop-wheat.jpg",
        "aliases": ["paddy", "rice", "dhan", "dhaan", "chawal", "basmati", "धान", "चावल"],
    },
    "mustard": {
        "key": "mustard",
        "name_hi": "सरसों",
        "name_en": "Mustard",
        "emoji": "🌼",
        "price_per_kg": 54.0,
        "local_mandi_price_per_kg": 46.5,
        "default_lot_kg": 3500,
        "image": "/assets/crop-wheat.jpg",
        "aliases": ["mustard", "sarson", "sarso", "rai", "सरसों", "सरसो"],
    },
    "gram": {
        "key": "gram",
        "name_hi": "चना",
        "name_en": "Desi Chana",
        "emoji": "🌿",
        "price_per_kg": 58.0,
        "local_mandi_price_per_kg": 50.0,
        "default_lot_kg": 3500,
        "image": "/assets/crop-harvest.jpg",
        "aliases": ["gram", "chana", "chickpea", "चना"],
    },
}

# Build reverse lookup for crop aliases
CROP_ALIAS_MAP = {}
for c_key, c_info in CROPS_CATALOG.items():
    CROP_ALIAS_MAP[c_key] = c_key
    for alias in c_info["aliases"]:
        CROP_ALIAS_MAP[alias.lower()] = c_key


def calculate_expected_mulya(crop_key: str, quantity_kg: int) -> dict:
    """Calculate expected KhetSetu payout after pooled transport & small charges vs Local Mandi."""
    crop = CROPS_CATALOG.get(crop_key, CROPS_CATALOG["potato"])
    qty = max(0, int(quantity_kg))
    rate = float(crop["price_per_kg"])
    mandi_rate = float(crop.get("local_mandi_price_per_kg", round(rate * 0.82, 2)))

    gross_inr = round(qty * rate)
    transport_charge_inr = round(qty * 0.65)
    small_service_fee_inr = round(gross_inr * 0.015)
    net_payout_inr = max(0, gross_inr - transport_charge_inr - small_service_fee_inr)

    mandi_gross = round(qty * mandi_rate)
    mandi_deductions = round(mandi_gross * 0.05 + qty * 0.80)
    mandi_net_inr = max(0, mandi_gross - mandi_deductions)
    extra_profit_inr = max(0, net_payout_inr - mandi_net_inr)

    return {
        "rate_per_kg": rate,
        "local_mandi_rate_per_kg": mandi_rate,
        "quantity_kg": qty,
        "gross_inr": gross_inr,
        "transport_charge_inr": transport_charge_inr,
        "small_service_fee_inr": small_service_fee_inr,
        "net_payout_inr": net_payout_inr,
        "mandi_net_inr": mandi_net_inr,
        "extra_profit_inr": extra_profit_inr,
    }


CROP_MARKET_INSIGHTS = {
    "potato": {
        "current_demand_kg": 22500,
        "future_demand_kg": 29000,
        "future_demand_window_hi": "अगले 30 दिनों में (+29% मांग बढ़त)",
        "future_demand_window_en": "Next 30 days (+29% demand growth)",
        "predicted_15d_kg": 20.5,
        "predicted_30d_kg": 22.0,
        "trend": "bullish",
        "recommendation_action": "hold_short",
        "advice_title_hi": "⏳ 15–20 दिन रोककर रखें (यदि सूखा भंडारण है)",
        "advice_title_en": "⏳ Hold 15–20 Days (If Dry Storage Available)",
        "advice_desc_hi": "प्रोसेसिंग और चिप्स कंपनियों की नई मांग आने वाली है, जिससे ₹1.5–₹2.5/kg तक बढ़ोतरी संभव है। यदि कोल्ड/सूखा भंडारण नहीं है, तो अभी Grade-A लॉट में बेचना सुरक्षित रहेगा।",
        "advice_desc_en": "Upcoming demand from food processors is projected to push prices up ₹1.5–₹2.5/kg. Hold for 2–3 weeks if dry storage is available; otherwise sell now in Grade-A pool.",
        "spec_grade_a_hi": "साफ छिलका, 45mm+ आकार, कोई कट या दाग नहीं",
        "spec_grade_a_en": "Clean skin, 45mm+ size, zero cuts or bruising",
        "spec_grade_b_hi": "मध्यम आकार (30–45mm), सामान्य मंडी ग्रेड",
        "spec_grade_b_en": "Medium size (30–45mm), standard grade",
        "spec_organic_hi": "बिना रासायनिक खाद, प्रमाणित प्राकृतिक उपज",
        "spec_organic_en": "Chemical-free, certified natural produce",
    },
    "wheat": {
        "current_demand_kg": 35000,
        "future_demand_kg": 46000,
        "future_demand_window_hi": "अगले 30–45 दिनों में (+31% आटा मिल मांग)",
        "future_demand_window_en": "Next 30–45 days (+31% flour mill demand)",
        "predicted_15d_kg": 26.2,
        "predicted_30d_kg": 28.0,
        "trend": "bullish",
        "recommendation_action": "hold",
        "advice_title_hi": "⏳ अभी रोककर रखें (Hold करें — बेहतर भाव मिलेगा)",
        "advice_title_en": "⏳ Hold Stock — Higher Rates Expected",
        "advice_desc_hi": "गेहूं लंबे समय तक सुरक्षित रखा जा सकता है। बड़ी आटा मिलों की खरीद बढ़ने से अगले 1 महीने में ₹2–₹3/kg (₹200–₹300/क्विंटल) अतिरिक्त मुनाफ़ा मिलने की पूरी उम्मीद है।",
        "advice_desc_en": "Wheat has long shelf life and rising flour-mill procurement indicates +₹2–₹3/kg (₹200–₹300/quintal) upside over the next 30 days. Holding is strongly favorable.",
        "spec_grade_a_hi": "शरबती / चमकदार दाना, 12% से कम नमी",
        "spec_grade_a_en": "Sharbati / lustrous grain, <12% moisture",
        "spec_grade_b_hi": "मिश्रित दाना, 12–14% नमी",
        "spec_grade_b_en": "Mixed grain, 12–14% moisture",
        "spec_organic_hi": "जैविक शरबती गेहूं, प्रीमियम बेकरी ग्रेड",
        "spec_organic_en": "Organic Sharbati wheat, premium bakery grade",
    },
    "onion": {
        "current_demand_kg": 28000,
        "future_demand_kg": 38500,
        "future_demand_window_hi": "अगले 30 दिनों में (+37% एक्सपोर्ट व रिटेल मांग)",
        "future_demand_window_en": "Next 30 days (+37% export & retail demand)",
        "predicted_15d_kg": 26.0,
        "predicted_30d_kg": 29.5,
        "trend": "bullish",
        "recommendation_action": "hold",
        "advice_title_hi": "⏳ हवादार भंडार में रोककर रखें (Hold करें)",
        "advice_title_en": "⏳ Hold in Ventilated Storage",
        "advice_desc_hi": "नासिक व मालवा बेल्ट में अच्छी गुणवत्ता वाले लाल प्याज की कॉर्पोरेट मांग तेज़ी से बढ़ रही है। 3–4 हफ्ते रोकने पर ₹4–₹5.5/kg तक ज़्यादा लाभ मिल सकता है।",
        "advice_desc_en": "Corporate retail and export demand for cured red onions is climbing rapidly. Holding in dry, ventilated storage for 3–4 weeks can yield +₹4–₹5.5/kg.",
        "spec_grade_a_hi": "सूखा गहरे लाल रंग का प्याज, 50mm+ आकार",
        "spec_grade_a_en": "Cured deep red bulb, 50mm+ diameter",
        "spec_grade_b_hi": "मध्यम आकार (35–50mm), हल्की नमी",
        "spec_grade_b_en": "Medium bulb (35–50mm), slight moisture",
        "spec_organic_hi": "रसायन-मुक्त सूखा प्याज, एक्सपोर्ट ग्रेड",
        "spec_organic_en": "Chemical-free cured onion, export grade",
    },
    "soybean": {
        "current_demand_kg": 24000,
        "future_demand_kg": 31000,
        "future_demand_window_hi": "अगले 30–45 दिनों में (+29% ऑयल मिल मांग)",
        "future_demand_window_en": "Next 30–45 days (+29% oil mill demand)",
        "predicted_15d_kg": 47.5,
        "predicted_30d_kg": 49.5,
        "trend": "bullish",
        "recommendation_action": "hold",
        "advice_title_hi": "⏳ अभी रोककर रखें (Hold 3–4 Weeks)",
        "advice_title_en": "⏳ Hold for 3–4 Weeks",
        "advice_desc_hi": "सोयाबीन तेल और प्रोटीन मिलों में नई खरीद शुरू होने से अगले महीने ₹3.5/kg तक उछाल अनुमानित है। नमी कम रखकर स्टोर करना फायदेमंद है।",
        "advice_desc_en": "Solvent extraction and soy-protein buyers are ramping up procurement next month, pointing to +₹3.5/kg upside.",
        "spec_grade_a_hi": "पीला चमकदार दाना, 10% नमी, <2% कचरा",
        "spec_grade_a_en": "Bright yellow seed, 10% moisture, <2% foreign matter",
        "spec_grade_b_hi": "सामान्य दाना, 12% नमी",
        "spec_grade_b_en": "Standard seed, 12% moisture",
        "spec_organic_hi": "नॉन-GMO जैविक सोयाबीन",
        "spec_organic_en": "Non-GMO certified organic soybean",
    },
    "tomato": {
        "current_demand_kg": 16500,
        "future_demand_kg": 18000,
        "future_demand_window_hi": "अगले 15 दिनों में (नई फसल आवक बढ़ने वाली है)",
        "future_demand_window_en": "Next 15 days (Fresh arrivals rising)",
        "predicted_15d_kg": 20.5,
        "predicted_30d_kg": 18.5,
        "trend": "sell_now",
        "recommendation_action": "sell_now",
        "advice_title_hi": "✅ अभी तुरंत बेचें (Hold न करें!)",
        "advice_title_en": "✅ Sell Immediately (Do Not Hold)",
        "advice_desc_hi": "टमाटर जल्दी खराब होने वाली फसल है और अगले 2–3 हफ्तों में मंडी आवक बढ़ने से भाव ₹2–₹3.5/kg गिर सकते हैं। अभी KhetSetu पर मंडी से ₹5/kg ज़्यादा मिल रहा है — तुरंत बेचें!",
        "advice_desc_en": "Tomatoes are highly perishable and incoming harvests may pull rates down ₹2–₹3.5/kg. Sell now while KhetSetu offers ₹5/kg above local mandi!",
        "spec_grade_a_hi": "पका लाल ठोस टमाटर, बिना दाग (Crate Pack)",
        "spec_grade_a_en": "Firm ripe red tomato, blemish-free (Crate Pack)",
        "spec_grade_b_hi": "मिश्रित आकार, प्यूरी/सॉस प्रोसेसिंग ग्रेड",
        "spec_grade_b_en": "Mixed size, puree/sauce processing grade",
        "spec_organic_hi": "जैविक देसी लाल टमाटर",
        "spec_organic_en": "Organic desi red tomato",
    },
    "paddy": {
        "current_demand_kg": 30000,
        "future_demand_kg": 35000,
        "future_demand_window_hi": "अगले 30 दिनों में (+17% राइस मिल मांग)",
        "future_demand_window_en": "Next 30 days (+17% rice mill demand)",
        "predicted_15d_kg": 35.0,
        "predicted_30d_kg": 36.2,
        "trend": "stable_up",
        "recommendation_action": "sell_now",
        "advice_title_hi": "✅ अभी बेचना या 15 दिन में पूल करना लाभदायक",
        "advice_title_en": "✅ Good Time to Sell Now / Within 15 Days",
        "advice_desc_hi": "बासमती धान का वर्तमान कॉर्पोरेट भाव ₹34/kg पहले से ही मंडी (₹28.5/kg) से काफी बेहतर है। भंडारण खर्च बचाने के लिए अभी KhetSetu पूल में बेचना अच्छा निर्णय है।",
        "advice_desc_en": "Current corporate rate (₹34/kg) already beats local mandi (₹28.5/kg) by ₹5.5/kg. Selling now avoids storage costs and locks in strong profit.",
        "spec_grade_a_hi": "लंबा बासमती दाना, 14% नमी",
        "spec_grade_a_en": "Long Basmati grain, 14% moisture",
        "spec_grade_b_hi": "सामान्य परमल/मोटा दाना",
        "spec_grade_b_en": "Standard coarse paddy grain",
        "spec_organic_hi": "जैविक सुगंधित बासमती धान",
        "spec_organic_en": "Organic aromatic Basmati paddy",
    },
    "mustard": {
        "current_demand_kg": 19500,
        "future_demand_kg": 26500,
        "future_demand_window_hi": "अगले 30–45 दिनों में (+36% तेल मिल मांग)",
        "future_demand_window_en": "Next 30–45 days (+36% oil mill demand)",
        "predicted_15d_kg": 56.0,
        "predicted_30d_kg": 58.5,
        "trend": "bullish",
        "recommendation_action": "hold",
        "advice_title_hi": "⏳ रोककर रखें (Hold करें — तेल मिल मांग तेज़)",
        "advice_title_en": "⏳ Hold Stock — Strong Oil-Mill Upside",
        "advice_desc_hi": "कच्ची घानी व बड़े तेल मिलों की मांग अगले 4 हफ्तों में बढ़ने वाली है। उच्च तेल प्रतिशत वाली सरसों को रोककर रखने से ₹3–₹4.5/kg तक अतिरिक्त लाभ मिलेगा।",
        "advice_desc_en": "Kachchi Ghani and commercial oil mills are increasing forward demand, giving high-oil-content mustard a projected +₹3–₹4.5/kg gain.",
        "spec_grade_a_hi": "काली/पीली मोटी सरसों (42%+ तेल मात्रा)",
        "spec_grade_a_en": "Bold mustard seed (42%+ oil content)",
        "spec_grade_b_hi": "मिश्रित सरसों (38–41% तेल मात्रा)",
        "spec_grade_b_en": "Mixed mustard seed (38–41% oil content)",
        "spec_organic_hi": "जैविक पीली सरसों, कोल्ड-प्रेस प्रीमियम",
        "spec_organic_en": "Organic yellow mustard, cold-press premium",
    },
    "gram": {
        "current_demand_kg": 18000,
        "future_demand_kg": 24500,
        "future_demand_window_hi": "अगले 30–45 दिनों में (+36% दाल मिल मांग)",
        "future_demand_window_en": "Next 30–45 days (+36% dal mill demand)",
        "predicted_15d_kg": 60.0,
        "predicted_30d_kg": 63.0,
        "trend": "bullish",
        "recommendation_action": "hold",
        "advice_title_hi": "⏳ रोककर रखें (Hold करें — ₹5/kg तक बढ़त)",
        "advice_title_en": "⏳ Hold Stock — Up to +₹5/kg Expected",
        "advice_desc_hi": "दाल मिलों और त्योहार/सीज़नल सप्लाई के कारण चने के भाव में ₹4–₹5/kg की तेज़ी संभावित है। साफ बोरी में सुरक्षित रखकर बेचना अधिक लाभदायक होगा।",
        "advice_desc_en": "Dal millers project tight supply over the next 45 days, with expected gains of ₹4–₹5/kg. Store dry in sealed sacks if possible.",
        "spec_grade_a_hi": "बड़ा देसी चना, घुन-रहित, चमकदार दाना",
        "spec_grade_a_en": "Bold desi chana, pest-free lustrous grain",
        "spec_grade_b_hi": "मध्यम दाना, सामान्य दाल मिल ग्रेड",
        "spec_grade_b_en": "Medium grain, standard dal mill grade",
        "spec_organic_hi": "जैविक देसी चना, प्रीमियम रिटेल पैक",
        "spec_organic_en": "Organic desi chana, premium retail grade",
    },
}


def get_crop_market_insights(db: Session, crop_key: str) -> dict:
    """Return live quality-wise mandi vs KhetSetu rates, demand in kg, forecast, and Hold/Sell advice."""
    key = normalize_crop_key(crop_key)
    crop = CROPS_CATALOG[key]
    meta = CROP_MARKET_INSIGHTS[key]

    base_ks = float(crop["price_per_kg"])
    base_mandi = float(crop["local_mandi_price_per_kg"])

    # Compute live pooled kg from active pools in SQLite/MySQL
    active_pools = (
        db.query(VirtualPool)
        .filter(VirtualPool.crop_key == key, VirtualPool.status != "sold")
        .all()
    )
    currently_pooled_kg = sum(p.current_quantity_kg for p in active_pools)
    active_lots_count = len(active_pools)

    # Quality-wise comparison tiers
    grade_a_ks = round(base_ks, 2)
    grade_a_mandi = round(base_mandi, 2)
    grade_b_ks = round(base_ks * 0.88, 2)
    grade_b_mandi = round(base_mandi * 0.86, 2)
    organic_ks = round(base_ks * 1.18, 2)
    organic_mandi = round(base_mandi * 1.06, 2)

    quality_tiers = [
        {
            "grade_key": "grade_a",
            "grade_hi": "Grade-A (प्रीमियम)",
            "grade_en": "Grade-A (Premium)",
            "mandi_rate_kg": grade_a_mandi,
            "khetsetu_rate_kg": grade_a_ks,
            "extra_per_kg": round(grade_a_ks - grade_a_mandi, 2),
            "spec_hi": meta["spec_grade_a_hi"],
            "spec_en": meta["spec_grade_a_en"],
        },
        {
            "grade_key": "grade_b",
            "grade_hi": "Grade-B (मानक)",
            "grade_en": "Grade-B (Standard)",
            "mandi_rate_kg": grade_b_mandi,
            "khetsetu_rate_kg": grade_b_ks,
            "extra_per_kg": round(grade_b_ks - grade_b_mandi, 2),
            "spec_hi": meta["spec_grade_b_hi"],
            "spec_en": meta["spec_grade_b_en"],
        },
        {
            "grade_key": "organic",
            "grade_hi": "ऑर्गेनिक (जैविक)",
            "grade_en": "Organic Certified",
            "mandi_rate_kg": organic_mandi,
            "khetsetu_rate_kg": organic_ks,
            "extra_per_kg": round(organic_ks - organic_mandi, 2),
            "spec_hi": meta["spec_organic_hi"],
            "spec_en": meta["spec_organic_en"],
        },
    ]

    return {
        "crop": {
            "key": key,
            "name_hi": crop["name_hi"],
            "name_en": crop["name_en"],
            "emoji": crop["emoji"],
            "image": crop["image"],
            "khetsetu_rate_kg": base_ks,
            "mandi_rate_kg": base_mandi,
        },
        "quality_tiers": quality_tiers,
        "demand": {
            "current_demand_kg": meta["current_demand_kg"],
            "currently_pooled_kg": currently_pooled_kg,
            "remaining_demand_kg": max(0, meta["current_demand_kg"] - currently_pooled_kg),
            "active_lots_count": active_lots_count,
            "future_demand_kg": meta["future_demand_kg"],
            "future_demand_window_hi": meta["future_demand_window_hi"],
            "future_demand_window_en": meta["future_demand_window_en"],
        },
        "forecast": {
            "predicted_15d_kg": meta["predicted_15d_kg"],
            "predicted_30d_kg": meta["predicted_30d_kg"],
            "trend": meta["trend"],
            "recommendation_action": meta["recommendation_action"],
            "advice_title_hi": meta["advice_title_hi"],
            "advice_title_en": meta["advice_title_en"],
            "advice_desc_hi": meta["advice_desc_hi"],
            "advice_desc_en": meta["advice_desc_en"],
        },
    }


def _gen_code(prefix: str) -> str:
    return f"{prefix}-{random.randint(1000, 9999)}"


def normalize_crop_key(raw_crop: str) -> str:
    cleaned = (raw_crop or "").strip().lower()
    if cleaned in CROP_ALIAS_MAP:
        return CROP_ALIAS_MAP[cleaned]
    for alias, c_key in CROP_ALIAS_MAP.items():
        if alias in cleaned:
            return c_key
    return "potato"


def match_cluster(db: Session, village: str, district: str = "") -> VillageCluster:
    """Match a farmer's village/district to the closest VillageCluster & Area Agent."""
    clusters = db.query(VillageCluster).all()
    query = f"{village or ''} {district or ''}".strip().lower()

    if query:
        for cl in clusters:
            tokens = [
                cl.village_name_en.lower(),
                cl.village_name_hi.lower(),
                cl.district_en.lower(),
                cl.district_hi.lower(),
                cl.state_en.lower(),
                *(k.strip().lower() for k in cl.keywords.split(",") if k.strip()),
            ]
            if any(tok and tok in query for tok in tokens):
                return cl

        # Partial word match
        words = [w for w in re.split(r"[\s,/-]+", query) if len(w) >= 3]
        for cl in clusters:
            haystack = f"{cl.village_name_en} {cl.district_en} {cl.keywords}".lower()
            if any(w in haystack for w in words):
                return cl

    # Deterministic zone fallback based on input text so any village maps consistently
    idx = sum(ord(ch) for ch in (query or "rampur")) % len(clusters)
    return clusters[idx]


# Realistic multi-village neighbors per Indian district for local virtual pooling
DISTRICT_VILLAGES_MAP = {
    "sehore": [
        ("Ashta", "आष्टा"),
        ("Ichhawar", "इच्छावर"),
        ("Nasrullaganj", "नसरुल्लागंज"),
    ],
    "barabanki": [
        ("Rampur Kalan", "रामपुर कलां"),
        ("Fatehpur", "फतेहपुर"),
        ("Haidergarh", "हैदरगढ़"),
    ],
    "nashik": [
        ("Lasalgaon", "लासलगांव"),
        ("Niphad", "निफाड़"),
        ("Pimpalgaon", "पिंपलगांव"),
    ],
    "karnal": [
        ("Nilokheri", "नीलोखेड़ी"),
        ("Gharaunda", "घरौंडा"),
        ("Indri", "इंद्री"),
    ],
    "alwar": [
        ("Behror", "बहरोड़"),
        ("Tijara", "तिजारा"),
        ("Rajgarh", "राजगढ़"),
    ],
    "anand": [
        ("Borsad", "बोरसद"),
        ("Petlad", "पेटलाद"),
        ("Umreth", "उमरेठ"),
    ],
    "indore": [
        ("Mhow Gaon", "महू गाँव"),
        ("Sanwer", "सांवेर"),
        ("Depalpur", "देपालपुर"),
    ],
    "bhopal": [
        ("Berasia", "बैरसिया"),
        ("Phanda", "फंदा"),
        ("Kolar Gramin", "कोलार ग्रामीण"),
    ],
    "lucknow": [
        ("Malihabad", "मलिहाबाद"),
        ("Mohanlalganj", "मोहनलालगंज"),
        ("Bakshi Ka Talab", "बख्शी का तालाब"),
    ],
    "jaipur": [
        ("Chomu", "चौमू"),
        ("Bassi", "बस्सी"),
        ("Shahpura", "शाहपुरा"),
    ],
    "patna": [
        ("Bihta", "बिहटा"),
        ("Masaurhi", "मसौढ़ी"),
        ("Fatuha", "फतुहा"),
    ],
    "pune": [
        ("Baramati", "बारामती"),
        ("Junnar", "जुन्नर"),
        ("Shirur", "शिरूर"),
    ],
    "agra": [
        ("Fatehabad", "फतेहाबाद"),
        ("Kheragarh", "खेरागढ़"),
        ("Etmadpur", "एतमादपुर"),
    ],
}

LOCAL_AGENT_ROSTER = [
    ("Amit Kumar Tiwari", "अमित कुमार तिवारी", "#1B7A43", "AT"),
    ("Priya Deshpande", "प्रिया देशपांडे", "#0F766E", "PD"),
    ("Sandeep Choudhary", "संदीप चौधरी", "#B45309", "SC"),
    ("Rekha Kushwaha", "रेखा कुशवाहा", "#15803D", "RK"),
    ("Dinesh Solanki", "दिनेश सोलंकी", "#5C4033", "DS"),
    ("Manoj Patidar", "मनोज पाटीदार", "#166534", "MP"),
]


def ensure_district_ecosystem(db: Session, village: str, district: str, state_name: str = "India") -> None:
    """Ensure the user's registered district has multiple villages, local Area Agents, and active pools."""
    dist_clean = (district or village or "").strip()
    if not dist_clean:
        return
    dist_lower = dist_clean.lower()

    with _ECOSYSTEM_LOCK:
        existing_clusters = (
            db.query(VillageCluster)
            .filter(VillageCluster.district_en.ilike(f"%{dist_clean}%"))
            .all()
        )
        existing_agents = (
            db.query(AreaAgent)
            .filter(AreaAgent.district.ilike(f"%{dist_clean}%"))
            .all()
        )

        # Ensure at least 2 Area Agents exist in this district
        agents_to_use = list(existing_agents)
        seed_offset = sum(ord(c) for c in dist_lower)
        while len(agents_to_use) < 2:
            idx = (seed_offset + len(agents_to_use)) % len(LOCAL_AGENT_ROSTER)
            name_en, name_hi, color, initials = LOCAL_AGENT_ROSTER[idx]
            phone_tail = 10000 + ((seed_offset * 37 + len(agents_to_use) * 191) % 89000)
            ag = AreaAgent(
                agent_code=f"AGT-LOC-{uuid.uuid4().hex[:6].upper()}",
                name_en=name_en,
                name_hi=name_hi,
                phone=f"+91 98{phone_tail // 1000:02d}0 {phone_tail % 10000:04d}1"[:15],
                whatsapp_number=f"+91 98{phone_tail // 1000:02d}0 {phone_tail % 10000:04d}1"[:15],
                avatar_initials=initials,
                avatar_color=color,
                zone_name_en=f"{dist_clean} Rural Cluster {len(agents_to_use) + 1}",
                zone_name_hi=f"{dist_clean} ग्रामीण क्लस्टर {len(agents_to_use) + 1}",
                district=dist_clean,
                experience_years=4 + (idx % 4),
                rating=4.8,
                verified_lots_count=28 + (idx * 7),
            )
            db.add(ag)
            db.flush()
            agents_to_use.append(ag)

        # Build 3 villages for this district (user's village + neighboring villages)
        neighbor_defs = DISTRICT_VILLAGES_MAP.get(
            dist_lower,
            [
                (f"{dist_clean} East", f"{dist_clean} पूर्व"),
                (f"{dist_clean} Mandi", f"{dist_clean} मंडी"),
                (f"{dist_clean} Gramin", f"{dist_clean} ग्रामीण"),
            ],
        )
        desired_villages = []
        if village and village.strip():
            v_clean = village.strip()
            desired_villages.append((v_clean, v_clean))
        for v_en, v_hi in neighbor_defs:
            if all(v_en.lower() != existing_v[0].lower() for existing_v in desired_villages):
                desired_villages.append((v_en, v_hi))
        desired_villages = desired_villages[:3]

        # Create missing village clusters & multi-village pools for this district
        crop_keys_cycle = ["potato", "wheat", "onion", "soybean"]
        existing_village_names = {c.village_name_en.lower() for c in existing_clusters}

        for i, (v_en, v_hi) in enumerate(desired_villages):
            cluster = next(
                (c for c in existing_clusters if v_en.lower() in c.village_name_en.lower()),
                None,
            )
            if cluster is None and v_en.lower() not in existing_village_names:
                ag = agents_to_use[i % len(agents_to_use)]
                cluster = VillageCluster(
                    cluster_code=f"CL-LOC-{uuid.uuid4().hex[:6].upper()}",
                    village_name_en=v_en,
                    village_name_hi=v_hi,
                    district_en=dist_clean,
                    district_hi=dist_clean,
                    state_en=state_name or "India",
                    state_hi=state_name or "भारत",
                    keywords=f"{v_en.lower()},{dist_lower}",
                    agent_id=ag.id,
                )
                db.add(cluster)
                db.flush()
                existing_clusters.append(cluster)

            # Ensure this village cluster has at least one active pool
            if cluster and db.query(VirtualPool).filter(VirtualPool.cluster_id == cluster.id).count() == 0:
                c_key = crop_keys_cycle[(seed_offset + i) % len(crop_keys_cycle)]
                c_meta = CROPS_CATALOG[c_key]
                target_kg = c_meta["default_lot_kg"]
                current_kg = int(target_kg * (0.58 + 0.14 * i))
                pool_num = 101 + db.query(VirtualPool).count()
                while db.query(VirtualPool).filter(VirtualPool.pool_code == f"KS-LOT-{pool_num}").first():
                    pool_num += 1
                new_pool = VirtualPool(
                    pool_code=f"KS-LOT-{pool_num}",
                    crop_key=c_key,
                    cluster_id=cluster.id,
                    target_quantity_kg=target_kg,
                    current_quantity_kg=current_kg,
                    farmer_count=5 + (i * 3),
                    quality_status="verified_grade_a" if i > 0 else "pending_check",
                    price_per_kg_inr=c_meta["price_per_kg"],
                    expected_ready_date=(date.today() + timedelta(days=2 + i)).isoformat(),
                    status="ready_for_sale" if current_kg >= int(target_kg * 0.8) else "open",
                )
                db.add(new_pool)

        db.commit()


def serialize_agent(agent: AreaAgent) -> dict:
    return {
        "id": agent.id,
        "agent_code": agent.agent_code,
        "name_en": agent.name_en,
        "name_hi": agent.name_hi,
        "phone": agent.phone,
        "whatsapp_number": agent.whatsapp_number,
        "avatar_initials": agent.avatar_initials,
        "avatar_color": agent.avatar_color,
        "zone_name_en": agent.zone_name_en,
        "zone_name_hi": agent.zone_name_hi,
        "district": agent.district,
        "experience_years": agent.experience_years,
        "rating": agent.rating,
        "verified_lots_count": agent.verified_lots_count,
    }


def serialize_pool(pool: VirtualPool) -> dict:
    """Public/Buyer-safe pool representation: strictly NO individual farmer identity fields."""
    crop = CROPS_CATALOG.get(pool.crop_key, CROPS_CATALOG["potato"])
    cluster = pool.cluster
    agent = cluster.agent
    progress_pct = min(100, round((pool.current_quantity_kg / max(1, pool.target_quantity_kg)) * 100))
    remaining_kg = max(0, pool.target_quantity_kg - pool.current_quantity_kg)

    return {
        "id": pool.id,
        "pool_code": pool.pool_code,
        "crop_key": pool.crop_key,
        "crop_name_hi": crop["name_hi"],
        "crop_name_en": crop["name_en"],
        "crop_emoji": crop["emoji"],
        "crop_image": crop["image"],
        "cluster_id": cluster.id,
        "cluster_code": cluster.cluster_code,
        "village_name_en": cluster.village_name_en,
        "village_name_hi": cluster.village_name_hi,
        "district_en": cluster.district_en,
        "district_hi": cluster.district_hi,
        "state_en": cluster.state_en,
        "state_hi": cluster.state_hi,
        "target_quantity_kg": pool.target_quantity_kg,
        "current_quantity_kg": pool.current_quantity_kg,
        "remaining_kg": remaining_kg,
        "progress_pct": progress_pct,
        # Strictly aggregate anonymous farmer count only
        "farmer_count": pool.farmer_count,
        "quality_status": pool.quality_status,
        "price_per_kg_inr": pool.price_per_kg_inr,
        "expected_ready_date": pool.expected_ready_date,
        "status": pool.status,
        "agent": {
            "name_en": agent.name_en,
            "name_hi": agent.name_hi,
            "phone": agent.phone,
            "zone_name_en": agent.zone_name_en,
            "zone_name_hi": agent.zone_name_hi,
            "avatar_initials": agent.avatar_initials,
            "avatar_color": agent.avatar_color,
        },
    }


def process_farmer_crop_submission(
    db: Session,
    farmer_name: str,
    phone: str,
    village: str,
    district: str,
    crop_type: str,
    quantity_kg: int,
    expected_ready_date: str,
    source: str = "web",
    user_id: Optional[int] = None,
) -> dict:
    """Privately store a farmer submission, update/create virtual pool, and auto-assign Area Agent."""
    crop_key = normalize_crop_key(crop_type)
    crop_meta = CROPS_CATALOG[crop_key]
    cluster = match_cluster(db, village, district)
    agent = cluster.agent

    ready_date = (expected_ready_date or "").strip()
    if not ready_date:
        ready_date = (date.today() + timedelta(days=5)).isoformat()

    # Find an active pool in this cluster for this crop that isn't already sold/reserved
    pool = (
        db.query(VirtualPool)
        .filter(
            VirtualPool.cluster_id == cluster.id,
            VirtualPool.crop_key == crop_key,
            VirtualPool.status.in_(["open", "ready_for_sale"]),
        )
        .order_by(VirtualPool.id.desc())
        .first()
    )

    # Create a new lot if none exists or adding this contribution exceeds target by >40%
    if pool is None or (
        pool.current_quantity_kg >= pool.target_quantity_kg
        and pool.status != "open"
    ):
        existing_count = db.query(VirtualPool).count()
        pool = VirtualPool(
            pool_code=f"KS-LOT-{101 + existing_count}",
            crop_key=crop_key,
            cluster_id=cluster.id,
            target_quantity_kg=max(crop_meta["default_lot_kg"], quantity_kg),
            current_quantity_kg=0,
            farmer_count=0,
            quality_status="pending_check",
            price_per_kg_inr=crop_meta["price_per_kg"],
            expected_ready_date=ready_date,
            status="open",
        )
        db.add(pool)
        db.flush()

    # Update virtual pool aggregate metrics
    pool.current_quantity_kg += quantity_kg
    pool.farmer_count += 1
    if pool.current_quantity_kg >= int(pool.target_quantity_kg * 0.8):
        pool.status = "ready_for_sale"

    # Store private farmer record
    submission = FarmerSubmission(
        tracking_code=_gen_code("KS-FRM"),
        farmer_name=farmer_name.strip(),
        phone=phone.strip(),
        village_input=village.strip() or cluster.village_name_en,
        district_input=district.strip() or cluster.district_en,
        cluster_id=cluster.id,
        crop_key=crop_key,
        quantity_kg=quantity_kg,
        expected_ready_date=ready_date,
        source=source,
        pool_id=pool.id,
        agent_id=agent.id,
        user_id=user_id,
    )
    db.add(submission)
    db.flush()

    # Auto-assign Area Agent with clear bilingual next steps
    next_step_hi = (
        f"{agent.name_hi} अगले 24 घंटे में {cluster.village_name_hi} संग्रह केंद्र पर आपकी "
        f"{quantity_kg} kg {crop_meta['name_hi']} की गुणवत्ता जांच करेंगे और बोरी व पिकअप वाहन का समय तय करेंगे।"
    )
    next_step_en = (
        f"{agent.name_en} will conduct a physical quality check for your {quantity_kg} kg "
        f"{crop_meta['name_en']} at {cluster.village_name_en} collection point within 24 hours "
        f"and coordinate grading & pickup logistics."
    )

    assignment = AgentAssignment(
        assignment_code=_gen_code("KS-AGT"),
        submission_id=submission.id,
        agent_id=agent.id,
        pool_id=pool.id,
        status="assigned",
        next_step_hi=next_step_hi,
        next_step_en=next_step_en,
    )
    db.add(assignment)
    db.flush()

    ensure_pool_shipment(db, pool)
    ensure_submission_payout(db, submission, pool)
    db.commit()
    db.refresh(pool)

    return {
        "success": True,
        "privacy_protected": True,
        "pricing_breakdown": calculate_expected_mulya(crop_key, quantity_kg),
        "submission": {
            "tracking_code": submission.tracking_code,
            "crop_key": crop_key,
            "crop_name_hi": crop_meta["name_hi"],
            "crop_name_en": crop_meta["name_en"],
            "quantity_kg": quantity_kg,
            "expected_ready_date": ready_date,
            "source": source,
            "village_matched_hi": cluster.village_name_hi,
            "village_matched_en": cluster.village_name_en,
        },
        "pool": serialize_pool(pool),
        "assigned_agent": {
            **serialize_agent(agent),
            "assignment_code": assignment.assignment_code,
            "assigned_village_hi": f"{cluster.village_name_hi}, {cluster.district_hi}",
            "assigned_village_en": f"{cluster.village_name_en}, {cluster.district_en}",
            "next_step_hi": next_step_hi,
            "next_step_en": next_step_en,
        },
    }


def _convert_devanagari_digits(text: str) -> str:
    trans = str.maketrans("०१२३४५६७८९", "0123456789")
    return text.translate(trans)


def parse_whatsapp_crop_text(raw_text: str) -> dict:
    """Parse Hindi/Hinglish/English WhatsApp text like '500 kg aloo' or '2 quintal gehu Rampur'."""
    text = _convert_devanagari_digits((raw_text or "").strip())
    lower = text.lower()

    # Check for help/status commands
    if lower in {"help", "madad", "मदद", "hi", "hello", "namaste", "नमस्ते", "start", "menu"}:
        return {"intent": "greeting"}
    if "status" in lower or "pool" in lower or "भाव" in lower or "bhav" in lower or "rate" in lower:
        return {"intent": "rates"}

    # Detect crop
    detected_crop: Optional[str] = None
    for alias in sorted(CROP_ALIAS_MAP.keys(), key=len, reverse=True):
        if alias in lower:
            detected_crop = CROP_ALIAS_MAP[alias]
            break

    # Detect quantity & unit (kg, kilo, quintal, ton/tonne)
    qty_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(kg|kilo|kilos|kilogram|किलो|किग्रा|quintal|qunital|qtl|क्विंटल|ton|tonne|टन)?",
        lower,
    )
    qty_kg = 0
    if qty_match:
        num = float(qty_match.group(1))
        unit = (qty_match.group(2) or "kg").lower()
        if any(u in unit for u in ["quintal", "qunital", "qtl", "क्विंटल"]):
            qty_kg = int(round(num * 100))
        elif any(u in unit for u in ["ton", "टन"]):
            qty_kg = int(round(num * 1000))
        else:
            qty_kg = int(round(num))

    # Extract optional village/name separated by comma (e.g. "500 kg aloo, Rampur, Ramesh")
    parts = [p.strip() for p in text.split(",") if p.strip()]
    village_hint = parts[1] if len(parts) >= 2 else ""
    name_hint = parts[2] if len(parts) >= 3 else ""

    if detected_crop and qty_kg > 0:
        return {
            "intent": "crop_entry",
            "crop_key": detected_crop,
            "quantity_kg": min(qty_kg, 100000),
            "village": village_hint,
            "farmer_name": name_hint,
        }

    return {"intent": "unknown", "raw": text}


def handle_whatsapp_message(
    db: Session,
    sender_phone: str,
    body: str,
    profile_name: str = "Kisan",
    default_village: str = "",
) -> dict:
    """Process incoming WhatsApp message using conversational state & return bilingual reply."""
    phone = (sender_phone or "whatsapp:+919800000001").strip()
    text = (body or "").strip()

    session = db.query(WhatsAppSession).filter(WhatsAppSession.phone_number == phone).first()
    if session is None:
        session = WhatsAppSession(phone_number=phone, state="idle")
        db.add(session)
        db.flush()

    parsed = parse_whatsapp_crop_text(text)

    # If awaiting village/name from previous step and current message isn't a new crop command
    if session.state == "awaiting_details" and parsed["intent"] != "crop_entry":
        if parsed["intent"] in {"greeting", "rates"}:
            session.state = "idle"
            db.commit()
        else:
            parts = [p.strip() for p in re.split(r"[,\n-]+", text) if p.strip()]
            village = parts[0] if parts else (default_village or "Rampur")
            farmer_name = parts[1] if len(parts) > 1 else (profile_name or "किसान साथी")
            crop_key = session.pending_crop_key or "potato"
            qty_kg = session.pending_qty_kg or 500

            result = process_farmer_crop_submission(
                db=db,
                farmer_name=farmer_name,
                phone=phone.replace("whatsapp:", ""),
                village=village,
                district="",
                crop_type=crop_key,
                quantity_kg=qty_kg,
                expected_ready_date="",
                source="whatsapp",
            )
            session.state = "idle"
            session.pending_crop_key = ""
            session.pending_qty_kg = 0
            session.last_message = text
            db.commit()

            pool = result["pool"]
            agent = result["assigned_agent"]
            reply_hi = (
                f"✅ धन्यवाद {farmer_name} जी! आपकी {qty_kg} kg {pool['crop_name_hi']} "
                f"गोपनीय रूप से दर्ज हो गई है।\n"
                f"📦 वर्चुअल पूल ({pool['pool_code']}): {pool['current_quantity_kg']:,} / {pool['target_quantity_kg']:,} kg ({pool['progress_pct']}%)\n"
                f"🧑‍🌾 क्षेत्र एजेंट: {agent['name_hi']} ({agent['phone']})\n"
                f"🔒 आपकी निजी जानकारी सुरक्षित है।"
            )
            reply_en = (
                f"✅ Thank you {farmer_name}! Your {qty_kg} kg {pool['crop_name_en']} "
                f"is privately registered.\n"
                f"📦 Virtual Pool ({pool['pool_code']}): {pool['current_quantity_kg']:,} / {pool['target_quantity_kg']:,} kg ({pool['progress_pct']}%)\n"
                f"🧑‍🌾 Area Agent: {agent['name_en']} ({agent['phone']})\n"
                f"🔒 Your personal details remain private."
            )
            return {
                "status": "registered",
                "reply_hi": reply_hi,
                "reply_en": reply_en,
                "registration": result,
            }

    if parsed["intent"] == "greeting":
        db.commit()
        return {
            "status": "greeting",
            "reply_hi": (
                "🙏 नमस्ते! KhetSetu WhatsApp सेवा में आपका स्वागत है।\n"
                "फसल जोड़ने के लिए बस लिखें:\n"
                "👉 '500 kg aloo' या '2 quintal gehu, Rampur'\n"
                "आज का मंडी रेट जानने के लिए 'भाव' लिखें।"
            ),
            "reply_en": (
                "🙏 Namaste! Welcome to KhetSetu WhatsApp Bot.\n"
                "To register your crop privately, simply text:\n"
                "👉 '500 kg aloo' or '2 quintal wheat, Rampur'\n"
                "Type 'rates' to check today's direct corporate rates."
            ),
        }

    if parsed["intent"] == "rates":
        db.commit()
        lines_hi = ["📊 आज के सीधे कॉर्पोरेट भाव (बिना बिचौलिये):"]
        lines_en = ["📊 Today's Direct Corporate Rates (Zero Middlemen):"]
        for c in list(CROPS_CATALOG.values())[:5]:
            lines_hi.append(f"{c['emoji']} {c['name_hi']}: ₹{c['price_per_kg']}/kg")
            lines_en.append(f"{c['emoji']} {c['name_en']}: ₹{c['price_per_kg']}/kg")
        return {
            "status": "rates",
            "reply_hi": "\n".join(lines_hi),
            "reply_en": "\n".join(lines_en),
        }

    if parsed["intent"] == "crop_entry":
        crop_key = parsed["crop_key"]
        qty_kg = parsed["quantity_kg"]
        if qty_kg < 200:
            db.commit()
            return {
                "status": "below_minimum",
                "reply_hi": (
                    f"⚠️ न्यूनतम मात्रा 200 kg (या 2 क्विंटल) होनी चाहिए।\n"
                    f"आपने {qty_kg} kg लिखा है — कृपया कम से कम 200 kg या 2 quintal लिखकर भेजें (जैसे: `200 kg aloo` या `2 quintal gehu`)।"
                ),
                "reply_en": (
                    f"⚠️ Minimum crop weight must be at least 200 kg (or 2 quintal).\n"
                    f"You sent {qty_kg} kg — please send at least 200 kg or 2 quintal (e.g. `200 kg aloo` or `2 quintal wheat`)."
                ),
            }
        crop_meta = CROPS_CATALOG[crop_key]
        village = parsed.get("village") or default_village
        farmer_name = parsed.get("farmer_name") or profile_name

        # If village is included in one shot (or passed by demo), register immediately!
        if village:
            result = process_farmer_crop_submission(
                db=db,
                farmer_name=farmer_name or "किसान साथी",
                phone=phone.replace("whatsapp:", ""),
                village=village,
                district="",
                crop_type=crop_key,
                quantity_kg=qty_kg,
                expected_ready_date="",
                source="whatsapp",
            )
            session.state = "idle"
            session.last_message = text
            db.commit()
            pool = result["pool"]
            agent = result["assigned_agent"]
            return {
                "status": "registered",
                "reply_hi": (
                    f"✅ {qty_kg} kg {crop_meta['name_hi']} ({village}) सफलतापूर्वक दर्ज!\n"
                    f"📦 पूल {pool['pool_code']}: {pool['current_quantity_kg']:,}/{pool['target_quantity_kg']:,} kg ({pool['progress_pct']}%)\n"
                    f"🧑‍🌾 आपके क्षेत्र एजेंट: {agent['name_hi']} ({agent['phone']})\n"
                    f"🔒 आपकी जानकारी गोपनीय रखी गई है।"
                ),
                "reply_en": (
                    f"✅ {qty_kg} kg {crop_meta['name_en']} ({village}) registered privately!\n"
                    f"📦 Pool {pool['pool_code']}: {pool['current_quantity_kg']:,}/{pool['target_quantity_kg']:,} kg ({pool['progress_pct']}%)\n"
                    f"🧑‍🌾 Assigned Agent: {agent['name_en']} ({agent['phone']})\n"
                    f"🔒 Your identity stays 100% private."
                ),
                "registration": result,
            }

        # Otherwise ask one friendly follow-up question for village & name
        session.state = "awaiting_details"
        session.pending_crop_key = crop_key
        session.pending_qty_kg = qty_kg
        session.last_message = text
        db.commit()
        return {
            "status": "awaiting_details",
            "reply_hi": (
                f"🌾 बढ़िया! हमने {qty_kg} kg {crop_meta['name_hi']} नोट कर लिया है।\n"
                f"कृपया अपना **गाँव और नाम** लिखें (जैसे: `रामपुर, रमेश यादव`) ताकि हम पास के KhetSetu एजेंट को जोड़ सकें।"
            ),
            "reply_en": (
                f"🌾 Great! Noted {qty_kg} kg {crop_meta['name_en']}.\n"
                f"Please reply with your **Village and Name** (e.g. `Rampur, Ramesh Yadav`) so we can assign your local Area Agent."
            ),
        }

    db.commit()
    return {
        "status": "unknown",
        "reply_hi": (
            "माफ़ कीजिए, समझ नहीं आया। कृपया ऐसे लिखें:\n"
            "• `500 kg aloo`\n"
            "• `2 quintal gehu, Sehore`\n"
            "• `300 kg pyaaz, Niphad, Suresh`"
        ),
        "reply_en": (
            "Sorry, I didn't catch that. Try sending:\n"
            "• `500 kg aloo`\n"
            "• `2 quintal wheat, Sehore`\n"
            "• `300 kg onion, Niphad, Suresh`"
        ),
    }


def _now_label() -> str:
    return datetime.now(timezone.utc).strftime("%d %b, %I:%M %p")


def ensure_pool_shipment(db: Session, pool: VirtualPool) -> PoolShipment:
    """Create or return live logistics tracking state for a virtual crop pool."""
    shp = db.query(PoolShipment).filter(PoolShipment.pool_id == pool.id).first()
    if shp is not None:
        return shp

    cluster = pool.cluster
    base_time = _now_label()
    expected_del = (date.today() + timedelta(days=4)).isoformat()
    expected_pay = (date.today() + timedelta(days=2)).isoformat()
    initial_cp = [
        {
            "time": base_time,
            "location": f"{cluster.village_name_hi} ({cluster.district_en})",
            "stage": "ready_for_loading",
            "note": "संग्रह केंद्र पर लॉट पैकिंग व लोडिंग की तैयारी",
        }
    ]
    shp = PoolShipment(
        pool_id=pool.id,
        current_stage="ready_for_loading",
        current_location=f"{cluster.village_name_hi}, {cluster.district_en}",
        last_checkpoint_time=base_time,
        expected_delivery_date=expected_del,
        expected_payment_date=expected_pay,
        checkpoints_json=json.dumps(initial_cp, ensure_ascii=False),
    )
    db.add(shp)
    db.flush()
    return shp


def serialize_shipment(shp: PoolShipment) -> dict:
    try:
        checkpoints = json.loads(shp.checkpoints_json or "[]")
    except Exception:
        checkpoints = []
    return {
        "current_stage": shp.current_stage,
        "current_location": shp.current_location,
        "last_checkpoint_time": shp.last_checkpoint_time,
        "expected_delivery_date": shp.expected_delivery_date,
        "expected_payment_date": shp.expected_payment_date,
        "checkpoints": checkpoints,
    }


def _find_farmer_user(db: Session, sub: FarmerSubmission) -> Optional[UserAccount]:
    if sub.user_id:
        u = db.query(UserAccount).filter(UserAccount.id == sub.user_id).first()
        if u:
            return u
    if sub.phone:
        digits = re.sub(r"\D", "", sub.phone)[-10:]
        if digits:
            return db.query(UserAccount).filter(UserAccount.phone == digits).first()
    return None


def ensure_submission_payout(db: Session, sub: FarmerSubmission, pool: VirtualPool) -> FarmerPayout:
    """Compute proportional payout for a farmer submission based on weight, price & charges."""
    payout = db.query(FarmerPayout).filter(FarmerPayout.submission_id == sub.id).first()
    calc = calculate_expected_mulya(sub.crop_key, sub.quantity_kg)
    shp = ensure_pool_shipment(db, pool)

    if payout is None:
        payout = FarmerPayout(
            payout_code=f"KS-PAY-{random.randint(10000, 99999)}",
            submission_id=sub.id,
            pool_id=pool.id,
            quantity_kg=sub.quantity_kg,
            gross_inr=float(calc["gross_inr"]),
            transport_charge_inr=float(calc["transport_charge_inr"]),
            service_fee_inr=float(calc["small_service_fee_inr"]),
            net_payout_inr=float(calc["net_payout_inr"]),
            payout_status="pending_loading",
            expected_payment_date=shp.expected_payment_date,
        )
        db.add(payout)
        db.flush()
    else:
        payout.expected_payment_date = shp.expected_payment_date
    return payout


def distribute_pool_payouts(db: Session, pool: VirtualPool) -> int:
    """Distribute proportional payouts to farmers once loading is completed and bank details are saved."""
    shp = ensure_pool_shipment(db, pool)
    loading_done = shp.current_stage in {"loading_completed", "in_transit", "out_for_delivery", "delivered"}
    subs = db.query(FarmerSubmission).filter(FarmerSubmission.pool_id == pool.id).all()
    paid_count = 0

    for sub in subs:
        payout = ensure_submission_payout(db, sub, pool)
        if not loading_done:
            if payout.payout_status != "paid":
                payout.payout_status = "pending_loading"
            continue

        farmer_user = _find_farmer_user(db, sub)
        has_bank = bool(farmer_user and farmer_user.bank_account_number and farmer_user.bank_ifsc)
        if has_bank:
            if payout.payout_status != "paid":
                payout.payout_status = "paid"
                payout.paid_at = _now_label()
                payout.tx_ref = f"KS-UTR-{random.randint(100000, 999999)}"
            paid_count += 1
        else:
            if payout.payout_status != "paid":
                payout.payout_status = "awaiting_bank_details"

    db.flush()
    return paid_count


def place_buyer_order(
    db: Session,
    pool_id: int,
    buyer_company: str,
    contact_person: str,
    buyer_phone: str,
    buyer_email: str,
    ordered_kg: int,
    delivery_city: str,
    notes: str = "",
    user_id: Optional[int] = None,
) -> dict:
    """Place a corporate bulk order against a virtual pool with 50% booking escrow payment."""
    pool = db.query(VirtualPool).filter(VirtualPool.id == pool_id).first()
    if pool is None:
        raise ValueError("Pool not found")
    if pool.status == "sold":
        raise ValueError("This lot has already been booked by a corporate buyer")
    if ordered_kg <= 0 or ordered_kg > pool.current_quantity_kg:
        raise ValueError(
            f"Requested quantity ({ordered_kg} kg) exceeds available pooled stock ({pool.current_quantity_kg} kg)"
        )

    total_amount = round(ordered_kg * pool.price_per_kg_inr, 2)
    advance_50 = round(total_amount * 0.50, 2)
    paid_ts = _now_label()

    order = BuyerOrder(
        order_code=_gen_code("KS-ORD"),
        pool_id=pool.id,
        buyer_company=buyer_company.strip(),
        contact_person=contact_person.strip(),
        buyer_phone=buyer_phone.strip(),
        buyer_email=buyer_email.strip(),
        ordered_kg=ordered_kg,
        agreed_price_per_kg=pool.price_per_kg_inr,
        total_amount_inr=total_amount,
        delivery_city=delivery_city.strip(),
        notes=notes.strip(),
        status="confirmed",
        amount_paid_inr=advance_50,
        payment_stage="50_percent_paid",
        paid_50_at=paid_ts,
        user_id=user_id,
    )
    db.add(order)
    ensure_pool_shipment(db, pool)

    # If buyer books >= 80% of available pooled stock, mark lot as reserved/sold
    if ordered_kg >= int(pool.current_quantity_kg * 0.8):
        pool.status = "sold"
    else:
        pool.current_quantity_kg -= ordered_kg
        if pool.current_quantity_kg < int(pool.target_quantity_kg * 0.8):
            pool.status = "open"

    db.commit()
    db.refresh(order)
    db.refresh(pool)

    crop_meta = CROPS_CATALOG.get(pool.crop_key, CROPS_CATALOG["potato"])
    agent = pool.cluster.agent
    return {
        "success": True,
        "order": {
            "order_code": order.order_code,
            "pool_code": pool.pool_code,
            "crop_name_hi": crop_meta["name_hi"],
            "crop_name_en": crop_meta["name_en"],
            "ordered_kg": order.ordered_kg,
            "agreed_price_per_kg": order.agreed_price_per_kg,
            "total_amount_inr": order.total_amount_inr,
            "amount_paid_inr": order.amount_paid_inr,
            "payment_stage": order.payment_stage,
            "buyer_company": order.buyer_company,
            "delivery_city": order.delivery_city,
            "status": order.status,
            "logistics_agent": {
                "name_hi": agent.name_hi,
                "name_en": agent.name_en,
                "phone": agent.phone,
                "zone_name_hi": agent.zone_name_hi,
                "zone_name_en": agent.zone_name_en,
            },
        },
        "updated_pool": serialize_pool(pool),
    }
