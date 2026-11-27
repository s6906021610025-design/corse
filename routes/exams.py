"""หน้าย่อย: ตารางสอบและนับถอยหลัง"""
from datetime import date, timedelta, timezone, datetime
from flask import Blueprint, g, render_template

import logic
from db import courses
from routes.auth import login_required

bp = Blueprint('exams', __name__, url_prefix='/exams')
TH_TZ = timezone(timedelta(hours=7))


@bp.route('/')
@login_required
def index():
    cs = courses(g.user['id'])
    _, exc, msgs = logic.conflicts(cs)
    es = logic.exam_list(cs, exc)
    parts = [[e for e in es if e.get('slot') == s] for s in (0, 1)]
    today_iso = datetime.now(TH_TZ).date().isoformat()
    return render_template(
        'exams.html',
        parts=parts,
        exams=es,
        msgs=msgs,
        today_iso=today_iso,
    )