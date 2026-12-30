"""DOE-GEO-001B - read-only county-level procurement attribution."""
import csv
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
if OUT == ROOT or ROOT in OUT.parents:
    raise RuntimeError("Evidence destination must be outside the repository.")
HEAD = "722c3fc9e70d7fec0aa3af613938f7f24aa9d540"
YEARS = range(2018, 2025)
EXPECTED = {
    2018: ("3346740935.87", "9533815962.71"),
    2019: ("3400360183.88", "10911230325.08"),
    2020: ("3645894732.75", "7010260608.19"),
    2021: ("3534150689.03", "10050731735.41"),
    2022: ("3377587236.03", "6836566081.96"),
    2023: ("3658192779.48", "7056659081.41"),
    2024: ("4015469767.79", "8731715325.97"),
}
CONTROLS = { (y, a): Decimal(v) for y, pair in EXPECTED.items()
             for a, v in zip(("DOE", "DOD"), pair)}
ZERO = Decimal("0")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(OUT / "execution.log", encoding="utf-8"),
                              logging.StreamHandler(sys.stdout)])
LOG = logging.getLogger("DOE-GEO-001B")
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0", PYTHONDONTWRITEBYTECODE="1")

# No repository code is executed. The reviewed etl/common/db.py uses these
# same environment variables and psycopg2. No credentials are exported.
def git(*args, ok=(0,)):
    p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True,
                       env=ENV, timeout=120)
    if p.returncode not in ok:
        raise RuntimeError("git command failed: " + args[0] + " exit=" + str(p.returncode))
    return p.stdout

def write_csv(name, cols, rows):
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)

def dump_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")

def source_checks():
    actual = git("rev-parse", "HEAD").decode().strip()
    status = git("status", "--porcelain", "--untracked-files=no").decode("utf-8", errors="replace")
    dump_json("repository_baseline.json", {"expected_head": HEAD, "observed_head": actual,
              "branch": git("rev-parse", "--abbrev-ref", "HEAD").decode().strip(),
              "tracked_status": status, "python": sys.version,
              "repository": str(ROOT)})
    if actual != HEAD:
        raise RuntimeError("HEAD differs from approved diagnostic baseline; stop and review.")
    if status.strip():
        raise RuntimeError("Tracked working tree changes detected; stop and review. Untracked files are ignored.")
    charts = [
        ("docs/presentations/wcffbp-247d/index.html", "58429fb21245169cb6635d0cadc06cae6dbde062"),
        ("docs/presentations/wcffbp-248d/index.html", "c8943e46c8528921fd1408b3eee0ddefba130d4f"),
    ]
    rows = []
    for path, known_blob in charts:
        raw = git("show", "HEAD:" + path)
        blob = hashlib.sha1(("blob %d\0" % len(raw)).encode() + raw).hexdigest()
        if blob != known_blob:
            raise RuntimeError("Presentation blob differs from reviewed source: " + path)
        match = re.search(r"const DATA=(\[.*?\]),\s*NAMES=(\[.*?\])", raw.decode("utf-8"), re.S)
        if not match:
            raise RuntimeError("Presentation data not found: " + path)
        data = json.loads(match[1], parse_float=Decimal)
        names = json.loads(match[2])
        for y in YEARS:
            row, = [r for r in data if r["year"] == y]
            for a, label in [("DOE", "DOE procurement"), ("DOD", "DoD procurement")]:
                n = Decimal(row["parts"][names.index(label)]) * Decimal(10**9)
                if n != CONTROLS[y, a]:
                    raise RuntimeError("Presentation control mismatch: " + str((y, a)))
                rows.append((path, blob, hashlib.sha256(raw).hexdigest(), y, a, n))
    write_csv("presentation_controls.csv", ["source_path","git_blob_sha1","sha256","fiscal_year","agency","usd"], rows)
    LOG.info("Both committed chart versions reproduce all 14 annual controls exactly.")
    # Narrow committed-code search for original selection/build logic. Includes
    # main lineage clues; results are not a substitute for reading those files.
    pattern = r"3346740935|3\.34674093587|9533815962|9\.53381596271|DOE procurement|DOE_PROCUREMENT|doe_procurement|doe_net|doe_obligations|funding_agency_code.*089|awarding_agency_code.*089"
    matches = git("grep","-n","-I","-m","12","-E","-e",pattern,"HEAD","--","*.py","*.sql","*.md",ok=(0,1))
    lines = matches.decode("utf-8", errors="replace").splitlines()
    (OUT / "committed_lineage_search.txt").write_text(
        f"Matched lines: {len(lines)}; first 500 retained, 1200 characters each.\n" +
        "\n".join(x[:1200] for x in lines[:500])+"\n",encoding="utf-8")
    paths = git("ls-tree","-r","--name-only","HEAD").decode("utf-8",errors="replace").splitlines()
    picks = [p for p in paths if re.search(r"(^|/)(213[iIdD]|237[a-zA-Z0-9]*|247[a-zA-Z0-9]*|248d[a-zA-Z0-9]*|validate_procurement_geography|link_procurement_places)", p)]
    (OUT / "lineage_candidate_paths.txt").write_text("\n".join(picks)+"\n",encoding="utf-8")
    LOG.info("Committed source-lineage search: %d matching lines, %d candidate paths.",len(lines),len(picks))

