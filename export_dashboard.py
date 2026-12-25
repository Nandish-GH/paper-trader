"""Export only approved public metrics from the private trial state."""
import json
from pathlib import Path

state = json.loads(Path("state.json").read_text())
peak, drawdown = 100.0, 0.0
points = []
for row in state["points"]:
    equity = row["equity"]
    peak = max(peak, equity)
    drawdown = max(drawdown, (peak - equity) / peak * 100)
    points.append(dict(time=row["time"], portfolio=round(equity - 100, 2),
                       spy=None if row["spy"] is None else round(row["spy"] - 100, 2)))
summary = dict(points=points, last_scan=state["scan"], end=state["end"],
               last_data_refresh=state.get("last_data_refresh"), feed_health=state.get("feed_health"),
               enabled=state["enabled"], fills=len(state["fills"]),
               drawdown=round(drawdown, 2), ranked_entries_since=state.get("ranked_entries_since"))
Path("dashboard/summary.json").write_text(json.dumps(summary, allow_nan=False) + "\n")
