#!/usr/bin/env bash
# Install the modules of this repository in fresh databases, run their tests, the
# JavaScript unit tests included, and take the modules off again. Twice:
#   alone   pan_timesheets with nothing but what it needs
#   with    everything here, with Sales, Attendances, the timesheet entries of time
#           off, and the helpdesk and timer of the OCA
#
# A test that is skipped fails the run: Odoo skips the JavaScript tests in
# silence when there is no Chrome.
#
# Docker only: the official Odoo image, plus Chrome and python3-websocket, which
# that image does not have. They go in an image of our own on top of it, built
# the first time and used again after.
# RUNS="alone": only that one.
# ODOO_IMAGE / PG_IMAGE override the images (e.g. a registry mirror).
# OCA_HELPDESK / OCA_TIMESHEET: checkouts to use instead of the commits below.
# CI_NAME: the name its containers and network start with.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
# Chrome for Testing keeps every version, so what CI tests with does not move.
chrome="159.0.8154.112"
chrome_sha256="6b10f4a9d82f26bff4c2ad4884f3ff955245de7cd8c9ec0745eee485fdd2f4eb"
# The modules of the OCA we stand next to, at a commit: what CI tests with does not move.
oca_helpdesk="8f86e2e38f6be385eda91988886b9ffb423623c4"
oca_timesheet="24ded29877facc95bb5f8964c396eb83971d2310"
# Chrome for Testing has no build for Linux on arm.
export DOCKER_DEFAULT_PLATFORM="${DOCKER_DEFAULT_PLATFORM:-linux/amd64}"