def bridge_lineage_checks():
    # The earlier 243e1 source CSV is a committed exact-dollar control, not
    # the absent accounting_registry SQL table. Preserve its bytes.
    path = "docs/presentations/wcffbp-244b/data/243e1_first_draft_annual_balance.csv"
    raw = git("show", "HEAD:" + path)
    blob = hashlib.sha1(("blob %d\0" % len(raw)).encode() + raw).hexdigest()
    if blob != "f89550a5ea3f30016d2be34db9ba88b8a1907565":
        raise RuntimeError("Committed 243e1 upstream control blob mismatch.")
    import io
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert sorted(int(r["fiscal_year"]) for r in rows) == list(YEARS)
    for r in rows:
        year = int(r["fiscal_year"])
        for a, field in (("DOE","doe_procurement_obligations_usd"),
                         ("DOD","dod_procurement_obligations_usd")):
            if Decimal(r[field]) != CONTROLS[year,a]:
                raise RuntimeError("243e1 upstream control mismatch: " + str((year,a)))
        if sum(Decimal(r[k]) for k in ("dod_procurement_obligations_usd",
           "doe_procurement_obligations_usd","other_non_va_procurement_obligations_usd")) != Decimal(r["total_non_va_procurement_obligations_usd"]):
            raise RuntimeError("243e1 non-VA bridge arithmetic failed.")
    (OUT / "243e1_committed_upstream_control.csv").write_bytes(raw)
    LOG.info("Committed 243e1 upstream controls: all 14 values exactly match both presentations.")
    # Recover original bridge artifact if still present locally. It was named
    # explicitly by the committed 243e1 builder. Local/untracked is not a
    # substitute for certified Git provenance.
    bridge = ROOT / "243d1_procurement_bridge.txt"
    report = {"committed_csv_path":path, "committed_csv_git_blob":blob,
              "committed_csv_sha256":hashlib.sha256(raw).hexdigest(),
              "local_bridge_present":bridge.is_file()}
    if bridge.is_file():
        data = bridge.read_bytes()
        if len(data) > 2_000_000:
            raise RuntimeError("Unexpected bridge file size; review separately.")
        (OUT / "243d1_local_procurement_bridge.txt").write_bytes(data)
        encoding = "utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig"
        bridge_rows = []
        for line in data.decode(encoding).splitlines():
            cells = [x.strip() for x in line.split("|")]
            if len(cells) == 13 and cells[0].isdigit() and int(cells[0]) in YEARS:
                y = int(cells[0])
                try:
                    dod,doe,other,va,nonva,allnet,diff = map(Decimal,cells[2:9])
                    exc = list(map(int,cells[9:13]))
                    bridge_rows.append((y,cells[1],dod,doe,other,va,nonva,allnet,diff,*exc))
                except (ValueError, ArithmeticError):
                    LOG.warning("Local 243d1 bridge contains an unparsed year row: %s",y)
        write_csv("243d1_local_bridge_controls.csv",
            ["fiscal_year","bridge_field_2","dod_usd","doe_usd","other_non_va_usd","va_usd",
             "non_va_usd","all_procurement_usd","difference_usd","exception_1","exception_2","exception_3","exception_4"],
            bridge_rows)
        report.update({"local_bridge_sha256":hashlib.sha256(data).hexdigest(),
            "local_bridge_tracked":bool(git("ls-files","--","243d1_procurement_bridge.txt").strip()),
            "local_bridge_exact_to_presentation":sorted(x[0] for x in bridge_rows)==list(YEARS)
                and all(x[2]==CONTROLS[x[0],"DOD"] and x[3]==CONTROLS[x[0],"DOE"] for x in bridge_rows)})
        LOG.info("Local 243d1 bridge recovered; exact chart match: %s",report["local_bridge_exact_to_presentation"])
    # Preserve paths of narrowly related existing SQL files; copy SQL only
    # after checking its size. No local SQL file is executed.
    paths = []
    for folder in (ROOT, ROOT/"etl"/"sql", ROOT/"etl"/"scripts"):
        if folder.is_dir():
            for f in sorted(folder.glob("243d*")):
                if f.is_file():
                    rel = str(f.relative_to(ROOT)).replace(os.sep,"/")
                    info={"path":rel,"size":f.stat().st_size,
                          "tracked":bool(git("ls-files","--",rel).strip())}
                    if f.suffix.lower()==".sql" and f.stat().st_size<=200_000:
                        b=f.read_bytes()
                        # Skip credential-shaped source text, rather than exporting it.
                        if not re.search(rb"(?i)(password|passwd|secret|api[_-]?key|token)",b):
                            dest="lineage_" + rel.replace("/","_")
                            (OUT/dest).write_bytes(b)
                            info.update({"preserved_as":dest,"sha256":hashlib.sha256(b).hexdigest()})
                    paths.append(info)
    report["local_243d_paths"]=paths
    dump_json("bridge_lineage.json",report)

