"""Simulate 26 weeks of a subscription app, including the ways real telemetry goes wrong.

Writes what a real company would have: client events (one Parquet file per received day) and backend
tables. Also writes truth.json, which the pipeline never reads. Only the tests do.
"""

from __future__ import annotations

import json
import shutil
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

START = pd.Timestamp("2026-01-05")  # a Monday
DAYS = 182
DAY = 86_400
PLATFORMS = np.array(["ios", "android", "web"])
CHANNELS = np.array(["organic", "paid_search", "referral", "paid_social", "invite"])
COUNTRIES = np.array(["US", "GB", "CA", "AU"])


@dataclass(frozen=True)
class World:
    """Everything that is true in the simulated world."""

    seed: int = 7
    scale: float = 2.5  # 1.0 is about 8,000 accounts
    launch_day: int = 91  # shared lists ship to everyone
    bug_days: tuple[int, int] = (119, 133)  # Android 5.2.0 fires invite_sent three times
    ios_missing: float = 0.30  # iOS 5.1.0: share of items added offline, sent without item_count
    ios_fixed_day: int = 112  # iOS 5.1.1 fixes it, for people who update
    campaign_days: tuple[int, int] = (140, 161)  # paid social brings low-intent Android users
    web_blocked: float = 0.18  # web devices whose ad blocker drops every client event
    invite_opened: float = 0.62  # new people who open an invite
    invite_started: float = 0.72  # of those, start creating an account
    invite_finished: float = 0.38  # of those, finish. This is the weak step.
    tap_rate: float = 0.080  # chance per active day of tapping Share
    send_rate: float = 0.62  # of taps, invites sent
    collab_retention: float = 0.65  # a shared list cuts the daily risk of leaving to this share


