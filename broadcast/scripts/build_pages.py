#!/usr/bin/env python3
"""Pre-render the home page and write one shareable page per team. Called by build.py; stdlib only.

The home page is a template (broadcast/templates/index.html) with <!--@name--> markers. The build
fills them with the same content app.js draws, so the page reads fine without JavaScript and search
engines see the results; app.js then redraws the same containers and adds sorting and drop-downs.
"""
from __future__ import annotations

import json
import re
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parents[1]
DIST = HERE / "dist"
SITE = "https://bionanomics.github.io/refintery-rankings/"
CONTACT = "celder@bionanomics.com"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
# Double-elimination bracket: the round a team goes out in fixes its finish (8 alliances).
FINISH = {2: "Tied 7th (out in playoff round 2)", 3: "Tied 5th (out in playoff round 3)", 4: "4th place", 5: "3rd place"}


def short_award(name):
    """'Innovation in Control Award sponsored by nVent' -> 'Innovation in Control Award'."""
    name = re.split(r" (?:sponsored by|in honor of|presented by) ", name)[0]
    name = re.sub(r"^District Championship FIRST Leadership Award Semi-Finalist.*", "FIRST Leadership Award semifinalist", name)
    return name


def e(value):
    return escape(str(value if value is not None else ""))


def ext(url, label, cls=""):
    return f'<a{f" class=\"{cls}\"" if cls else ""} href="{e(url)}" target="_blank" rel="noopener">{e(label)}</a>'


def short(iso):
    try:
        d = date.fromisoformat(iso)
    except ValueError:  # Some sources give a season such as "2025-2026" rather than a day.
        return str(iso)
    return f"{d:%b} {d.day}, {d.year}"


def span(start, end):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    if a == b:
        return short(start)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a:%b} {a.day}–{b.day}, {a.year}"
    return f"{a:%b} {a.day} – {b:%b} {b.day}, {b.year}"


def record(r):
    return f"{r['wins']}-{r['losses']}" + (f"-{r['ties']}" if r["ties"] else "")


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def playoff_result(p):
    if not p:
        return "Not picked for playoffs"
    if p["result"] == "Won event":
        return "Won the event"
    if p["result"] == "Finalist":
        return "Runner-up (lost in the finals)"
    digits = [int(c) for c in p["result"] if c.isdigit()]
    return FINISH.get(digits[0], "Reached playoffs") if digits else "Reached playoffs"


def playoff_role(p):
    if not p or not p.get("alliance"):
        return ""
    seed = f"#{p['alliance']} alliance"
    role = p["role"] or ""
    return f"Captain of the {seed}" if role == "Captain" else f"Backup robot for the {seed}" if role == "Backup" else f"{role[:1].upper()}{role[1:].lower()} of the {seed}"


def logo(logos, number, display, prefix=""):
    mark = next((logos.get(k) for k in ("team", "school") if (logos or {}).get(k, {}).get("file")), None)
    if not mark:
        return f'<span class="logo placeholder" aria-hidden="true">{e(number)}</span>'
    shown = display.get(mark["file"])
    size = f' width="{shown["width"]}" height="{shown["height"]}"' if shown else ""
    return f'<span class="logo{" dark-logo" if mark.get("background") == "dark" else ""}"><img src="{prefix}{e(shown["file"] if shown else mark["file"])}" alt="" loading="lazy" decoding="async"{size}></span>'


def identity_logos(t, display, prefix="", kind=None):
    marks = []
    for kind in (kind,) if kind else ("school", "team"):
        mark = t.get("logos", {}).get(kind)
        if not mark or not mark.get("file"):
            continue
        shown = display.get(mark["file"], {})
        image = f'<span class="logo{(" dark-logo" if mark.get("background") == "dark" else "")}"><img src="{prefix}{e(shown.get("file", mark["file"]))}" alt="{e(mark["label"])}" loading="lazy" decoding="async"></span>'
        name = (t.get("school") or "").split(" / ")[0] if kind == "school" else f'{t["name"]} · {t["number"]}'
        marks.append(f'<figure class="{kind}-identity">{image}<figcaption><strong>{e(name)}</strong><span>{"School / organization" if kind == "school" else "Robotics team"}</span></figcaption></figure>')
    return '<div class="profile-logos">' + ''.join(marks) + '</div>'


def standings_mark(t, display, kind):
    mark = t.get("logos", {}).get(kind)
    if not mark or not mark.get("file") or mark.get("status") != "verified":
        return ""
    shown = display.get(mark["file"])
    size = f' width="{shown["width"]}" height="{shown["height"]}"' if shown else ""
    label = f'{"School" if kind == "school" else "Team"}: {mark["label"]}'
    return f'<span class="logo {kind}-mark{" dark-logo" if mark.get("background") == "dark" else ""}"><img src="{e(shown["file"] if shown else mark["file"])}" alt="{e(label)}" title="{e(label)}" loading="lazy" decoding="async"{size}></span>'


def person_evidence(p):
    status = p.get("status", "")
    if "confirmed" in status:
        parts = ["Confirmed with the team" + (", " + short(p["date"]) if p.get("date") else "")]
    else:
        how = [("historical", "Past role"), ("retrospective", "From a later interview"), ("indexed", "From a search listing"), ("self reported", "Self-reported online")]
        parts = ["As of " + short(p["date"]) if p.get("date") else "Source has no date"]
        parts.extend(label for term, label in how if term in status)
    if p.get("note") and "confirmed" in status:
        parts.append(p["note"])
    elif "confirmed" not in status:
        parts.append("Confirm current role with the team")
    return e(" · ".join(parts))


