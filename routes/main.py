"""หน้าหลัก (แดชบอร์ด) + โปรไฟล์มหาวิทยาลัย + ฟีดแบ็ก"""
from datetime import date, datetime, timedelta, timezone
import os

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

import data
from db import add_feedback, courses, ex, get_catalog, profiles, q, q1
import logic
from routes.auth import login_required

bp = Blueprint('main', __name__)
TH_TZ = timezone(timedelta(hours=7))

# ตั้งอีเมลเจ้าของเว็บได้ที่นี่ หรือตั้งผ่าน environment variable ชื่อ OWNER_EMAIL
DEFAULT_OWNER_EMAILS = {
    'uthaiwan2550kanjanakit@gmail.com',
}


def get_owner_emails():
    env_val = (os.environ.get('OWNER_EMAIL') or '').strip()
    emails = {e.strip().lower() for e in DEFAULT_OWNER_EMAILS if e.strip()}
    if env_val:
        for item in env_val.split(','):
            if item.strip():
                emails.add(item.strip().lower())
    return emails

def _parse_exam_dt(e):
    dt = e.get('dt')
    if isinstance(dt, datetime):
        return dt if dt.tzinfo is None else dt.astimezone(TH_TZ).replace(tzinfo=None)
    iso = (e.get('iso') or '').strip()
    if iso:
        for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(iso[:len(fmt)], fmt)
            except ValueError:
                continue
    return None


@bp.route('/')
@login_required
def index():
    uid = g.user['id']
    ps = profiles(uid)
    slot = 1 if session.get('slot') == 1 else 0
    cs = courses(uid)
    _, exc, msgs = logic.conflicts(cs)
    today = (date.today().weekday() + 1) % 7
    classes = sorted([c for c in cs if c['day'] == today and c['st']], key=lambda c: c['st'] or '')

    now_dt = datetime.now()
    future_exams = []
    for item in logic.exam_list(cs, exc):
        ex_dt = _parse_exam_dt(item)
        if ex_dt and ex_dt >= now_dt:
            copied = dict(item)
            copied['_sort_dt'] = ex_dt
            if not copied.get('iso'):
                copied['iso'] = ex_dt.strftime("%Y-%m-%dT%H:%M")
            future_exams.append(copied)

    future_exams.sort(key=lambda x: x['_sort_dt'])
    upcoming = future_exams[:5]
    next_exam = upcoming[0] if upcoming else None

    mine = [c for c in cs if c['slot'] == slot]
    prof = ps[slot] if len(ps) > slot else q1('select * from profiles where user_id=? and slot=?', (uid, slot))
    tasks = q("select * from tasks where user_id=? and done=0 order by due='', due, prio desc limit 5", (uid,))
    return render_template(
        'dashboard.html',
        classes=classes,
        upcoming=upcoming,
        next_exam=next_exam,
        msgs=msgs,
        stats=logic.calc(mine, prof, '1'),
        tasks=tasks,
        today=today,
        wk=week_minutes(uid),
        ncourses=len(cs),
        today_iso=date.today().isoformat(),
        profs=ps,
        slot=slot,
    )

def is_owner(user=None):
    u = user if user is not None else g.get('user')
    if not u:
        return False
    email = (u.get('email') or '').strip().lower()
    return bool(email and email in get_owner_emails())


def _merged_catalog_data():
    custom_grouped = {}
    custom_all = []
    try:
        from db import get_custom_unis
        custom_grouped, custom_all = get_custom_unis()
    except ImportError:
        pass
    return data.get_merged_catalog(get_catalog(), custom_grouped, custom_all)


def _save_custom_entries(uni_val, fac_val, maj_val, group_val='มหาวิทยาลัยทั่วไป'):
    try:
        from db import add_uni
        if uni_val and uni_val not in data.ALL_UNIS:
            add_uni(uni_val, group_val)
    except ImportError:
        pass
    try:
        from db import add_faculty
        if fac_val and maj_val:
            add_faculty(fac_val, maj_val)
    except ImportError:
        pass


