"""Read annual figures only when a filing identifies the periods, units and profit line."""

import re
from decimal import Decimal

VALUE = r"(?:\([\d,]+(?:\.\d+)?\)|-?[\d,]+(?:\.\d+)?)"
UNIT = r"(?:in\s+(?:₹\s*|Rs\.?\s*)?|₹\s+)(millions?|lakhs?|crores?)\b"
ANNUAL = r"(?:(?:March\s*31,?|31/03/|Fiscal(?:\s+year)?)\s*(20\d\d))"


def annual_financials(pages, url):
    for index, page in enumerate(pages, start=1):
        lines = [" ".join(line.split()) for line in page.splitlines() if line.strip()]
        lines = re.sub(
            r"(Profit/\(Loss\) for the)\n(year/period)",
            r"\1 \2",
            "\n".join(lines),
            flags=re.I,
        ).splitlines()
        text = " ".join(lines)
        revenue = re.search(
            r"\bRevenue from Operations(?:\s*\(\d+\))?(?:\s*₹\s*millions?)?\s+(?=\d)",
            text,
            re.I,
        )
        if not revenue:
            continue
        header = text[: revenue.start()]
        units = re.findall(UNIT, header[-2500:] + revenue[0], re.I)
        years = re.findall(ANNUAL, header[-1150:], re.I)
        grouped = re.search(
            r"March 31,\s*(20\d\d)\s+(20\d\d)\s+(20\d\d)\b", header[-1150:], re.I
        )
        if grouped:
            years = list(grouped.groups())
        years = [int(y) for y in years[-3:]]
        if (
            len(years) != 3
            or years != list(range(years[0], years[0] - 3, -1))
            or not units
            or not re.search(r"Fiscal|year ended|year[s]?\s+period", header, re.I)
        ):
            continue
        divisor = {"million": 10, "lakh": 100, "crore": 1}[
            units[-1].lower().rstrip("s")
        ]

        # Capture a whole numeric row on one printed line. Never guess split columns.
        def numbers(label):
            for line in lines:
                match = re.fullmatch(
                    r"(?:[IVX]+\.?|\d+\.?)?\s*(?:"
                    + label
                    + r")(?:\s*\(\d+\))?(?:\s*\(C-D\))?(?:\s*₹\s*millions?)?\s+((?:"
                    + VALUE
                    + r"[*#]?\s+){2,5}"
                    + VALUE
                    + r"[*#]?)",
                    line,
                    re.I,
                )
                if match:
                    return [
                        round(
                            float(
                                Decimal(
                                    v.replace(",", "")
                                    .replace("(", "-")
                                    .replace(")", "")
                                )
                                / divisor
                            ),
                            5,
                        )
                        for v in re.findall(VALUE, match[1])
                    ]
            return []

        rev = numbers(r"Revenue from Operations")
        profit = numbers(
            r"(?:Net |Restated )?Profit(?:\s*/\s*\(?loss\)?)?\s*(?:after tax(?:es)?|for the (?:period|year)(?:\s*/\s*(?:period|year))?)"
        )
        if len(rev) != len(profit) or not rev:
            continue
        return {
            "financials": [
                ["Period", *(f"31 Mar {y}" for y in years)],
                ["Revenue", *rev[-3:]],
                ["Profit After Tax", *profit[-3:]],
            ],
            "financialSource": url + "#page=" + str(index),
            "financialPage": index,
            "mixedBasis": bool(
                re.search("standalone", header, re.I)
                and re.search("consolidated", header, re.I)
            ),
        }
    return {}