def people_details(people, gaps=()):
    if not people:
        return ""
    rows = []
    for p in people:
        sources = " · ".join(ext(url, f"source {i + 1}") for i, url in enumerate(p["sourceUrls"]))
        research = p.get("note") and "confirmed" not in p.get("status", "")
        more = f'<details class="person-note"><summary>Source notes</summary><p>{e(p["note"])}</p></details>' if research else ""
        rows.append(f'<li><strong>{e(p["name"])}</strong> · {e(p["role"])}<br><small>{person_evidence(p)} · {sources}</small>{more}</li>')
    note = " ".join(gaps) or "Confirm current captains and coaches with the team before publishing."
    return f'<details open><summary>Coaches, leaders &amp; supporters ({len(people)})</summary><ul class="people">{"".join(rows)}</ul><p class="muted small">{e(note)}</p></details>'


def follow_label(link):
    if link["type"] == "Website":
        return "Team website"
    if link["type"] in ("Instagram", "X", "YouTube", "TikTok"):
        return f"{link['type']} @{link['url'].rstrip('/').split('/')[-1].lstrip('@')}"
    return link["type"]


def replay_thumbnail(match, result, team_name, prefix=""):
    thumbnail = result.get("videoThumbnails", {}).get((match or {}).get("videoUrl"))
    if not thumbnail:
        return ""
    label = f"Watch {team_name}: {match['eventName']}, {match['matchLabel']}"
    alt = f"Replay preview: {match.get('videoTitle') or match['matchLabel']}"
    return (f'<a class="replay-thumbnail" href="{e(match["videoUrl"])}" target="_blank" rel="noopener" aria-label="{e(label)}">'
            f'<img src="{prefix}{e(thumbnail["file"])}" width="{thumbnail["width"]}" height="{thumbnail["height"]}" alt="{e(alt)}" loading="lazy" decoding="async">'
            '<span>▶ Watch replay</span></a>')


# ---------------------------------------------------------------- home page pieces

def standings_rows(result):
    display = result["displayAssets"]
    rows = []
    for t in sorted(result["standings"], key=lambda t: t["standingsRank"]):
        honors = "".join(f'<span class="{"trophy" if "winner" in b.lower() else "worlds" if "World" in b else ""}">{e(b)}</span>' for b in t["badges"])
        rows.append(f"""<details class="team" id="team-{t['number']}"><summary class="team-row"><span class="rank">{t['standingsRank']}</span><span class="identity">{standings_mark(t, display, "school")}<span class="identity-copy"><strong class="school-name">{e(t['school'])}</strong><small class="team-secondary"><span class="team-name">{e(t['name'])}</span> <span class="team-number">· FRC {t['number']}</span></small><small class="school-city">{e(t['city'])}</small></span>{standings_mark(t, display, "team")}</span><span class="stat r num">{record(t['record'])}<small>W-L</small></span><span class="stat r district num">#{t['district']['rank']}<small>{t['district']['points']} points</small></span><span class="stat r epa num">{t['epa']:.1f}<small>EPA</small></span><span class="honors">{honors}</span><span class="chev" aria-hidden="true"></span></summary><div class="team-detail" data-team="{t['number']}"><p><a class="text-link" href="team/{t['number']}/">Full team page</a></p></div></details>""")
    head = '<div class="standings-header" aria-hidden="true"><span>#</span><span>School / team</span><span class="r">Record</span><span class="r">District</span><span class="r">EPA</span><span class="h-honors">2026 honors</span><span></span></div>'
    return head + "".join(rows)


def highlights(result):
    teams, s = result["standings"], result["seasonSummary"]
    cards = []
    for t in sorted((t for t in teams if t["titles"]), key=lambda t: -len(t["titles"])):
        season = 2026 - t["rookieYear"] + 1
        extra = f", then reached the {t['worlds']}" if t["worlds"] else (f" in just its {'first' if season == 1 else 'second'} season" if season <= 2 else "")
        cards.append((f"{len(t['titles'])}×", f"{t['name']} ({t['number']})", f"Won the {' and '.join(t['titles'])} district event{'s' if len(t['titles']) > 1 else ''}{extra}.", f"team/{t['number']}/"))
    for t in (t for t in teams if t["worlds"] and not t["titles"]):
        cards.append(("Worlds", f"{t['name']} ({t['number']})", f"Earned a trip to the {t['worlds']} in Houston.", f"team/{t['number']}/"))
    winners = len({t["number"] for t in teams if t["awards"]})
    cards.append((s["awards"], "Judged awards", f"Won by {winners} regional teams, from Innovation in Control to Rising All-Star.", "#standings"))
    return "".join(f'<a class="highlight" href="{e(href)}"><span class="big">{e(big)}</span><h3>{e(title)}</h3><p>{e(text)}</p></a>' for big, title, text, href in cards[:4])


def gallery(result):
    order = ["winner-banners", "team-8742", "robot-9431", "judging", "robot-9119"]
    photos = {p["id"]: p for p in result["photos"]}
    return "".join(f'<figure><img src="{e(p["file"])}" alt="{e(p["caption"])}" loading="lazy" decoding="async" width="{p["width"]}" height="{p["height"]}"><figcaption>{e(p["caption"])} Photo: {e(p["credit"])}</figcaption></figure>' for p in (photos.get(i) for i in order) if p)


