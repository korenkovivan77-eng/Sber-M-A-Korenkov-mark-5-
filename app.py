"""
Сбер M&A — Система оценки инвестиционной привлекательности компаний
Автор: студент РТУ МИРЭА Коренков И.В.
"""
import os
import json
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)

# ── ПУТЬ К БД ────────────────────────────────────────────────────────────────
# Render.com и Railway дают запись только в /tmp.
# Локально — храним рядом с app.py в файле companies.db.
_here = os.path.dirname(os.path.abspath(__file__))
_local_db = os.path.join(_here, "companies.db")

def _get_db_path():
    # Если локальная директория доступна для записи — используем её.
    # Иначе (продакшн-контейнер) — /tmp.
    if os.access(_here, os.W_OK):
        return _local_db
    return "/tmp/companies.db"

# ── ВЕСА БЛОКОВ ───────────────────────────────────────────────────────────────
WEIGHTS = {"financial": 0.35, "market": 0.25, "strategic": 0.25, "risk": 0.15}

# ── БАЗА ДАННЫХ ───────────────────────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(_get_db_path())
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL,
                industry    TEXT DEFAULT '',
                revenue_bln REAL DEFAULT 0,
                employees   INTEGER DEFAULT 0,
                founded     INTEGER DEFAULT 2020,
                description TEXT DEFAULT '',
                is_demo     INTEGER DEFAULT 0,
                financial   TEXT NOT NULL DEFAULT '{}',
                market      TEXT NOT NULL DEFAULT '{}',
                strategic   TEXT NOT NULL DEFAULT '{}',
                risk        TEXT NOT NULL DEFAULT '{}',
                created_at  TEXT DEFAULT (datetime('now'))
            )
        """)
        # Добавляем демо-компании, если их ещё нет
        count = db.execute(
            "SELECT COUNT(*) FROM companies WHERE is_demo=1"
        ).fetchone()[0]
        if count == 0:
            _seed(db)

def _seed(db):
    demos = [
        (
            "ФинТех Про", "Финансовые технологии", 12.4, 850, 2016,
            "Платёжная B2B-платформа для МСБ с API-first подходом. 4 млн транзакций в сутки.",
            {"revenue_growth": 42, "ebitda_margin": 28, "debt_ebitda": 1.2, "roe": 31, "fcf_positive": True},
            {"market_share": 8, "market_growth": 35, "competitive_position": 2, "tam_billion": 280},
            {"digital_core": True, "data_assets": True, "ecosystem_fit": True,
             "regulatory_clean": True, "management_quality": True, "brand_value": False},
            {"regulatory_risk": False, "key_person_risk": True, "litigation_risk": False,
             "tech_obsolescence_risk": False, "customer_concentration_risk": False,
             "currency_risk": False, "esg_risk": False},
        ),
        (
            "МедТех Сервис", "Медицинские технологии", 5.7, 420, 2018,
            "AI-диагностика и телемедицина. Партнёрства с 200+ клиниками по России.",
            {"revenue_growth": 58, "ebitda_margin": 18, "debt_ebitda": 2.1, "roe": 22, "fcf_positive": True},
            {"market_share": 12, "market_growth": 45, "competitive_position": 1, "tam_billion": 150},
            {"digital_core": True, "data_assets": True, "ecosystem_fit": True,
             "regulatory_clean": True, "management_quality": True, "brand_value": True},
            {"regulatory_risk": True, "key_person_risk": False, "litigation_risk": False,
             "tech_obsolescence_risk": False, "customer_concentration_risk": True,
             "currency_risk": False, "esg_risk": False},
        ),
        (
            "РитейлДата", "Розничная торговля / Данные", 34.2, 2100, 2012,
            "Сеть супермаркетов с программой лояльности (12 млн участников) и аналитической платформой.",
            {"revenue_growth": 8, "ebitda_margin": 12, "debt_ebitda": 3.5, "roe": 14, "fcf_positive": True},
            {"market_share": 5, "market_growth": 10, "competitive_position": 3, "tam_billion": 800},
            {"digital_core": False, "data_assets": True, "ecosystem_fit": True,
             "regulatory_clean": True, "management_quality": True, "brand_value": True},
            {"regulatory_risk": False, "key_person_risk": False, "litigation_risk": True,
             "tech_obsolescence_risk": True, "customer_concentration_risk": False,
             "currency_risk": False, "esg_risk": True},
        ),
    ]
    for d in demos:
        db.execute(
            """INSERT INTO companies
               (name, industry, revenue_bln, employees, founded, description,
                is_demo, financial, market, strategic, risk)
               VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)""",
            (d[0], d[1], d[2], d[3], d[4], d[5],
             json.dumps(d[6]), json.dumps(d[7]), json.dumps(d[8]), json.dumps(d[9]))
        )

def row_to_dict(row):
    d = dict(row)
    for key in ("financial", "market", "strategic", "risk"):
        if isinstance(d.get(key), str):
            d[key] = json.loads(d[key])
    return d

# ── СКОРИНГ ───────────────────────────────────────────────────────────────────
def score_financial(d):
    s = 0
    g = float(d.get("revenue_growth", 0) or 0)
    s += 20 if g >= 30 else 15 if g >= 15 else 10 if g >= 5 else 5 if g >= 0 else 0
    m = float(d.get("ebitda_margin", 0) or 0)
    s += 20 if m >= 30 else 15 if m >= 20 else 10 if m >= 10 else 5 if m >= 0 else 0
    de = float(d.get("debt_ebitda", 99) or 99)
    s += 20 if de <= 1 else 15 if de <= 2 else 10 if de <= 3 else 5 if de <= 5 else 0
    roe = float(d.get("roe", 0) or 0)
    s += 20 if roe >= 25 else 15 if roe >= 15 else 10 if roe >= 8 else 5 if roe >= 0 else 0
    if d.get("fcf_positive", False):
        s += 20
    return min(s, 100)

def score_market(d):
    s = 0
    ms = float(d.get("market_share", 0) or 0)
    s += 25 if ms >= 30 else 20 if ms >= 15 else 12 if ms >= 5 else 6 if ms >= 1 else 0
    mg = float(d.get("market_growth", 0) or 0)
    s += 25 if mg >= 20 else 18 if mg >= 10 else 12 if mg >= 5 else 5 if mg >= 0 else 0
    cp = int(d.get("competitive_position", 5) or 5)
    s += max(0, 25 - (cp - 1) * 6)
    tam = float(d.get("tam_billion", 0) or 0)
    s += 25 if tam >= 500 else 18 if tam >= 100 else 12 if tam >= 50 else 6 if tam >= 10 else 0
    return min(s, 100)

def score_strategic(d):
    pts = {"digital_core": 20, "data_assets": 20, "ecosystem_fit": 20,
           "regulatory_clean": 15, "management_quality": 15, "brand_value": 10}
    return min(sum(v for k, v in pts.items() if d.get(k, False)), 100)

def score_risk(d):
    pen = {"regulatory_risk": 20, "key_person_risk": 15, "litigation_risk": 15,
           "tech_obsolescence_risk": 15, "customer_concentration_risk": 10,
           "currency_risk": 10, "esg_risk": 15}
    return max(100 - sum(v for k, v in pen.items() if d.get(k, False)), 0)

def compute_overall(scores):
    return round(sum(scores[k] * WEIGHTS[k] for k in WEIGHTS), 1)

def get_verdict(score):
    if score >= 80:
        return {"label": "Высокая привлекательность",   "color": "excellent", "stars": 5, "action": "Рекомендуется к поглощению"}
    if score >= 65:
        return {"label": "Хорошая привлекательность",   "color": "good",      "stars": 4, "action": "Детальный due diligence"}
    if score >= 50:
        return {"label": "Умеренная привлекательность", "color": "moderate",  "stars": 3, "action": "Дополнительный анализ"}
    if score >= 35:
        return {"label": "Низкая привлекательность",    "color": "low",       "stars": 2, "action": "Наблюдение за рынком"}
    return {"label": "Непривлекательна", "color": "poor", "stars": 1, "action": "Отказ от рассмотрения"}

def process(c):
    fin   = score_financial(c["financial"])
    mkt   = score_market(c["market"])
    strat = score_strategic(c["strategic"])
    risk  = score_risk(c["risk"])
    scores  = {"financial": fin, "market": mkt, "strategic": strat, "risk": risk}
    overall = compute_overall(scores)
    return {**c, "scores": scores, "overall": overall, "verdict": get_verdict(overall)}

# ── МАРШРУТЫ ──────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    init_db()
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM companies ORDER BY is_demo DESC, id ASC"
        ).fetchall()
    companies = [process(row_to_dict(r)) for r in rows]
    return render_template("index.html", companies=companies, now=datetime.now())


@app.route("/company/<int:cid>")
def detail(cid):
    init_db()
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM companies WHERE id=?", (cid,)
        ).fetchone()
    if not row:
        return redirect(url_for("index"))
    c = process(row_to_dict(row))
    return render_template("detail.html", c=c, now=datetime.now())


@app.route("/company/<int:cid>/delete", methods=["POST"])
def delete_company(cid):
    init_db()
    with get_db() as db:
        db.execute("DELETE FROM companies WHERE id=? AND is_demo=0", (cid,))
    return redirect(url_for("index"))


@app.route("/evaluate", methods=["GET", "POST"])
def evaluate():
    init_db()
    result = None
    form_data = {}
    saved_id = None

    if request.method == "POST":
        f = request.form
        form_data = f

        fin = {
            "revenue_growth": float(f.get("revenue_growth") or 0),
            "ebitda_margin":  float(f.get("ebitda_margin")  or 0),
            "debt_ebitda":    float(f.get("debt_ebitda")    or 0),
            "roe":            float(f.get("roe")            or 0),
            "fcf_positive":   f.get("fcf_positive") == "on",
        }
        mkt = {
            "market_share":         float(f.get("market_share")         or 0),
            "market_growth":        float(f.get("market_growth")        or 0),
            "competitive_position": int(f.get("competitive_position")   or 3),
            "tam_billion":          float(f.get("tam_billion")          or 0),
        }
        strat = {k: f.get(k) == "on" for k in [
            "digital_core", "data_assets", "ecosystem_fit",
            "regulatory_clean", "management_quality", "brand_value"
        ]}
        risk = {k: f.get(k) == "on" for k in [
            "regulatory_risk", "key_person_risk", "litigation_risk",
            "tech_obsolescence_risk", "customer_concentration_risk",
            "currency_risk", "esg_risk"
        ]}
        company = {
            "name":        f.get("company_name") or "Новая компания",
            "industry":    f.get("industry")     or "—",
            "revenue_bln": float(f.get("revenue_bln") or 0),
            "employees":   int(f.get("employees")     or 0),
            "founded":     int(f.get("founded")       or 2020),
            "description": f.get("description")       or "",
            "is_demo":     0,
            "financial":   fin,
            "market":      mkt,
            "strategic":   strat,
            "risk":        risk,
        }
        result = process(company)

        with get_db() as db:
            cur = db.execute(
                """INSERT INTO companies
                   (name, industry, revenue_bln, employees, founded, description,
                    is_demo, financial, market, strategic, risk)
                   VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)""",
                (company["name"], company["industry"], company["revenue_bln"],
                 company["employees"], company["founded"], company["description"],
                 json.dumps(fin), json.dumps(mkt), json.dumps(strat), json.dumps(risk))
            )
            saved_id = cur.lastrowid
        result["id"] = saved_id

    return render_template(
        "evaluate.html",
        result=result,
        form_data=form_data,
        saved_id=saved_id,
        now=datetime.now()
    )


@app.route("/clear_custom", methods=["POST"])
def clear_custom():
    init_db()
    with get_db() as db:
        db.execute("DELETE FROM companies WHERE is_demo=0")
    return redirect(url_for("index"))


@app.route("/methodology")
def methodology():
    return render_template("methodology.html", now=datetime.now())


# ── ТОЧКА ВХОДА ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
