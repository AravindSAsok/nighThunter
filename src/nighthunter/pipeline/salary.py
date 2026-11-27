"""Salary parsing across INR LPA/CTC, USD/EUR/GBP/AED/SGD and hourly/monthly units."""

from __future__ import annotations

import re
from dataclasses import dataclass

CURRENCY_SYMBOLS = {
    "₹": "INR", "rs": "INR", "inr": "INR", "$": "USD", "usd": "USD", "€": "EUR",
    "eur": "EUR", "£": "GBP", "gbp": "GBP", "aed": "AED", "sgd": "SGD", "s$": "SGD",
}
PERIODS = {
    "year": ["per year", "a year", "/year", "annually", "annual", "p.a", "pa", "yr"],
    "month": ["per month", "a month", "/month", "monthly", "pm"],
    "hour": ["per hour", "/hour", "hourly", "/hr", "hr"],
    "day": ["per day", "/day", "daily"],
}

_SALARY_HINT = re.compile(
    r"(salary|compensation|ctc|lpa|per annum|per year|/yr|per month|/month|hourly|"
    r"₹|\$|€|£|usd|inr|eur|gbp|aed|sgd)",
    re.IGNORECASE,
)
_NUM = r"\d[\d,]*(?:\.\d+)?"


@dataclass
class SalaryRange:
    min: float | None = None
    max: float | None = None
    currency: str = ""
    period: str = ""
    is_estimated: bool = False
    raw: str = ""

    @property
    def annual_min(self) -> float | None:
        return self._annual(self.min)

    @property
    def annual_max(self) -> float | None:
        return self._annual(self.max)

    def _annual(self, value: float | None) -> float | None:
        if value is None:
            return None
        if self.period == "month":
            return value * 12
        if self.period == "hour":
            return value * 2080
        if self.period == "day":
            return value * 240
        return value

    def display(self) -> str:
        if self.min is None and self.max is None:
            return ""
        unit = {"year": "yr", "month": "mo", "hour": "hr", "day": "day"}.get(self.period, "")
        if self.currency == "INR" and self.period == "year":
            low = f"{self.min / 100000:.1f}" if self.min else "?"
            high = f"{self.max / 100000:.1f}" if self.max else "?"
            return f"INR {low}-{high} LPA"
        low = f"{self.min:,.0f}" if self.min is not None else "?"
        high = f"{self.max:,.0f}" if self.max is not None else "?"
        return f"{self.currency or ''} {low}-{high}/{unit}".strip()

    def to_dict(self) -> dict[str, object]:
        return {
            "min": self.min, "max": self.max, "currency": self.currency,
            "period": self.period, "is_estimated": self.is_estimated,
            "annual_min": self.annual_min, "annual_max": self.annual_max,
            "display": self.display(),
        }


def _detect_currency(text: str) -> str:
    lowered = text.lower()
    for token, currency in CURRENCY_SYMBOLS.items():
        if token in lowered:
            return currency
    return ""


def _detect_period(text: str, currency: str) -> str:
    lowered = text.lower()
    for period, tokens in PERIODS.items():
        for token in tokens:
            if re.search(rf"(?<![a-z]){re.escape(token)}(?![a-z])", lowered):
                return period
    if "lpa" in lowered or "ctc" in lowered:
        return "year"
    return "year" if currency else ""


def _to_absolute(value: float, text: str) -> float:
    lowered = text.lower()
    if "crore" in lowered or re.search(r"\d\s*cr\b", lowered):
        return value * 10_000_000
    if "lakh" in lowered or "lpa" in lowered:
        return value * 100_000
    if re.search(rf"{_NUM}\s*k\b", lowered) and value < 1000:
        return value * 1000
    return value


def _convert(value: float, snippet: str, lpa_mode: bool) -> float:
    if lpa_mode:
        return value * 100_000 if value < 1000 else value
    return _to_absolute(value, snippet)


def parse_salary(text: str) -> SalaryRange:
    if not text or not _SALARY_HINT.search(text):
        return SalaryRange(raw=text or "")
    snippet = text[:400]
    lowered = snippet.lower()
    currency = _detect_currency(snippet)
    period = _detect_period(snippet, currency)
    lpa_mode = "lpa" in lowered or "ctc" in lowered
    if lpa_mode and currency in {"", "INR"}:
        currency, period = "INR", "year"

    range_match = re.search(rf"({_NUM})\s*(?:-|\u2013|\u2014|to)\s*({_NUM})", snippet)
    raw_values: list[str] = []
    if range_match:
        raw_values = [range_match.group(1), range_match.group(2)]
    else:
        anchor = re.search(
            r"(?:salary|compensation|pay|ctc|package)[^0-9]{0,30}(\d[\d,]*(?:\.\d+)?)",
            lowered,
        )
        if anchor:
            raw_values.append(anchor.group(1))
        raw_values.extend(re.findall(_NUM, snippet))
    values: list[float] = []
    for raw in raw_values:
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            continue
        if value <= 0:
            continue
        if lpa_mode and value >= 1000:
            continue
        if not lpa_mode and value > 1_000_000_000:
            continue
        values.append(_convert(value, snippet, lpa_mode))
        if len(values) >= 2:
            break
    if not values:
        return SalaryRange(currency=currency, period=period, raw=snippet)
    low, high = min(values), max(values)
    estimated = "estimat" in lowered
    return SalaryRange(
        min=low, max=high, currency=currency, period=period or "year",
        is_estimated=estimated, raw=snippet.strip(),
    )


def inr_to_lpa(value: float) -> float:
    return round(value / 100_000, 2)
