"""สมัคร เข้าสู่ระบบ กู้รหัสผ่าน (หน้าย่อย: /login /register /forgot)"""
from functools import wraps
import re

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import ex, q1

bp = Blueprint('auth', __name__)
QS = [
    'ชื่อสัตว์เลี้ยงตัวแรกของคุณ',
    'ชื่อโรงเรียนประถมของคุณ',
    'เมืองที่คุณเกิด',
    'อาหารจานโปรด',
    'ชื่อเล่นของเพื่อนสนิท',
]

norm_email = lambda s: (s or "").strip().lower()
norm_ans = lambda s: (s or "").strip().lower()
norm = norm_email


def hash_secret(val: str) -> str:
    return generate_password_hash((val or "").strip())


def verify_secret(pw_or_hash: str, raw_val: str) -> bool:
    if not pw_or_hash or not raw_val:
        return False
    if pw_or_hash.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(pw_or_hash, raw_val.strip())
    return pw_or_hash == raw_val.strip()


def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not g.user:
            return redirect(url_for('auth.login'))
        return f(*a, **k)
    return w


@bp.route('/login', methods=['GET', 'POST'])
def login():
    email_val = ""
    if request.method == 'POST':
        email_val = norm(request.form.get('email', ''))
        pw_val = request.form.get('password', '')
        u = q1('select * from users where email=?', (email_val,))
        if u and check_password_hash(u['pw'], pw_val):
            session.clear()
            session['uid'] = u['id']
            session.permanent = True
            flash('ยินดีต้อนรับกลับมาสู่ Course Flow 💜', 'ok')
            return redirect(url_for('main.index'))
        flash('อีเมลหรือรหัสผ่านไม่ถูกต้อง ลองตรวจสอบอีกครั้งนะคะ', 'err')
    return render_template('auth.html', mode='login', email_val=email_val)


@bp.route('/register', methods=['GET', 'POST'])
def register():
    form_data = {'email': '', 'question': QS[0]}
    if request.method == 'POST':
        f = request.form
        e = norm(f.get('email', ''))
        pw = f.get('password', '')
        a = norm_ans(f.get('answer', ''))
        q_sel = f.get('question') or QS[0]
        form_data = {'email': e, 'question': q_sel}

        err = None
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', e):
            err = 'รูปแบบอีเมลไม่ถูกต้อง'
        elif len(pw) < 6:
            err = 'รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษรขึ้นไป'
        elif not a:
            err = 'กรุณากรอกคำตอบของคำถามกู้รหัสผ่าน'
        elif q1('select 1 from users where email=?', (e,)):
            err = 'อีเมลนี้ถูกสมัครใช้งานไว้แล้ว'

        if not err:
            uid = ex(
                'insert into users(email,pw,question,answer) values(?,?,?,?)',
                (e, generate_password_hash(pw), q_sel, generate_password_hash(a)),
            )
            session.clear()
            session['uid'] = uid
            session.permanent = True
            flash('สมัครสมาชิกสำเร็จ! เริ่มวางแผนการเรียนได้เลย ✨', 'ok')
            return redirect(url_for('main.index'))
        flash(err, 'err')
    return render_template('auth.html', mode='register', QS=QS, form_data=form_data)


@bp.route('/forgot', methods=['GET', 'POST'])
def forgot():
    u = None
    email_val = ""
    if request.method == 'POST':
        email_val = norm(request.form.get('email', ''))
        u = q1('select * from users where email=?', (email_val,))
        if not u:
            flash('ไม่พบอีเมลนี้ในระบบ', 'err')
        elif 'answer' in request.form:
            pw = request.form.get('password', '')
            ans_raw = norm_ans(request.form.get('answer', ''))
            if len(pw) < 6:
                flash('รหัสผ่านใหม่ต้องมีอย่างน้อย 6 ตัวอักษรขึ้นไป', 'err')
            elif not verify_secret(u['answer'], ans_raw):
                flash('คำตอบของคำถามกู้รหัสผ่านไม่ถูกต้อง', 'err')
            else:
                ex('update users set pw=? where id=?', (generate_password_hash(pw), u['id']))
                flash('ตั้งรหัสผ่านใหม่เรียบร้อยแล้ว เข้าสู่ระบบได้เลยค่ะ', 'ok')
                return redirect(url_for('auth.login'))
    return render_template('auth.html', mode='forgot', u=u, email_val=email_val)


@bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    flash('ออกจากระบบเรียบร้อยแล้วค่ะ', 'ok')
    return redirect(url_for('auth.login'))