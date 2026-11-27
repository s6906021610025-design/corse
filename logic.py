"""ตรรกะล้วน ๆ: เวลาชน, เกรด, ตารางเรียน, แผนซ่อม (ไม่ผูกกับ Flask)"""
from datetime import date, datetime

DAYS = ['อาทิตย์', 'จันทร์', 'อังคาร', 'พุธ', 'พฤหัสบดี', 'ศุกร์', 'เสาร์']
ORD = [1, 2, 3, 4, 5, 6, 0]
GR = {'A': 4, 'B+': 3.5, 'B': 3, 'C+': 2.5, 'C': 2, 'D+': 1.5, 'D': 1, 'F': 0}
TERMS = {'1': 'เทอม 1', '2': 'เทอม 2', 'S': 'ฤดูร้อน'}
CATS = ['วิชาศึกษาทั่วไป', 'วิชาแกน', 'วิชาเอกบังคับ', 'วิชาเอกเลือก', 'วิชาเสรี']
KINDS = (('mid', 'Midterm'), ('fin', 'Final'))
MON = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.']


def tm(t):
    return int(t[:2]) * 60 + int(t[3:5]) if t else None


def t0(t, d):
    return tm(t) if t else d


def hm(m):
    return f'{m // 60:02d}:{m % 60:02d}'


def ov(a, b, c, d):
    return a < d and c < b


def thdate(s):
    try:
        d = date.fromisoformat(s)
        return f'{d.day} {MON[d.month - 1]} {d.year + 543}'
    except (ValueError, TypeError):
        return s or ''


def lab(c):
    return f"{c['code']}{' ' + c['title'] if c['title'] else ''} ({'AB'[c['slot']]})"


def study_mood(week_min, goal_h):
    goal_min = max(1.0, float(goal_h or 10) * 60.0)
    pct = (float(week_min or 0) / goal_min) * 100.0
    if pct >= 100:
        return dict(badge='ทะลุเป้าแล้ว 🏆', pct=round(pct, 1))
    if pct >= 70:
        return dict(badge='ใกล้ถึงเป้าแล้ว 🔥', pct=round(pct, 1))
    if pct >= 35:
        return dict(badge='กำลังไปได้สวย 💜', pct=round(pct, 1))
    return dict(badge='เริ่มต้นดีมาก ✨', pct=round(pct, 1))


def conflicts(cs):
    """คืน (id วิชาที่เรียนชน, {(id, 'mid'|'fin')} ที่สอบชน, ข้อความเตือน)"""
    cl, ex_set, msg = set(), set(), []
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            if (
                a['day'] is not None
                and a['day'] == b['day']
                and a['st']
                and a['en']
                and b['st']
                and b['en']
                and ov(tm(a['st']), tm(a['en']), tm(b['st']), tm(b['en']))
            ):
                cl |= {a['id'], b['id']}
                msg.append(f"เรียนชนกัน: {lab(a)} กับ {lab(b)} วัน{DAYS[a['day']]}")
            if a['code'] == b['code'] and a['slot'] == b['slot']:
                continue
            for k, name in KINDS:
                d = a[k + '_d']
                if d and d == b[k + '_d'] and ov(
                    t0(a[k + '_s'], 0),
                    t0(a[k + '_e'], 1440),
                    t0(b[k + '_s'], 0),
                    t0(b[k + '_e'], 1440),
                ):
                    ex_set |= {(a['id'], k), (b['id'], k)}
                    msg.append(f"สอบ {name} ชนกัน: {lab(a)} กับ {lab(b)} วันที่ {thdate(d)}")
    return cl, ex_set, msg


def exam_list(cs, clash=()):
    out, seen = [], set()
    for c in cs:
        for k, name in KINDS:
            d = c[k + '_d']
            if not d or (c['slot'], c['code'], k, d) in seen:
                continue
            seen.add((c['slot'], c['code'], k, d))
            s, e = c[k + '_s'] or '', c[k + '_e'] or ''
            try:
                dt = datetime.fromisoformat(f"{d}T{s or '00:00'}")
            except ValueError:
                continue
            out.append(
                dict(
                    cid=c['id'],
                    slot=c['slot'],
                    code=c['code'],
                    title=c['title'],
                    kind=name,
                    d=d,
                    s=s,
                    e=e,
                    dt=dt,
                    iso=dt.strftime('%Y-%m-%dT%H:%M'),
                    cr=c['credits'],
                    bad=(c['id'], k) in clash,
                )
            )
    return sorted(out, key=lambda x: x['dt'])


