"""Indian location search (3-letter typeahead) & reverse-geocoding for map pin selection."""

import math
from typing import List
import httpx

# Curated high-speed Indian rural & urban agri-hub directory (always available offline/online)
INDIA_LOCATIONS = [
    {"village": "Rampur Kalan", "district": "Barabanki", "state": "Uttar Pradesh", "lat": 26.9255, "lng": 81.1965, "aliases": "रामपुर बाराबंकी up"},
    {"village": "Dewas", "district": "Dewas", "state": "Madhya Pradesh", "lat": 22.9676, "lng": 76.0534, "aliases": "देवास mp"},
    {"village": "Ashta", "district": "Sehore", "state": "Madhya Pradesh", "lat": 23.0211, "lng": 76.7204, "aliases": "आष्टा सीहोर mp"},
    {"village": "Sehore", "district": "Sehore", "state": "Madhya Pradesh", "lat": 23.2030, "lng": 77.0844, "aliases": "सीहोर mp"},
    {"village": "Lasalgaon", "district": "Nashik", "state": "Maharashtra", "lat": 20.1436, "lng": 74.2392, "aliases": "लासलगांव निफाड़ नासिक mh"},
    {"village": "Niphad", "district": "Nashik", "state": "Maharashtra", "lat": 20.0725, "lng": 74.1066, "aliases": "निफाड़ नासिक mh"},
    {"village": "Nilokheri", "district": "Karnal", "state": "Haryana", "lat": 29.8350, "lng": 76.9242, "aliases": "नीलोखेड़ी करनाल haryana"},
    {"village": "Karnal", "district": "Karnal", "state": "Haryana", "lat": 29.6857, "lng": 76.9905, "aliases": "करनाल हरियाणा"},
    {"village": "Behror", "district": "Alwar", "state": "Rajasthan", "lat": 27.8878, "lng": 76.2830, "aliases": "बहरोड़ अलवर rajasthan"},
    {"village": "Alwar", "district": "Alwar", "state": "Rajasthan", "lat": 27.5530, "lng": 76.6346, "aliases": "अलवर राजस्थान"},
    {"village": "Borsad", "district": "Anand", "state": "Gujarat", "lat": 22.4090, "lng": 72.8980, "aliases": "बोरसद आणंद gujarat"},
    {"village": "Anand", "district": "Anand", "state": "Gujarat", "lat": 22.5645, "lng": 72.9289, "aliases": "आणंद गुजरात"},
    {"village": "Sitapur", "district": "Sitapur", "state": "Uttar Pradesh", "lat": 27.5680, "lng": 80.6790, "aliases": "सीतापुर up"},
    {"village": "Lucknow", "district": "Lucknow", "state": "Uttar Pradesh", "lat": 26.8467, "lng": 80.9462, "aliases": "लखनऊ up"},
    {"village": "Agra", "district": "Agra", "state": "Uttar Pradesh", "lat": 27.1767, "lng": 78.0081, "aliases": "आगरा आलू potato up"},
    {"village": "Kanpur", "district": "Kanpur Nagar", "state": "Uttar Pradesh", "lat": 26.4499, "lng": 80.3319, "aliases": "कानपुर up"},
    {"village": "Varanasi", "district": "Varanasi", "state": "Uttar Pradesh", "lat": 25.3176, "lng": 82.9739, "aliases": "वाराणसी बनारस up"},
    {"village": "Indore", "district": "Indore", "state": "Madhya Pradesh", "lat": 22.7196, "lng": 75.8577, "aliases": "इंदौर mp"},
    {"village": "Bhopal", "district": "Bhopal", "state": "Madhya Pradesh", "lat": 23.2599, "lng": 77.4126, "aliases": "भोपाल mp"},
    {"village": "Ujjain", "district": "Ujjain", "state": "Madhya Pradesh", "lat": 23.1765, "lng": 75.7885, "aliases": "उज्जैन mp"},
    {"village": "Vidisha", "district": "Vidisha", "state": "Madhya Pradesh", "lat": 23.5251, "lng": 77.8081, "aliases": "विदिशा mp"},
    {"village": "Nashik", "district": "Nashik", "state": "Maharashtra", "lat": 19.9975, "lng": 73.7898, "aliases": "नासिक mh"},
    {"village": "Pune", "district": "Pune", "state": "Maharashtra", "lat": 18.5204, "lng": 73.8567, "aliases": "पुणे mh"},
    {"village": "Mumbai", "district": "Mumbai", "state": "Maharashtra", "lat": 19.0760, "lng": 72.8777, "aliases": "मुंबई mh"},
    {"village": "Nagpur", "district": "Nagpur", "state": "Maharashtra", "lat": 21.1458, "lng": 79.0882, "aliases": "नागपुर mh"},
    {"village": "Kurukshetra", "district": "Kurukshetra", "state": "Haryana", "lat": 29.9695, "lng": 76.8783, "aliases": "कुरुक्षेत्र हरियाणा"},
    {"village": "Panipat", "district": "Panipat", "state": "Haryana", "lat": 29.3909, "lng": 76.9635, "aliases": "पानीपत हरियाणा"},
    {"village": "Hisar", "district": "Hisar", "state": "Haryana", "lat": 29.1492, "lng": 75.7217, "aliases": "हिसार हरियाणा"},
    {"village": "Ludhiana", "district": "Ludhiana", "state": "Punjab", "lat": 30.9010, "lng": 75.8573, "aliases": "लुधियाना पंजाब"},
    {"village": "Amritsar", "district": "Amritsar", "state": "Punjab", "lat": 31.6340, "lng": 74.8723, "aliases": "अमृतसर पंजाब"},
    {"village": "Patiala", "district": "Patiala", "state": "Punjab", "lat": 30.3398, "lng": 76.3869, "aliases": "पटियाला पंजाब"},
    {"village": "Sikar", "district": "Sikar", "state": "Rajasthan", "lat": 27.6094, "lng": 75.1398, "aliases": "सीकर राजस्थान"},
    {"village": "Jaipur", "district": "Jaipur", "state": "Rajasthan", "lat": 26.9124, "lng": 75.7873, "aliases": "जयपुर राजस्थान"},
    {"village": "Kota", "district": "Kota", "state": "Rajasthan", "lat": 25.2138, "lng": 75.8648, "aliases": "कोटा राजस्थान"},
    {"village": "Ahmedabad", "district": "Ahmedabad", "state": "Gujarat", "lat": 23.0225, "lng": 72.5714, "aliases": "अहमदाबाद गुजरात"},
    {"village": "Mehsana", "district": "Mehsana", "state": "Gujarat", "lat": 23.5880, "lng": 72.3693, "aliases": "मेहसाणा गुजरात"},
    {"village": "Rajkot", "district": "Rajkot", "state": "Gujarat", "lat": 22.3039, "lng": 70.8022, "aliases": "राजकोट गुजरात"},
    {"village": "Patna", "district": "Patna", "state": "Bihar", "lat": 25.5941, "lng": 85.1376, "aliases": "पटना बिहार"},
    {"village": "Muzaffarpur", "district": "Muzaffarpur", "state": "Bihar", "lat": 26.1197, "lng": 85.3910, "aliases": "मुजफ्फरपुर बिहार"},
    {"village": "Nalanda", "district": "Nalanda", "state": "Bihar", "lat": 25.1367, "lng": 85.4438, "aliases": "नालंदा बिहार"},
    {"village": "Delhi NCR", "district": "New Delhi", "state": "Delhi", "lat": 28.6139, "lng": 77.2090, "aliases": "दिल्ली okhla azadpur"},
    {"village": "Bengaluru", "district": "Bengaluru Urban", "state": "Karnataka", "lat": 12.9716, "lng": 77.5946, "aliases": "बेंगलुरु कर्नाटक"},
    {"village": "Belagavi", "district": "Belagavi", "state": "Karnataka", "lat": 15.8497, "lng": 74.4977, "aliases": "बेलगाम कर्नाटक"},
    {"village": "Guntur", "district": "Guntur", "state": "Andhra Pradesh", "lat": 16.3067, "lng": 80.4365, "aliases": "गुंटूर आंध्र"},
    {"village": "Nizamabad", "district": "Nizamabad", "state": "Telangana", "lat": 18.6725, "lng": 78.0941, "aliases": "निजामाबाद तेलंगाना"},
    {"village": "Bardhaman", "district": "Purba Bardhaman", "state": "West Bengal", "lat": 23.2324, "lng": 87.8615, "aliases": "बर्धमान बंगाल"},
    {"village": "Raipur", "district": "Raipur", "state": "Chhattisgarh", "lat": 21.2514, "lng": 81.6296, "aliases": "रायपुर छत्तीसगढ़"},
    {"village": "Cuttack", "district": "Cuttack", "state": "Odisha", "lat": 20.4625, "lng": 85.8830, "aliases": "कटक ओडिशा"},
]


