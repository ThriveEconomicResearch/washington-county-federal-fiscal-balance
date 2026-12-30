"""DOE-GEO-001A-R2 - read-only statewide procurement reconciliation."""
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
LOG = logging.getLogger("DOE-GEO-001A-R2")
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

# Each query is SELECT only; transaction is repeatable-read + read-only.
CONTROL_SQL = """
SELECT t.fiscal_year, t.load_batch_id,
       count(*) AS transaction_count,
       count(DISTINCT t.award_transaction_id) AS distinct_transactions,
       count(*) FILTER (WHERE federal_action_obligation IS NULL) AS null_obligations,
       coalesce(sum(federal_action_obligation) FILTER (WHERE federal_action_obligation > 0),0) AS positive_usd,
       coalesce(sum(federal_action_obligation) FILTER (WHERE federal_action_obligation < 0),0) AS negative_usd,
       coalesce(sum(federal_action_obligation),0) AS net_usd
FROM procurement.award_transaction t
WHERE t.fiscal_year BETWEEN 2018 AND 2024
GROUP BY t.fiscal_year,t.load_batch_id
ORDER BY 1,2
"""
SCHEMA_SQL = """
SELECT table_schema,table_name,ordinal_position,column_name,data_type
FROM information_schema.columns
WHERE (table_schema='procurement' AND table_name IN
 ('award_transaction','award','agency','raw_award_transaction','award_transaction_observation',
 'place_of_performance','place','load_batch'))
 OR (table_schema='reference' AND table_name IN ('state_registry','county_registry'))
 OR (table_schema='accounting_registry' AND table_name='canonical_annual_ledger')
ORDER BY 1,2,3
"""
BATCH_SOURCE_SQL = """
SELECT lb.load_batch_id,lb.source_file,lb.load_status
FROM procurement.load_batch lb
WHERE EXISTS (SELECT 1 FROM procurement.award_transaction t
 WHERE t.load_batch_id=lb.load_batch_id AND t.fiscal_year BETWEEN 2018 AND 2024)
ORDER BY lb.load_batch_id
"""
REGISTRY_SQL = """
SELECT fiscal_year, family_id, candidate_observed_amount_usd, authorized_amount_usd,
 ledger_status,measure_basis,source_reference
FROM accounting_registry.canonical_annual_ledger
WHERE family_id='USASPENDING_PROCUREMENT' AND fiscal_year BETWEEN 2018 AND 2024
ORDER BY fiscal_year
"""
COVERAGE_SQL = """
WITH t AS MATERIALIZED (
 SELECT award_transaction_id AS id,fiscal_year,load_batch_id,source_row_number,
  federal_action_obligation AS amount
 FROM procurement.award_transaction WHERE fiscal_year BETWEEN 2018 AND 2024
),
obs AS (
 SELECT t.id,count(*) AS link_rows,count(DISTINCT r.raw_award_transaction_id) AS distinct_raw
 FROM t JOIN procurement.award_transaction_observation o ON o.award_transaction_id=t.id
 JOIN procurement.raw_award_transaction r ON r.raw_award_transaction_id=o.raw_award_transaction_id
 GROUP BY t.id
),
direct AS (
 SELECT t.id,count(*) AS link_rows FROM t JOIN procurement.raw_award_transaction r
 ON r.load_batch_id=t.load_batch_id AND r.source_row_number=t.source_row_number
 GROUP BY t.id
)
SELECT fiscal_year,t.load_batch_id,count(*) AS transactions,
 count(*) FILTER (WHERE obs.id IS NULL) AS missing_observation,
 coalesce(sum(amount) FILTER (WHERE obs.id IS NULL),0) AS missing_observation_net_usd,
 coalesce(sum(abs(amount)) FILTER (WHERE obs.id IS NULL),0) AS missing_observation_abs_usd,
 count(*) FILTER (WHERE obs.link_rows>1) AS multiple_observations,
 count(*) FILTER (WHERE obs.link_rows>obs.distinct_raw) AS repeated_raw_links,
 count(*) FILTER (WHERE direct.id IS NULL) AS missing_direct,
 coalesce(sum(amount) FILTER (WHERE direct.id IS NULL),0) AS missing_direct_net_usd,
 coalesce(sum(abs(amount)) FILTER (WHERE direct.id IS NULL),0) AS missing_direct_abs_usd,
 count(*) FILTER (WHERE direct.link_rows>1) AS multiple_direct
FROM t LEFT JOIN obs ON obs.id=t.id LEFT JOIN direct ON direct.id=t.id
GROUP BY fiscal_year,t.load_batch_id ORDER BY 1,2
"""