# Accepted DOE-GEO-001A-R2 controls, extracted from the verified parent
# evidence archive. Signed adjustments, transaction counts and net USD are
# preserved separately, not just a rounded published chart number.
PARENT_ARCHIVE_SHA256="cab9e423575ac5a5a6dd5df67071cab46fd56e69316448679ac8408e878fba7f"
PARENT_SCRIPT_SHA256="7844adcdbc3e0dfd3beb43644e0565784e42357341397d9b5027699852a73d34"
PARENT_ROWS = [
 (2018,"DOD",58737,"9741757075.40","-207941112.69","9533815962.71"),
 (2018,"DOE",885,"3400728432.26","-53987496.39","3346740935.87"),
 (2019,"DOD",75660,"11308316188.85","-397085863.77","10911230325.08"),
 (2019,"DOE",806,"3496781790.25","-96421606.37","3400360183.88"),
 (2020,"DOD",69080,"7289195495.07","-278934886.88","7010260608.19"),
 (2020,"DOE",765,"3801891618.84","-155996886.09","3645894732.75"),
 (2021,"DOD",64789,"10297768150.94","-247036415.53","10050731735.41"),
 (2021,"DOE",815,"3638028763.59","-103878074.56","3534150689.03"),
 (2022,"DOD",66028,"7064655869.58","-228089787.62","6836566081.96"),
 (2022,"DOE",764,"3384323163.15","-6735927.12","3377587236.03"),
 (2023,"DOD",64032,"7408235668.25","-351576586.84","7056659081.41"),
 (2023,"DOE",720,"3689124567.29","-30931787.81","3658192779.48"),
 (2024,"DOD",73409,"8967298806.41","-235583480.44","8731715325.97"),
 (2024,"DOE",707,"4070735797.98","-55266030.19","4015469767.79"),
]
PARENT = {(y,a):(n,Decimal(p),Decimal(d),Decimal(t)) for y,a,n,p,d,t in PARENT_ROWS}
ALL_PARENT = {
 2018:(74740,Decimal("14334133261.88")),2019:(123212,Decimal("15958654400.53")),
 2020:(110244,Decimal("12753218807.19")),2021:(104818,Decimal("15601001919.04")),
 2022:(107814,Decimal("12073161380.90")),2023:(109731,Decimal("12980535732.75")),
 2024:(120813,Decimal("15355300329.56")),
}
TARGET_CODES={"89":"DOE","97":"DOD"}
AGENCIES=("DOE","DOD")
BENTON="53005"
FRANKLIN="53021"

