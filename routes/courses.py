"""หน้าย่อย: จัดการรายวิชา, เวลาเรียน, วันสอบ และเกรด"""
import json
import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

import data
from db import add_catalog, courses, ex, q1
import logic
from routes.auth import login_required

bp = Blueprint('courses', __name__, url_prefix='/courses')


def _num(v, d=0.0):
    try:
        if v is None or str(v).strip() == '':
            return d
        return float(v)
    except (TypeError, ValueError):
        return d


def _opt_int(v):
    if v is None or str(v).strip() == '':
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _norm_time(v):
    s = (v or '').strip()
    if not s:
        return ''
    parts = s.split(':')
    if len(parts) >= 2:
        try:
            hh = int(parts[0])
            mm = int(parts[1])
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                return f'{hh:02d}:{mm:02d}'
        except ValueError:
            pass
    return s


def _safe_conflicts(cs):
    normalized = []
    for c in cs or []:
        item = dict(c)
        item.setdefault('slot', 0)
        item.setdefault('credits', 3)
        item.setdefault('day', None)
        item['st'] = _norm_time(item.get('st'))
        item['en'] = _norm_time(item.get('en'))
        item.setdefault('mid_d', '')
        item['mid_s'] = _norm_time(item.get('mid_s'))
        item['mid_e'] = _norm_time(item.get('mid_e'))
        item.setdefault('fin_d', '')
        item['fin_s'] = _norm_time(item.get('fin_s'))
        item['fin_e'] = _norm_time(item.get('fin_e'))
        normalized.append(item)
    try:
        cl, _, msgs = logic.conflicts(normalized)
        return set(cl or []), (msgs or [])
    except Exception:
        return set(), []


def _code_suggestions_json():
    code_map = getattr(data, 'CODES', None)
    if isinstance(code_map, dict):
        return json.dumps(code_map, ensure_ascii=False)
    return '{}'


@bp.route('/')
@login_required
def index():
    uid = g.user['id']
    cs = courses(uid)
    cl, msgs = _safe_conflicts(cs)

    edit_id = _opt_int(request.args.get('edit'))
    edit_course = None
    if edit_id is not None:
        edit_course = next((dict(c) for c in cs if c.get('id') == edit_id), None)

    form_data = edit_course if edit_course else {}

    return render_template(
        'courses.html',
        cs=cs,
        cl=cl,
        msgs=msgs,
        cats=logic.CATS,
        grades=list(logic.GR),
        edit=edit_course,
        f=form_data,
        err='',
        codes=_code_suggestions_json(),
    )


@bp.route('/add', methods=['POST'])
@login_required
def add():
    f = request.form
    uid = g.user['id']
    edit_id = _opt_int(f.get('id'))

    # รองรับการเลือกทั้งมหาวิทยาลัยที่ 1 ('0') และมหาวิทยาลัยที่ 2 ('1')
    raw_slot = (f.get('slot') or '').strip()
    if raw_slot in ('0', '1'):
        slot = int(raw_slot)
    else:
        slot = 1 if session.get('slot') == 1 else 0
    session['slot'] = slot

    code = (f.get('code') or '').strip().upper()
    if not code:
        flash('กรุณากรอกรหัสวิชาก่อนครับ', 'err')
        return redirect(url_for('courses.index'))

    title = (f.get('title') or '').strip()
    cat = (f.get('cat_o') if f.get('cat') == '__o' else (f.get('cat') or '')).strip()
    term = (f.get('term') or '').strip()
    if term and term not in logic.TERMS:
        term = '1'
    credits = max(0.0, _num(f.get('credits'), 3.0))
    day = _opt_int(f.get('day'))
    if day is not None and day not in range(0, 7):
        day = None
    st = _norm_time(f.get('st'))
    en = _norm_time(f.get('en'))
    mid_d = (f.get('mid_d') or '').strip()
    mid_s = _norm_time(f.get('mid_s'))
    mid_e = _norm_time(f.get('mid_e'))
    fin_d = (f.get('fin_d') or '').strip()
    fin_s = _norm_time(f.get('fin_s'))
    fin_e = _norm_time(f.get('fin_e'))
    grade = (f.get('grade') or '').strip()
    if grade and grade not in logic.GR:
        grade = ''

    uni_label = f'มหาวิทยาลัยที่ {slot + 1}'

    try:
        if edit_id is not None:
            ex(
                """
                update courses
                set slot=?, code=?, title=?, cat=?, term=?, credits=?, day=?, st=?, en=?,
                    mid_d=?, mid_s=?, mid_e=?, fin_d=?, fin_s=?, fin_e=?
                where id=? and user_id=?
                """,
                (
                    slot, code, title, cat, term, credits, day, st, en,
                    mid_d, mid_s, mid_e, fin_d, fin_s, fin_e,
                    edit_id, uid,
                ),
            )
            flash(f'บันทึกการแก้ไขรายวิชา {code} ({uni_label}) เรียบร้อยแล้ว 💜', 'ok')
        else:
            try:
                ex(
                    """
                    insert into courses(
                      user_id, slot, code, title, cat, term, credits, day, st, en,
                      mid_d, mid_s, mid_e, fin_d, fin_s, fin_e, grade, retake
                    ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        uid, slot, code, title, cat, term, credits, day, st, en,
                        mid_d, mid_s, mid_e, fin_d, fin_s, fin_e, grade, '',
                    ),
                )
            except sqlite3.OperationalError:
                ex(
                    """
                    insert into courses(
                      user_id, slot, code, title, cat, term, credits, day, st, en,
                      mid_d, mid_s, mid_e, fin_d, fin_s, fin_e, grade
                    ) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        uid, slot, code, title, cat, term, credits, day, st, en,
                        mid_d, mid_s, mid_e, fin_d, fin_s, fin_e, grade,
                    ),
                )
            flash(f'เพิ่มรายวิชา {code} ({uni_label}) เรียบร้อยแล้ว 💜', 'ok')
    except Exception as exc:
        flash(f'บันทึกรายวิชาไม่สำเร็จ: {exc}', 'err')
        return redirect(url_for('courses.index'))

    try:
        prof = q1('select fac, maj from profiles where user_id=? and slot=?', (uid, slot))
        if prof and prof.get('fac') and prof.get('maj'):
            add_catalog(prof['fac'], prof['maj'])
    except Exception:
        pass

    return redirect(url_for('courses.index'))


@bp.route('/<int:cid>/delete', methods=['POST'])
@login_required
def delete(cid):
    try:
        ex('delete from courses where id=? and user_id=?', (cid, g.user['id']))
        flash('ลบรายวิชาเรียบร้อยแล้ว', 'ok')
    except Exception as exc:
        flash(f'ลบรายวิชาไม่สำเร็จ: {exc}', 'err')
    return redirect(url_for('courses.index'))