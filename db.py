"""ชั้นฐานข้อมูล SQLite (ใช้ไลบรารีมาตรฐาน ไม่ต้องติดตั้งเพิ่ม)"""
import sqlite3
from flask import current_app, g

SCHEMA = """
create table if not exists users(
  id integer primary key, email text unique not null, pw text not null,
  question text not null, answer text not null);
create table if not exists profiles(
  user_id integer, slot integer, uni text default '', fac text default '', maj text default '',
  cr real default 0, gpa real default 0, tot real default 130, t1 real default 3.6, t2 real default 3.25,
  primary key(user_id, slot));
create table if not exists courses(
  id integer primary key, user_id integer not null, slot integer not null,
  code text not null, title text default '', cat text default '', term text default '1',
  credits real default 3, day integer, st text default '', en text default '',
  mid_d text default '', mid_s text default '', mid_e text default '',
  fin_d text default '', fin_s text default '', fin_e text default '',
  grade text default '', retake text default '');
create table if not exists prefs(user_id integer, key text, value text, primary key(user_id, key));
create table if not exists history(
  id integer primary key, user_id integer, ts integer, slot integer, uni text,
  term text, gpa real, gpax real, n integer);
create table if not exists catalog_faculties(
  id integer primary key autoincrement,
  fac text not null,
  maj text not null,
  unique(fac, maj)
);
create table if not exists catalog_unis(
  id integer primary key autoincrement,
  group_name text not null default 'มหาวิทยาลัยทั่วไป',
  uni_name text unique not null
);
create table if not exists feedbacks(
  id integer primary key autoincrement,
  user_id integer,
  rating integer not null,
  comment text,
  contact_info text,
  created_at timestamp default current_timestamp
);
create table if not exists tasks(
  id integer primary key, user_id integer, title text not null, course text default '',
  due text default '', prio integer default 1, done integer default 0);
create table if not exists studylog(
  id integer primary key, user_id integer, day text, course text default '',
  minutes integer, note text default '');
"""


def db():
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"])
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        g.db = conn
    return g.db


def close_db(_=None):
    d = g.pop("db", None)
    if d:
        d.close()


# เพิ่มฟังก์ชันจัดการมหาวิทยาลัยที่เพิ่มใหม่
def add_uni(uni_name, group_name="มหาวิทยาลัยทั่วไป"):
    uni_name = (uni_name or "").strip()
    group_name = (group_name or "มหาวิทยาลัยทั่วไป").strip() or "มหาวิทยาลัยทั่วไป"
    if uni_name:
        ex(
            "insert or ignore into catalog_unis(group_name, uni_name) values(?, ?)",
            (group_name, uni_name),
        )


def get_custom_unis():
    rows = q("select group_name, uni_name from catalog_unis order by id asc")
    grouped = {}
    all_custom = []
    for r in rows:
        g_name = r["group_name"] or "มหาวิทยาลัยทั่วไป"
        u_name = r["uni_name"]
        grouped.setdefault(g_name, [])
        if u_name not in grouped[g_name]:
            grouped[g_name].append(u_name)
        if u_name not in all_custom:
            all_custom.append(u_name)
    return grouped, all_custom

    try:
        conn.execute("alter table courses add column acad_year text default '2569'")
    except sqlite3.OperationalError:
        pass

def init_db():
    conn = db()
    conn.executescript(SCHEMA)
    from data import MAJORS
    for f, ms in MAJORS.items():
        for m in ms:
            conn.execute(
                "insert or ignore into catalog_faculties(fac, maj) values(?, ?)",
                (f, m),
            )
    conn.commit()


def q(sql, a=()):
    return [dict(r) for r in db().execute(sql, a).fetchall()]


def q1(sql, a=()):
    r = db().execute(sql, a).fetchone()
    return dict(r) if r else None


def ex(sql, a=()):
    c = db().execute(sql, a)
    db().commit()
    return c.lastrowid


def pref(uid, k, d=None):
    r = q1("select value from prefs where user_id=? and key=?", (uid, k))
    return r["value"] if r else d


def set_pref(uid, k, v):
    ex(
        "insert into prefs values(?,?,?) on conflict(user_id,key) do update set value=excluded.value",
        (uid, k, str(v)),
    )


def profiles(uid):
    rows = {r["slot"]: r for r in q("select * from profiles where user_id=?", (uid,))}
    for s in (0, 1):
        if s not in rows:
            ex("insert into profiles(user_id,slot) values(?,?)", (uid, s))
    return [q1("select * from profiles where user_id=? and slot=?", (uid, s)) for s in (0, 1)]


def courses(uid, slot=None):
    if slot is None:
        return q("select * from courses where user_id=? order by id", (uid,))
    return q("select * from courses where user_id=? and slot=? order by id", (uid, slot))


def add_catalog(fac, maj):
    fac, maj = (fac or "").strip(), (maj or "").strip()
    if fac and maj:
        ex("insert or ignore into catalog_faculties(fac, maj) values(?, ?)", (fac, maj))


def add_faculty(fac, maj):
    add_catalog(fac, maj)


def get_catalog():
    out = {}
    for r in q("select fac, maj from catalog_faculties order by id desc"):
        out.setdefault(r["fac"], [])
        if r["maj"] not in out[r["fac"]]:
            out[r["fac"]].append(r["maj"])
    return out


def add_feedback(user_id, rating, comment, contact_info):
    ex(
        "insert into feedbacks (user_id, rating, comment, contact_info) values (?, ?, ?, ?)",
        (user_id, rating, comment, contact_info),
    )


def get_recent_feedbacks(limit=10):
    return q("select * from feedbacks order by id desc limit ?", (max(1, int(limit)),))