"""ERD (Mermaid erDiagram) and data dictionary (Markdown) from the PostgreSQL catalog and COMMENT ON (m16_4 plan
section 3), so chapter 3 of the thesis can take them as they are.

Run from the repo root:  python -m src.db.docs <out_dir>
"""
import sys
from pathlib import Path

from sqlalchemy import text

from src.db.connection import engine as make_engine
from src.db.load import MODEL_TABLES, TABLES

ORDER = TABLES + MODEL_TABLES + ["schema_migrations"]
SHORT = {"text": "text", "double precision": "float8", "timestamp with time zone": "timestamptz", "smallint": "int2",
         "integer": "int4", "bigint": "int8", "boolean": "bool", "numeric": "numeric"}
KIND = {"p": "PRIMARY KEY", "f": "FOREIGN KEY", "u": "UNIQUE", "c": "CHECK"}


def catalog(eng) -> dict:
    q = {"rel": """SELECT c.oid, c.relname, c.relkind, obj_description(c.oid, 'pg_class') AS comment
                   FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v', 'm')""",
         "col": """SELECT a.attrelid AS oid, a.attnum, a.attname, format_type(a.atttypid, a.atttypmod) AS type,
                          a.attnotnull, col_description(a.attrelid, a.attnum) AS comment
                   FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
                   JOIN pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attrelid, a.attnum""",
         "con": """SELECT conrelid AS oid, conname, contype, pg_get_constraintdef(oid) AS def, conkey,
                          confrelid::regclass::text AS ref
                   FROM pg_constraint WHERE connamespace = 'public'::regnamespace ORDER BY conrelid, contype, conname""",
         "idx": "SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY indexname"}
    with eng.connect() as conn:
        r = {k: [dict(x._mapping) for x in conn.execute(text(v))] for k, v in q.items()}
        rel = {x["relname"]: x for x in r["rel"]}
        for name, x in rel.items():
            x["columns"] = [c for c in r["col"] if c["oid"] == x["oid"]]
            x["constraints"] = [c for c in r["con"] if c["oid"] == x["oid"]]
            x["indexes"] = [i for i in r["idx"] if i["tablename"] == name]
            x["rows"] = conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar_one() if x["relkind"] == "r" else None
            x["view_def"] = (conn.execute(text("SELECT pg_get_viewdef(CAST(:o AS oid), true)"), {"o": x["oid"]}).scalar_one()
                             if x["relkind"] in ("v", "m") else None)  # m: materialized view (m16_4 A1)
    tables = [n for n in ORDER if n in rel] + sorted(n for n, x in rel.items() if x["relkind"] == "r" and n not in ORDER)
    views = sorted(n for n, x in rel.items() if x["relkind"] in ("v", "m"))
    return {"rel": rel, "tables": tables, "views": views}


def keys(t) -> dict:
    """{column: [PK, FK, UK]} of one table."""
    names = {c["attnum"]: c["attname"] for c in t["columns"]}
    out = {}
    for c in t["constraints"]:
        tag = {"p": "PK", "f": "FK", "u": "UK"}.get(c["contype"])
        for k in (c["conkey"] or []) if tag else []:
            out.setdefault(names[k], [])
            if tag not in out[names[k]]:
                out[names[k]].append(tag)
    return out


def erd(cat) -> str:
    lines = ["erDiagram"]
    for n in cat["tables"]:
        t = cat["rel"][n]
        ks = keys(t)
        lines.append(f"    {n} {{")
        for c in t["columns"]:
            k = ",".join(ks.get(c["attname"], []))
            cm = (c["comment"] or "").replace('"', "'")
            lines.append(f'        {SHORT.get(c["type"], c["type"].replace(" ", "_"))} {c["attname"]}'
                         f'{" " + k if k else ""} "{cm}"')
        lines.append("    }")
    for n in cat["tables"]:
        t = cat["rel"][n]
        names = {c["attnum"]: c for c in t["columns"]}
        for c in t["constraints"]:
            if c["contype"] != "f":
                continue
            cols = [names[k] for k in c["conkey"]]
            left = "|o" if any(not x["attnotnull"] for x in cols) else "||"
            lines.append(f'    {c["ref"]} {left}--o{{ {n} : "{", ".join(x["attname"] for x in cols)}"')
    return "\n".join(lines) + "\n"


def dictionary(cat) -> str:
    out = ["# m16_4: từ điển dữ liệu CSDL PostgreSQL", "",
           "Sinh bởi `src/db/docs.py` từ catalog PostgreSQL và `COMMENT ON` của `db/migrations/`. CSDL là bản nạp có "
           "kiểm của gói m16_1 (parquet có SHA256 vẫn là nguồn gốc); không có bộ báo, mức hay ngưỡng nào được tính "
           "trong CSDL. Mọi thời điểm là `timestamptz` UTC; giá trị thiếu là `NULL`. Prototype thử nghiệm, không "
           "tuyên bố vận hành.", ""]
    for n in cat["tables"]:
        t = cat["rel"][n]
        ks = keys(t)
        out += [f"## Bảng `{n}`", "", f"{t['comment'] or ''} Số dòng: {t['rows']:,}.".replace(f"{t['rows']:,}", f"{t['rows']:,}".replace(",", " ")), "",
                "| Cột | Kiểu | NULL | Khóa | Mô tả |", "| --- | --- | --- | --- | --- |"]
        for c in t["columns"]:
            out.append(f"| `{c['attname']}` | {c['type']} | {'không' if c['attnotnull'] else 'có'} | "
                       f"{', '.join(ks.get(c['attname'], []))} | {(c['comment'] or '').replace('|', '/')} |")
        out += ["", "Ràng buộc:", ""]
        out += [f"- `{c['conname']}` ({KIND.get(c['contype'], c['contype'])}): `{c['def']}`" for c in t["constraints"]]
        out += ["", "Chỉ mục:", ""] + [f"- `{i['indexname']}`: `{i['indexdef']}`" for i in t["indexes"]] + [""]
    for n in cat["views"]:
        v = cat["rel"][n]
        kind = "Materialized view" if v["relkind"] == "m" else "View"
        out += [f"## {kind} `{n}`", "", v["comment"] or "", "", "| Cột | Kiểu |", "| --- | --- |"]
        out += [f"| `{c['attname']}` | {c['type']} |" for c in v["columns"]]
        if v["indexes"]:
            out += ["", "Chỉ mục:", ""] + [f"- `{i['indexname']}`: `{i['indexdef']}`" for i in v["indexes"]]
        out += ["", "Định nghĩa:", "", "```sql", v["view_def"].strip(), "```", ""]
    return "\n".join(out)


def write(out_dir, eng=None, prefix="m16_4_") -> dict:
    cat = catalog(eng or make_engine())
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"erd": out_dir / f"{prefix}erd.mmd", "dictionary": out_dir / f"{prefix}data_dictionary.md"}
    paths["erd"].write_text(erd(cat), encoding="utf-8", newline="\n")
    paths["dictionary"].write_text(dictionary(cat), encoding="utf-8", newline="\n")
    return paths


if __name__ == "__main__":
    print(write(sys.argv[1] if len(sys.argv) > 1 else "."))