def run_query(cur, name, sql):
    LOG.info("Running %s",name)
    (OUT / (name+".sql")).write_text(sql.strip()+";\n", encoding="utf-8")
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    write_csv(name+".csv", cols, rows)
    LOG.info("%s: %d result rows",name,len(rows))
    return [dict(zip(cols,r)) for r in rows]

# Split reconciliation: perform four narrow indexed joins per year rather
# than the large multi-CTE join from R1. Financial aggregation is done in
# Python using Decimal, with transaction cardinality checks on every input.
TX_YEAR_SQL = """
SELECT t.award_transaction_id,t.federal_action_obligation,
       fa.agency_code,aa.agency_code
FROM procurement.award_transaction t
LEFT JOIN procurement.award aw ON aw.award_id=t.award_id
LEFT JOIN procurement.agency fa ON fa.agency_id=aw.funding_agency_id
LEFT JOIN procurement.agency aa ON aa.agency_id=aw.awarding_agency_id
WHERE t.fiscal_year=%s
"""
RAW_DIRECT_YEAR_SQL = """
SELECT t.award_transaction_id,r.raw_award_transaction_id,
       r.raw_record->>'funding_agency_code',r.raw_record->>'awarding_agency_code'
FROM procurement.award_transaction t
JOIN procurement.raw_award_transaction r
  ON r.load_batch_id=t.load_batch_id AND r.source_row_number=t.source_row_number
WHERE t.fiscal_year=%s
ORDER BY t.award_transaction_id,r.raw_award_transaction_id
"""
RAW_OBS_YEAR_SQL = """
SELECT t.award_transaction_id,r.raw_award_transaction_id,
       r.raw_record->>'funding_agency_code',r.raw_record->>'awarding_agency_code'
FROM procurement.award_transaction t
JOIN procurement.award_transaction_observation o ON o.award_transaction_id=t.award_transaction_id
JOIN procurement.raw_award_transaction r ON r.raw_award_transaction_id=o.raw_award_transaction_id
WHERE t.fiscal_year=%s
ORDER BY t.award_transaction_id,r.raw_award_transaction_id
"""
GEO_YEAR_SQL = """
SELECT t.award_transaction_id,pop.award_transaction_id AS pop_link,
       p.state_fips::text,pop.location_scope::text,
       (p.place_id IS NOT NULL AND p.state_fips='53'
         AND p.county_fips::text ~ '^53[0-9]{3}$'
         AND sr.state_fips=p.state_fips AND cr.full_fips=p.county_fips
         AND cr.state_id=pop.state_id AND pop.county_code=p.county_fips
         AND pop.location_scope IN ('OBSERVED','DERIVED_FROM_FIPS','DERIVED_FROM_ZIP')) AS valid_wa_county
FROM procurement.award_transaction t
LEFT JOIN procurement.place_of_performance pop ON pop.award_transaction_id=t.award_transaction_id
LEFT JOIN procurement.place p ON p.place_id=pop.place_id
LEFT JOIN reference.state_registry sr ON sr.state_id=pop.state_id
LEFT JOIN reference.county_registry cr ON cr.county_id=pop.county_id
WHERE t.fiscal_year=%s
"""
RESULT_COLS = ["fiscal_year","method","agency","role","geo_class","location_scope",
    "transactions","distinct_transactions","null_amounts","multiple_source_rows",
    "conflicting_agency_codes","missing_role_codes","cross_doe_dod_role",
    "positive_usd","negative_usd","net_usd"]
SPLIT_AUDIT_COLS = ["fiscal_year","dataset","input_rows","distinct_transactions",
    "missing_transactions","multiple_rows_transactions","conflicting_agency_transactions",
    "repeated_raw_links","signed_net_usd","absolute_usd"]

def normalize_code(code):
    return (str(code).strip().lstrip("0") or None) if code is not None else None

def rows_iter(cur, size=4096):
    while True:
        b=cur.fetchmany(size)
        if not b: return
        yield from b