def ftc_cards(result):
    display, cards = result["displayAssets"], []
    for t, rookie in [(t, False) for t in result["ftc"]["teams"]] + [(t, True) for t in result["ftc"]["newTeams"]]:
        stats = '<p class="muted">Rookie team for 2026–27. First matches this season.</p>' if rookie else f'<div class="card-stats"><div><strong>{t["opr"]:.1f}</strong><span>Best OPR, 2025–26</span></div><div><strong>{t["regionalRank"]}<small class="muted">/{t["regionalCount"]}</small></strong><span>Rank at Indiana events</span></div></div>'
        h = t.get("history") or {}
        if h.get("events"):
            stats += f'<p class="card-history"><strong>All-time:</strong> {h["events"]} event{"s" if h["events"] != 1 else ""} · {e(h["record"])} qualifying · {h["awards"]} award{"s" if h["awards"] != 1 else ""}' + (f' · {h["eventWins"]} event win{"s" if h["eventWins"] != 1 else ""}' if h["eventWins"] else "") + '</p>'
        cards.append(f'<article class="card"><span class="label {"new" if rookie else "ftc"}">{"New this season" if rookie else "FTC"} · {t["number"]}</span><div class="identity">{logo(t["logos"], t["number"], display)}<span><strong>{e(t["name"])}</strong><small>{e(t["school"])}{" · " + e(t["city"]) if t.get("city") else ""}</small></span></div>{stats}<p><a class="text-link" href="team/{t["number"]}/">Team page</a></p></article>')
    return "".join(cards)


def region_teams(event, result, prefix=""):
    """Same wording as app.js entrants(): the note wins when the source supplied one."""
    entry = event.get("entrants")
    if not entry:
        return ""
    if not entry["posted"]:
        if "registered" in (entry.get("note") or ""):
            text = entry["note"]
        else:
            text = ("Teams qualify during the season. Region qualifiers will be listed here." if event["type"] == "Championship"
                    else "Entry list not posted yet. Region teams will be listed here when it is.")
        return f'<div class="region-teams"><span class="rt-label">REFINERY-region teams</span><p class="muted">{e(text)}</p></div>'
    roster = {t["number"]: t for t in result["standings"] + result["ftc"]["teams"] + result["ftc"]["newTeams"]}
    if not entry["local"]:
        body = f'<p class="muted">{e(str(entry["count"]) + " teams entered; none from The REFINERY’s region yet." if entry.get("count") else entry.get("note") or "Entry list not posted yet.")}</p>'
    else:
        def item(n):
            t = roster.get(n)
            name = f'<a href="{prefix}team/{n}/">{e(t["name"])}</a>' if t else f"Team {n}"
            return f'<li>{logo(t["logos"], n, result["displayAssets"], prefix) if t else ""}<span><strong>{name}</strong><small>{n}{" · " + e(t["school"]) if t and t.get("school") else ""}</small></span></li>'
        local = entry["local"]
        count = entry.get("count")
        summary = f'{len(local)} of {count} teams entered {"is" if len(local) == 1 else "are"} from The REFINERY’s region.' if count else entry.get("note", "")
        body = f'<ul class="entered">{"".join(item(n) for n in local)}</ul><p class="muted">{e(summary)}</p>'
    return f'<div class="region-teams"><span class="rt-label">REFINERY-region teams</span>{body}</div>'


def calendar(result, today):
    months, html = {}, []
    for ev in result["calendar"]["events"]:
        if ev["endDate"] >= today:
            months.setdefault(ev["startDate"][:7], []).append(ev)
    for key, events in months.items():
        year, month = map(int, key.split("-"))
        items = []
        for ev in events:
            d = date.fromisoformat(ev["startDate"])
            place = " · ".join(x for x in (ev["venue"], ", ".join(x for x in (ev["city"], ev["state"]) if x)) if x)
            items.append(f'<li><div class="date-block"><span class="m">{d:%b}</span><span class="d">{d.day}</span></div><div><span class="label{" ftc" if ev["program"] == "FTC" else ""}">{e(ev["program"])} · {e(ev["type"])}{f" · Week {ev["week"]}" if ev.get("week") else ""}</span><h4>{e(ev["name"])}</h4><p>{span(ev["startDate"], ev["endDate"])}{" · " + e(place) if place else ""}</p>{f"<p class=\"desc\">{e(ev['description'])}</p>" if ev["description"] else ""}{region_teams(ev, result)}<ul class="link-list"><li>{ext(ev["url"], "Event details", "text-link")}</li></ul></div></li>')
        html.append(f'<h3 class="month">{MONTHS[month - 1]} {year}</h3><ol class="schedule">{"".join(items)}</ol>')
    return "".join(html)


def school_leader(s, linked=False):
    leader = s.get("leader")
    if not leader or not leader.get("name"):
        return "School leader name not verified in public sources."
    name = ext(leader["sourceUrl"], leader["name"]) if linked else e(leader["name"])
    return f'{e(leader["role"])}: {name} · {e(leader["evidenceLabel"])}'


def dnf_list(dnf, limit=24):
    # Same first page app.js shows (dnfLimit); the full list loads from dnf.json on demand.
    rows = sorted(dnf["schools"], key=lambda s: s["distanceMiles"])[:limit]
    return "".join(f'<li><details class="school"><summary><span><strong>{e(s["name"])}</strong><small>{e(s["city"])}, {e(s["state"])} · {e(s["sector"])}</small><small class="school-leader">{school_leader(s)}</small></span><span class="miles">{s["distanceMiles"]:.1f}<small> mi</small></span></summary><div class="school-body"><p>{e(s["district"])}</p><p>{school_leader(s, True)}</p></div></details></li>' for s in rows)


