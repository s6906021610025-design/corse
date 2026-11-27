"""หน้าย่อย: คำนวณเกรด (/grades) และวางแผนซ่อม (/grades/retake)"""
from datetime import date, timedelta
import json
import time

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from db import courses, ex, pref, q, q1, set_pref
import logic
from routes.auth import login_required

bp = Blueprint('grades', __name__, url_prefix='/grades')


def num(v, d=0.0):
    try:
        if v is None or str(v).strip() == '':
            return d
        return float(v)
    except (TypeError, ValueError):
        return d


def term_arg():
    t = request.values.get('term', '1')
    return t if t in logic.TERMS else '1'


def _honors_summary(mine, prof, st):
    """คำนวณสถานะเกียรตินิยมอันดับ 1 และ 2 เทียบกับ GPAX ปัจจุบัน"""
    t1_target = round(min(4.0, max(0.0, num(prof.get('t1'), 3.60))), 2)
    t2_target = round(min(4.0, max(0.0, num(prof.get('t2'), 3.25))), 2)
    tot_cr = max(1.0, num(prof.get('tot'), 130.0))

    prev_cr = max(0.0, num(prof.get('cr'), 0.0))
    prev_gpa = min(4.0, max(0.0, num(prof.get('gpa'), 0.0)))
    prev_pts = prev_cr * prev_gpa

    graded_cr = 0.0
    graded_pts = 0.0
    for c in mine or []:
        gr = (c.get('grade') or '').strip()
        if gr in logic.GR and logic.GR[gr] is not None:
            cr = max(0.0, num(c.get('credits'), 0.0))
            graded_cr += cr
            graded_pts += cr * float(logic.GR[gr])

    cur_cr = prev_cr + graded_cr
    cur_pts = prev_pts + graded_pts
    gpax_raw = st.get('gpax')
    cur_gpax = round(float(gpax_raw), 4) if gpax_raw is not None else (round(cur_pts / cur_cr, 4) if cur_cr > 0 else None)
    rem_cr = max(0.0, round(tot_cr - cur_cr, 2))

    def build_tier(rank_label, target_gpa):
        if cur_gpax is None:
            return {
                'rank': rank_label,
                'target': target_gpa,
                'current': None,
                'gap': None,
                'status': 'no_data',
                'status_text': 'ยังไม่มีข้อมูลเกรด',
                'needed_future_gpa': None,
            }

        gap = round(target_gpa - cur_gpax, 2)
        if cur_gpax >= target_gpa:
            return {
                'rank': rank_label,
                'target': target_gpa,
                'current': round(cur_gpax, 2),
                'gap': 0.0,
                'status': 'reached',
                'status_text': 'ถึงเป้าหมายแล้ว 🎉',
                'needed_future_gpa': 0.0,
            }

        needed_future = None
        if rem_cr > 0:
            req = ((target_gpa * (cur_cr + rem_cr)) - cur_pts) / rem_cr
            needed_future = round(req, 2)

        return {
            'rank': rank_label,
            'target': target_gpa,
            'current': round(cur_gpax, 2),
            'gap': round(max(0.01, gap), 2),
            'status': 'behind',
            'status_text': f'ขาดอีก {max(0.01, gap):.2f}',
            'needed_future_gpa': needed_future,
        }

    return {
        'current_gpax': round(cur_gpax, 2) if cur_gpax is not None else None,
        'cur_cr': round(cur_cr, 2),
        'rem_cr': rem_cr,
        'tot_cr': round(tot_cr, 2),
        'tier1': build_tier('เกียรตินิยมอันดับ 1', t1_target),
        'tier2': build_tier('เกียรตินิยมอันดับ 2', t2_target),
    }


def _load_year_map(uid):
    raw = pref(uid, 'course_acad_years', '{}')
    try:
        data = json.loads(raw or '{}')
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@bp.route('/')
@login_required
def index():
    uid, slot, term = g.user['id'], 1 if session.get('slot') == 1 else 0, term_arg()
    prof = q1('select * from profiles where user_id=? and slot=?', (uid, slot)) or {}
    mine = courses(uid, slot)
    year_map = _load_year_map(uid)
    for c in mine:
        c['acad_year'] = year_map.get(str(c['id']), '2568')

    hist = q('select * from history where user_id=? and slot=? order by ts desc limit 30', (uid, slot))
    st = logic.calc(mine, prof, term)
    tot_cr = max(1.0, num(prof.get('tot'), 130))
    done_cr = max(0.0, num(st.get('earned'), 0))
    prog_pct = min(100, round((done_cr / tot_cr) * 100, 1))
    honors = _honors_summary(mine, prof, st)
    return render_template(
        'grades.html',
        term=term,
        cs=[c for c in mine if c.get('term') == term],
        all_courses=mine,
        st=st,
        honors=honors,
        t1=honors['tier1']['target'],
        t2=honors['tier2']['target'],
        grades=list(logic.GR),
        hist=hist,
        cfg=prof,
        prog_pct=prog_pct,
        now=time.time(),
    )


