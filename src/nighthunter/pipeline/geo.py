"""Location normalisation, country detection, remote eligibility, time-zone hints."""

from __future__ import annotations

import re
from dataclasses import dataclass

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "kochi": "Kochi", "cochin": "Kochi", "ernakulam": "Kochi",
    "mumbai": "Mumbai", "bombay": "Mumbai", "navi mumbai": "Navi Mumbai",
    "new delhi": "New Delhi", "delhi": "New Delhi", "ncr": "Delhi NCR",
    "noida": "Noida", "ghaziabad": "Ghaziabad", "faridabad": "Faridabad",
    "hyderabad": "Hyderabad", "secunderabad": "Hyderabad",
    "chennai": "Chennai", "madras": "Chennai",
    "pune": "Pune", "poona": "Pune",
    "kolkata": "Kolkata", "calcutta": "Kolkata",
    "ahmedabad": "Ahmedabad", "jaipur": "Jaipur", "indore": "Indore",
    "coimbatore": "Coimbatore", "trivandrum": "Thiruvananthapuram",
    "thiruvananthapuram": "Thiruvananthapuram", "kozhikode": "Kozhikode",
    "san francisco": "San Francisco", "sf": "San Francisco", "bay area": "San Francisco",
    "new york": "New York", "nyc": "New York", "seattle": "Seattle",
    "austin": "Austin", "boston": "Boston", "london": "London",
    "berlin": "Berlin", "amsterdam": "Amsterdam", "dublin": "Dublin",
    "singapore": "Singapore", "dubai": "Dubai", "toronto": "Toronto",
    "sydney": "Sydney", "tokyo": "Tokyo", "remote": "Remote",
}

COUNTRY_HINTS: dict[str, str] = {
    "india": "IN", "in": "IN", "bharat": "IN",
    "united states": "US", "usa": "US", "u.s.": "US", "us": "US", "america": "US",
    "united kingdom": "GB", "uk": "GB", "england": "GB", "britain": "GB",
    "germany": "DE", "deutschland": "DE", "netherlands": "NL", "ireland": "IE",
    "singapore": "SG", "united arab emirates": "AE", "uae": "AE", "dubai": "AE",
    "canada": "CA", "australia": "AU", "japan": "JP", "france": "FR",
    "spain": "ES", "portugal": "PT", "poland": "PL", "brazil": "BR",
    "mexico": "MX", "remote worldwide": "WW", "worldwide": "WW", "anywhere": "WW",
}

CITY_COUNTRY: dict[str, str] = {
    "Bengaluru": "IN", "Gurugram": "IN", "Kochi": "IN", "Mumbai": "IN",
    "New Delhi": "IN", "Delhi NCR": "IN", "Noida": "IN", "Hyderabad": "IN",
    "Chennai": "IN", "Pune": "IN", "Kolkata": "IN", "Ahmedabad": "IN",
    "Jaipur": "IN", "Indore": "IN", "Coimbatore": "IN",
    "Thiruvananthapuram": "IN", "Kozhikode": "IN", "Navi Mumbai": "IN",
    "San Francisco": "US", "New York": "US", "Seattle": "US", "Austin": "US",
    "Boston": "US", "London": "GB", "Berlin": "DE", "Amsterdam": "NL",
    "Dublin": "IE", "Singapore": "SG", "Dubai": "AE", "Toronto": "CA",
    "Sydney": "AU", "Tokyo": "JP",
}

TZ_HINTS: dict[str, str] = {
    "IN": "IST (UTC+5:30)", "US": "US hours - expect 6-11h offset from IST",
    "GB": "GMT/BST - expect 4.5-5.5h offset from IST",
    "DE": "CET - expect 3.5-4.5h offset from IST", "NL": "CET - 3.5-4.5h offset",
    "SG": "SGT (UTC+8) - 2.5h ahead of IST", "AE": "GST (UTC+4) - 1.5h behind IST",
}

