"""
Re-calculate auto attendance when biometric punches reach ERPNext late.

HRMS marks a shift's attendance once "Last Sync of Checkin" passes the shift's
actual end. On this site that marker moves forward every hour on its own, whether
or not the biometric system has pushed the day's punches. A punch that arrives
after that finds the attendance already made: HRMS sets skip_auto_attendance = 1
on it and never uses it again, so the day stays Absent or short of hours.
Deleting the attendance does not help: the next run rebuilds it from the punches
that were used before, and the late ones stay skipped.

Every hour (at :30, between HRMS's own hourly runs) this job finds punches that
are not linked to any attendance and were created after the auto attendance of
their day. For each such employee-day it:

  1. cancels that attendance (it stays as a cancelled record, with a comment),
  2. clears skip_auto_attendance and the attendance link on the day's punches,
     and re-reads their shift from the employee's current shift (so all of the
     day's punches are on one shift),
  3. runs the Shift Type's auto attendance, so the day is rebuilt from all of
     its punches with the shift's current settings.

Left alone: attendance from a Leave Application or an Attendance Request,
attendance created by any user other than Administrator, statuses other than
Present / Absent / Half Day, shifts without auto attendance, holidays the shift
does not mark, and late punches that cannot change the day (they fall between
the first and last punch already counted).

No email or notification is sent.

Loop guard: only punches created after the attendance count, so once a day is
rebuilt (or rebuilding fails and HRMS marks it Absent again) it is not picked
again. Re-run by hand for older dates:

    bench --site <site> execute custom_app.tasks.reprocess_late_checkins.run \
        --kwargs "{'from_date': '2026-12-01', 'to_date': '2026-12-17', 'dry_run': 1}"

include_rebuilt=1 (by hand only) also takes days whose attendance was rebuilt
after the late punch arrived, e.g. when someone deleted it. It drops the loop
guard, so never put it in the scheduler.
"""

from collections import defaultdict

import frappe
from frappe.utils import add_days, cint, get_datetime, getdate, nowdate

# How far back the hourly run looks for late punches, by punch time.
LOOKBACK_DAYS = 7

AUTO_STATUSES = ("Present", "Absent", "Half Day")
AUTO_OWNER = "Administrator"

# With these two settings HRMS uses only the first and the last punch of the day,
# so a late punch between them cannot change the result.
ALTERNATING = "Alternating entries as IN and OUT during the same shift"
FIRST_IN_LAST_OUT = "First Check-in and Last Check-out"


def run_hourly():
	"""Scheduler entry point (hooks.py, cron "30 * * * *")."""
	run()


def run(from_date=None, to_date=None, dry_run=False, include_rebuilt=False):
	"""
	Find late punches between from_date and to_date (by punch time) and rebuild
	the attendance of each employee-day they belong to.

	Defaults: the last LOOKBACK_DAYS days up to today.
	dry_run: only report what would be rebuilt; change nothing.
	include_rebuilt: also take days whose attendance was made after the late
	    punch arrived. For a manual run only (see the module docstring).

	Returns a list of dicts, one per employee-day, for bench execute / logs.
	"""
	dry_run = cint(dry_run)
	include_rebuilt = cint(include_rebuilt)
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or add_days(to_date, -LOOKBACK_DAYS))

	punches = get_unlinked_punches(from_date, to_date)
	if not punches:
		return []

	keys = {(p.employee, get_datetime(p.shift_start).date()) for p in punches}
	attendance = get_attendance(keys)
	shifts = get_shifts({p.shift for p in punches})

	picked = pick_days(punches, attendance, shifts, include_rebuilt=include_rebuilt)
	picked = [day for day in picked if should_mark(shifts[day["shift"]], day["employee"], day["date"])]

	if dry_run or not picked:
		return picked

	to_process = set()
	for day in picked:
		try:
			frappe.db.savepoint("late_checkin_day")
			to_process.update(reset_day(day))
		except Exception:
			frappe.db.rollback(save_point="late_checkin_day")
			day["error"] = True
			frappe.log_error(
				title=f"Late punch re-process failed: {day['employee']} {day['date']}",
				message=frappe.get_traceback(),
			)

	# Keep the cancel + reset even if rebuilding fails below: HRMS's own hourly
	# run then rebuilds these days from all their punches.
	frappe.db.commit()  # nosemgrep

	for shift in sorted(to_process):
		try:
			frappe.get_doc("Shift Type", shift).process_auto_attendance()
		except Exception:
			frappe.log_error(
				title=f"Late punch re-process: Mark Attendance failed for {shift}",
				message=frappe.get_traceback(),
			)

	return picked


def get_unlinked_punches(from_date, to_date):
	return frappe.get_all(
		"Employee Checkin",
		filters={
			"time": ["between", [f"{from_date} 00:00:00", f"{to_date} 23:59:59"]],
			"attendance": ["is", "not set"],
			"shift": ["is", "set"],
			"shift_start": ["is", "set"],
			"offshift": 0,
		},
		fields=["name", "employee", "time", "creation", "shift", "shift_start", "shift_actual_end"],
		order_by="employee, time",
	)