@bp.route('/set', methods=['POST'])
@login_required
def set_grade():
    g_ = (request.form.get('grade') or '').strip()
    cid = (request.form.get('id') or '').strip()
    if cid and (g_ in logic.GR or g_ == ''):
        ex(
            "update courses set grade=?, retake=case when ?='F' then retake else '' end where id=? and user_id=?",
            (g_, g_, cid, g.user['id']),
        )
        flash(f"อัปเดตเกรดเป็น {g_ if g_ else 'ยังไม่กรอก'} เรียบร้อยแล้ว 💜", 'ok')
    return redirect(url_for('grades.index', term=term_arg()))


@bp.route('/save_bulk', methods=['POST'])
@login_required
def save_bulk():
    uid = g.user['id']
    user_courses = courses(uid)
    year_map = _load_year_map(uid)

    for c in user_courses:
        cid = c['id']
        new_grade = (request.form.get(f'grade_{cid}') or '').strip()
        new_term = (request.form.get(f'term_{cid}') or c.get('term') or '1').strip()
        new_year = (request.form.get(f'year_{cid}') or '').strip()

        if new_grade not in logic.GR:
            new_grade = ''
        if new_term not in logic.TERMS:
            new_term = '1'
        if new_year:
            year_map[str(cid)] = new_year

        ex(
            "update courses set grade=?, term=?, retake=case when ?='F' then retake else '' end where id=? and user_id=?",
            (new_grade, new_term, new_grade, cid, uid),
        )

    set_pref(uid, 'course_acad_years', json.dumps(year_map, ensure_ascii=False))
    flash('บันทึกเกรด ปีการศึกษา และภาคเรียนของทุกรายวิชาเรียบร้อยแล้ว 🎓', 'ok')
    return redirect(url_for('grades.index', term=term_arg()))


@bp.route('/cfg', methods=['POST'])
@login_required
def cfg():
    f = request.form
    slot = 1 if session.get('slot') == 1 else 0
    ex(
        'update profiles set cr=?, gpa=?, tot=?, t1=?, t2=? where user_id=? and slot=?',
        (
            max(0.0, num(f.get('cr'), 0.0)),
            min(4.0, max(0.0, num(f.get('gpa'), 0.0))),
            max(1.0, num(f.get('tot'), 130.0)),
            min(4.0, max(0.0, num(f.get('t1'), 3.6))),
            min(4.0, max(0.0, num(f.get('t2'), 3.25))),
            g.user['id'],
            slot,
        ),
    )
    flash('บันทึกข้อมูลตั้งต้นและเป้าหมายเกียรตินิยมแล้ว ✨', 'ok')
    return redirect(url_for('grades.index', term=term_arg()))


@bp.route('/save', methods=['POST'])
@login_required
def save():
    uid, slot, term = g.user['id'], 1 if session.get('slot') == 1 else 0, term_arg()
    prof = q1('select * from profiles where user_id=? and slot=?', (uid, slot)) or {}
    mine = courses(uid, slot)
    st = logic.calc(mine, prof, term)
    ex(
        'insert into history(user_id,ts,slot,uni,term,gpa,gpax,n) values(?,?,?,?,?,?,?,?)',
        (
            uid,
            int(time.time()),
            slot,
            prof.get('uni') or '',
            term,
            round(st['term'], 2) if st.get('term') is not None else None,
            round(st['gpax'], 2) if st.get('gpax') is not None else None,
            sum(1 for c in mine if c.get('grade')),
        ),
    )
    flash(f'บันทึกสรุปเกรดเทอม {term} ลงประวัติเรียบร้อยแล้ว', 'ok')
    return redirect(url_for('grades.index', term=term))