work="$(mktemp -d)"
net="${CI_NAME:-open-timesheets-ci}-$$"
cleanup() {
  docker rm -f -v "$net-odoo" "$net-db" >/dev/null 2>&1 || true
  docker volume rm "$net-data" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT

# clone REPOSITORY COMMIT: of the OCA; prints the folder.
clone() {
  local to="$work/oca-$1"
  git init -q "$to"
  git -C "$to" fetch -q --depth 1 "https://github.com/OCA/$1" "$2"
  git -C "$to" checkout -q FETCH_HEAD
  echo "$to"
}

# The Odoo image with Chrome, by name: another base, Chrome or recipe is another name.
image_with_chrome() {
  local base="$1" context="$work/image" tag
  mkdir "$context"
  cat >"$context/Dockerfile" <<DOCKERFILE
FROM $base
USER root
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends python3-websocket \
    fonts-liberation libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 \
    libcairo2 libcups2t64 libdbus-1-3 libexpat1 libgbm1 libglib2.0-0t64 libnspr4 libnss3 \
    libpango-1.0-0 libudev1 libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 \
    libxkbcommon0 libxrandr2 >/dev/null && rm -rf /var/lib/apt/lists/*
COPY chrome-linux64 /opt/chrome
RUN ln -s /opt/chrome/chrome /usr/local/bin/google-chrome
USER odoo
DOCKERFILE
  docker image inspect "$base" >/dev/null 2>&1 || docker pull -q "$base" >&2
  tag="$( (docker image inspect -f '{{.Id}}' "$base"; echo "$chrome"; cat "$context/Dockerfile") | cksum | cut -d' ' -f1)"
  tag="open-timesheets-ci:$tag"
  if ! docker image inspect "$tag" >/dev/null 2>&1; then
    echo "Building $tag: $base with Chrome $chrome" >&2
    curl -fsSL --retry 3 -o "$work/chrome.zip" \
      "https://storage.googleapis.com/chrome-for-testing-public/$chrome/linux64/chrome-linux64.zip"
    python3 - "$work/chrome.zip" "$chrome_sha256" <<'PYTHON'
import hashlib, sys
got = hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()
sys.exit(None if got == sys.argv[2] else f"Chrome's zip has sha256 {got}, not {sys.argv[2]}.")
PYTHON
    unzip -q "$work/chrome.zip" -d "$context"
    docker build -q -t "$tag" "$context" >&2
  fi
  echo "$tag"
}

image="$(image_with_chrome "${ODOO_IMAGE:-odoo:19.0}")"
helpdesk="${OCA_HELPDESK:-$(clone helpdesk "$oca_helpdesk")}"
timesheet="${OCA_TIMESHEET:-$(clone timesheet "$oca_timesheet")}"
docker network create "$net" >/dev/null
docker run -d --name "$net-db" --network "$net" \
  -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo -e POSTGRES_DB=postgres "${PG_IMAGE:-postgres:16}" \
  -c fsync=off -c full_page_writes=off >/dev/null
for _ in $(seq 1 30); do docker exec "$net-db" pg_isready -U odoo >/dev/null 2>&1 && break; sleep 1; done

# odoo DATABASE ARGS...: ARGS as for odoo-bin, `shell` first when it is a shell.
odoo() {
  local db="$1" command=()
  shift
  [[ "$1" == shell ]] && { command=(shell); shift; }
  # The image's entrypoint takes the database from HOST / USER / PASSWORD and waits for it.
  docker run --rm -i --name "$net-odoo" --network "$net" -v "$here:/mnt/extra-addons:ro" \
    -v "$helpdesk:/mnt/oca-helpdesk:ro" -v "$timesheet:/mnt/oca-timesheet:ro" -v "$net-data:/var/lib/odoo" -e HOST="$net-db" -e USER=odoo -e PASSWORD=odoo "$image" \
    odoo "${command[@]}" -d "$db" --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons,/mnt/oca-helpdesk,/mnt/oca-timesheet "$@"
}
fail() { echo "FAILED: $1"; exit 1; }

# run NAME INSTALL OURS: install, test and uninstall in a database of its own.
run() {
  local name="$1" install="$2" ours="$3" db="ci_$1" log="$work/$1.log" code=0 summary bad module ran
  echo "== $name: $install"
  odoo "$db" -i "$install" --test-enable --test-tags="/${ours//,/,/}" --stop-after-init --log-level=test \
    </dev/null 2>&1 | tee "$log" || code=$?
  summary="$(grep -E "[0-9]+ failed, [0-9]+ error\(s\) of [0-9]+ tests" "$log" | tail -1 || true)"
  echo "summary $name: ${summary:-none}"
  [[ -n "$summary" ]] || fail "no test summary, the tests did not run (exit code $code)."
  [[ "$summary" =~ \ 0\ failed,\ 0\ error ]] || fail "tests failed."
  (( code == 0 )) || fail "Odoo stopped with exit code $code."
  bad="$(grep -E "odoo\.addons\.[a-z0-9_.]+: skipped " "$log" || true)"
  [[ -z "$bad" ]] || { echo "$bad"; fail "tests were skipped."; }
  for module in ${ours//,/ }; do
    grep -qE "odoo\.addons\.$module\.tests\..*Starting " "$log" || fail "no test of $module ran."
    # A module with JavaScript tests has to show that Chrome ran them, and how many.
    if compgen -G "$here/$module/static/tests/*" >/dev/null; then
      ran="$(grep -E "odoo\.addons\.$module\.tests\..*\[HOOT\] Passed [1-9][0-9]* tests?" "$log" | grep -oE "Passed [0-9]+ tests?" | paste -sd, || true)"
      [[ -n "$ran" ]] || fail "no JavaScript test of $module ran."
      echo "$module JavaScript: $ran"
    fi
  done
  # With work that is open: an approved week, and a timer that runs, on a ticket where there are tickets. The app
  # takes its other parts with it.
  odoo "$db" shell --no-http --log-level=info <<'PYTHON' >"$log" 2>&1 || { cat "$log"; fail "uninstall stopped."; }
from datetime import timedelta
from odoo import fields
admin = env.ref("base.user_admin")
env = env(user=admin, su=False)
employee = env["hr.employee"].search([("user_id", "=", admin.id)], limit=1) or env["hr.employee"].create({"name": "CI", "user_id": admin.id})
project = env["project.project"].create({"name": "CI"})
Week, Timer, Line = env["pan.timesheet.week"], env["pan.timesheet.timer"], env["account.analytic.line"]
last_week = fields.Date.today() - timedelta(days=7)
line = Line.create({"employee_id": employee.id, "project_id": project.id, "date": last_week, "unit_amount": 3})
row = next(p for p in Week.get_team(str(last_week))["people"] if p["id"] == employee.id)
assert Week.approve_week(str(last_week), [{"id": employee.id, "seen": row["seen"]}])["approved"] == 1
env.company.pan_remind_employee = True
if "helpdesk.ticket" in env:
    admin.sudo().group_ids += env.ref("helpdesk_mgmt.group_helpdesk_manager")
    team = env["helpdesk.ticket.team"].create({"name": "CI", "allow_timesheet": True})
    ticket = env["helpdesk.ticket"].create({"name": "CI", "description": "CI", "team_id": team.id, "project_id": project.id})
    timer = Timer.start_timer(source={"model": "helpdesk.ticket", "id": ticket.id})["timer"]
    assert timer["source"]["id"] == ticket.id
else:
    timer = Timer.start_timer(project.id)["timer"]
Timer.sudo().browse(timer["id"]).started_on -= timedelta(hours=2)
assert line.pan_approval_state == "approved"
env.cr.commit()
env["ir.module.module"].sudo().search([("name", "=", "pan_timesheets")]).button_immediate_uninstall()
env = env(cr=env.registry.cursor())
env.cr.execute("SELECT count(*) FROM ir_module_module WHERE name LIKE 'pan_timesheets%' AND state != 'uninstalled'")
left = env.cr.fetchone()[0]
for query in (
    "SELECT count(*) FROM ir_model WHERE model LIKE 'pan.timesheet%'",
    "SELECT count(*) FROM ir_model_fields WHERE name LIKE 'pan\\_%'",
    "SELECT count(*) FROM information_schema.tables WHERE table_name LIKE 'pan_timesheet%'",
    "SELECT count(*) FROM information_schema.columns WHERE column_name LIKE 'pan\\_%'",
    "SELECT count(*) FROM ir_cron WHERE cron_name LIKE 'Timesheets: send%'",
    "SELECT count(*) FROM mail_template WHERE name::text LIKE '%Timesheets: reminder%'",
    "SELECT count(*) FROM ir_ui_menu WHERE name->>'en_US' IN ('My Week', 'Approvals')",
    "SELECT count(*) FROM ir_ui_view WHERE arch_db::text LIKE '%pan\\_approval%'",
):
    env.cr.execute(query)
    found = env.cr.fetchone()[0]
    if found:
        print("LEFT BEHIND", found, query)
        left += found
env.cr.execute("SELECT unit_amount FROM account_analytic_line WHERE project_id = %s ORDER BY unit_amount", [project.id])
hours = [round(row[0], 1) for row in env.cr.fetchall()]
if hours != [2.0, 3.0]:
    print("LEFT BEHIND: the hours are", hours)
    left += 1
env.cr.close()
print("UNINSTALLED" if not left else "NOT CLEAN")
PYTHON
  bad="$(grep -E " (WARNING|ERROR|CRITICAL) |LEFT BEHIND|NOT CLEAN|Traceback|Error:" "$log" || true)"
  [[ -z "$bad" ]] && grep -q "^.*UNINSTALLED" "$log" || { echo "$bad"; tail -20 "$log"; fail "the uninstall was not clean."; }
  echo "uninstall $name: clean"
}

runs="${RUNS:-alone with}"
[[ " $runs " != *" alone "* ]] || run alone pan_timesheets pan_timesheets
[[ " $runs " != *" with "* ]] || run with \
  pan_timesheets,pan_timesheets_sale,project_timesheet_holidays,helpdesk_mgmt_timesheet,hr_attendance,hr_timesheet_attendance \
  pan_timesheets,pan_timesheets_sale,pan_timesheets_time_control,pan_timesheets_helpdesk,pan_timesheets_attendance
