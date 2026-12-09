"""
The Sync now pipeline on the Warehouse page: five boxes joined by arrows, redrawn while the ETL runs.

    1 Changes   ->  2 Bronze   ->  3 Silver   ->  4 Gold        ->  5 Check
      PostgreSQL      raw copy       staging        star schema       audit log

etl.run_sync(progress=tracker) reports every stage as 'running', 'done', 'skipped' or 'failed'.
Tracker keeps those states (and marks a stage that never started after a failure 'not-run');
html() turns them into the boxes (the styles are .pipe-* in app/style.css). Before a sync,
idle() gives the boxes their resting state.
"""
import time
from html import escape

from app import etl

# (title, what the stage holds, layer colour in style.css, icon while the stage is idle)
STAGES = [("Changes", "PostgreSQL", "source", "database"),
          ("Bronze", "raw copy", "bronze", "inventory_2"),
          ("Silver", "staging", "silver", "cleaning_services"),
          ("Gold", "star schema", "gold", "star"),
          ("Check", "audit log", "check", "fact_check")]
STATE_ICONS = {"waiting": "schedule", "running": "progress_activity", "done": "check_circle",
               "skipped": "skip_next", "failed": "error", "not-run": "block"}
REACHED = ("done", "skipped", "failed")      # the sync got to these stages

# the tables the stages write, read from the SQL files the sync runs
SILVER = [t for t in map(etl.target, etl.statements(etl.SQL_DIR / "02_staging.sql")) if t.startswith("stg_")]
GOLD = [etl.target(s) for s in etl.statements(etl.SQL_DIR / "03_refresh_star_schema.sql")]


def idle(now=None):
    """The boxes before a sync: what each stage holds. now = etl.state(), or None when it is unknown."""
    details = [f"{now['pg_applications'] + now['pg_submissions']:,} applications" if now else "2 schemas",
               f"{len(etl.SOURCES)} tables", f"{len(SILVER)} tables",
               f"{now['fact_rows']:,} fact rows" if now else f"{len(GOLD)} tables", "etl.sync_log"]
    return [{"state": "idle", "detail": detail, "seconds": None} for detail in details]


def html(stages):
    """The five boxes and the arrows between them, as HTML for st.html()."""
    parts = []
    for number, (stage, (title, what, layer, icon)) in enumerate(zip(stages, STAGES), start=1):
        state = stage["state"]
        if number > 1:                    # the arrow into this stage: red while the data flows into it,
            came = stages[number - 2]["state"] in REACHED                 # black once it has passed
            flow = "active" if state == "running" else "passed" if came and state in REACHED else ""
            parts.append(f'<span class="pipe-icon pipe-arrow {flow}">arrow_forward</span>')
        detail = stage["detail"] if len(stage["detail"]) <= 90 else stage["detail"][:87] + "..."
        seconds = f'{stage["seconds"]:.1f} s' if state in ("done", "failed") and stage["seconds"] is not None else ""
        parts.append(
            f'<div class="pipe-step {state} {layer}">'
            f'<div class="pipe-top"><span class="pipe-num">{number}</span><span class="pipe-title">{title}</span>'
            f'<span class="pipe-icon pipe-state">{STATE_ICONS.get(state, icon)}</span></div>'
            f'<div class="pipe-what">{what}</div>'
            f'<div class="pipe-detail">{escape(detail).replace("_", "_<wbr>")}</div>'     # long names wrap at _
            f'<div class="pipe-time">{seconds}</div></div>')
    # pipe-frame lets style.css size the boxes by the width of the card, not of the window
    return '<div class="pipe-frame"><div class="pipeline">' + "".join(parts) + "</div></div>"


class Tracker:
    """Follows one sync and redraws the boxes at every step:
        tracker = Tracker(board.html)          (board = st.empty())
        etl.run_sync(progress=tracker)
    Afterwards tracker.stages holds the final state, so the page can draw it again later."""

    def __init__(self, draw):
        self.draw = draw
        self.stages = [{"state": "waiting", "detail": "waiting", "seconds": None} for _ in STAGES]
        self.started = {}                      # stage number -> when it started running
        self.last = time.perf_counter()        # when the last stage finished
        draw(html(self.stages))

    def __call__(self, number, state, detail=""):
        """run_sync() calls this: stage `number` is now running, done, skipped or failed."""
        stage, now = self.stages[number - 1], time.perf_counter()
        if state == "running":
            self.started.setdefault(number, now)
        else:                                  # finished: the time since it started (or since the last stage)
            stage["seconds"] = now - self.started.get(number, self.last)
            self.last = now
        stage.update(state=state, detail=detail)
        if number == len(STAGES):              # the last stage: a stage that was never reached did not run
            for other in self.stages:
                if other["state"] == "waiting":
                    other.update(state="not-run", detail="not run")
        self.draw(html(self.stages))
