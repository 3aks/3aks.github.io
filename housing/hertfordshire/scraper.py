"""
Hertfordshire student house scraper: 3 to 9 bedroom houses near the University of Hertfordshire for 2027/28.

Sources: Rightmove and OnTheMarket student lets, UniHomes (Hatfield), and the websites of two PAL agents,
Nicholas Humphreys and Raine & Co. Strats has no website of its own; its houses come in through Rightmove.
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
import json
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
base.SOURCE_RANK = ["Nicholas Humphreys", "Raine and Co", "Rightmove", "OnTheMarket", "UniHomes"]  # agents' own pages lead a merged card
base.RENT_ONLY = set()

# PAL accredited agents, from the live pal-online.org.uk/view-all-agents (checked 5 December 2026).
# Matched against the agent name a portal shows, ignoring case and punctuation.
PAL_AGENTS = [
    r"strats", r"nicholas humphreys", r"raine\s*(?:and|&)?\s*co", r"management office",
    r"martin\s*(?:and|&)\s*co", r"wrights", r"mint lettings", r"harrps", r"cs lets",
    r"infinity property", r"west hyde", r"kings estate", r"larkham\s*(?:and|&)\s*pike",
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


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def move_in_date(text):
    """'01/07/2027', '3rd July 2027', 'April 24th 2027', 'SEPT 2027' or 'summer 2027' -> date."""
    found = base.parse_date(text)
    if found or not text:
        return found
    m = re.search(r"(?i)\b([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", text)
    if m and m[1].lower() in MONTHS:
        return base.date(int(m[3]), MONTHS.index(m[1].lower()) + 1, int(m[2]))
    m = re.search(r"(?i)\b(summer|[a-z]{3})[a-z]*\.?\s+(20\d\d)\b", text)
    if m and (m[1].lower() == "summer" or m[1].lower() in MONTHS):
        month = 7 if m[1].lower() == "summer" else MONTHS.index(m[1].lower()) + 1  # summer: the window's start
        return base.date(int(m[2]), month, 1)
    return None


NH = "https://www.nicholashumphreys.com"


def scrape_nicholas_humphreys():
    """Houses to let from Nicholas Humphreys' Hatfield branch page; details come from each house's schema.org data."""
    h = base.get(f"{NH}/estate-agents-and-letting-agents/branch/hatfield/property-to-rent/")
    links = dict.fromkeys(re.findall(rf'href="({NH}/properties-for-letting/(\d+)-bedrooms?-[a-z-]*?(?:house|bungalow)[a-z-]*-al\d+/[\w-]+/)"', h))
    out = []
    for url, beds in links:
        beds = int(beds)
        if beds not in base.BEDROOMS:
            continue
        try:
            detail = base.get(url)
        except Exception as e:  # one broken page shouldn't drop the agent
            print(f"  skipped {url}: {e}", file=sys.stderr)
            continue
        data = next((g for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', detail, re.S)
                     for g in json.loads(block).get("@graph", []) if g.get("@type") == "RealEstateListing"), None)
        if not data:
            continue
        text = f"{data.get('name', '')} {data.get('description', '')}"
        if base.ROOM_ONLY.search(text):
            continue
        pcm = re.search(r"£\s*([\d,]+)\s*PCM", detail, re.I)
        pcm = float(pcm[1].replace(",", "")) if pcm else 0
        street = re.search(r"Let in ([^,]+),", data.get("name", ""))
        street = street[1] if street else "Hatfield"
        a, geo = data.get("address") or {}, data.get("geo") or {}
        bills_text = re.sub(r"(?i)bills\s+excluded|not\s+included", "", detail)
        out.append(base.listing(
            id=f"nh_{url.rstrip('/').rsplit('/', 1)[-1]}", source="Nicholas Humphreys",
            title=f"{beds} bed house, {street}", address=", ".join(x for x in (street, a.get("addressLocality"), a.get("postalCode")) if x),
            area="", bedrooms=beds, bathrooms=data.get("numberOfBathroomsTotal"),
            price_pppw=base.pppw_from_pcm(pcm, beds), price_pcm=pcm, bills=base.says_bills_included(bills_text),
            available=move_in_date(text), url=url, image=None, images=data.get("image") or [],
            lat=geo.get("latitude"), lng=geo.get("longitude"),
        ))
    return out


RAINE = "https://www.raineandco.com"


def scrape_raine():
    """Raine & Co's student lets; the move-in date is only on each house's page."""
    h = base.get(f"{RAINE}/properties/student-let-to-rent").replace('\\"', '"')
    out, seen = [], set()
    for m in re.finditer(r'\{"address[^{}]*?"bedrooms":(\d+).*?"price":(\d+).*?"slug":"([\w-]+)"', h):
        beds, pcm, slug = int(m[1]), float(m[2]), m[3]
        block = m[0]
        if slug in seen or beds not in base.BEDROOMS:
            continue
        seen.add(slug)
        town = re.search(r'"addressTown":"([^"]*)"', block)
        street = re.search(r'"addressStreet":"([^"]*)"', block)
        postcode = re.search(r'"postcode":"([^"]*)"', block)
        lat, lng = re.search(r'"latitude":([-\d.]+)', block), re.search(r'"longitude":([-\d.]+)', block)
        url = f"{RAINE}/property/{slug}"
        try:
            detail = base.get(url).replace('\\"', '"')
        except Exception as e:
            print(f"  skipped {url}: {e}", file=sys.stderr)
            continue
        avail = re.search(r'"availableDate":"([^"]*)"', detail)
        excerpt = re.search(r'"excerpt":"([^"]*)"', block)
        # The description's own "AVAILABLE SEPT 2027" wins over the date field, which agents often leave stale
        text_date = move_in_date(re.search(r"AVAILABLE\s+[A-Z]+\s+20\d\d", detail)[0]) if re.search(r"AVAILABLE\s+[A-Z]+\s+20\d\d", detail) else None
        images = list(dict.fromkeys(re.findall(r"https://raineandco\.estate-track\.co\.uk/wp-content/uploads/[\w/-]+\.(?:jpe?g|png|webp)", detail)))
        street = street[1] if street and street[1] else re.sub(r"-hatfield(?:-\d+)?$", "", slug).replace("-", " ").title()
        out.append(base.listing(
            id=f"raine_{slug}", source="Raine and Co", title=f"{beds} bed house, {street}",
            address=", ".join(x for x in (street, town[1] if town else "Hatfield", postcode[1] if postcode else "") if x),
            area="", bedrooms=beds, bathrooms=None, price_pppw=base.pppw_from_pcm(pcm, beds), price_pcm=pcm,
            bills=base.says_bills_included(excerpt[1] if excerpt else ""),
            available=text_date or move_in_date(avail[1] if avail else None), url=url, image=None, images=images,
            lat=float(lat[1]) if lat else None, lng=float(lng[1]) if lng else None,
        ))
    return out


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
    assert is_pal("Kings Estate Agent") and is_pal("Larkham & Pike")
    assert move_in_date("STUDENT PROPERTY TO LET SUMMER 2027").isoformat() == "2027-07-01"
    assert move_in_date("from  April 24th 2027").isoformat() == "2027-04-24"
    assert move_in_date("AVAILABLE SEPT 2027").isoformat() == "2027-09-01"
    assert move_in_date("01/09/2027").isoformat() == "2027-09-01" and move_in_date("no date") is None
    assert not is_pal("UniHomes") and not is_pal("OpenRent") and not is_pal("Connells")


def main():
    selfcheck()
    sources = [("Rightmove", scrape_rightmove), ("OnTheMarket", scrape_onthemarket),
               ("UniHomes", scrape_unihomes), ("Nicholas Humphreys", scrape_nicholas_humphreys),
               ("Raine and Co", scrape_raine)]
    return base.run([(name, lambda fn=fn: mark_pal(label_areas(fn()))) for name, fn in sources],
                    HERE / "listings.json", HERE / "hertfordshire_student_houses.csv")


if __name__ == "__main__":
    sys.exit(main())
