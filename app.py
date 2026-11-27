"""สมุดเรียน - แอปจัดตารางเรียน ตารางสอบ เกรด และการอ่านหนังสือ
รัน:  pip install -r requirements.txt  แล้ว  python app.py
"""
from datetime import datetime, timedelta, timezone
import os
import secrets

from flask import Flask, abort, g, request, session

import data
from db import close_db, courses as get_user_courses, get_catalog, get_custom_unis, init_db, profiles, q1
import logic

TH_TZ = timezone(timedelta(hours=7))
TH_MONTHS = [
    "", "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม"
]
TH_MONTHS_SHORT = [
    "", "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
    "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."
]


def to_th_dt(val):
    if not val:
        return None
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(val, tz=TH_TZ)
    if isinstance(val, datetime):
        dt = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return dt.astimezone(TH_TZ)
    s = str(val).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.replace(tzinfo=TH_TZ)
        except ValueError:
            continue
    return None


def fmt_th_date(val, short=False):
    dt = to_th_dt(val)
    if not dt:
        return str(val or "-")
    be_year = dt.year + 543
    m_name = TH_MONTHS_SHORT[dt.month] if short else TH_MONTHS[dt.month]
    return f"{dt.day} {m_name} {be_year}"


def fmt_th_datetime(val):
    dt = to_th_dt(val)
    if not dt:
        return str(val or "-")
    be_year = dt.year + 543
    return f"{dt.day} {TH_MONTHS_SHORT[dt.month]} {be_year} เวลา {dt:%H:%M} น."


def fmt_timestamp(t):
    if t is None or t == "":
        return "-"
    try:
        return datetime.fromtimestamp(float(t), tz=TH_TZ).strftime('%d/%m/%Y %H:%M')
    except (ValueError, TypeError, OSError):
        return str(t)


def fmt_num(v):
    if v is None or v == "" or str(v) == "Undefined":
        return "-"
    try:
        return f"{float(v):g}"
    except (TypeError, ValueError):
        return "-"


def fmt_f2(v):
    if v is None or v == "" or str(v) == "Undefined":
        return "-"
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return "-"


def create_app():
    app = Flask(__name__)
    secret = os.environ.get("SECRET_KEY")
    if not secret:
        os.makedirs(app.instance_path, exist_ok=True)
        kf = os.path.join(app.instance_path, 'secret.key')
        if not os.path.exists(kf):
            with open(kf, 'w') as f:
                f.write(secrets.token_hex(32))
        with open(kf, 'r') as f:
            secret = f.read().strip()

    app.config.update(
        SECRET_KEY=secret,
        DATABASE=os.path.join(app.instance_path, 'studyhub.db'),
        SESSION_COOKIE_SAMESITE='Lax',
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )

    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    from routes import auth, courses, exams, grades, main, schedule, study
    for m in (auth, main, courses, schedule, exams, grades, study):
        app.register_blueprint(m.bp)

    @app.before_request
    def load():
        g.user = q1('select * from users where id=?', (session['uid'],)) if 'uid' in session else None
        if g.user:
            profiles(g.user['id'])  # สร้างโปรไฟล์ A/B ถ้ายังไม่มี
        if request.method == 'POST':
            tok = request.form.get('_t') or request.headers.get('X-CSRF')
            if not tok or tok != session.get('csrf'):
                abort(400)

    @app.context_processor
    def inject():
        session.setdefault('csrf', secrets.token_hex(16))
        custom_grouped_unis, custom_all_unis = get_custom_unis()
        merged = data.get_merged_catalog(get_catalog(), custom_grouped_unis, custom_all_unis)
        ctx = dict(
            APP_NAME="Course Flow",
            csrf=session['csrf'],
            DAYS=logic.DAYS,
            TERMS=logic.TERMS,
            CATALOG=merged["MAJORS"],
            UNI_GROUPS=merged["UNI_GROUPS"],
            ALL_UNIS=merged["ALL_UNIS"],
            FACS=merged["FACS"],
            CATALOG_SUMMARY=data.catalog_summary(merged),
        )
        if g.get('user'):
            slot = session.get('slot', 0)
            ps = profiles(g.user['id'])
            ctx.update(slot=slot, profs=ps, prof=ps[slot])
        return ctx

    @app.context_processor
    def inject_exam_alerts():
        if not getattr(g, 'user', None):
            return dict(exam_alerts=[], is_after_7am_th=False)

        now_th = datetime.now(TH_TZ)
        today_th = now_th.date()
        is_after_7am = now_th.hour >= 7  # เริ่มแจ้งเตือนตั้งแต่ 07:00 น. เวลาไทย

        user_courses = get_user_courses(g.user['id'])
        exams = logic.exam_list(user_courses)

        alerts = []
        for ex in exams:
            exam_date = ex['dt'].date()
            days_left = (exam_date - today_th).days

            if days_left in (0, 3):
                alert_type = 'today' if days_left == 0 else '3days'
                time_str = f"{ex['s']} - {ex['e']}" if ex['s'] and ex['e'] else (ex['s'] or 'ไม่ระบุเวลา')
                alerts.append({
                    'key': f"{ex['cid']}_{ex['kind']}_{ex['d']}_{alert_type}",
                    'type': alert_type,
                    'days_left': days_left,
                    'code': ex['code'],
                    'title': ex['title'] or '',
                    'kind': ex['kind'],
                    'date': logic.thdate(ex['d']),
                    'time': time_str
                })
                
    @app.route('/manifest.json')
    def manifest():
        return {
            "name": "Course Flow - สมุดเรียน",
            "short_name": "Course Flow",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#ffffff",
            "theme_color": "#6d28d9",
            "icons": [
                {
                    "src": "https://cdn-icons-png.flaticon.com/512/2997/2997322.png",
                    "sizes": "512x512",
                    "type": "image/png"
                }
            ]
        }
    
        return dict(exam_alerts=alerts, is_after_7am_th=is_after_7am)

    app.jinja_env.filters["th_date"] = fmt_th_date
    app.jinja_env.filters["th_datetime"] = fmt_th_datetime
    app.jinja_env.globals['enumerate'] = enumerate
    app.jinja_env.filters['short'] = lambda s: (s or '').split(' (')[0]
    app.jinja_env.filters['thdate'] = logic.thdate
    app.jinja_env.filters['n'] = fmt_num
    app.jinja_env.filters['f2'] = fmt_f2
    app.jinja_env.filters['timestamp'] = fmt_timestamp
    return app


app = create_app()

if __name__ == '__main__':
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host='0.0.0.0', debug=debug_mode, port=5000)