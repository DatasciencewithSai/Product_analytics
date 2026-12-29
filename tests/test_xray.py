from product_analytics.xray import STEPS, xray


def counted(dot: dict, retries: bool, repeats: bool, clock: bool, backend: bool) -> bool:
    """The same rule xray/app.js uses to decide where a dot goes."""
    if dot["kind"] == "hidden":
        return backend
    if (retries and dot["kind"] == "retry") or (repeats and dot["kind"] != "good"):
        return False
    return bool(dot["this_week"] if clock else dot["device_says_this_week"])


def test_the_dots_add_up_to_the_count_for_every_combination(con):
    x = xray(con)
    dots = [dict(zip(x["columns"], d, strict=True)) for d in x["dots"]]
    assert len(x["counts"]) == 2 ** len(STEPS)
    for key, count in x["counts"].items():
        on = [c == "1" for c in key]
        for platform in ("ios", "android", "web"):
            n = sum(d["platform"] == platform and counted(d, *on) for d in dots)
            assert n == count[platform], (key, platform)


def test_all_steps_on_gives_the_true_count_and_all_off_does_not(con):
    x = xray(con)
    assert x["counts"]["1111"] == x["truth"]
    assert x["counts"]["0000"]["change"] - x["truth"]["change"] > 0.3


def test_removed_dots_name_the_event_that_was_kept(con):
    x = xray(con)
    dots = [dict(zip(x["columns"], d, strict=True)) for d in x["dots"]]
    repeats = [d for d in dots if d["kind"] == "repeat"]
    assert repeats
    assert all(d["kept"] != d["event_id"] for d in repeats)