REMOTE_PATTERNS = [
    (r"fully remote|100% remote|remote[- ]first|work from anywhere|worldwide|global remote", "remote"),
    (r"\bhybrid\b|\d\s*days? (?:a week )?(?:in|at) (?:the )?office", "hybrid"),
    (r"\bon[- ]?site\b|\bin[- ]office\b|\bon[- ]?site only\b", "onsite"),
]
_REGION_RE = re.compile(r"remote\s*[-–(]\s*([A-Za-z ]{2,30})", re.IGNORECASE)


@dataclass
class GeoInfo:
    normalized: str = ""
    cities: list[str] = None  # type: ignore[assignment]
    countries: list[str] = None  # type: ignore[assignment]
    work_mode: str = "unknown"
    remote_regions: list[str] = None  # type: ignore[assignment]
    tz_hint: str = ""

    def __post_init__(self) -> None:
        self.cities = self.cities or []
        self.countries = self.countries or []
        self.remote_regions = self.remote_regions or []

    def to_dict(self) -> dict[str, object]:
        return {
            "normalized": self.normalized, "cities": self.cities,
            "countries": self.countries, "work_mode": self.work_mode,
            "remote_regions": self.remote_regions, "tz_hint": self.tz_hint,
        }


def normalize_location(location: str, description: str = "") -> GeoInfo:
    raw = (location or "").strip()
    lowered = f"{raw} {description[:600] if description else ''}".lower()
    cities: list[str] = []
    for alias, canonical in CITY_ALIASES.items():
        if (re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", raw.lower() or lowered)
                and canonical not in cities and canonical != "Remote"):
            cities.append(canonical)
    work_mode = "unknown"
    for pattern, mode in REMOTE_PATTERNS:
        if re.search(pattern, lowered):
            work_mode = mode
            break
    if work_mode == "unknown" and "remote" in lowered:
        work_mode = "remote"
    countries: list[str] = []
    for token, code in COUNTRY_HINTS.items():
        if (re.search(rf"(?<![a-z]){re.escape(token)}(?![a-z])", lowered)
                and code not in countries):
            countries.append(code)
    for city in cities:
        city_code = CITY_COUNTRY.get(city)
        if city_code and city_code not in countries:
            countries.append(city_code)
    regions = [(m.group(1) or "").strip().title() for m in _REGION_RE.finditer(raw or "")]
    parts = list(cities) or ([raw] if raw else [])
    if work_mode in {"remote", "hybrid"}:
        prefix = "Remote" if work_mode == "remote" else "Hybrid"
        region = regions[0] if regions else (", ".join(parts) if parts else "")
        normalized = f"{prefix} - {region}" if region else prefix
    else:
        normalized = ", ".join(parts) if parts else raw
    tz = TZ_HINTS.get(countries[0], "") if countries else ""
    return GeoInfo(normalized=normalized, cities=cities, countries=countries,
                   work_mode=work_mode, remote_regions=regions, tz_hint=tz)


def location_matches(job_geo: GeoInfo, wanted: list[str], remote_ok: bool = True) -> float:
    """0..1 fit between a job's location and the user's location preferences."""
    if not wanted:
        return 0.7 if job_geo.work_mode != "unknown" else 0.5
    lowered = [w.lower() for w in wanted]
    if any("remote" in w for w in lowered) and job_geo.work_mode == "remote":
        if "india" in " ".join(lowered) and "IN" in job_geo.countries:
            return 1.0
        if any(w.strip() == "remote" for w in lowered):
            return 1.0
        return 0.9
    job_text = f"{job_geo.normalized} {' '.join(job_geo.cities)}".lower()
    for want in lowered:
        for alias, canonical in CITY_ALIASES.items():
            if alias in want and canonical.lower() in job_text:
                return 1.0
        if want and want in job_text:
            return 1.0
        if want in {"in", "india"} and "IN" in job_geo.countries:
            return 1.0
    if job_geo.work_mode == "remote" and remote_ok:
        return 0.75
    return 0.2
