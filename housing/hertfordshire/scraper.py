"""
Hertfordshire student house scraper: 3 to 9 bedroom houses near the University of Hertfordshire for 2027/28.

Sources: Rightmove and OnTheMarket student lets, and UniHomes (Hatfield).
Rightmove and OnTheMarket carry the local letting agents' own listings with the agent's name.
Agents registered with PAL (Partnership Accreditation for Landlords, run by the University and
Welwyn Hatfield Borough Council) get "pal": true, so the page can badge them. The University only
recommends PAL-registered agents. Check the live list at https://www.pal-online.org.uk/view-all-agents/
and update PAL_AGENTS when it changes.
Everything else (dedupe, walking routes, CSV) comes from the Cardiff scraper in ../scraper.py.
Walk times are to the Forum, College Lane campus.

    pip install -r ../requirements.txt
    python scraper.py
"""

import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
# Load ../scraper.py by path: both files are called scraper.py, so a plain import would find this one
_spec = importlib.util.spec_from_file_location("housing_base", HERE.parent / "scraper.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

# Load the Warwick scraper too, for its postcode-area lookup
_spec = importlib.util.spec_from_file_location("housing_warwick", HERE.parent / "warwick" / "scraper.py")
warwick = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(warwick)
warwick.base = base  # share one base module with it

base.UNI = (51.7518, -0.2412)  # the Forum, College Lane campus
base.CSL_PLACEHOLDER = (0.0, 0.0)  # Cardiff-only quirk: nothing here sits on it
base.SOURCE_RANK = ["Rightmove", "OnTheMarket", "UniHomes"]  # agent-named listings lead a merged card
base.RENT_ONLY = set()

# PAL accredited agents, from pal-online.org.uk/view-all-agents (checked December 2026).
# Matched against the agent name a portal shows, ignoring case and punctuation.
PAL_AGENTS = [
    r"strats", r"nicholas humphreys", r"raine\s*(?:and|&)?\s*co", r"management office",
    r"martin\s*(?:and|&)\s*co", r"wrights", r"mint lettings", r"harrps", r"cs lets",
    r"infinity property", r"west hyde",
]
PAL = re.compile(r"(?i)\b(?:" + "|".join(PAL_AGENTS) + r")")


def is_pal(source):
    return bool(PAL.search(source or ""))


# Many portal addresses stop at "Street, Hatfield, AL10": name the area from the postcode district instead
DISTRICTS = {"AL10": "Hatfield", "AL9": "Old Hatfield & Brookmans Park", "AL7": "Welwyn Garden City",
             "AL8": "Welwyn Garden City", "AL1": "St Albans", "AL3": "St Albans", "AL4": "St Albans"}
warwick.DISTRICTS = DISTRICTS
warwick.VAGUE = {"", "hatfield", "hertfordshire", "herts"}


def label_areas(listings):
    vague = [p for p in listings if p["area"].strip().lower() in warwick.VAGUE]
    for p in vague:
        district = re.search(r"\b(AL\d{1,2})(?:\s+\d[A-Z]{2})?\s*$", p["address"].upper())
        p["area"] = DISTRICTS.get(district[1], "") if district else ""
    unnamed = [p for p in vague if not p["area"] and p["lat"] is not None]
    for p, outcode in zip(unnamed, warwick.outcodes_near([(p["lat"], p["lng"]) for p in unnamed])):
        p["area"] = DISTRICTS.get(outcode, "")
    for p in vague:  # no coordinates either: the town at least
        p["area"] = p["area"] or p["address"].split(",")[-1].strip().title()
    return listings


def mark_pal(listings):
    for p in listings:
        p["pal"] = is_pal(p["source"])
        if p["pal"] and "PAL" not in p["notes"]:
            # In the notes too, so searching "PAL" on the page finds these houses
            p["notes"] = (p["notes"] + " PAL accredited agent.").strip()
    return listings


def scrape_rightmove():
    return base.scrape_rightmove(606, 1.0)  # Hatfield, Hertfordshire: the town and the campus edge


def scrape_onthemarket():
    return base.scrape_onthemarket("hatfield", 1)


def scrape_unihomes():
    return base.scrape_unihomes("hertfordshire/hatfield")


def selfcheck():
    assert base.walk_minutes(base.estimate_metres(*base.UNI)) == 1
    station = base.estimate_metres(51.7638, -0.2154)  # Hatfield station: ~2.1 km straight
    assert 2000 <= station <= 3200, station
    assert label_areas([dict(area="", address="Bishops Rise, Hatfield, AL10")])[0]["area"] == "Hatfield"
    assert label_areas([dict(area="Roe Green", address="Bramble Road, Roe Green, AL10 9RZ")])[0]["area"] == "Roe Green"
    assert is_pal("Strats Estates & Lettings") and is_pal("Raine and Co") and is_pal("Raine & Co")
    assert is_pal("Martin & Co Welwyn Hatfield") and is_pal("Nicholas Humphreys")
    assert not is_pal("UniHomes") and not is_pal("OpenRent") and not is_pal("Connells")


def main():
    selfcheck()
    sources = [("Rightmove", scrape_rightmove), ("OnTheMarket", scrape_onthemarket),
               ("UniHomes", scrape_unihomes)]
    return base.run([(name, lambda fn=fn: mark_pal(label_areas(fn()))) for name, fn in sources],
                    HERE / "listings.json", HERE / "hertfordshire_student_houses.csv")


if __name__ == "__main__":
    sys.exit(main())