COUNTIES_SQL = """
SELECT cr.full_fips::text, cr.county_name
FROM reference.county_registry cr
JOIN reference.state_registry sr ON sr.state_id=cr.state_id
WHERE sr.state_fips='53'
ORDER BY cr.full_fips
"""
TX_SQL = """
SELECT t.award_transaction_id,t.federal_action_obligation
FROM procurement.award_transaction t
WHERE t.fiscal_year=%s
"""
# Same verified POP criteria as R2, plus the explicit full county FIPS.
GEO_SQL = """
SELECT t.award_transaction_id,pop.award_transaction_id AS pop_link,
       p.state_fips::text,p.county_fips::text,pop.location_scope::text,
       (p.place_id IS NOT NULL AND p.state_fips='53'
         AND p.county_fips::text ~ '^53[0-9]{3}$'
         AND sr.state_fips=p.state_fips AND cr.full_fips=p.county_fips
         AND cr.state_id=pop.state_id AND pop.county_code=p.county_fips
         AND pop.location_scope='OBSERVED') AS valid_observed_wa_county
FROM procurement.award_transaction t
LEFT JOIN procurement.place_of_performance pop ON pop.award_transaction_id=t.award_transaction_id
LEFT JOIN procurement.place p ON p.place_id=pop.place_id
LEFT JOIN reference.state_registry sr ON sr.state_id=pop.state_id
LEFT JOIN reference.county_registry cr ON cr.county_id=pop.county_id
WHERE t.fiscal_year=%s
"""
# The original repository loader documents these raw source FIPS fields.
# Both source linkage methods are evaluated independently.
RAW_DIRECT_SQL = """
SELECT t.award_transaction_id,r.raw_award_transaction_id,
       r.raw_record->>'funding_agency_code',
       r.raw_record->>'prime_award_transaction_place_of_performance_state_fips_code',
       r.raw_record->>'prime_award_transaction_place_of_performance_county_fips_code',
       r.raw_record->>'primary_place_of_performance_state_code'
FROM procurement.award_transaction t
JOIN procurement.raw_award_transaction r
  ON r.load_batch_id=t.load_batch_id AND r.source_row_number=t.source_row_number
WHERE t.fiscal_year=%s
ORDER BY t.award_transaction_id,r.raw_award_transaction_id
"""
RAW_OBS_SQL = """
SELECT t.award_transaction_id,r.raw_award_transaction_id,
       r.raw_record->>'funding_agency_code',
       r.raw_record->>'prime_award_transaction_place_of_performance_state_fips_code',
       r.raw_record->>'prime_award_transaction_place_of_performance_county_fips_code',
       r.raw_record->>'primary_place_of_performance_state_code'
FROM procurement.award_transaction t
JOIN procurement.award_transaction_observation o ON o.award_transaction_id=t.award_transaction_id
JOIN procurement.raw_award_transaction r ON r.raw_award_transaction_id=o.raw_award_transaction_id
WHERE t.fiscal_year=%s
ORDER BY t.award_transaction_id,r.raw_award_transaction_id
"""
COUNTY_COLS=["fiscal_year","agency","county_fips","county_name","transactions","positive_usd",
             "negative_usd","net_usd","statewide_net_usd","share_of_statewide_net_pct"]
TRI_COLS=["fiscal_year","agency","statewide_transactions","statewide_net_usd",
          "benton_transactions","benton_net_usd","franklin_transactions","franklin_net_usd",
          "combined_transactions","combined_positive_usd","combined_negative_usd","combined_net_usd",
          "other_37_counties_net_usd","combined_share_statewide_net_pct"]
