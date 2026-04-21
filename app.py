from flask import Flask, render_template, redirect, url_for, flash, request
import sqlite3
from datetime import datetime

app = Flask(__name__)
app.secret_key = "attendance-secret-key"

DB_NAME = "attendance.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

#DB初期化
def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_code TEXT NOT NULL,
            event_type TEXT NOT NULL,
            event_time TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()

def get_today_events(employee_code):
    today = datetime.now().strftime("%Y-%m-%d")
    return get_events_by_date(today, employee_code)

#勤怠状況取得
def get_events_by_date(target_date, employee_code):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT *
        FROM attendance_events
        WHERE substr(event_time, 1, 10) = ?
          AND employee_code = ?
        ORDER BY event_time ASC
    """, (target_date, employee_code))

    events = cur.fetchall()
    conn.close()
    return events

def get_current_status(events):
    if not events:
        return "未出勤"

    last_event = events[-1]["event_type"]

    if last_event == "clock_in":
        return "勤務中"
    elif last_event == "break_start":
        return "休憩中"
    elif last_event == "break_end":
        return "勤務中"
    elif last_event == "outing_start":
        return "中抜け中"
    elif last_event == "outing_end":
        return "勤務中"
    elif last_event == "clock_out":
        return "退勤済み"

    return "不明"

#勤怠保存
def save_event(employee_code, event_type):
    conn = get_connection()
    cur = conn.cursor()

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cur.execute("""
        INSERT INTO attendance_events (employee_code, event_type, event_time)
        VALUES (?, ?, ?)
    """, (employee_code, event_type, now))

    conn.commit()
    conn.close()

# 打刻取り消し
def delete_today_events():
    conn = get_connection()
    cur = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")

    cur.execute("""
        DELETE FROM attendance_events
        WHERE substr(event_time, 1, 10) = ?
    """, (today,))

    conn.commit()
    conn.close()


def delete_last_event():
    conn = get_connection()
    cur = conn.cursor()

    today = datetime.now().strftime("%Y-%m-%d")

    cur.execute("""
        SELECT id
        FROM attendance_events
        WHERE substr(event_time, 1, 10) = ?
        ORDER BY event_time DESC
        LIMIT 1
    """, (today,))

    row = cur.fetchone()

    if row:
        cur.execute("""
            DELETE FROM attendance_events
            WHERE id = ?
        """, (row["id"],))
        conn.commit()

    conn.close()
    return row is not None

def get_event_by_id(event_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT *
        FROM attendance_events
        WHERE id = ?
    """, (event_id,))

    event = cur.fetchone()
    conn.close()
    return event    

def delete_event_by_id(event_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM attendance_events
        WHERE id = ?
    """, (event_id,))

    deleted_count = cur.rowcount

    conn.commit()
    conn.close()

    return deleted_count > 0

def update_event_time(event_id, new_event_time):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE attendance_events
        SET event_time = ?
        WHERE id = ?
    """, (new_event_time, event_id))

    updated_count = cur.rowcount

    conn.commit()
    conn.close()

    return updated_count > 0

def get_allowed_actions(status):
    if status == "未出勤":
        return ["clock_in"]
    elif status == "勤務中":
        return ["clock_out", "break_start", "outing_start"]
    elif status == "休憩中":
        return ["break_end"]
    elif status == "中抜け中":
        return ["outing_end"]
    elif status == "退勤済み":
        return []
    return []


def can_do_action(status, action):
    allowed_actions = get_allowed_actions(status)
    return action in allowed_actions


def parse_dt(dt_str):
    return datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")