def podcast():
    """The REFINERY's sports-show-style podcast. Until an episode is listed in data/podcast.json,
    the player is a placeholder; the newest episode then becomes the featured video."""
    show = json.loads((HERE / "data/podcast.json").read_text(encoding="utf-8"))
    episodes = sorted(show["episodes"], key=lambda x: x["date"], reverse=True)
    if episodes:
        ep = episodes[0]
        player = (f'<button type="button" class="replay-play" data-video="{e(ep["videoId"])}" data-title="{e(show["title"])}: {e(ep["title"])}" aria-label="Play episode {e(ep.get("number", ""))}: {e(ep["title"])}">'
                  f'<img src="https://i.ytimg.com/vi/{e(ep["videoId"])}/hqdefault.jpg" width="480" height="360" alt="" loading="lazy"><span class="play-icon" aria-hidden="true"></span></button>'
                  f'<figcaption><strong>Episode {e(ep.get("number", ""))}: {e(ep["title"])}</strong> {e(ep.get("summary", ""))} <span class="muted">{short(ep["date"])}</span></figcaption>')
        more = "".join(f'<li>{ext("https://www.youtube.com/watch?v=" + x["videoId"], "Episode " + str(x.get("number", "")) + ": " + x["title"])}<small>{short(x["date"])}</small></li>' for x in episodes[1:])
        archive = f'<h3 class="col-title">Past episodes</h3><ul class="news-list">{more}</ul>' if more else ""
    else:
        player = ('<div class="podcast-placeholder" role="img" aria-label="Video placeholder: the first episode is coming soon">'
                  '<span class="play-icon" aria-hidden="true"></span><strong>Episode 1</strong><span>Coming soon</span></div>'
                  '<figcaption><strong>First episode coming soon.</strong> <span class="muted">New episodes will play right here.</span></figcaption>')
        archive = ""
    topics = "".join(f"<li>{e(t)}</li>" for t in show["topics"])
    return (f'<div class="podcast-grid"><figure class="replay podcast-player">{player}</figure>'
            f'<div><h3 class="col-title">On the show</h3><ul class="podcast-topics">{topics}</ul>{archive}'
            '<p class="source-note">Want a team on the show, or have a question for the hosts? '
            '<a href="mailto:celder@bionanomics.com?subject=Podcast%3A%20Northeast%20Indiana%20robotics">Email the show</a>.</p></div></div>'), show


NEWS_CARDS = 6


def team_tags(story, result):
    names = {f"frc{t['number']}": t["name"] for t in result["standings"]}
    names.update({f"ftc{t['number']}": t["name"] for t in result["ftc"]["teams"] + result["ftc"]["newTeams"]})
    tags = [f'<span class="tag">{e(names[k])}</span>' for k in story["teams"] if k in names]
    return "".join(tags) or '<span class="tag tag-region">Region</span>'


def news(result, more=False):
    stories = sorted(result["news"]["stories"], key=lambda s: s["date"], reverse=True)
    if more:
        return "".join(f'<li>{ext(s["url"], s["title"])}<small>{e(s["outlet"])} · {short(s["date"])}</small></li>' for s in stories[NEWS_CARDS:])
    return "".join(f'<li class="news-card"><small class="news-meta">{e(s["outlet"])} · {short(s["date"])}</small>{ext(s["url"], s["title"])}<span class="tags">{team_tags(s, result)}</span></li>' for s in stories[:NEWS_CARDS])


def latest(result):
    blocks = []
    for ev in result["latestResults"]:
        rows = "".join(f'<li class="{"won" if r["outcome"] == "Won event" else ""}"><strong><a href="team/{r["number"]}/">{e(r["name"])}</a> <span class="muted">{r["number"]}</span></strong><span>{e(r["result"])}{" · " + e(", ".join(r["awards"])) if r["awards"] else ""}</span></li>' for r in ev["teams"])
        kind = "Offseason" if ev["type"] == "offseason" else "Official"
        blocks.append(f'<article class="result-card"><p class="news-meta">{kind} · {short(ev["endDate"])}</p><h4>{ext(ev["tbaUrl"], ev["name"])}</h4><ul class="result-list">{rows}</ul></article>')
    return "".join(blocks)


# Event-level honors, biggest first. Each entry: (score, honor key, chip, sentence).
def event_honors(ev):
    p, where = ev["playoff"] or {}, ev["shortName"]
    result, role, seed = p.get("result") or "", p.get("role") or "", p.get("alliance")
    found = []
    if result == "Won event":
        found.append((100, "event-winner", "Won the event", f"Won {where}"))
    if ev["type"] == "championship_division":
        found.append((95, "world-championship", "World Championship", f"Competed at the {where}"))
    if result == "Finalist":
        found.append((80, "event-finalist", "Runner-up", f"Runner-up at {where}"))
    for award in ev["awards"]:
        if award not in ("District Event Winner", "District Event Finalist"):
            name = short_award(award)
            found.append((70, name, name, f"{name} at {where}"))
    if ev["type"] == "district_championship":
        found.append((60, "state-qualifier", "State qualifier", f"Competed at the {where}"))
    digits = [int(c) for c in result if c.isdigit()]
    if digits and digits[0] >= 4:
        found.append((51 + digits[0], "playoff-finish", FINISH[digits[0]], f"{FINISH[digits[0]]} at {where}"))
    if role == "Captain" and seed:
        found.append((50, "alliance-captain", f"#{seed} alliance captain", f"Captain of the #{seed} alliance at {where}"))
    elif "Pick" in role and seed:
        found.append((40, "alliance-pick", "Drafted", f"Drafted by the #{seed} alliance at {where}"))
    return sorted(found, key=lambda h: -h[0])