def aggregate_year(cur, year, expected_count, expected_net):
    import itertools
    import time
    audit=[]
    tx={}
    geo={}
    summary=defaultdict(lambda: [0,0,0,0,0,0,0,ZERO,ZERO,ZERO])
    def query(label,sql):
        LOG.info("FY%d %s: query starting",year,label)
        start=time.monotonic()
        cur.execute(sql,(year,))
        LOG.info("FY%d %s: %s result rows (%.1fs)",year,label,cur.rowcount,time.monotonic()-start)
    def add(method,ident,fs,aas,n_rows,missing,conflicts):
        amount=tx[ident][0]
        gc,scope=geo[ident]
        fd,ad,fb,ab="89" in fs,"89" in aas,"97" in fs,"97" in aas
        cross=(fd or ad) and (fb or ab)
        for agency,role,selected in [
            ("DOE","funding",fd),("DOE","awarding",ad),("DOE","either",fd or ad),
            ("DOD","funding",fb),("DOD","awarding",ab),("DOD","either",fb or ab)]:
            if not selected: continue
            k=(year,method,agency,role,gc,scope)
            v=summary[k]
            v[0]+=1
            v[1]+=1 # proven once per method / agency / role / tx
            v[2]+=int(amount is None)
            v[3]+=int(n_rows>1)
            v[4]+=int(conflicts)
            v[5]+=int(missing)
            v[6]+=int(cross)
            if amount is not None:
                v[7]+=max(amount,ZERO)
                v[8]+=min(amount,ZERO)
                v[9]+=amount

    query("canonical_transactions",TX_YEAR_SQL)
    for ident,amt,fc,ac in rows_iter(cur):
        if ident in tx: raise RuntimeError("Duplicate canonical transaction: "+str(ident))
        if amt is None or not isinstance(amt,Decimal):
            raise RuntimeError("Non-Decimal or null normalized obligation.")
        tx[ident]=(amt,normalize_code(fc),normalize_code(ac))
    net=sum((r[0] for r in tx.values()),ZERO)
    abssum=sum((abs(r[0]) for r in tx.values()),ZERO)
    if len(tx)!=expected_count or net!=expected_net:
        raise RuntimeError("FY%d split transaction count/net differs from annual controls"%year)
    audit.append((year,"canonical_transactions",len(tx),len(tx),0,0,0,0,net,abssum))

    query("geography",GEO_YEAR_SQL)
    # A left join returns a row even without POP. Retain multiplicity,
    # not the monetary amounts; a duplicate POP cannot inflate dollars.
    gcount=defaultdict(int)
    for ident,link,state,scope,valid in rows_iter(cur):
        if ident not in tx: raise RuntimeError("Unknown geography transaction id")
        gcount[ident]+=1
        if gcount[ident]>1:
            geo[ident]=("MULTIPLE_POP_LINKS","[NOT_SINGLE]")
            continue
        if link is None:
            geo[ident]=("NO_POP_LINK","[NOT_SINGLE]")
        elif valid is True:
            geo[ident]=("WA_VERIFIED_COUNTY_LINK",scope or "[NULL]")
        elif state=="53":
            geo[ident]=("WA_COUNTY_UNRESOLVED_OR_CONFLICT",scope or "[NULL]")
        elif state is not None:
            geo[ident]=("NON_WA_CANONICAL_STATE",scope or "[NULL]")
        else:
            geo[ident]=("UNRESOLVED_STATE_OR_PLACE",scope or "[NULL]")
    if set(geo)!=set(tx): raise RuntimeError("Missing geography classification")
    audit.append((year,"geography",sum(gcount.values()),len(geo),0,
                 sum(v>1 for v in gcount.values()),0,0,net,abssum))
    del gcount
    for ident,(_,f,a) in tx.items():
        fs={f} if f is not None else set()
        aas={a} if a is not None else set()
        add("canonical_award",ident,fs,aas,1,f is None or a is None,False)

    for method,sql in [("raw_direct",RAW_DIRECT_YEAR_SQL),("raw_observation",RAW_OBS_YEAR_SQL)]:
        query(method,sql)
        seen=set()
        n_input=n_multi=n_conflict=n_repeated=0
        method_net=method_abs=ZERO
        for ident,group in itertools.groupby(rows_iter(cur),key=lambda r:r[0]):
            if ident not in tx or ident in seen:
                raise RuntimeError("Raw-source join order or identity violation")
            seen.add(ident)
            fset,aset,rawids=set(),set(),set()
            count=0
            missing=False
            for _,rid,fc,ac in group:
                count+=1
                rawids.add(rid)
                f=normalize_code(fc); a=normalize_code(ac)
                if f is None or a is None: missing=True
                if f is not None:fset.add(f)
                if a is not None:aset.add(a)
            conflict=len(fset)>1 or len(aset)>1
            n_input+=count
            n_multi+=int(count>1)
            n_conflict+=int(conflict)
            n_repeated+=count-len(rawids)
            method_net+=tx[ident][0]
            method_abs+=abs(tx[ident][0])
            add(method,ident,fset,aset,count,missing,conflict)
        audit.append((year,method,n_input,len(seen),len(tx)-len(seen),n_multi,
                      n_conflict,n_repeated,method_net,method_abs))
        if set(tx)!=seen or method_net!=net:
            raise RuntimeError("FY%d %s coverage or money differs from annual transaction control"%(year,method))
        if method=="raw_direct" and n_multi:
            raise RuntimeError("Raw direct links unexpectedly non-unique")
        if n_repeated:
            raise RuntimeError("Repeated raw identity within a single transaction")
    output=[dict(zip(RESULT_COLS,(*k,*v))) for k,v in sorted(summary.items())]
    for r in output:
        if r["transactions"]!=r["distinct_transactions"] or r["net_usd"]!=r["positive_usd"]+r["negative_usd"]:
            raise RuntimeError("Post-aggregation financial/cardinality check failed")
    LOG.info("FY%d split diagnostics complete; %d transactions and %d result strata",year,len(tx),len(output))
    return output,audit

