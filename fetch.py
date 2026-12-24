import json, os, re, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

UA = os.environ.get("SEC_USER_AGENT") or sys.exit("Set the SEC_USER_AGENT secret: your name and email")
FORMS = {"8-K": "Completed acquisition or disposal", "DEFM14A": "Merger vote (pending)",
         "PREM14A": "Merger proxy, preliminary", "SC TO-T": "Tender offer",
         "SC 14D9": "Tender offer response", "S-4": "Possible merger (check filing)",
         "425": "Deal communication"}
NS = "{http://www.w3.org/2005/Atom}"

def get(url):
    time.sleep(0.2)  # stay well under SEC's limit
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=30).read()

def sector(sic):
    n = int(sic or 0)
    if (6000 <= n < 6500 or 6700 <= n < 6800) and n not in (6770, 6798):
        return "FIG"
    if 1000 <= n < 1300 or 1400 <= n < 1500 or 3300 <= n < 3400:
        return "Metals & Mining"
    return "Other"

def parse(xml, form):
    for e in ET.fromstring(xml).findall(NS + "entry"):
        m = re.match(r"(.+?) - (.+) \((\d{10})\) \((.+)\)", e.findtext(NS + "title", ""))
        if not m:
            continue
        kind, name, cik, role = m.groups()
        if form == "8-K" and "Item 2.01" not in e.findtext(NS + "summary", ""):
            continue
        link = e.find(NS + "link").get("href")
        yield {"id": cik + link, "company": name, "cik": cik, "role": role, "form": kind,
               "status": FORMS[form], "date": e.findtext(NS + "updated", ""), "link": link}

def main():
    try:
        with open("data.json") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {"deals": []}
    deals = {d["id"]: d for d in old["deals"]}
    sics, errors = {d["cik"]: d["sic"] for d in deals.values() if d.get("sic")}, []
    for form in FORMS:
        query = urllib.parse.urlencode({"action": "getcurrent", "type": form, "count": 100, "output": "atom"})
        try:
            found = list(parse(get("https://www.sec.gov/cgi-bin/browse-edgar?" + query), form))
        except Exception as ex:
            errors.append(f"{form}: {ex}")
            continue
        for d in found:
            if d["id"] in deals:
                continue
            if d["cik"] not in sics:
                try:
                    info = json.loads(get(f"https://data.sec.gov/submissions/CIK{d['cik']}.json"))
                    sics[d["cik"]] = info.get("sic", "")
                except Exception as ex:
                    errors.append(f"{d['company']}: {ex}")
            d["sic"] = sics.get(d["cik"], "")
            d["sector"] = sector(d["sic"]) if d["cik"] in sics else "Unknown"
            deals[d["id"]] = d
    newest = sorted(deals.values(), key=lambda d: d["date"], reverse=True)[:600]
    with open("data.json", "w") as f:
        json.dump({"checked": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "errors": errors[:10], "deals": newest}, f)
    print(len(newest), "items;", len(errors), "errors", errors[:3])
    if len([e for e in errors if e.split(":")[0] in FORMS]) == len(FORMS):
        sys.exit("All SEC feeds failed")

if __name__ == "__main__":
    main()
