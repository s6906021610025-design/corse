"""หน้าย่อย: ตารางเรียนรายสัปดาห์"""
from datetime import date

from flask import Blueprint, g, render_template

from db import courses
import logic
from routes.auth import login_required

bp = Blueprint('schedule', __name__, url_prefix='/schedule')


@bp.route('/')
@login_required
def index():
    cs = courses(g.user['id'])
    cl, _, msgs = logic.conflicts(cs)
    parts = []
    total_slots_count = 0
    for s in (0, 1):
        mine = [c for c in cs if c['slot'] == s]
        by_day = {
            d: sorted([c for c in mine if c['day'] == d], key=lambda c: c['st'] or '')
            for d in logic.ORD
        }
        slot_classes_count = sum(len(v) for v in by_day.values())
        total_slots_count += slot_classes_count
        parts.append(
            dict(
                slot=s,
                grid=logic.build_grid(mine, cl),
                by_day=by_day,
                any=any(by_day.values()),
                count=slot_classes_count,
            )
        )
    today_wday = (date.today().weekday() + 1) % 7
    return render_template(
        'schedule.html',
        parts=parts,
        cl=cl,
        msgs=msgs,
        order=logic.ORD,
        today_wday=today_wday,
        total_classes=total_slots_count,
    )