def headline_cards(result):
    """One card per FRC team: its biggest honor at its most recent event that had one."""
    cards = []
    for t in result["standings"]:
        events = sorted(t["events"], key=lambda ev: ev["endDate"], reverse=True)
        ev = next((ev for ev in events if event_honors(ev)), None)
        if not ev:
            continue
        honors = event_honors(ev)
        top = honors[0]
        extra = [h[3].rsplit(" at ", 1)[0] for h in honors[1:2] if h[0] >= 50]
        cards.append((ev["endDate"], top[0], t, ev, top, extra))
    cards.sort(key=lambda c: (c[0], c[1]), reverse=True)
    html = []
    for end, score, t, ev, top, extra in cards:
        kind = "Offseason" if ev["type"] == "offseason" else "Official"
        cls = "trophy" if top[1] in ("event-winner", "event-finalist") else "worlds" if top[1] == "world-championship" else ""
        sentence = top[3] + (f"; also {extra[0][0].lower()}{extra[0][1:]}" if extra else "") + "."
        best = f'<p class="headline-best"><span>Season best</span> {e(t["badges"][0])}</p>' if t["badges"] else ""
        html.append(f'<a class="headline-card" href="team/{t["number"]}/"><p class="news-meta">{kind} · {short(end)} · {e(ev["shortName"])}</p>'
                    f'<p class="honors"><span class="{cls}">{e(top[2])}</span></p><h3>{e(t["name"])} <span class="muted">{t["number"]}</span></h3>'
                    f'<p class="headline-school">{e(t["school"])}</p><p class="headline-text">{e(sentence)}</p>{best}</a>')
    return "".join(html)


def honors_guide(result):
    """What each honor means, its 2026 district-point value, and who earned it most recently."""
    guide = json.loads((HERE / "data/honors.json").read_text(encoding="utf-8"))
    latest = {}
    for t in sorted(result["standings"], key=lambda team: team["number"]):
        for ev in t["events"]:
            for score, key, chip, sentence in event_honors(ev):
                row = latest.setdefault(key, {"date": "", "events": {}})
                if ev["endDate"] > row["date"]:
                    row.update(date=ev["endDate"], events={})
                if ev["endDate"] == row["date"]:
                    event = row["events"].setdefault(ev["key"], {"event": ev, "teams": {}})
                    event["teams"][t["number"]] = t
    blocks, group = [], None
    for h in guide["honors"]:
        if h["group"] != group:
            group = h["group"]
            blocks.append(f'<h4 class="honors-group">{e(group)}</h4>')
        recent = latest.get(h["key"])
        if recent:
            recipients = []
            for _, event in sorted(recent["events"].items()):
                ev = event["event"]
                who = ", ".join(f'<a href="team/{number}/">{e(team["name"])} ({number})</a>'
                                for number, team in sorted(event["teams"].items()))
                note = " Offseason event: no district points." if ev["type"] == "offseason" else ""
                recipients.append(f'{who} at {ext(ev["tbaUrl"], ev["name"])}, {short(ev["endDate"])}.{note}')
            recent_html = '<p class="honor-recent"><strong>Most recent:</strong> ' + " ".join(recipients) + '</p>'
        else:
            recent_html = '<p class="honor-recent"><strong>Most recent:</strong> no Northeast Indiana team has earned this yet in 2026.</p>'
        blocks.append(f'<details id="honor-{e(re.sub(r"[^a-z0-9]+", "-", h["key"].lower()).strip("-"))}"><summary>{e(h["label"])}</summary>'
                      f'<p>{e(h["what"])}</p><p>{e(h["technical"])}</p><p class="honor-points"><strong>District points:</strong> {e(h["points"])}</p>'
                      f'{recent_html}<p class="source-note">Source: {ext(guide["sources"][h["source"]], "FIRST")}</p></details>')
    return f'<p class="section-lede">{e(guide["pointsIntro"])}</p><div class="faq honors-guide">{"".join(blocks)}</div>'


def fast_facts(result):
    s = result["seasonSummary"]
    top = sorted(result["standings"], key=lambda t: t["standingsRank"])[0]
    banners = sum((t.get("history") or {}).get("bannerCount", 0) for t in result["standings"])
    return e(f"Northeast Indiana has {s['teams']} FIRST Robotics Competition (FRC) teams for high-school students and {len(result['ftc']['teams']) + len(result['ftc']['newTeams'])} FIRST Tech Challenge (FTC) teams to follow in The REFINERY's 12-county region. "
             f"In 2026 they won {s['eventTitles']} district event titles and {s['awards']} judged awards, and {len(s['worldsTeams'])} teams reached the World Championship in Houston. "
             f"{top['name']} ({top['number']}) of {top['school'].split(' / ')[0]} led the region in official district points. "
             f"Together the region's FRC teams have earned {banners} blue banners. The 2027 FRC season starts with the game reveal on Jan. 9, 2027. "
             f"Source: The Blue Alliance and FIRST Indiana; site by The REFINERY, a Fort Wayne nonprofit robotics makerspace.")