RAW_CHECK_COLS=["fiscal_year","agency","method","raw_geo_status","transactions","positive_usd","negative_usd","net_usd"]
AUDIT_COLS=["fiscal_year","agency","expected_count","actual_count","expected_positive_usd","actual_positive_usd",
            "expected_negative_usd","actual_negative_usd","expected_net_usd","actual_net_usd",
            "same_direct_and_observation_transaction_set","all_observed_wa_county_links","raw_geography_exact_match_count_direct",
            "raw_geography_exact_match_count_observation","raw_geography_nonexact_count_direct","raw_geography_nonexact_count_observation"]
def clean(v):
    return str(v).strip().upper() if v is not None and str(v).strip() else None
def norm_code(v):
    return str(v).strip().lstrip("0") or None if v is not None else None
def rows_iter(cur,size=4096):
    while True:
        b=cur.fetchmany(size)
        if not b:return
        yield from b
def bucket():
    return [0,ZERO,ZERO,ZERO]
def add_amount(b,amount):
    b[0]+=1
    b[1]+=max(amount,ZERO)
    b[2]+=min(amount,ZERO)
    b[3]+=amount
def add_bucket(b,other):
    for i,v in enumerate(other):b[i]+=v
def share(n,d):
    if d==0:raise RuntimeError("Zero statewide net denominator")
    return (Decimal(100)*n/d).quantize(Decimal("0.000001"))
def check_raw_geo(sf,cf,sc,county):
    sf,cf,sc=clean(sf),clean(cf),clean(sc)
    if cf is None:return "MISSING_RAW_COUNTY_FIPS"
    if cf!=county:return "RAW_COUNTY_FIPS_MISMATCH"
    if (sf is not None and sf!="53") or (sc is not None and sc!="WA"):
        return "RAW_STATE_CONFLICT"
    if sf is None and sc is None:return "COUNTY_MATCH_NO_RAW_STATE"
    if sf is None:return "COUNTY_MATCH_STATE_FIPS_MISSING"
    return "MATCH"