def week_minutes(uid):
    d0 = (date.today() - timedelta(days=6)).isoformat()
    row = q1('select coalesce(sum(minutes),0) m from studylog where user_id=? and day>=?', (uid, d0))
    return row['m'] if row else 0


def _is_future_exam(dt):
    if not dt:
        return False
    now_naive = datetime.now()
    now_th = datetime.now(TH_TZ)
    if getattr(dt, 'tzinfo', None) is not None:
        return dt > now_th
    return dt > now_naive

@bp.route('/switch', methods=['POST'])
@login_required
def switch():
    session['slot'] = 1 if request.form.get('slot') == '1' else 0
    return redirect(request.referrer or url_for('main.index'))


@bp.route('/profile')
@login_required
def profile():
    cat = _merged_catalog_data()
    return render_template(
        'profile.html',
        groups=cat['UNI_GROUPS'],
        facs=cat['FACS'],
        majors=cat['MAJORS'],
        all_unis=cat['ALL_UNIS'],
    )


@bp.route('/profile/<int:s>', methods=['POST'])
@login_required
def profile_save(s):
    f = request.form
    slot_idx = 1 if s else 0

    def pick(k):
        v = f.get(k, '')
        return (f.get(k + '_o', '') if v == '__o' else v).strip()

    uni_val = pick('uni')
    fac_val = pick('fac')
    maj_val = pick('maj')
    grp_val = (f.get('uni_group') or 'มหาวิทยาลัยทั่วไป').strip() or 'มหาวิทยาลัยทั่วไป'

    _save_custom_entries(uni_val, fac_val, maj_val, grp_val)

    ex(
        'update profiles set uni=?, fac=?, maj=? where user_id=? and slot=?',
        (uni_val, fac_val, maj_val, g.user['id'], slot_idx),
    )
    flash(f'บันทึกข้อมูลมหาวิทยาลัยที่ {slot_idx + 1} เรียบร้อยแล้ว 💜', 'ok')
    return redirect(url_for('main.profile'))


@bp.route('/feedback', methods=['GET', 'POST'])
def feedback():
    uid = g.user['id'] if g.get('user') else None

    if request.method == 'POST':
        try:
            rating = int(request.form.get('rating', 5))
        except (TypeError, ValueError):
            rating = 5
        rating = max(1, min(5, rating))
        comment = request.form.get('comment', '').strip()
        contact_info = request.form.get('contact_info', '').strip()

        if not comment:
            flash('กรุณากรอกความคิดเห็นก่อนส่งข้อเสนอแนะนะคะ', 'err')
            return redirect(url_for('main.feedback'))

        add_feedback(uid, rating, comment, contact_info)
        flash('ขอบคุณสำหรับคำแนะนำและข้อติชมของคุณค่ะ! 💜', 'success')
        return redirect(url_for('main.feedback'))

    return render_template('feedback.html', can_view_feedbacks=is_owner())


@bp.route('/feedback/admin')
@login_required
def feedback_admin():
    if not is_owner():
        flash('หน้านี้สงวนไว้สำหรับเจ้าของเว็บไซต์เท่านั้นค่ะ', 'err')
        return redirect(url_for('main.feedback'))

    rows = q(
        """
        select f.id, f.user_id, f.rating, f.comment, f.contact_info, f.created_at, u.email as user_email
        from feedbacks f
        left join users u on u.id = f.user_id
        order by f.id desc
        """
    )
    total = len(rows)
    avg_rating = round(sum(r['rating'] for r in rows) / total, 1) if total else 0.0
    return render_template('feedback_admin.html', feedbacks=rows, total=total, avg_rating=avg_rating)


@bp.route('/feedback/admin/<int:fid>/delete', methods=['POST'])
@login_required
def feedback_delete(fid):
    if not is_owner():
        flash('ไม่มีสิทธิ์ลบข้อเสนอแนะคะ', 'err')
        return redirect(url_for('main.feedback'))

    ex('delete from feedbacks where id=?', (fid,))
    flash('ลบความคิดเห็นเรียบร้อยแล้ว', 'ok')
    return redirect(url_for('main.feedback_admin'))