def simulate(out: Path, world: World = World()) -> dict:
    rng = np.random.default_rng(world.seed)
    cap = 60_000
    u = {
        "created": np.zeros(cap),
        "start_day": np.full(cap, 10**6),
        "platform": np.zeros(cap, int),
        "channel": np.zeros(cap, int),
        "country": np.zeros(cap, int),
        "device": np.zeros(cap, int),
        "freq": np.zeros(cap),
        "risk": np.zeros(cap),
        "alive": np.zeros(cap, bool),
        "internal": np.zeros(cap, bool),
        "collab": np.zeros(cap, bool),
        "plan": np.zeros(cap, int),  # 0 free, 1 trial, 2 monthly, 3 annual, 4 family
        "plan_day": np.zeros(cap, int),
        "has_list": np.zeros(cap, bool),
    }
    n = 0
    device_platform: list[int] = []
    events: dict[str, list] = defaultdict(list)
    subs: list[tuple] = []
    shares: list[dict] = []

    def new_devices(platform: np.ndarray) -> np.ndarray:
        first = len(device_platform)
        device_platform.extend(platform.tolist())
        return np.arange(first, first + len(platform))

    def emit(name, ts, device, user=None, prop=None):
        ts = np.atleast_1d(np.asarray(ts, float))
        size = len(ts)
        user = np.full(size, -1) if user is None else np.broadcast_to(user, size)
        prop = np.full(size, None, object) if prop is None else np.asarray(prop, object)
        events[name].append((ts, np.broadcast_to(device, size), user, np.broadcast_to(prop, size)))

    def add_users(created, start_day, platform, channel, device):
        nonlocal n
        k = len(created)
        ids = np.arange(n, n + k)
        n += k
        low = channel == 3
        u["created"][ids] = created
        u["start_day"][ids] = start_day
        u["platform"][ids] = platform
        u["channel"][ids] = channel
        u["country"][ids] = rng.choice(4, k, p=[0.62, 0.17, 0.12, 0.09])
        u["device"][ids] = device
        u["freq"][ids] = rng.beta(2.0, 3.6, k) * np.where(low, 0.5, 1.0)
        u["risk"][ids] = rng.gamma(2.0, 0.0055, k) * np.where(low, 2.2, 1.0)
        u["alive"][ids] = True
        return ids

    for day in range(DAYS):
        t0 = day * DAY
        weekend = (day % 7) >= 5

        # New people arrive. Some never finish signing up.
        rates = [40.0, 15.0, 7.0, 0.0]
        if world.campaign_days[0] <= day < world.campaign_days[1]:
            rates[3] = 55.0
        volume = world.scale * (1.15 if weekend else 0.95)
        channel = np.repeat(np.arange(4), rng.poisson(np.array(rates) * volume))
        k = len(channel)
        platform = np.where(
            channel == 3,
            rng.choice(3, k, p=[0.12, 0.80, 0.08]),
            rng.choice(3, k, p=[0.42, 0.33, 0.25]),
        )
        device = new_devices(platform)
        ts = t0 + rng.uniform(7, 21, k) * 3600
        emit("app_opened", ts, device)
        started = rng.random(k) < 0.80
        emit("signup_started", ts[started] + 20, device[started])
        done = started & (rng.random(k) < 0.78)
        created = ts[done] + 75
        ids = add_users(created, day, platform[done], channel[done], device[done])
        emit("signup_completed", created, device[done], ids)
        if day == 0:  # employees test the product and must not count as customers
            u["internal"][ids[:12]] = True
            u["freq"][ids[:12]], u["risk"][ids[:12]] = 0.97, 0

        # Who is active today?
        live = np.flatnonzero(u["alive"][:n] & (u["start_day"][:n] <= day))
        fresh = u["created"][live] >= t0
        active = live[(rng.random(len(live)) < u["freq"][live] * (1.1 if weekend else 1.0)) | fresh]
        sessions = np.where(u["internal"][active], 5, 1 + rng.poisson(0.35, len(active)))
        who = np.repeat(active, sessions)
        start = t0 + rng.uniform(7, 22.5, len(who)) * 3600
        start = np.maximum(start, u["created"][who] + 15)
        dev = u["device"][who]
        emit("app_opened", start, dev, who)

        first = ~u["has_list"][who] & (rng.random(len(who)) < 0.8)
        makes_list = first | (rng.random(len(who)) < 0.08)
        emit("list_created", start[makes_list] + 25, dev[makes_list], who[makes_list])
        u["has_list"][who[makes_list]] = True
        adds = u["has_list"][who] & (rng.random(len(who)) < 0.78)
        emit(
            "items_added",
            start[adds] + rng.uniform(40, 400, adds.sum()),
            dev[adds],
            who[adds],
            1 + rng.poisson(4, adds.sum()),
        )

        # Paywall, trial, plan changes. The backend records these, so they are complete.
        sees = (rng.random(len(who)) < 0.07) & (u["plan"][who] == 0)
        emit("paywall_viewed", start[sees] + 420, dev[sees], who[sees])
        for i, at in zip(who[sees], start[sees], strict=True):
            if u["plan"][i] == 0 and not u["internal"][i] and rng.random() < 0.16:
                u["plan"][i], u["plan_day"][i] = 1, day
                subs.append((i, at + 450, "trial", "trial", 0.0))
        for i in np.flatnonzero((u["plan"][:n] == 1) & (u["plan_day"][:n] == day - 14)):
            at = t0 + 6 * 3600
            if u["alive"][i] and rng.random() < 0.55:
                annual = rng.random() < 0.35
                u["plan"][i] = 3 if annual else 2
                name, mrr = ("annual", 3.33) if annual else ("monthly", 4.99)
                subs.append((i, at, "active", name, mrr))
            else:
                u["plan"][i] = 0
                subs.append((i, at, "expired", "none", 0.0))
        since = day - u["plan_day"][:n]
        paying = (u["plan"][:n] == 2) | (u["plan"][:n] == 4)
        for i in np.flatnonzero(paying & (since > 14) & (since % 30 == 14)):
            at = t0 + 6 * 3600
            if not u["alive"][i] or rng.random() < 0.03:
                u["plan"][i] = 0
                subs.append((i, at, "cancelled", "none", 0.0))
            elif u["plan"][i] == 2 and u["collab"][i] and rng.random() < 0.25:
                u["plan"][i] = 4
                subs.append((i, at, "active", "family", 7.99))

        # The feature. Engaged users share more, so sharers would have stayed longer anyway.
        if day >= world.launch_day:
            novelty = 1 + 1.2 * np.exp(-(day - world.launch_day) / 7)
            p = world.tap_rate * novelty * (0.4 + 1.8 * u["freq"][active])
            taps_today = (rng.random(len(active)) < p) & ~u["internal"][active]
            taps = active[taps_today]
            tap_ts = start[np.cumsum(sessions) - 1][taps_today] + 480  # late in their last session
            emit("share_tapped", tap_ts, u["device"][taps], taps)
            for i, at in zip(taps, tap_ts, strict=True):
                if rng.random() >= world.send_rate:
                    continue
                sid = f"s_{len(shares):06d}"
                sent = at + 30
                emit("invite_sent", sent, u["device"][i], i, sid)
                share = {
                    "share_id": sid,
                    "inviter": i,
                    "platform": PLATFORMS[u["platform"][i]],
                    "created": sent,
                    "accepted": None,
                    "invitee": None,
                }
                shares.append(share)
                opened = sent + rng.exponential(9 * 3600) + 60
                if rng.random() < 0.25:  # the invited person already has the app
                    j = int(rng.choice(live))
                    if j == i or rng.random() >= 0.80:
                        continue
                    emit("invite_opened", opened, u["device"][j], j, sid)
                    if rng.random() < 0.88:
                        share["accepted"], share["invitee"] = opened + 20, j
                        emit("invite_accepted", opened + 20, u["device"][j], j, sid)
                        u["collab"][[i, j]] = True
                elif rng.random() < world.invite_opened:
                    where = rng.choice(3, 1, p=[0.38, 0.27, 0.35])
                    d = new_devices(where)
                    emit("invite_opened", opened, d, None, sid)
                    if rng.random() >= world.invite_started:
                        continue
                    emit("signup_started", opened + 25, d, None, sid)
                    if rng.random() >= world.invite_finished:
                        continue
                    done_ts = opened + 160
                    if done_ts >= DAYS * DAY:
                        continue
                    j = add_users(
                        np.array([done_ts]),
                        max(int(done_ts // DAY), day + 1),
                        where,
                        np.array([4]),
                        d,
                    )
                    emit("signup_completed", done_ts, d, j)
                    emit("invite_accepted", done_ts + 5, d, j, sid)
                    share["accepted"], share["invitee"] = done_ts + 5, int(j[0])
                    u["collab"][[i, int(j[0])]] = True

        # Some people leave for good, mostly in their first week.
        age = day - u["created"][live] // DAY
        risk = u["risk"][live] * np.where(age < 7, 5.0, np.where(age < 28, 1.8, 0.8))
        risk = risk * np.where(u["collab"][live], world.collab_retention, 1.0)
        u["alive"][live[rng.random(len(live)) < risk]] = False

    raw, truth = _break_telemetry(events, np.array(device_platform), world, rng)
    _write(out, raw, u, n, subs, shares)
    end = DAYS * DAY
    truth |= {
        "world": asdict(world),
        "accounts": int((u["created"][:n] < end).sum()),
        "shares": int(sum(s["created"] < end for s in shares)),
        "accepted": int(sum(s["accepted"] is not None and s["accepted"] < end for s in shares)),
    }
    (out / "truth.json").write_text(json.dumps(truth, indent=2) + "\n")
    return truth


def _break_telemetry(events, device_platform, world, rng):
    """Turn what happened into what the server received."""
    frames = []
    for name, chunks in events.items():
        ts, device, user, prop = (np.concatenate([c[i] for c in chunks]) for i in range(4))
        frames.append(
            pd.DataFrame(
                {"event_name": name, "true_ts": ts, "device": device, "user": user, "prop": prop}
            )
        )
    df = pd.concat(frames, ignore_index=True)
    df = df[df.true_ts < DAYS * DAY].sort_values("true_ts", kind="stable").reset_index(drop=True)
    platform = device_platform[df.device]
    df["platform"] = PLATFORMS[platform]
    happened = df.groupby("event_name").size().to_dict()

    # App versions. Not everyone updates.
    day = (df.true_ts // DAY).to_numpy()
    updates = rng.random(len(device_platform))[df.device] < 0.85
    version = np.where(day >= world.launch_day, "5.1.0", "5.0.0").astype(object)
    android = (platform == 1) & updates
    version[android & (day >= world.bug_days[0])] = "5.2.0"
    version[android & (day >= world.bug_days[1])] = "5.2.1"
    version[(platform == 0) & updates & (day >= world.ios_fixed_day)] = "5.1.1"
    df["app_version"] = version

    # 1. Ad blockers: these devices never report anything.
    blocked = (device_platform == 2) & (rng.random(len(device_platform)) < world.web_blocked)
    lost = blocked[df.device]
    df = df[~lost].reset_index(drop=True)
    delivered = df.groupby("event_name").size().to_dict()

    # 2. The Android bug: two extra fires, each with its own event_id.
    bug = df[(df.event_name == "invite_sent") & (df.app_version == "5.2.0")]
    extra = pd.concat([bug.assign(true_ts=bug.true_ts + s) for s in (0.4, 0.9)])
    df = pd.concat([df, extra], ignore_index=True)
    df["event_id"] = [f"e_{i:08d}" for i in range(len(df))]

    # 3. Offline phones send late, and some device clocks are wrong by hours or days.
    late = np.where(rng.random(len(df)) < 0.02, rng.uniform(1, 96, len(df)) * 3600, 0)
    sent = df.true_ts + 1 + late
    clock = np.where(
        rng.random(len(device_platform)) < 0.01, rng.uniform(-72, 72, len(device_platform)), 0
    )
    skew = clock[df.device] * 3600
    df["client_ts"], df["sent_ts"] = df.true_ts + skew, sent + skew
    df["received_ts"] = sent + rng.exponential(0.4, len(df))

    # 4. iOS 5.1.0 forgets a required property when the phone is offline.
    items = df.event_name == "items_added"
    bad = items & (df.platform == "ios") & (df.app_version == "5.1.0")
    bad &= rng.random(len(df)) < world.ios_missing
    has_share = df.prop.notna() & ~items
    df["properties"] = "{}"
    good = items & ~bad
    df.loc[good, "properties"] = [f'{{"item_count": {c}}}' for c in df.prop[good]]
    df.loc[has_share, "properties"] = [f'{{"share_id": "{s}"}}' for s in df.prop[has_share]]

    # 5. Network retries deliver the same event twice.
    retry = df[rng.random(len(df)) < 0.012].copy()
    retry["received_ts"] += rng.uniform(1, 1800, len(retry))
    df = pd.concat([df, retry], ignore_index=True)

    df["device_id"] = [f"d_{d:06d}" for d in df.device]
    df["user_id"] = [None if x < 0 else f"u_{x:06d}" for x in df.user]
    for c in ("client_ts", "sent_ts", "received_ts"):
        df[c] = _clock(df[c])
    cols = "event_id event_name client_ts sent_ts received_ts device_id user_id platform"
    truth = {
        "events_happened": happened,
        "events_delivered": delivered,
        "bug_extra_fires": len(extra),
        "network_retries": len(retry),
        "missing_property": int(bad.sum()),
        "missing_property_rows": int(
            (df.event_name.eq("items_added") & df.properties.eq("{}")).sum()
        ),
    }
    return df[[*cols.split(), "app_version", "properties"]], truth


def _clock(seconds) -> np.ndarray:
    ts = START + pd.to_timedelta(np.round(np.asarray(seconds, float), 3), unit="s")
    return pd.Series(ts).astype("datetime64[us]").to_numpy()


def _write(out: Path, raw: pd.DataFrame, u: dict, n: int, subs: list, shares: list) -> None:
    shutil.rmtree(out, ignore_errors=True)
    (out / "events").mkdir(parents=True)
    raw = raw.sort_values("received_ts", kind="stable")
    for day, part in raw.groupby(raw.received_ts.dt.strftime("%Y-%m-%d")):
        part.to_parquet(out / "events" / f"{day}.parquet", index=False)
    pd.DataFrame(
        {
            "user_id": [f"u_{i:06d}" for i in range(n)],
            "created_at": _clock(u["created"][:n]),
            "signup_platform": PLATFORMS[u["platform"][:n]],
            "channel": CHANNELS[u["channel"][:n]],
            "country": COUNTRIES[u["country"][:n]],
            "is_internal": u["internal"][:n],
        }
    ).to_parquet(out / "accounts.parquet", index=False)
    s = pd.DataFrame(subs, columns=["user", "ts", "status", "plan", "mrr"])
    s = s[s.ts < DAYS * DAY]
    pd.DataFrame(
        {
            "user_id": [f"u_{i:06d}" for i in s.user],
            "changed_at": _clock(s.ts),
            "status": s.status.to_numpy(),
            "plan": s.plan.to_numpy(),
            "mrr": s.mrr.to_numpy(),
        }
    ).to_parquet(out / "subscription_changes.parquet", index=False)
    s = pd.DataFrame(shares)
    s.loc[s.accepted >= DAYS * DAY, ["accepted", "invitee"]] = None  # hasn't happened yet
    pd.DataFrame(
        {
            "share_id": s.share_id,
            "inviter_user_id": [f"u_{i:06d}" for i in s.inviter],
            "platform": s.platform,
            "created_at": _clock(s.created),
            "accepted_at": _clock(s.accepted),
            "invitee_user_id": [None if pd.isna(i) else f"u_{int(i):06d}" for i in s.invitee],
        }
    ).to_parquet(out / "list_shares.parquet", index=False)
