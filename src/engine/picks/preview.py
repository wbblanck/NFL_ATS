"""Provisional picks for games that have not locked yet, from the LATEST captured market.

Not a final prediction: nothing is written to predictions.csv. The official, immutable
pick is made by lock-run 15-25 min before each lock, when the market may differ.
"""
from __future__ import annotations

import datetime as dt
import statistics

import polars as pl

from engine import config
from engine.data import league_lines, store
from engine.models.margin_dist import MarginDist
from engine.picks import default_picks, final
from engine.picks.grading import is_half_point


def latest_market(game_ids: set[str]) -> dict[str, dict]:
    rows = [r for r in store.read_rows(config.path("lines") / "market_captures.csv")
            if r.get("status") == "ok" and r.get("game_id") in game_ids]
    out = {}
    for g in game_ids:
        rs = [r for r in rows if r["game_id"] == g]
        if not rs:
            continue
        t = max(r["captured_at"] for r in rs)
        pts = [float(r["home_spread"]) for r in rs if r["captured_at"] == t]
        pin = [float(r["home_spread"]) for r in rs if r["captured_at"] == t and r["book"] == "pinnacle"]
        out[g] = {"median": statistics.median(pts), "n_books": len(pts), "captured_at": t,
                  "pinnacle": pin[0] if pin else None}
    return out


def _projections(proj_games, season, week, games, v3=None, names=None):
    """Tracked projection for display: proj-players-v3 when its inputs load, else v1. Returns
    game_id -> (Projection, version, flags, explanation, v1 Projection)."""
    if proj_games is None:
        return {}
    import sys
    from engine.models import projection as P
    rt = P.fit(proj_games, season * 25 + week, season, final.PROJ_H, final.PROJ_LAM)
    feats, m = {}, None
    if v3 is not None:
        try:
            got = v3([g["game_id"] for g in games])
            m = got["model"]
            feats = {(r["game_id"], r["team"]): r for r in got["features"].iter_rows(named=True)}
        except Exception as e:
            print("proj-players-v3 unavailable for preview:", repr(e), file=sys.stderr)
    from engine.picks import explain
    out = {}
    for g in games:
        try:
            h, a = P.FRANCHISE.get(g["home_team"], g["home_team"]), P.FRANCHISE.get(g["away_team"], g["away_team"])
            q = rt.rates(h, a)
        except Exception:
            continue
        fh, fa = feats.get((g["game_id"], h)), feats.get((g["game_id"], a))
        pr1 = P.Projection(P.points_pmf(q["home_td"], q["home_fg"], rt.p_xp, rt.p_2),
                           P.points_pmf(q["away_td"], q["away_fg"], rt.p_xp, rt.p_2))     # v1, for the hybrid
        version, flags, used = final.PROJ_VERSION, [], False
        if m is not None and fh is not None and fa is not None and all(
                f[c] is not None for f in (fh, fa) for c in m["features"]):
            from engine.models import players_v3_live as L
            q = {"home_td": q["home_td"] * L.multiplier(fh, m, "td"), "home_fg": q["home_fg"] * L.multiplier(fh, m, "fg"),
                 "away_td": q["away_td"] * L.multiplier(fa, m, "td"), "away_fg": q["away_fg"] * L.multiplier(fa, m, "fg")}
            version, used = L.VERSION, True
            if not (fh.get("injury_status_published") and fa.get("injury_status_published")):
                flags.append("INJ_STATUS_MISSING")
        pr = P.Projection(P.points_pmf(q["home_td"], q["home_fg"], rt.p_xp, rt.p_2),
                          P.points_pmf(q["away_td"], q["away_fg"], rt.p_xp, rt.p_2))
        try:
            hs_, as_ = pr.mean_scores()
            if used and names:
                fh, fa = ({**f, "starter_name": names.get(f.get("starter"))} for f in (fh, fa))
            why = explain.game(rt, h, a, fh if used else None, fa if used else None, m if used else None,
                               shown=(round(hs_, 1), round(as_, 1)))
        except Exception as e:
            print("projection explanation unavailable:", repr(e), file=sys.stderr)
            why = None
        out[g["game_id"]] = (pr, version, flags, why, pr1)
    return out