@bp.route('/history/<int:hid>/delete', methods=['POST'])
@login_required
def del_hist(hid):
    ex('delete from history where id=? and user_id=?', (hid, g.user['id']))
    flash('ลบรายการประวัติเกรดแล้ว', 'ok')
    return redirect(url_for('grades.index', term=term_arg()))


# ---------- แผนซ่อม / ภาคฤดูร้อน ----------
@bp.route('/retake')
@login_required
def retake():
    uid = g.user['id']
    slot = 1 if session.get('slot') == 1 else 0
    term = term_arg()
    prof = q1('select * from profiles where user_id=? and slot=?', (uid, slot)) or {}
    cs = courses(uid)
    F = [c for c in cs if c.get('grade') == 'F']
    others = [c for c in cs if c.get('grade') != 'F']
    hpc = max(1.0, num(pref(uid, 'sum_hpc', 3), 3.0))
    weeks = max(1, int(num(pref(uid, 'sum_weeks', 8), 8)))
    start = pref(uid, 'sum_start', '') or ''
    busy = {}
    for c in cs:
        if c.get('day') is not None and c.get('st') and c.get('en'):
            s_m, e_m = logic.tm(c['st']), logic.tm(c['en'])
            if s_m is not None and e_m is not None:
                busy.setdefault(c['day'], []).append((s_m, e_m))
    plan_items = (
        logic.sched([c for c in F if c.get('retake') == 'summer'], {}, [1, 2, 3, 4, 5], 9, 17, hpc)
        + logic.sched([c for c in F if c.get('retake') == 'normal'], busy, [1, 2, 3, 4, 5, 6, 0], 8, 20, hpc)
    )
    info = ''
    if start:
        try:
            s = date.fromisoformat(start)
            d = (s - date.today()).days
            info = (
                f"ฤดูร้อน {logic.thdate(start)} ถึง {logic.thdate((s + timedelta(weeks=weeks)).isoformat())} ({weeks} สัปดาห์), "
                + (f'อีก {d} วันเปิดเรียน' if d > 0 else 'เริ่มเรียนแล้ว')
            )
        except ValueError:
            pass

    mine = courses(uid, slot)
    st = logic.calc(mine, prof, term)
    honors = _honors_summary(mine, prof, st)
    return render_template(
        'retake.html',
        cs=cs,
        F=F,
        others=others,
        plan=plan_items,
        hpc=hpc,
        weeks=weeks,
        start=start,
        info=info,
        summer_cr=sum(num(c.get('credits'), 0) for c in F if c.get('retake') == 'summer'),
        honors=honors,
        cfg=prof,
        term=term,
    )


@bp.route('/retake/mark', methods=['POST'])
@login_required
def mark():
    cid = (request.form.get('id') or '').strip()
    if cid:
        ex("update courses set grade='F' where id=? and user_id=?", (cid, g.user['id']))
        flash('ทำเครื่องหมายวิชาเป็นเกรด F เพื่อเข้าสู่แผนซ่อมแล้ว', 'ok')
    return redirect(url_for('grades.retake'))


@bp.route('/retake/<int:cid>/plan', methods=['POST'])
@login_required
def set_plan(cid):
    v = (request.form.get('retake') or '').strip()
    ex('update courses set retake=? where id=? and user_id=?', (v if v in ('normal', 'summer') else '', cid, g.user['id']))
    flash('อัปเดตตัวเลือกการซ่อมวิชาเรียบร้อยแล้ว', 'ok')
    return redirect(url_for('grades.retake'))


@bp.route('/retake/<int:cid>/clear', methods=['POST'])
@login_required
def clear(cid):
    ex("update courses set grade='', retake='' where id=? and user_id=?", (cid, g.user['id']))
    flash('ล้างสถานะเกรด F ของรายวิชาแล้ว', 'ok')
    return redirect(url_for('grades.retake'))


@bp.route('/retake/prefs', methods=['POST'])
@login_required
def prefs():
    f, uid = request.form, g.user['id']
    set_pref(uid, 'sum_start', (f.get('start') or '').strip())
    set_pref(uid, 'sum_weeks', max(1, int(num(f.get('weeks'), 8))))
    set_pref(uid, 'sum_hpc', max(1.0, num(f.get('hpc'), 3.0)))
    flash('บันทึกการตั้งค่าภาคฤดูร้อนและแผนซ่อมแล้ว 💜', 'ok')
    return redirect(url_for('grades.retake'))