def calc_minutes_between(start_str, end_str):
    start_dt = parse_dt(start_str)
    end_dt = parse_dt(end_str)
    diff = end_dt - start_dt
    return int(diff.total_seconds() // 60)


def calc_work_summary(events):
    clock_in_time = None
    clock_out_time = None

    break_total = 0
    outing_total = 0

    break_start_time = None
    outing_start_time = None

    for event in events:
        event_type = event["event_type"]
        event_time = event["event_time"]

        if event_type == "clock_in":
            clock_in_time = event_time

        elif event_type == "clock_out":
            clock_out_time = event_time

        elif event_type == "break_start":
            break_start_time = event_time

        elif event_type == "break_end" and break_start_time:
            break_total += calc_minutes_between(break_start_time, event_time)
            break_start_time = None

        elif event_type == "outing_start":
            outing_start_time = event_time

        elif event_type == "outing_end" and outing_start_time:
            outing_total += calc_minutes_between(outing_start_time, event_time)
            outing_start_time = None

    total_work = 0

    if clock_in_time:
        end_time = clock_out_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        total_work = calc_minutes_between(clock_in_time, end_time)

    actual_work = total_work - break_total - outing_total
    if actual_work < 0:
        actual_work = 0

    return {
        "total_work": total_work,
        "break_total": break_total,
        "outing_total": outing_total,
        "actual_work": actual_work
    }

def calc_work_summary_from_events(events):
    clock_in_time = None
    clock_out_time = None

    break_total = 0
    outing_total = 0

    break_start_time = None
    outing_start_time = None

    for event in events:
        event_type = event["event_type"]
        event_time = event["event_time"]

        if event_type == "clock_in":
            clock_in_time = event_time

        elif event_type == "clock_out":
            clock_out_time = event_time

        elif event_type == "break_start":
            break_start_time = event_time

        elif event_type == "break_end" and break_start_time:
            break_total += calc_minutes_between(break_start_time, event_time)
            break_start_time = None

        elif event_type == "outing_start":
            outing_start_time = event_time

        elif event_type == "outing_end" and outing_start_time:
            outing_total += calc_minutes_between(outing_start_time, event_time)
            outing_start_time = None

    total_work = 0

    if clock_in_time and clock_out_time:
        total_work = calc_minutes_between(clock_in_time, clock_out_time)

    actual_work = total_work - break_total - outing_total
    if actual_work < 0:
        actual_work = 0

    return {
        "clock_in": clock_in_time[11:16] if clock_in_time else "",
        "clock_out": clock_out_time[11:16] if clock_out_time else "",
        "break_total": break_total,
        "outing_total": outing_total,
        "actual_work": actual_work
    }

def get_monthly_records(employee_code):
    conn = get_connection()
    cur = conn.cursor()

    current_month = datetime.now().strftime("%Y-%m")

    cur.execute("""
        SELECT *
        FROM attendance_events
        WHERE substr(event_time, 1, 7) = ?
          AND employee_code = ?
        ORDER BY event_time ASC
    """, (current_month, employee_code))

    rows = cur.fetchall()
    conn.close()

    grouped = {}

    for row in rows:
        work_date = row["event_time"][:10]
        if work_date not in grouped:
            grouped[work_date] = []
        grouped[work_date].append(row)

    result = []

    for work_date, events in grouped.items():
        summary = calc_work_summary_from_events(events)
        result.append({
            "date": work_date,
            "clock_in": summary["clock_in"],
            "clock_out": summary["clock_out"],
            "break_total": summary["break_total"],
            "outing_total": summary["outing_total"],
            "actual_work": summary["actual_work"]
        })

    result.sort(key=lambda x: x["date"])
    return result

    for row in rows:
        work_date = row["event_time"][:10]
        if work_date not in grouped:
            grouped[work_date] = []
        grouped[work_date].append(row)

    result = []

    for work_date, events in grouped.items():
        summary = calc_work_summary_from_events(events)
        result.append({
            "date": work_date,
            "clock_in": summary["clock_in"],
            "clock_out": summary["clock_out"],
            "break_total": summary["break_total"],
            "outing_total": summary["outing_total"],
            "actual_work": summary["actual_work"]
        })

    result.sort(key=lambda x: x["date"])
    return result

def event_type_label(event_type):
    labels = {
        "clock_in": "出勤",
        "clock_out": "退勤",
        "break_start": "休憩開始",
        "break_end": "休憩終了",
        "outing_start": "中抜け開始",
        "outing_end": "中抜け終了"
    }
    return labels.get(event_type, event_type)


def format_minutes(minutes):
    hours = minutes // 60
    mins = minutes % 60
    return f"{hours}時間 {mins}分"

@app.route("/")
def home():
    selected_date = request.args.get("date")
    employee_code = request.args.get("employee_code", "").strip()

    if not selected_date:
        selected_date = datetime.now().strftime("%Y-%m-%d")

    events = []
    status = "社員番号を入力してください"
    allowed_actions = []
    summary = {
        "total_work": 0,
        "break_total": 0,
        "outing_total": 0,
        "actual_work": 0
    }

    if employee_code:
        events = get_events_by_date(selected_date, employee_code)
        status = get_current_status(events)
        allowed_actions = get_allowed_actions(status)
        summary = calc_work_summary(events)

    is_today = selected_date == datetime.now().strftime("%Y-%m-%d")

    return render_template(
        "index.html",
        events=events,
        status=status,
        allowed_actions=allowed_actions,
        summary=summary,
        format_minutes=format_minutes,
        event_type_label=event_type_label,
        selected_date=selected_date,
        is_today=is_today,
        employee_code=employee_code
    )

@app.route("/clock_in", methods=["POST"])
def clock_in():
    employee_code = request.form.get("employee_code", "").strip()

    if not employee_code:
        flash("社員番号を入力してください。")
        return redirect(url_for("home"))

    events = get_today_events(employee_code)
    status = get_current_status(events)

    if not can_do_action(status, "clock_in"):
        flash("現在の状態では出勤打刻はできません。")
        return redirect(url_for("home", employee_code=employee_code))

    save_event(employee_code, "clock_in")
    flash("出勤を打刻しました。")
    return redirect(url_for("home", employee_code=employee_code))

@app.route("/clock_out", methods=["POST"])
def clock_out():
    employee_code = request.form.get("employee_code", "").strip()

    if not employee_code:
        flash("社員番号を入力してください。")
        return redirect(url_for("home"))

    events = get_today_events(employee_code)
    status = get_current_status(events)

    if not can_do_action(status, "clock_out"):
        flash("現在の状態では退勤打刻はできません。")
        return redirect(url_for("home", employee_code=employee_code))

    save_event(employee_code, "clock_out")
    flash("退勤を打刻しました。")
    return redirect(url_for("home", employee_code=employee_code))


@app.route("/break_start", methods=["POST"])
def break_start():
    employee_code = request.form.get("employee_code", "").strip()

    if not employee_code:
        flash("社員番号を入力してください。")
        return redirect(url_for("home"))

    events = get_today_events(employee_code)
    status = get_current_status(events)

    if not can_do_action(status, "break_start"):
        flash("現在の状態では休憩開始できません。")
        return redirect(url_for("home", employee_code=employee_code))

    save_event(employee_code, "break_start")
    flash("休憩開始を打刻しました。")
    return redirect(url_for("home", employee_code=employee_code))


@app.route("/break_end", methods=["POST"])
def break_end():
    employee_code = request.form.get("employee_code", "").strip()

    if not employee_code:
        flash("社員番号を入力してください。")
        return redirect(url_for("home"))

    events = get_today_events(employee_code)
    status = get_current_status(events)

    if not can_do_action(status, "break_end"):
        flash("現在の状態では休憩終了できません。")
        return redirect(url_for("home", employee_code=employee_code))

    save_event(employee_code, "break_end")
    flash("休憩終了を打刻しました。")
    return redirect(url_for("home", employee_code=employee_code))


@app.route("/outing_start", methods=["POST"])
def outing_start():
    employee_code = request.form.get("employee_code", "").strip()

    if not employee_code:
        flash("社員番号を入力してください。")
        return redirect(url_for("home"))

    events = get_today_events(employee_code)
    status = get_current_status(events)

    if not can_do_action(status, "outing_start"):
        flash("現在の状態では中抜け開始できません。")
        return redirect(url_for("home", employee_code=employee_code))

    save_event(employee_code, "outing_start")
    flash("中抜け開始を打刻しました。")
    return redirect(url_for("home", employee_code=employee_code))


@app.route("/outing_end", methods=["POST"])
def outing_end():
    employee_code = request.form.get("employee_code", "").strip()

    if not employee_code:
        flash("社員番号を入力してください。")
        return redirect(url_for("home"))

    events = get_today_events(employee_code)
    status = get_current_status(events)

    if not can_do_action(status, "outing_end"):
        flash("現在の状態では中抜け終了できません。")
        return redirect(url_for("home", employee_code=employee_code))

    save_event(employee_code, "outing_end")
    flash("中抜け終了を打刻しました。")
    return redirect(url_for("home", employee_code=employee_code))

@app.route("/reset_today", methods=["POST"])
def reset_today():
    delete_today_events()
    flash("本日の打刻をリセットしました。")
    return redirect(url_for("home"))

@app.route("/delete_event/<int:event_id>", methods=["POST"])
def delete_event(event_id):
    selected_date = request.form.get("selected_date")
    employee_code = request.form.get("employee_code", "").strip()

    deleted = delete_event_by_id(event_id)

    if deleted:
        flash("打刻を1件削除しました。")
    else:
        flash("対象の打刻が見つかりませんでした。")

    return redirect(url_for("home", date=selected_date, employee_code=employee_code))

@app.route("/undo_last", methods=["POST"])
def undo_last():
    deleted = delete_last_event()

    if deleted:
        flash("最新の打刻を1件取り消しました。")
    else:
        flash("取り消せる打刻がありません。")

    return redirect(url_for("home"))

@app.route("/monthly")
def monthly():
    employee_code = request.args.get("employee_code", "").strip()

    records = []
    if employee_code:
        records = get_monthly_records(employee_code)

    return render_template(
        "monthly.html",
        records=records,
        format_minutes=format_minutes,
        employee_code=employee_code
    )

@app.route("/edit_event/<int:event_id>")
def edit_event(event_id):
    event = get_event_by_id(event_id)

    if not event:
        flash("対象の打刻が見つかりませんでした。")
        return redirect(url_for("home"))

    # HTMLのdatetime-local入力用に変換
    event_dt = datetime.strptime(event["event_time"], "%Y-%m-%d %H:%M:%S")
    event_time_for_input = event_dt.strftime("%Y-%m-%dT%H:%M:%S")

    return render_template(
        "edit_event.html",
        event=event,
        event_type_label=event_type_label,
        event_time_for_input=event_time_for_input
    )

if __name__ == "__main__":
    init_db()
    app.run(debug=True)