def aggregate_counties(cur,year,counties):
    import itertools
    import time
    def query(label,sql):
        LOG.info("FY%d %s: starting",year,label)
        started=time.monotonic()
        cur.execute(sql,(year,))
        LOG.info("FY%d %s: %s rows in %.1fs",year,label,cur.rowcount,time.monotonic()-started)
    tx={}
    query("canonical transactions",TX_SQL)
    for ident,amt in rows_iter(cur):
        if ident in tx or not isinstance(amt,Decimal):
            raise RuntimeError("Duplicate transaction or non-Decimal/null obligation.")
        tx[ident]=amt
    if (len(tx),sum(tx.values(),ZERO))!=ALL_PARENT[year]:
        raise RuntimeError("All-agency annual count or net differs from accepted R2.")
    geo={}
    query("observed county geography",GEO_SQL)
    for ident,link,state,county,scope,valid in rows_iter(cur):
        if ident not in tx:raise RuntimeError("Unknown transaction in county link")
        if ident in geo:geo[ident]=None # duplicate or ambiguous; never allocate
        elif link is not None and valid is True and county in counties:
            geo[ident]=county
        else:geo[ident]=None
    if set(geo)!=set(tx):raise RuntimeError("Geography join lost transactions.")

    selections={}
    rawchecks=defaultdict(bucket)
    for method,sql in (("raw_direct",RAW_DIRECT_SQL),("raw_observation",RAW_OBS_SQL)):
        query(method,sql)
        seen=set(); selected={}
        multi=0;raw_count=0
        for ident,rows in itertools.groupby(rows_iter(cur),key=lambda r:r[0]):
            if ident in seen or ident not in tx:raise RuntimeError("Raw transaction id/order violation")
            seen.add(ident)
            codes=set();rawids=set();source_geo=set();n=0;missing_code=False
            for _,rid,fc,sf,cf,sc in rows:
                n+=1
                rawids.add(rid)
                fc=norm_code(fc)
                if fc is None:missing_code=True
                else:codes.add(fc)
                source_geo.add((sf,cf,sc))
            raw_count+=n;multi+=int(n>1)
            if n!=len(rawids) or (method=="raw_direct" and n!=1):
                raise RuntimeError("Duplicate raw identity or non-unique direct source row.")
            if len(codes)>1:
                raise RuntimeError("Conflicting source funding agency codes.")
            relevant=codes.intersection(TARGET_CODES)
            if not relevant:continue
            if missing_code:raise RuntimeError("Selected transaction has missing raw funding code.")
            code,=relevant
            agency=TARGET_CODES[code]
            county=geo[ident]
            if county is None:raise RuntimeError("Selected transaction lacks a unique observed WA county.")
            selected[ident]=agency
            statuses={check_raw_geo(sf,cf,sc,county) for sf,cf,sc in source_geo}
            status="|".join(sorted(statuses))
            add_amount(rawchecks[year,agency,method,status],tx[ident])
        if set(tx)!=seen:raise RuntimeError("Raw join lost one or more normalized transactions.")
        LOG.info("FY%d %s: %d distinct, %d source rows, %d multi-observation, %d selected",
                 year,method,len(seen),raw_count,multi,len(selected))
        selections[method]=selected
    direct=selections["raw_direct"]
    obs=selections["raw_observation"]
    if direct!=obs:
        only_direct=len(set(direct)-set(obs));only_obs=len(set(obs)-set(direct))
        disagree=sum(direct[i]!=obs[i] for i in set(direct)&set(obs))
        raise RuntimeError("Source selection membership mismatch: direct-only=%d observation-only=%d conflicting agency=%d"
                           %(only_direct,only_obs,disagree))
    bycounty=defaultdict(bucket)
    state=defaultdict(bucket)
    for ident,agency in direct.items():
        county=geo[ident]
        amount=tx[ident]
        add_amount(bycounty[agency,county],amount)
        add_amount(state[agency],amount)
    annual=[];tri=[];audit=[]
    for agency in AGENCIES:
        actual=tuple(state[agency])
        expected=PARENT[year,agency]
        if actual!=expected or actual[3]!=CONTROLS[year,agency]:
            raise RuntimeError("FY%d %s counts, signed components or net differ from accepted R2"%(year,agency))
        check=bucket()
        for county,name in sorted(counties.items()):
            b=bycounty[agency,county]
            add_bucket(check,b)
            annual.append((year,agency,county,name,*b,actual[3],share(b[3],actual[3])))
        if tuple(check)!=actual:raise RuntimeError("County rollup did not reconcile to statewide control.")
        b=bycounty[agency,BENTON];f=bycounty[agency,FRANKLIN]
        combined=bucket();add_bucket(combined,b);add_bucket(combined,f)
        rest=actual[3]-combined[3]
        tri.append((year,agency,actual[0],actual[3],b[0],b[3],f[0],f[3],
                    combined[0],combined[1],combined[2],combined[3],rest,share(combined[3],actual[3])))
        exact={}
        for method in ("raw_direct","raw_observation"):
            rawtotal=bucket()
            for (yy,aa,mm,status),rb in rawchecks.items():
                if yy==year and aa==agency and mm==method:add_bucket(rawtotal,rb)
            if tuple(rawtotal)!=actual:raise RuntimeError("Raw geography diagnostic did not reconcile.")
            exact[method]=rawchecks.get((year,agency,method,"MATCH"),bucket())[0]
        audit.append((year,agency,expected[0],actual[0],expected[1],actual[1],expected[2],actual[2],
                     expected[3],actual[3],True,True,exact["raw_direct"],exact["raw_observation"],
                     actual[0]-exact["raw_direct"],actual[0]-exact["raw_observation"]))
        LOG.info("FY%d %s statewide $%s; Benton + Franklin $%s (%s%%), raw FIPS exact %d/%d direct, %d/%d observation",
                 year,agency,actual[3],combined[3],share(combined[3],actual[3]),
                 exact["raw_direct"],actual[0],exact["raw_observation"],actual[0])
    return annual,tri,[(y,a,m,s,*b) for (y,a,m,s),b in sorted(rawchecks.items())],audit