def _format_loc(item: dict, source: str = "khetsetu-india") -> dict:
    label = f"{item['village']}, {item['district']}, {item['state']}"
    return {
        "label": label,
        "village": item["village"],
        "district": item["district"],
        "state": item["state"],
        "lat": item["lat"],
        "lng": item["lng"],
        "source": source,
    }


def search_indian_locations(query: str, limit: int = 8) -> List[dict]:
    """Return matching Indian locations once user types at least 3 characters."""
    q = (query or "").strip().lower()
    if len(q) < 3:
        return []

    matches: List[dict] = []
    seen_labels = set()

    # 1. Fast local match (starts-with prioritized, then substring)
    starts_with = []
    contains = []
    for item in INDIA_LOCATIONS:
        hay = f"{item['village']} {item['district']} {item['state']} {item['aliases']}".lower()
        if item["village"].lower().startswith(q) or item["district"].lower().startswith(q):
            starts_with.append(item)
        elif q in hay:
            contains.append(item)

    for item in starts_with + contains:
        formatted = _format_loc(item, "directory")
        key = formatted["label"].lower()
        if key not in seen_labels:
            seen_labels.add(key)
            matches.append(formatted)

    # 2. Enrich with live OpenStreetMap Nominatim India search if < 5 local matches
    if len(matches) < 5:
        try:
            resp = httpx.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": q,
                    "countrycodes": "in",
                    "format": "json",
                    "addressdetails": 1,
                    "limit": 5,
                },
                headers={"User-Agent": "KhetSetuLocationAPI/1.0 (support@khetsetu.in)"},
                timeout=2.2,
            )
            if resp.status_code == 200:
                for row in resp.json():
                    addr = row.get("address", {})
                    village = (
                        addr.get("village")
                        or addr.get("town")
                        or addr.get("suburb")
                        or addr.get("city")
                        or row.get("display_name", "").split(",")[0].strip()
                    )
                    district = (
                        addr.get("state_district")
                        or addr.get("county")
                        or addr.get("city")
                        or village
                    )
                    state = addr.get("state") or "India"
                    formatted = {
                        "label": f"{village}, {district}, {state}",
                        "village": village,
                        "district": district.replace(" District", "").strip(),
                        "state": state,
                        "lat": round(float(row["lat"]), 5),
                        "lng": round(float(row["lon"]), 5),
                        "source": "osm",
                    }
                    key = formatted["label"].lower()
                    if key not in seen_labels:
                        seen_labels.add(key)
                        matches.append(formatted)
        except Exception:
            pass

    return matches[:limit]


