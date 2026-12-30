"""Read-only verification of the published DOE-GEO-001B aggregate evidence."""
from pathlib import Path
from collections import defaultdict
from decimal import Decimal as D
import csv
import hashlib

ROOT = Path(__file__).resolve().parent
def read(path):
    with (ROOT/path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def require(ok, message):
    if not ok:
        raise ValueError(message)
def vals(r):
    return (int(r["transactions"]), D(r["positive_usd"]), D(r["negative_usd"]), D(r["net_usd"]))
def sums(rows):
    return tuple(sum(x) for x in zip(*(vals(r) for r in rows)))
def key(r):
    return (int(r["fiscal_year"]), r["agency"])

manifest=read("original_payload_manifest.csv")
for r in manifest:
    b=(ROOT/r["path"]).read_bytes()
    require(len(b)==int(r["bytes"]) and hashlib.sha256(b).hexdigest()==r["sha256"],r["path"])
print(f"PASS: {len(manifest)} original payloads match manifest")
rows=read("county/county_obligations_2018_2024.csv")
registry={r["county_fips"]:r["county_name"] for r in read("county/wa_county_registry.csv")}
require(len(registry)==39,"County registry")
expected={(y,a,c) for y in range(2018,2025) for a in ("DOE","DOD") for c in registry}
require(len(rows)==546 and {(*key(r),r["county_fips"]) for r in rows}==expected,"County coverage")
group=defaultdict(list); county=defaultdict(list)
for r in rows:
    n,p,m,t=vals(r)
    require(n>=0 and p>=0 and m<=0 and p+m==t,"Invalid signed totals")
    require(registry[r["county_fips"]]==r["county_name"],"County name")
    group[key(r)].append(r);county[r["agency"],r["county_fips"]].append(r)
print("PASS: 546 unique county-year-agency rows with signed totals")
recon={key(r):r for r in read("county/annual_reconciliation.csv")}
parent={key(r):r for r in read("county/parent_R2_financial_controls.csv")}
raw=read("county/raw_geography_crosscheck.csv")
controls=read("county/presentation_controls.csv")
upstream={int(r["fiscal_year"]):r for r in read("county/243e1_committed_upstream_control.csv")}
metro={key(r):r for r in read("county/tri_cities_annual.csv")}
for k,g in group.items():
    n,p,m,t=sums(g);r=recon[k]
    require(vals(parent[k])==(n,p,m,t),"Parent control")
    for prefix in ("expected","actual"):
        require((int(r[prefix+"_count"]),*(D(r[prefix+"_"+c+"_usd"]) for c in ("positive","negative","net")))==(n,p,m,t),"Annual reconciliation")
    require(r["same_direct_and_observation_transaction_set"]=="True" and r["all_observed_wa_county_links"]=="True","Transaction set / county link")
    for method in ("direct","observation"):
        require(int(r["raw_geography_exact_match_count_"+method])==n and int(r["raw_geography_nonexact_count_"+method])==0,"Geography counts")
        x=[x for x in raw if key(x)==k and x["method"]=="raw_"+method]
        require(len(x)==1 and x[0]["raw_geo_status"]=="MATCH" and vals(x[0])==(n,p,m,t),"Source crosscheck")
    require(len([x for x in controls if key(x)==k and D(x["usd"])==t])==2,"Presentation controls")
    require(D(upstream[k[0]][k[1].lower()+"_procurement_obligations_usd"])==t,"Upstream control")
    require(all(D(x["statewide_net_usd"])==t for x in g),"Statewide total field")
    b,f=([x for x in g if x["county_fips"]==c][0] for c in ("53005","53021"))
    mt=metro[k]; mn,mp,mm,ms=sums([b,f])
    require((int(mt["statewide_transactions"]),D(mt["statewide_net_usd"]))==(n,t),"Metro statewide")
    for x,prefix in ((b,"benton"),(f,"franklin")):
        require((int(mt[prefix+"_transactions"]),D(mt[prefix+"_net_usd"]))==(int(x["transactions"]),D(x["net_usd"])),"Metro county")
    require((int(mt["combined_transactions"]),D(mt["combined_positive_usd"]),D(mt["combined_negative_usd"]),D(mt["combined_net_usd"]))==(mn,mp,mm,ms),"Metro totals")
    require(D(mt["other_37_counties_net_usd"])==t-ms,"Other counties")
print("PASS: 14 annual reconciliations; 28 raw method controls; upstream and presentation totals")
seven=read("county/county_seven_year_totals.csv")
require(len(seven)==78 and {(r["agency"],r["county_fips"]) for r in seven}==set(county),"Seven-year coverage")
for r in seven:
    require(vals(r)==sums(county[r["agency"],r["county_fips"]]),"Seven-year county")
summary={r["agency"]:r for r in read("county/tri_cities_seven_year_summary.csv")}
for a in ("DOE","DOD"):
    n,p,m,t=sums([r for r in rows if r["agency"]==a])
    b=sums(county[a,"53005"]);f=sums(county[a,"53021"])
    combined=tuple(x+y for x,y in zip(b,f));r=summary[a]
    require((int(r["statewide_transactions"]),D(r["statewide_net_usd"]))==(n,t),"Seven-year state")
    require((int(r["combined_transactions"]),D(r["combined_positive_usd"]),D(r["combined_negative_usd"]),D(r["combined_net_usd"]))==combined,"Seven-year metro")
    require(D(r["combined_share_statewide_net_pct"])==(combined[3]*100/t).quantize(D(".000001")),"Metro percentage")
    require(D(r["average_annual_combined_net_usd"])==(combined[3]/7).quantize(D(".01")),"Metro annual average")
    print(f"{a}: statewide {n:,} actions, ${t:,.2f}; combined {combined[0]:,} actions, ${combined[3]:,.2f}, {r['combined_share_statewide_net_pct']}%")
batch=read("statewide/annual_batch_controls.csv")
require(sum(int(r["distinct_transactions"]) for r in batch)==751372,"Loaded WA transactions")
require(sum(int(x["statewide_transactions"]) for x in summary.values())==477197,"Selected transactions")
pop=read("population_and_per_capita.csv")
require(len(pop)==7 and {int(r["fiscal_year"]) for r in pop}==set(range(2018,2025)),"Population years")
for r in pop:
    n=int(r["benton_april1_population"])+int(r["franklin_april1_population"])
    t=D(metro[int(r["fiscal_year"]),"DOE"]["combined_net_usd"])
    require(int(r["combined_april1_population"])==n and D(r["combined_doe_net_obligations_usd"])==t and D(r["net_obligations_per_resident_usd"])==(t/n).quantize(D(".01")),"Population arithmetic")
n=sum(int(r["combined_april1_population"]) for r in pop)
require(n==2149085,"Resident-years")
print(f"PASS: {n:,} resident-years, DOE ${D(summary['DOE']['combined_net_usd'])/n:,.2f}/resident-year")
print("PASS: public evidence arithmetic and original payload integrity (not an independent database rerun)")