def write_index(result, dnf):
    s = result["seasonSummary"]
    ftc_count = len(result["ftc"]["teams"]) + len(result["ftc"]["newTeams"])
    stats = [(s["teams"], "Northeast Indiana FRC teams"), (s["eventTitles"], "Event titles in 2026"), (len(s["worldsTeams"]), "World Championship teams"), (s["awards"], "Judged awards"), (ftc_count, "FTC teams to follow")]
    today = result["calendar"]["retrievedDate"]
    fill = {
        "stats": "".join(f'<div><dt>{e(label)}</dt><dd data-count="{value}">{value}</dd></div>' for value, label in stats),
        "updated": f"Final 2026 results · updated {short(s['updated'])}",
        "region": f"Every team from the {len(result['scope']['counties'])} counties of Northeast Indiana: {e(', '.join(result['scope']['counties'][:-1]))} and {e(result['scope']['counties'][-1])}.",
        "standings": standings_rows(result),
        "standings-source": f"Records, events and awards: {e(s['resultsSource'])}. Ratings: {e(s['ratingsSource'])}. District rank is among {result['standings'][0]['district']['teamCount']} Indiana teams.",
        "highlights": highlights(result), "gallery": gallery(result), "ftc": ftc_cards(result), "calendar": calendar(result, today),
        "dnf-count": f'<strong data-count="{len(dnf["schools"])}">{len(dnf["schools"])}</strong><span>schools without a team</span>',
        "podcast": podcast()[0], "podcast-title": e(podcast()[1]["title"]), "podcast-tagline": e(podcast()[1]["tagline"]),
        "dnf": dnf_list(dnf), "news": news(result), "newsmore": news(result, more=True), "latest": latest(result), "headlines": headline_cards(result), "honors-guide": honors_guide(result), "fastfacts": fast_facts(result),
        "og-description": e(f"{s['teams']} FRC teams, {s['eventTitles']} event titles, {len(s['worldsTeams'])} World Championship teams. Records, results and stories from Northeast Indiana."),
    }
    page = (HERE / "templates/index.html").read_text(encoding="utf-8")
    for name, html in fill.items():
        marker = f"<!--@{name}-->"
        if marker not in page:
            raise ValueError(f"Template marker missing: {marker}")
        page = page.replace(marker, html)
    (DIST / "index.html").write_text(page, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- team pages

def page_shell(title, description, image, url, body, json_ld):
    return f"""<!doctype html>
<html lang="en" class="team-page">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="theme-color" content="#18181b">
  <title>{e(title)}</title>
  <meta name="description" content="{e(description)}">
  <link rel="canonical" href="{e(url)}">
  <meta property="og:type" content="profile">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(url)}">
  <meta property="og:image" content="{e(image)}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" href="../../assets/refinery-logo.svg" type="image/svg+xml">
  <link rel="stylesheet" href="../../styles.css?v=20261201-honors-region">
  <script src="../../upcoming.js" defer></script>
  <script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>
  <header class="page-bar"><div class="wrap"><a class="brand" href="../../"><img src="../../assets/refinery-logo-reversed.svg" alt="The REFINERY" width="132" height="34"></a><a class="back" href="../../#standings">All standings</a></div></header>
  <main id="main">
{body}
  </main>
  <footer class="site-footer"><div class="wrap footer-inner"><p>Media contact: <a href="mailto:{CONTACT}">{CONTACT}</a> · <a href="../../press/">Press kit</a> · <a href="../../press/media.html">Logos &amp; photos</a></p><p>Built by <a href="https://refineryrobotics.org/" target="_blank" rel="noopener">The REFINERY</a>. Results: The Blue Alliance; ratings: Statbotics and FTCScout. Not affiliated with or endorsed by <i>FIRST</i>.</p></div></footer>
</body>
</html>
"""


def team_hero(t, program, stats, honors, display):
    epa_note = '<p class="stat-def">EPA (Expected Points Added) is Statbotics’ estimate of how many points a robot adds to its alliance’s score in an average match, like points per game. District points are the official FIRST Indiana standings.</p>'
    return f"""    <section class="team-hero"><div class="wrap"><div class="team-hero-grid">{identity_logos(t, display, '../../', 'school')}<div class="team-hero-copy">
      <p class="eyebrow">{program} {t['number']}{' · ' + e(t['city']) if t.get('city') else ''}</p>
      <h1>{e(t.get('school') or t['name'])}</h1>
      <p class="team-school">{e(t['name'])} · {program} {t['number']}</p>
      {f'<p class="honors">{honors}</p>' if honors else ''}
    </div>{identity_logos(t, display, '../../', 'team')}</div>
    <dl class="stat-bar">{''.join(f'<div><dt>{e(label)}</dt><dd>{e(value)}</dd></div>' for value, label in stats)}</dl>{epa_note if program == "FRC" else ""}</div></section>"""


def follow(t):
    links = t.get("teamLinks") or []
    return f'<h2>Follow the team</h2><ul class="link-list follow">{"".join(f"<li>{ext(l["url"], follow_label(l), "text-link")}</li>" for l in links)}</ul>' if links else ""


def news_list(stories):
    return f'<h2>In the news</h2><ul class="news-list">{"".join(f"<li>{ext(s["url"], s["title"])}<small>{e(s["outlet"])} · {short(s["date"])}</small></li>" for s in stories)}</ul>' if stories else ""


def upcoming_for(number, result):
    rows = [ev for ev in result["calendar"]["events"] if ev.get("entrants", {}).get("posted") and number in ev["entrants"]["local"]]
    if not rows:
        return '<h2>Coming up</h2><p class="muted">Entry lists for 2026–27 events haven’t posted yet. <a href="../../#schedule">See the full calendar</a>.</p>'
    return "<h2>Coming up</h2><ul class=\"news-list\" data-upcoming-limit=\"99\">" + "".join(f"<li data-end=\"{ev['endDate']}\"><strong>{span(ev['startDate'], ev['endDate'])}</strong> · {ext(ev['url'], ev['name'])}<small>{e(ev['venue'])} · {e(ev['city'])}</small></li>" for ev in rows) + "<li class=\"muted\" data-upcoming-empty hidden>No upcoming events for this team. <a href=\"../../#schedule\">See the full calendar</a>.</li></ul>"


def frc_page(t, result):
    display = result["displayAssets"]
    photos = {p["id"]: p for p in result["photos"]}
    honors = "".join(f'<span class="{"trophy" if "winner" in b.lower() else "worlds" if "World" in b else ""}">{e(b)}</span>' for b in t["badges"])
    stats = [(record(t["record"]), "2026 record"), (f"#{t['district']['rank']}", f"Indiana district rank (of {t['district']['teamCount']})"),
             (t["district"]["points"], "District points"), (f"{t['epa']:.1f}", "EPA · points added per match"), ((t.get("history") or {}).get("bannerCount", 0), "Blue banners, all-time"), (t["rookieYear"], "Rookie year")]
    def row(ev):
        role = playoff_role(ev["playoff"])
        won = ev["playoff"] and ev["playoff"]["result"] == "Won event"
        return f'<tr><td>{ext(ev["tbaUrl"], ev["shortName"])}<br><small class="muted">{span(ev["startDate"], ev["endDate"])}</small></td><td>{ordinal(ev["qualRank"])}<br><small class="muted">{e(ev["qualRecord"].removesuffix("-0"))} record</small></td><td class="{"won" if won else ""}">{e(playoff_result(ev["playoff"]))}{f"<br><small class=\"muted\">{e(role)}</small>" if role else ""}</td></tr>'
    head = "<thead><tr><th>Event</th><th>After qualifying</th><th>Playoffs</th></tr></thead>"
    official = [ev for ev in t["events"] if ev["type"] != "offseason"]
    offseason = [ev for ev in t["events"] if ev["type"] == "offseason"]
    events = f'<table class="events">{head}<tbody>{"".join(row(ev) for ev in official)}</tbody></table>'
    if offseason:
        events += f'<details><summary>Offseason events ({len(offseason)})</summary><table class="events">{head}<tbody>{"".join(row(ev) for ev in offseason)}</tbody></table></details>'
    awards = f'<h2>Awards</h2><ul class="award-list">{"".join(f"<li>{e(a["award"])} <span>· {e(a["event"])}</span></li>" for a in t["awards"])}</ul>' if t["awards"] else ""
    h = t.get("history")
    all_time = ""
    if h:
        banners = "".join(f'<li><b>{e(x["award"])}</b><small>{e(x["event"])}</small></li>' for x in h["banners"])
        by_year = "".join(f'<li>{y["year"]} · {e(a["award"])} <span>· {e(a["event"])}</span></li>' for y in h["awardsByYear"] for a in y["awards"])
        all_time = (f'<h2>All-time history</h2><div class="all-time"><div><strong>{h["bannerCount"]}</strong><span>Blue banners</span></div><div><strong>{h["awardCount"]}</strong><span>Awards</span></div><div><strong>{h["seasonsPlayed"]}</strong><span>Seasons</span></div></div>'
                    + (f'<ul class="banners">{banners}</ul>' if banners else '')
                    + (f'<details><summary>Every award, by season ({h["awardCount"]})</summary><ul class="award-list">{by_year}</ul></details>' if by_year else '')
                    + f'<p class="muted small">Blue banners are what <i>FIRST</i> hangs for an event win or a top team award. From {ext(h["tbaUrl"], "The Blue Alliance team history")}.</p>')
    m = t["closestMatch"]
    closest = f'<h2>Closest game</h2><div class="close-game">{replay_thumbnail(m, result, t["name"], "../../")}<div>{e(m["eventName"])} · {e(m["matchLabel"])}</div><div class="scoreline"><span class="red">{m["redScore"]}</span><span class="muted">–</span><span class="blue">{m["blueScore"]}</span></div><div class="muted">{m["margin"]}-point {e(m["outcome"].lower())} on the {e(m["teamAlliance"].lower())} alliance</div><ul class="link-list">{f"<li>{ext(m["videoUrl"], "Watch replay", "text-link")}</li>" if m.get("videoUrl") else ""}<li>{ext(m["officialUrl"], "Official result", "text-link")}</li></ul></div>' if m else ""
    pic = next((photos[p] for p in t["photos"] if p in photos), None)
    figure = f'<figure class="team-photo"><img src="../../{e(pic["file"])}" alt="{e(pic["caption"])}" width="{pic["width"]}" height="{pic["height"]}" loading="lazy"><figcaption>{e(pic["caption"])} Photo: {e(pic["credit"])}</figcaption></figure>' if pic else ""
    people = t["students"] + t["representatives"] + t["adults"]
    people_html = people_details(people, t.get("gaps", []))
    body = f"""{team_hero(t, 'FRC', stats, honors, display)}
    <section class="section team-body"><div class="wrap team-columns"><div>
      {people_html}<h2>2026 season</h2>{events}{awards}{all_time}{upcoming_for(t['number'], result)}{f'<p><a class="text-link" href="../../top10.html#team/{t["number"]}">View in the Top 10 display</a></p>' if t['standingsRank'] <= 10 else ''}
      <h2>Team facts</h2><ul class="people"><li>{e(t['school'])} · {e(t['city'])}, {e(t['county'])} County</li><li>{e(t['affiliationNote'])}</li><li>{t['seasons']} FIRST seasons through 2026 · rookie year {t['rookieYear']}</li><li>Indiana EPA rank {t['stateEpaRank']} of {t['stateEpaCount']} · world {t['worldEpaRank']:,} of {t['worldEpaCount']:,}</li></ul>
    </div><aside>{follow(t)}{closest}{figure}{news_list(t['news'])}
      <h2>Stats &amp; profiles</h2><ul class="link-list"><li>{ext(t['links']['tba'], 'The Blue Alliance', 'text-link')}</li><li>{ext(t['links']['statbotics'], 'Statbotics', 'text-link')}</li><li>{ext(t['links']['first'], 'FIRST profile', 'text-link')}</li>{f"<li>{ext(t['links']['school'], 'School site', 'text-link')}</li>" if t['links'].get('school') else ''}</ul>
      <h2>Media</h2><p>Interview requests: <a href="mailto:{CONTACT}?subject={quote(f'Media request: {t["name"]} ({t["number"]})')}">{CONTACT}</a></p>
      <p><a class="text-link" href="../../press/media.html">Logos &amp; photos</a></p>
    </aside></div></section>"""
    titles = f"won {' and '.join(t['titles'])}; " if t["titles"] else ""
    description = f"{t['name']} (FRC {t['number']}), {t['school']}, {t['city']}: {record(t['record'])} in 2026, {titles}#{t['district']['rank']} in Indiana district points."
    return body, description


def ftc_page(t, result, rookie):
    display = result["displayAssets"]
    stats = [("New", "2026–27 rookie team")] if rookie else [(f"{t['opr']:.1f}", "Best OPR, 2025–26"), (f"{t['regionalRank']}/{t['regionalCount']}", "Rank at Indiana events"), (f"{t['worldRank']:,}", f"World OPR rank (of {t['worldCount']:,})")]
    stories = [s for s in result["news"]["stories"] if f"ftc{t['number']}" in s["teams"]]
    people = (t.get("students") or []) + (t.get("adults") or [])
    people_html = people_details(people, t.get("gaps", []))
    note = e(t.get("note") or "Best OPR is the team's top scoring estimate (Offensive Power Rating) at any 2025–26 event. The Indiana rank compares it with teams at Indiana events.")
    h = t.get("history")
    history_html = ""
    if h:
        if h["events"]:
            stats = stats + [(h["events"], "Events, all-time"), (h["eventWins"], "Event wins, all-time")]
        head = "<thead><tr><th>Event</th><th>After qualifying</th><th>Playoffs</th></tr></thead>"
        def ftc_row(ev):
            quals = f'{ordinal(ev["qualRank"])}<br><small class="muted">{e(ev["qualRecord"])} record</small>' if ev["qualRank"] else '<small class="muted">—</small>'
            awards = "".join(f'<br><small class="award-chip">{e(a)}</small>' for a in ev["awards"])
            return f'<tr><td>{ext(ev["url"], ev["name"])}<br><small class="muted">{span(ev["startDate"], ev["endDate"])}</small></td><td>{quals}</td><td>{e(ev["playoff"] or "Did not reach playoffs")}{awards}</td></tr>'
        seasons = "".join(f'<h3 class="season-head">{e(x["label"] or x["season"])}{(" · " + e(x["name"])) if x["name"] else ""} <span class="muted">· {e(x["record"])} · {x["awards"]} award{"s" if x["awards"] != 1 else ""}</span></h3><table class="events">{head}<tbody>{"".join(ftc_row(ev) for ev in x["events"])}</tbody></table>' for x in h["seasons"])
        upcoming = "".join(f'<li data-end="{ev["endDate"]}"><strong>{span(ev["startDate"], ev["endDate"])}</strong> · {ext(ev["eventUrl"], ev["name"])}<small>{e(ev.get("city") or "")}{", " + e(ev["state"]) if ev.get("state") else ""}</small></li>' for ev in h["upcoming"])
        history_html = ((f'<h2>Registered events</h2><ul class="news-list" data-upcoming-limit="99">{upcoming}<li class="muted" data-upcoming-empty hidden>No upcoming events.</li></ul>' if upcoming else "")
                        + (f'<h2>All-time history</h2><div class="all-time"><div><strong>{h["events"]}</strong><span>Events</span></div><div><strong>{e(h["record"])}</strong><span>Qualifying W-L-T</span></div><div><strong>{h["awards"]}</strong><span>Awards</span></div></div>{seasons}<p class="muted small">From {ext(h["url"], "FTCScout")}. Records count qualification matches.</p>' if h["seasons"] else ""))
    body = f"""{team_hero(t, 'FTC', stats, '', display)}
    <section class="section team-body"><div class="wrap team-columns"><div>
      <h2>About</h2><p>{note}</p><p class="muted">FTC (<i>FIRST</i> Tech Challenge) uses smaller robots than FRC and its own game; OPR ratings aren’t comparable to FRC’s EPA.</p>
      {history_html or upcoming_for(t['number'], result)}{people_html}
    </div><aside>{follow(t)}{news_list(stories)}
      <h2>Stats &amp; profiles</h2><ul class="link-list"><li>{ext(f"https://ftcscout.org/teams/{t['number']}", 'FTCScout', 'text-link')}</li>{f"<li>{ext(t['profileUrl'], 'FIRST profile', 'text-link')}</li>" if t.get('profileUrl') else ''}</ul>
      <h2>Media</h2><p>Interview requests: <a href="mailto:{CONTACT}">{CONTACT}</a></p>
    </aside></div></section>"""
    description = f"{t['name']} (FTC {t['number']}), {t.get('school', '')}: " + ("new FTC team for 2026–27." if rookie else f"best 2025–26 OPR {t['opr']:.1f}, {t['regionalRank']} of {t['regionalCount']} at Indiana events.")
    return body, description


def write_team_pages(result):
    cards = json.loads((HERE / "data/share-images.json").read_text(encoding="utf-8"))["cards"]
    entries = [(t, "FRC", frc_page(t, result)) for t in result["standings"]]
    entries += [(t, "FTC", ftc_page(t, result, False)) for t in result["ftc"]["teams"]]
    entries += [(t, "FTC", ftc_page(t, result, True)) for t in result["ftc"]["newTeams"]]
    for t, program, (body, description) in entries:
        url = f"{SITE}team/{t['number']}/"
        image = SITE + cards[str(t["number"])]["file"] if str(t["number"]) in cards else SITE + "assets/share/home.jpg"
        json_ld = {"@context": "https://schema.org", "@type": "SportsTeam", "name": t["name"], "sport": "Robotics",
                   "url": url, "memberOf": {"@type": "SportsOrganization", "name": f"FIRST {'Robotics Competition' if program == 'FRC' else 'Tech Challenge'}"},
                   "location": {"@type": "Place", "name": t.get("city", "")}, "sameAs": [l["url"] for l in t.get("teamLinks") or []]}
        folder = DIST / "team" / str(t["number"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(page_shell(f"{t['name']} · {program} {t['number']} · Northeast Indiana Robotics", description, image, url, body, json_ld), encoding="utf-8", newline="\n")
    return len(entries)


def write_pages(result, dnf):
    write_index(result, dnf)
    return write_team_pages(result)