def split_diagnostics(cur,batch):
    for label,sql in [("canonical_transactions_year",TX_YEAR_SQL),
      ("geography_year",GEO_YEAR_SQL),("raw_direct_year",RAW_DIRECT_YEAR_SQL),("raw_observation_year",RAW_OBS_YEAR_SQL)]:
        (OUT/(label+".sql")).write_text(sql.strip()+";\n-- %s is the fiscal year parameter.\n",encoding="utf-8")
    rows=[];audit=[]
    byyear=defaultdict(lambda:[0,ZERO])
    for r in batch:
        byyear[r["fiscal_year"]][0]+=r["transaction_count"]
        byyear[r["fiscal_year"]][1]+=r["net_usd"]
    for y in YEARS:
        annual,checks=aggregate_year(cur,y,*byyear[y])
        rows.extend(annual);audit.extend(checks)
        write_csv("agency_geography_diagnostics_FY%d.csv"%y,RESULT_COLS,
                  ([r[k] for k in RESULT_COLS] for r in annual))
        write_csv("split_query_audit.csv",SPLIT_AUDIT_COLS,audit)
    write_csv("agency_geography_diagnostics.csv",RESULT_COLS,
              ([r[k] for k in RESULT_COLS] for r in rows))
    return rows

METHODS = ("raw_observation", "raw_direct", "canonical_award")
ROLES = ("funding","awarding","either")
SCOPES = ("all_loaded", "canonical_wa_state", "verified_wa_county")
def reconcile(rows):
    totals = defaultdict(lambda: [ZERO, ZERO, ZERO, 0, 0, 0, 0, 0])
    for r in rows:
        assert r["net_usd"] == r["positive_usd"] + r["negative_usd"], "Signed amount invariant"
        assert r["transactions"] == r["distinct_transactions"], "Duplicate candidate transaction"
        eligible = ["all_loaded"]
        if r["geo_class"] in ("WA_VERIFIED_COUNTY_LINK","WA_COUNTY_UNRESOLVED_OR_CONFLICT"):
            eligible.append("canonical_wa_state")
        if r["geo_class"]=="WA_VERIFIED_COUNTY_LINK":
            eligible.append("verified_wa_county")
        for scope in eligible:
            k=(r["method"],r["agency"],r["role"],scope,r["fiscal_year"])
            v=totals[k]
            vals=[r["net_usd"],r["positive_usd"],r["negative_usd"],r["transactions"],
                  r["null_amounts"],r["conflicting_agency_codes"],r["multiple_source_rows"],r["cross_doe_dod_role"]]
            for i,n in enumerate(vals): v[i]+=n
    output=[]
    groups=[]
    for method in METHODS:
        for agency in ("DOE","DOD"):
            for role in ROLES:
                for scope in SCOPES:
                    matches=0
                    for year in YEARS:
                        v=totals[method,agency,role,scope,year]
                        delta=v[0]-CONTROLS[year,agency]
                        match=(delta==ZERO and v[3]>0 and v[4]==0)
                        matches+=int(match)
                        output.append((method,agency,role,scope,year,CONTROLS[year,agency],
                                       *v,delta,"EXACT" if match else "NO_MATCH"))
                    groups.append((method,agency,role,scope,matches,len(YEARS),
                                   "ALL_7_EXACT" if matches==len(YEARS) else "NOT_ALL_EXACT"))
    write_csv("annual_candidate_reconciliation.csv",
      ["method","agency","role","scope","fiscal_year","published_usd","candidate_net_usd",
       "positive_usd","negative_usd","transactions","null_amounts","conflicting_agency_codes",
       "multiple_source_rows","cross_doe_dod_role","delta_usd","match"],output)
    write_csv("candidate_match_summary.csv",
      ["method","agency","role","scope","exact_years","required_years","status"],groups)
    exact=[g for g in groups if g[4]==len(YEARS)]
    for g in exact:
        LOG.info("ALL 7 EXACT: %s %s %s %s",*g[:4])
    return {"status":"COMPLETE_DIAGNOSTIC_REVIEW_REQUIRED",
            "all_seven_exact_candidates":[list(g[:4]) for g in exact],
            "doe_exact_candidate_found":any(g[1]=="DOE" for g in exact),
            "note":"Exact match alone does not establish source lineage or geographic validity; no county share certified."}

