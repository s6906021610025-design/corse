"""หน้าย่อยใหม่: การเรียน - งานที่ต้องทำ, จับเวลาอ่านหนังสือ, บันทึกชั่วโมง, ความพร้อมก่อนสอบ"""
from datetime import date, datetime, timedelta

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from db import courses, ex, pref, q, q1, set_pref
import logic
from routes.auth import login_required

bp = Blueprint('study', __name__, url_prefix='/study')


def num(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


@bp.route('/')
@login_required
def index():
    uid = g.user['id']
    today = date.today()
    cs = courses(uid)
    _, exc, _ = logic.conflicts(cs)
    goal = num(pref(uid, 'goal_h', 10), 10)
    hpc = num(pref(uid, 'study_hpc', 6), 6)

    tasks = q("select * from tasks where user_id=? order by done, due='', due, prio desc, id desc", (uid,))
    for t in tasks:
        t['late'] = bool(t['due']) and not t['done'] and t['due'] < today.isoformat()
    codes = sorted({c['code'] for c in cs if c['code']})

    days = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        m = q1('select coalesce(sum(minutes),0) m from studylog where user_id=? and day=?', (uid, d.isoformat()))['m']
        days.append(dict(d=d, m=m, label=['จ', 'อ', 'พ', 'พฤ', 'ศ', 'ส', 'อา'][d.weekday()]))
    week = sum(x['m'] for x in days)
    peak = max([x['m'] for x in days] + [goal * 60 / 7, 1])
    goal_min = max(1.0, goal * 60.0)
    week_pct = min(100, round((week / goal_min) * 100, 1))

    logs = q('select * from studylog where user_id=? order by day desc, id desc limit 12', (uid,))
    totals = {r['course']: r['m'] for r in q('select course, sum(minutes) m from studylog where user_id=? group by course', (uid,))}

    ready, seen = [], set()
    cr = {}
    for c in cs:
        cr[c['code']] = max(cr.get(c['code'], 0), c['credits'])
    for e in logic.exam_list(cs, exc):
        if e['dt'] <= datetime.now() or (e['code'], e['kind']) in seen:
            continue
        seen.add((e['code'], e['kind']))
        days_left = max(1, (e['dt'].date() - today).days)
        target = cr.get(e['code'], 3) * hpc * 60
        done = totals.get(e['code'], 0)
        left = max(0, target - done)
        ready.append(
            dict(
                e=e,
                days=(e['dt'].date() - today).days,
                target=target,
                done=done,
                pct=min(100, round(done * 100 / target)) if target else 0,
                per_day=left / days_left,
            )
        )
    open_tasks = {}
    for t in tasks:
        if not t['done']:
            open_tasks[t['course']] = open_tasks.get(t['course'], 0) + 1

    pending_count = sum(1 for t in tasks if not t['done'])
    return render_template(
        'study.html',
        tasks=tasks,
        pending_count=pending_count,
        codes=codes,
        days=days,
        week=week,
        week_pct=week_pct,
        peak=peak,
        goal=goal,
        hpc=hpc,
        logs=logs,
        totals=totals,
        ready=ready[:6],
        open_tasks=open_tasks,
        today=today.isoformat(),
    )


@bp.route('/task', methods=['POST'])
@login_required
def add_task():
    f = request.form
    title = f.get('title', '').strip()
    if title:
        ex(
            'insert into tasks(user_id,title,course,due,prio) values(?,?,?,?,?)',
            (g.user['id'], title[:200], f.get('course', ''), f.get('due', ''), int(num(f.get('prio'), 1))),
        )
        flash('เพิ่มงานที่ต้องทำเรียบร้อยแล้ว 💜', 'ok')
    else:
        flash('กรุณากรอกชื่องานก่อนบันทึกนะคะ', 'err')
    return redirect(url_for('study.index'))


@bp.route('/task/<int:tid>/toggle', methods=['POST'])
@login_required
def toggle(tid):
    ex('update tasks set done=1-done where id=? and user_id=?', (tid, g.user['id']))
    return redirect(url_for('study.index'))


@bp.route('/task/<int:tid>/delete', methods=['POST'])
@login_required
def del_task(tid):
    ex('delete from tasks where id=? and user_id=?', (tid, g.user['id']))
    flash('ลบงานออกจากรายการแล้ว', 'ok')
    return redirect(url_for('study.index'))


@bp.route('/log', methods=['POST'])
@login_required
def log():
    j = request.get_json(silent=True)
    f = j if j else request.form
    m = int(num(f.get('minutes'), 0))
    course_code = str(f.get('course', '')).strip()[:60]
    note_txt = str(f.get('note', '')).strip()[:200]
    if 1 <= m <= 720:
        ex(
            'insert into studylog(user_id,day,course,minutes,note) values(?,?,?,?,?)',
            (g.user['id'], date.today().isoformat(), course_code, m, note_txt),
        )
        if not j:
            flash(f'บันทึกเวลาอ่านหนังสือ {m} นาทีเรียบร้อยแล้ว ✨', 'ok')
    elif not j:
        flash('กรุณาระบุจำนวนนาทีระหว่าง 1 - 720 นาที', 'err')
    return jsonify(ok=True) if j else redirect(url_for('study.index'))


@bp.route('/log/<int:lid>/delete', methods=['POST'])
@login_required
def del_log(lid):
    ex('delete from studylog where id=? and user_id=?', (lid, g.user['id']))
    flash('ลบบันทึกชั่วโมงเรียนแล้ว', 'ok')
    return redirect(url_for('study.index'))


@bp.route('/goals', methods=['POST'])
@login_required
def goals():
    set_pref(g.user['id'], 'goal_h', max(1, num(request.form.get('goal'), 10)))
    set_pref(g.user['id'], 'study_hpc', max(1, num(request.form.get('hpc'), 6)))
    flash('บันทึกเป้าหมายการอ่านหนังสือเรียบร้อยแล้ว 💜', 'ok')
    return redirect(url_for('study.index'))