def summarize(annual,counties):
    totals=defaultdict(bucket)
    for y,a,county,name,n,p,d,t,_,_ in annual:
        add_bucket(totals[a,county],(n,p,d,t))
    out=[];tri=[]
    for a in AGENCIES:
        total=bucket();p=bucket()
        for county in counties:add_bucket(total,totals[a,county])
        expected=bucket()
        for y in YEARS:add_bucket(expected,PARENT[y,a])
        if total!=expected:raise RuntimeError("Seven-year county reconciliation failed")
        for county,name in sorted(counties.items()):
            b=totals[a,county]
            out.append((a,county,name,*b,total[3],share(b[3],total[3])))
        b=totals[a,BENTON];f=totals[a,FRANKLIN]
        add_bucket(p,b);add_bucket(p,f)
        tri.append((a,total[0],total[3],b[0],b[3],f[0],f[3],p[0],p[1],p[2],p[3],
                   total[3]-p[3],share(p[3],total[3]),
                   (p[3]/Decimal(7)).quantize(Decimal("0.01"))))
    return out,tri

def main():
    source_checks()
    bridge_lineage_checks()
    dump_json("parent_R2_evidence.json",{"archive_name":"DOE-GEO-001A-R2_20261229_225503_737_32420.zip",
        "sha256":PARENT_ARCHIVE_SHA256,"parent_script_sha256":PARENT_SCRIPT_SHA256,
        "parent_files_verified":35,
        "note":"Parent evidence independently reviewed before authoring this read-only follow-up."})
    write_csv("parent_R2_financial_controls.csv",["fiscal_year","agency","transactions","positive_usd","negative_usd","net_usd"],PARENT_ROWS)
    import psycopg2
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=ROOT/".env",override=False)
    db=os.getenv("DB_NAME");host=os.getenv("DB_HOST","localhost")
    if db!="wcffbp" or host not in ("localhost","127.0.0.1","::1"):
        raise RuntimeError("Expected local wcffbp connection settings; no connection attempted.")
    try:
        conn=psycopg2.connect(dbname=db,user=os.getenv("DB_USER"),password=os.getenv("DB_PASSWORD"),
            host=host,port=os.getenv("DB_PORT","5432"),connect_timeout=15,
            options="-c default_transaction_read_only=on")
    except psycopg2.Error as e:
        raise RuntimeError("Local database connection failed ("+type(e).__name__+"); check .env and PostgreSQL service.") from None
    try:
        conn.set_session(readonly=True,isolation_level="REPEATABLE READ",autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(),current_setting('transaction_read_only'),current_setting('transaction_isolation'),current_setting('server_version')")
            info=cur.fetchone()
            dump_json("database_session.json",dict(zip(("database","read_only","isolation","server_version"),info)))
            if info[0]!="wcffbp" or info[1]!="on" or info[2]!="repeatable read":
                raise RuntimeError("Read-only session guard failed.")
            cur.execute("SET LOCAL statement_timeout = '120s'")
            cur.execute("SET LOCAL lock_timeout = '10s'")
            for name,sql in (("county_registry",COUNTIES_SQL),("transactions_by_year",TX_SQL),
                ("observed_county_geography_by_year",GEO_SQL),("raw_direct_by_year",RAW_DIRECT_SQL),
                ("raw_observation_by_year",RAW_OBS_SQL)):
                (OUT/(name+".sql")).write_text(sql.strip()+";\n",encoding="utf-8")
            cur.execute(COUNTIES_SQL)
            records=cur.fetchall();counties=dict(records)
            if len(records)!=39 or len(counties)!=39 or any(not re.fullmatch("53[0-9]{3}",k) or not v for k,v in counties.items()):
                raise RuntimeError("WA county registry not exactly 39 unique, valid county records.")
            if not counties.get(BENTON,"").lower().startswith("benton") or not counties.get(FRANKLIN,"").lower().startswith("franklin"):
                raise RuntimeError("Benton and Franklin county identities failed verification.")
            write_csv("wa_county_registry.csv",["county_fips","county_name"],records)
            annual=[];tri=[];checks=[];audit=[]
            for y in YEARS:
                ca,tr,rc,au=aggregate_counties(cur,y,counties)
                annual.extend(ca);tri.extend(tr);checks.extend(rc);audit.extend(au)
                write_csv("county_obligations_FY%d.csv"%y,COUNTY_COLS,ca)
                write_csv("tri_cities_annual_partial.csv",TRI_COLS,tri)
                write_csv("raw_geography_crosscheck_partial.csv",RAW_CHECK_COLS,checks)
                write_csv("annual_reconciliation_partial.csv",AUDIT_COLS,audit)
            if len(annual)!=7*2*39 or len(tri)!=14 or len(audit)!=14:
                raise RuntimeError("Incomplete final report coverage")
            seven,tri7=summarize(annual,counties)
            write_csv("county_obligations_2018_2024.csv",COUNTY_COLS,annual)
            write_csv("tri_cities_annual.csv",TRI_COLS,tri)
            write_csv("county_seven_year_totals.csv",COUNTY_COLS[1:],seven)
            write_csv("tri_cities_seven_year_summary.csv",TRI_COLS[1:]+["average_annual_combined_net_usd"],tri7)
            write_csv("raw_geography_crosscheck.csv",RAW_CHECK_COLS,checks)
            write_csv("annual_reconciliation.csv",AUDIT_COLS,audit)
            raw_issues=sum(r[14]+r[15] for r in audit)
            status="COMPLETE_RAW_GEOGRAPHY_REVIEW_REQUIRED" if raw_issues else "PASS_EXACT_COUNTY_RECONCILIATION"
            dump_json("diagnostic_status.json",{"status":status,
                "annual_reconciliations":14,"county_year_agency_records":len(annual),
                "raw_geography_nonexact_method_transaction_pairs":raw_issues,
                "qualification":"Reported net obligation attribution by OBSERVED primary place of performance; not cash outlays or locally retained income. Population denominators are a separate task."})
            LOG.info("DOE-GEO-001B status: %s",status)
            for a,_,state,_,b,_,f,_,_,_,combined,other,pct,avg in tri7:
                LOG.info("%s seven-year WA $%s | Benton $%s | Franklin $%s | combined $%s (%s%%) | annual average $%s",
                         a,state,b,f,combined,pct,avg)
    finally:
        try:
            conn.rollback()
            LOG.info("Database transaction rolled back.")
        finally:conn.close()
    return 0

def finish(exit_code):
    LOG.info("Diagnostic exit code: %d. No database or repository writes authorized/performed.",exit_code)
    logging.shutdown()
    # Hash only closed evidence files. Manifest excludes itself and archive.
    evidence=sorted(p for p in OUT.iterdir() if p.is_file() and p.name!="sha256_manifest.csv")
    rows=[]
    for p in evidence:
        b=p.read_bytes()
        rows.append((p.name,len(b),hashlib.sha256(b).hexdigest()))
    write_csv("sha256_manifest.csv",["file","bytes","sha256"],rows)
    archive=OUT.with_suffix(".zip")
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.iterdir()):
            if p.is_file(): z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None: raise RuntimeError("Archive CRC verification failed.")
        for name,size,digest in rows:
            b=z.read(name)
            if len(b)!=size or hashlib.sha256(b).hexdigest()!=digest:
                raise RuntimeError("Archived bytes failed verification: "+name)
        if z.read("sha256_manifest.csv")!=(OUT/"sha256_manifest.csv").read_bytes():
            raise RuntimeError("Archived manifest mismatch")
    print("Evidence ZIP:",archive,flush=True)
    print("ZIP SHA256:",hashlib.sha256(archive.read_bytes()).hexdigest(),flush=True)

if __name__=="__main__":
    code=1
    try:
        code=main()
    except Exception as e:
        # Avoid full connection traces and credential/configuration dumps.
        LOG.error("%s: %s",type(e).__name__,str(e))
        dump_json("diagnostic_status.json",{"status":"STOPPED","error_type":type(e).__name__,"message":str(e)})
    finish(code)
    sys.exit(code)