def main():
    source_checks()
    bridge_lineage_checks()
    import psycopg2
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=ROOT / ".env", override=False)
    db=os.getenv("DB_NAME")
    host=os.getenv("DB_HOST","localhost")
    if db != "wcffbp" or host not in ("localhost","127.0.0.1","::1"):
        raise RuntimeError("Connection settings do not specify local wcffbp; no connection attempted.")
    LOG.info("Opening local wcffbp connection with default_transaction_read_only=on")
    try:
        conn=psycopg2.connect(dbname=db,user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
                             host=host,port=os.getenv("DB_PORT","5432"),connect_timeout=15,
                             options="-c default_transaction_read_only=on")
    except psycopg2.Error as e:
        raise RuntimeError("Local database connection failed ("+type(e).__name__+"); check .env and PostgreSQL service.") from None
    try:
        conn.set_session(readonly=True, isolation_level="REPEATABLE READ", autocommit=False)
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(),current_setting('transaction_read_only'),current_setting('transaction_isolation'),current_setting('server_version')")
            info=cur.fetchone()
            dump_json("database_session.json",dict(zip(("database","read_only","isolation","server_version"),info)))
            if info[0]!="wcffbp" or info[1]!="on" or info[2]!="repeatable read":
                raise RuntimeError("Read-only session guard failed.")
            cur.execute("SET LOCAL statement_timeout = '600s'")
            cur.execute("SET LOCAL lock_timeout = '10s'")
            LOG.info("Confirmed read-only repeatable-read transaction.")
            run_query(cur,"schema_inventory",SCHEMA_SQL)
            batch=run_query(cur,"annual_batch_controls",CONTROL_SQL)
            if not batch or any(r["transaction_count"]!=r["distinct_transactions"] or r["null_obligations"] for r in batch):
                raise RuntimeError("Transaction uniqueness or non-null financial control failed.")
            if {r["fiscal_year"] for r in batch}!=set(YEARS):
                raise RuntimeError("One or more fiscal years missing from procurement transaction table.")
            run_query(cur,"batch_sources",BATCH_SOURCE_SQL)
            cur.execute("SELECT to_regclass('accounting_registry.canonical_annual_ledger') IS NOT NULL")
            registry_exists = cur.fetchone()[0]
            dump_json("registry_availability.json", {"sql_relation_exists":registry_exists,
                "required_for_this_diagnostic":False,
                "control_source":"committed 243e1 annual CSV and presentation source; no registry migration"})
            if registry_exists:
                run_query(cur,"registry_controls",REGISTRY_SQL)
            else:
                LOG.info("Registry table absent as observed in 001A; not required. Continuing without it.")
            run_query(cur,"raw_observation_coverage",COVERAGE_SQL)
            cur.execute("SET LOCAL statement_timeout = '120s'")
            rows=split_diagnostics(cur,batch)
            result=reconcile(rows)
            dump_json("diagnostic_status.json",result)
            LOG.info("DOE all-seven-year exact candidate found: %s",result["doe_exact_candidate_found"])
    finally:
        try:
            conn.rollback()
            LOG.info("Database transaction rolled back.")
        finally:
            conn.close()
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