def build(sched: pl.DataFrame, season: int, week: int, now: dt.datetime | None = None, proj_games=None,
          v3=None, names=None) -> list[dict]:
    now = now or dt.datetime.now(dt.timezone.utc)
    wk = sched.filter((pl.col("season") == season) & (pl.col("week") == week)).sort("kickoff_utc")
    ll = {r["game_id"]: float(r["spread"]) for r in league_lines.load()}
    finals = {r["game_id"]: r for r in store.read_rows(final.predictions_path())}
    stood = default_picks.standing(set(finals), now)
    mk = latest_market(set(wk["game_id"].to_list()))
    dist, _ = final.fit_dist(sched, now)
    tdist = final.fit_total_dist(sched, now)
    shadow = None if dist is None else MarginDist(kind=final.SHADOW).fit(dist.c, dist.m)
    projs = _projections(proj_games, season, week, wk.to_dicts(), v3, names)
    rec_v1 = {r["game_id"]: r.get("proj_pick") or None for r in store.read_rows(final.projections_path())
              if (r.get("model_version") or final.PROJ_VERSION) == final.PROJ_VERSION}
    out = []
    for g in wk.to_dicts():
        gid = g["game_id"]
        base = {"game_id": gid, "away": g["away_team"], "home": g["home_team"],
                "kickoff_utc": g["kickoff_utc"].isoformat(), "league_line": ll.get(gid),
                "away_score": g.get("away_score"), "home_score": g.get("home_score")}
        got = projs.get(gid)
        if got is not None:
            pr, version, pflags, why, pr1 = got
            hs, as_ = pr.mean_scores()
            line = ll.get(gid)
            pp = pr.p_home_cover(line) if line is not None and is_half_point(line) else None
            p1 = pr1.p_home_cover(line) if line is not None and is_half_point(line) else None
            base["v1_pick"] = None if p1 is None else (g["home_team"] if p1 > 0.5 else g["away_team"])
            base.update(proj_home=round(hs, 1), proj_away=round(as_, 1), proj_version=version,
                        proj_flags=";".join(pflags), proj_why=why,
                        proj_pick=None if pp is None else (g["home_team"] if pp > 0.5 else g["away_team"]))
        if gid in finals:
            f = finals[gid]
            if gid in rec_v1:
                base["v1_pick"] = rec_v1[gid]          # the v1 pick recorded at lock
            base["keynum_pick"] = f.get("shadow_pick_keynum") or None   # the key-number pick recorded at lock
            out.append({**base, "status": "final", "market": f["market_at_lock"], "drift": f["drift"],
                        "p_home": f["p_home_cover"], "p_away": f["p_away_cover"], "pick": f["pick_team"],
                        "flags": f["flags"], "market_time": f["created_at"]})
            continue
        if gid in stood:                               # locked with no final pick: the default saved before lock stands
            f = stood[gid]
            ph = float(f["p_home_cover"]) if f["p_home_cover"] else None
            out.append({**base, "status": "default", "league_line": float(f["league_line"]), "market": float(f["market"]),
                        "drift": float(f["drift"]), "p_home": ph, "p_away": None if ph is None else 1 - ph,
                        "pick": f["pick_team"], "flags": f["flags"], "market_time": f["market_captured_at"]})
            continue
        if g["kickoff_utc"] <= now:
            out.append({**base, "status": "started_no_final_pick", "market": None, "drift": None,
                        "p_home": None, "p_away": None, "pick": None, "flags": "NO_FINAL_PICK", "market_time": None})
            continue
        m = mk.get(gid)
        total = g.get("total_line")
        use_t = tdist is not None and total is not None
        prob = (lambda a, b, T=total: tdist.cover_probs(a, b, T)) if use_t else dist
        mk_in = None if not m else (m["pinnacle"] if m["pinnacle"] is not None else m["median"])
        d = final.decide(ll.get(gid), mk_in, None, prob)
        flags = [x for x in d["flags"].split(";") if x] + ["PROVISIONAL"]
        pick = None if d["pick"] is None else (g["home_team"] if d["pick"] == "home" else g["away_team"])
        # Key-number (tracked, never the pick): same rule as final.py's shadow column, on the provisional market.
        line_used = d.get("line_used")
        if shadow is not None and mk_in is not None and line_used is not None and is_half_point(float(line_used)):
            base["keynum_pick"] = g["home_team"] if shadow.cover_probs(mk_in, line_used)[0] > 0.5 else g["away_team"]
        if m and m["pinnacle"] is None:
            flags.append("MARKET_MEDIAN_FALLBACK")
        out.append({**base, "status": "provisional", "market": mk_in,
                    "market_books": m["n_books"] if m else 0, "pinnacle": m["pinnacle"] if m else None,
                    "drift": d["drift"], "p_home": d["p_home"], "p_away": d["p_away"], "pick": pick,
                    "flags": ";".join(flags), "market_time": m["captured_at"] if m else None, "total": total})
    return out


def write_md(rows: list[dict], season: int, week: int) -> str:
    L = [f"# Preview — {season} week {week}\n",
         f"Generated {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}. **Provisional** rows use the "
         "latest captured market and can change: the official pick is made at lock and archived in predictions.csv.\n",
         "| Game | Kickoff (UTC) | League line (home) | Market (home) | Drift | P(home)/P(away) | Pick | Status |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ph = "—" if r["p_home"] in (None, "", "UNAVAILABLE") else f"{float(r['p_home']):.3f}/{float(r['p_away']):.3f}"
        L.append(f"| {r['away']} @ {r['home']} | {r['kickoff_utc'][:16]} | {r['league_line'] if r['league_line'] is not None else 'MISSING'} | "
                 f"{r['market'] if r['market'] not in (None, '') else '—'} | {r['drift'] if r['drift'] not in (None, '') else '—'} | "
                 f"{ph} | **{r['pick'] or '—'}** | {r['status']} |")
    p = config.path("predictions") / f"preview_{season}_w{int(week):02d}.md"
    p.write_text("\n".join(L) + "\n")
    return str(p)