def build_grid(cs, cl):
    ev = [c for c in cs if c['day'] is not None and c['st'] and c['en']]
    if not ev:
        return None
    mn, mx, H = 480, 1080, 44
    for c in ev:
        mn = min(mn, tm(c['st']) // 60 * 60)
        mx = max(mx, -(-tm(c['en']) // 60) * 60)
    hrs = [hm(mn + i * 60) for i in range((mx - mn) // 60)]
    cols = [
        (
            d,
            [
                dict(
                    code=c['code'],
                    title=c['title'],
                    st=c['st'],
                    en=c['en'],
                    k=c['id'] % 6,
                    bad=c['id'] in cl,
                    top=round((tm(c['st']) - mn) / 60 * H),
                    h=max(22, round((tm(c['en']) - tm(c['st'])) / 60 * H) - 2),
                )
                for c in ev
                if c['day'] == d
            ],
        )
        for d in ORD
    ]
    return dict(hrs=hrs, height=len(hrs) * H, cols=cols)


def honor(name, t, gx, tc, tp, rem):
    if not tc:
        return None
    if gx >= t and not rem:
        return dict(ok=True, text=f'{name} ({t}): ถึงเกณฑ์แล้ว')
    if not rem:
        return dict(ok=False, text=f'{name} ({t}): หน่วยกิตครบแล้ว แต่ GPAX ยังไม่ถึงเกณฑ์')
    need = (t * (tc + rem) - tp) / rem
    if need > 4:
        return dict(ok=False, text=f'{name} ({t}): ต้องได้เฉลี่ย {need:.2f} ในอีก {rem:g} หน่วยกิต เป็นไปไม่ได้แล้ว')
    if need <= 0:
        return dict(ok=True, text=f'{name} ({t}): ได้แน่นอนแล้ว แม้วิชาที่เหลือจะได้ 0')
    return dict(
        ok=None,
        text=f'{name} ({t}): ต้องได้เฉลี่ย {need:.2f} ในอีก {rem:g} หน่วยกิต '
        f'(GPAX ตอนนี้ขาดอีก {max(0, t - gx):.2f})',
    )


def calc(cs, prof, term):
    acc, P, C, earn = {}, 0, 0, 0
    for c in cs:
        g = c['grade']
        if g:
            a = acc.setdefault(c['term'], [0, 0])
            a[0] += GR[g] * c['credits']
            a[1] += c['credits']
            P += GR[g] * c['credits']
            C += c['credits']
            if g != 'F':
                earn += c['credits']
    by = {k: (a[0] / a[1] if a[1] else None) for k, a in acc.items()}
    base_cr = (prof['cr'] if prof and prof['cr'] is not None else 0)
    base_gpa = (prof['gpa'] if prof and prof['gpa'] is not None else 0)
    tot_cr = (prof['tot'] if prof and prof['tot'] is not None else 130)
    t1 = (prof['t1'] if prof and prof['t1'] is not None else 3.6)
    t2 = (prof['t2'] if prof and prof['t2'] is not None else 3.25)

    tp = base_cr * base_gpa + P
    tc = base_cr + C
    gx = tp / tc if tc else None
    rem = max(0, tot_cr - base_cr - earn)
    hon = (
        [
            honor('เกียรตินิยมอันดับ 1', t1, gx, tc, tp, rem),
            honor('เกียรตินิยมอันดับ 2', t2, gx, tc, tp, rem),
        ]
        if tc
        else []
    )
    return dict(
        term=by.get(term),
        term_cr=acc.get(term, [0, 0])[1],
        by=by,
        gpax=gx,
        earned=earn,
        rem=rem,
        graded=C,
        honors=[h for h in hon if h],
    )


def sched(items, busy, days, h0, h1, hpc):
    """จัดเวลาเรียนซ่อม/ทบทวนลงช่องว่าง (ครั้งละไม่เกิน 2 ชม.)"""
    out, used = [], {}
    fits = lambda d, a, b: all(not ov(a, b, x[0], x[1]) for x in busy.get(d, []) + used.get(d, []))
    for c in items:
        need, k, g, res = int(round(c['credits'] * hpc * 60)), 0, 0, []
        while need > 0 and g < 300:
            g += 1
            d = days[k % len(days)]
            k += 1
            ln = min(120, need)
            a = h0 * 60
            while a + ln <= h1 * 60:
                if fits(d, a, a + ln):
                    used.setdefault(d, []).append((a, a + ln))
                    res.append((d, a, a + ln))
                    need -= ln
                    break
                a += 30
        res.sort(key=lambda x: (ORD.index(x[0]), x[1]))
        out.append(dict(c=c, res=[f'{DAYS[d]} {hm(a)}-{hm(b)}' for d, a, b in res], left=need / 60))
    return out