def get_attendance(keys):
	"""Submitted attendance for the (employee, date) pairs, keyed by the pair."""
	if not keys:
		return {}

	employees = sorted({employee for employee, _ in keys})
	dates = sorted({date for _, date in keys})
	rows = frappe.get_all(
		"Attendance",
		filters={
			"employee": ["in", employees],
			"attendance_date": ["in", dates],
			"docstatus": 1,
		},
		fields=[
			"name",
			"employee",
			"attendance_date",
			"status",
			"owner",
			"creation",
			"in_time",
			"out_time",
			"leave_application",
			"attendance_request",
		],
	)
	found = defaultdict(list)
	for row in rows:
		key = (row.employee, getdate(row.attendance_date))
		if key in keys:
			found[key].append(row)
	return found


def get_shifts(names):
	shifts = {}
	for name in names:
		# Not the cached doc: last_sync_of_checkin changes every hour.
		shift = frappe.get_doc("Shift Type", name)
		if (
			cint(shift.enable_auto_attendance)
			and shift.process_attendance_after
			and shift.last_sync_of_checkin
		):
			shifts[name] = shift
	return shifts


def pick_days(punches, attendance, shifts, include_rebuilt=False):
	"""
	Decide which employee-days to rebuild. Plain data in, plain data out, so it
	can be tested without a site.

	punches:    unlinked Employee Checkins (name, employee, time, creation,
	            shift, shift_start, shift_actual_end)
	attendance: {(employee, date): [submitted Attendance rows]}
	shifts:     {shift name: Shift Type} for shifts with auto attendance on
	"""
	by_day = defaultdict(list)
	for punch in punches:
		by_day[(punch.employee, get_datetime(punch.shift_start).date())].append(punch)

	picked = []
	for (employee, date), day_punches in sorted(by_day.items(), key=lambda item: (item[0][1], item[0][0])):
		# Every punch's shift must have auto attendance on, and HRMS must already
		# have passed it; otherwise HRMS will use these punches itself.
		if not all(
			p.shift in shifts
			and get_datetime(p.shift_actual_end) < get_datetime(shifts[p.shift].last_sync_of_checkin)
			for p in day_punches
		):
			continue
		shift_name = day_punches[0].shift
		shift = shifts[shift_name]

		rows = attendance.get((employee, date)) or []
		if len(rows) != 1:
			continue  # none: HRMS will mark it; more than one: leave for a person
		row = rows[0]
		if not is_auto_attendance(row):
			continue

		made = get_datetime(row.creation)
		late = [p for p in day_punches if include_rebuilt or get_datetime(p.creation) > made]
		if not late:
			continue

		if not changes_the_day(late, row, shift):
			continue

		picked.append(
			{
				"employee": employee,
				"date": date,
				"shift": shift_name,
				"attendance": row.name,
				"status": row.status,
				"late_punches": [p.name for p in late],
			}
		)
	return picked


def is_auto_attendance(row):
	return (
		row.owner == AUTO_OWNER
		and not row.leave_application
		and not row.attendance_request
		and row.status in AUTO_STATUSES
	)


def changes_the_day(late, row, shift):
	"""False only when HRMS would give the same result with the late punches."""
	if (
		shift.determine_check_in_and_check_out != ALTERNATING
		or shift.working_hours_calculation_based_on != FIRST_IN_LAST_OUT
	):
		return True
	if not (row.in_time and row.out_time):
		return True
	first, last = get_datetime(row.in_time), get_datetime(row.out_time)
	return any(not first <= get_datetime(p.time) <= last for p in late)


def should_mark(shift, employee, date):
	"""Skip holidays the shift does not mark: rebuilding would leave no attendance."""
	return shift.should_mark_attendance(employee, date)


def reset_day(day):
	attendance = frappe.get_doc("Attendance", day["attendance"])
	attendance.flags.ignore_permissions = True
	attendance.cancel()
	attendance.add_comment(
		"Comment",
		text=(
			"Cancelled automatically: biometric punches reached ERPNext after this record was made "
			f"({', '.join(day['late_punches'])}). The day was re-calculated from all punches."
		),
	)

	# All of the day's punches, including the ones cancel() just unlinked.
	names = frappe.get_all(
		"Employee Checkin",
		filters={
			"employee": day["employee"],
			"shift_start": ["between", [f"{day['date']} 00:00:00", f"{day['date']} 23:59:59"]],
			"attendance": ["is", "not set"],
		},
		pluck="name",
	)

	# Re-read each punch's shift from the employee's current assignment, as HRMS
	# does whenever a punch is saved. Without this, a punch that arrived after HR
	# changed the employee's shift sits on a different shift from the rest of the
	# day; HRMS then builds the day from one group and skips the other.
	shifts = set()
	for name in names:
		log = frappe.get_doc("Employee Checkin", name)
		log.attendance = None
		log.skip_auto_attendance = 0
		log.fetch_shift()
		log.db_update()
		if log.shift:
			shifts.add(log.shift)
	return shifts