def reverse_geocode_india(lat: float, lng: float) -> dict:
    """Resolve map coordinates (lat, lng) into Indian Village/Town, District, and State."""
    try:
        resp = httpx.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lng, "format": "json", "addressdetails": 1},
            headers={"User-Agent": "KhetSetuLocationAPI/1.0 (support@khetsetu.in)"},
            timeout=2.5,
        )
        if resp.status_code == 200:
            data = resp.json()
            addr = data.get("address", {})
            village = (
                addr.get("village")
                or addr.get("town")
                or addr.get("suburb")
                or addr.get("city")
                or addr.get("county")
                or ""
            )
            district = (addr.get("state_district") or addr.get("county") or addr.get("city") or "").replace(" District", "").strip()
            state = addr.get("state") or ""
            if village or district:
                v = village or district
                d = district or v
                s = state or "India"
                return {
                    "label": f"{v}, {d}, {s}",
                    "village": v,
                    "district": d,
                    "state": s,
                    "lat": round(lat, 5),
                    "lng": round(lng, 5),
                    "source": "osm-reverse",
                }
    except Exception:
        pass

    # Fallback: nearest location from curated Indian directory
    nearest = min(
        INDIA_LOCATIONS,
        key=lambda item: math.hypot(item["lat"] - lat, item["lng"] - lng),
    )
    return {
        "label": f"{nearest['village']}, {nearest['district']}, {nearest['state']}",
        "village": nearest["village"],
        "district": nearest["district"],
        "state": nearest["state"],
        "lat": round(lat, 5),
        "lng": round(lng, 5),
        "source": "nearest-hub",
    }
