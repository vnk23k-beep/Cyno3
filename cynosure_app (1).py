
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
import streamlit as st

APP_TITLE = "Cynosure 2025 — Event Finder, Timeline & Live Roster"

# --- Load data ---
DATA_PATH = Path(__file__).with_name("cynosure_events.json")
if not DATA_PATH.exists():
    st.error("Data file 'cynosure_events.json' not found next to the app. Please place it alongside the app file.")
    st.stop()

with open(DATA_PATH, "r", encoding="utf-8") as f:
    DATA = json.load(f)

EVENTS = DATA.get("events", [])

# --- Shared store for participants, completions, messages, sessions, event metas ---
STORE_PATH = Path(__file__).with_name("participants_store.json")
if not STORE_PATH.exists():
    STORE_PATH.write_text(json.dumps({"participants": [], "completions": [], "messages": [], "sessions": [], "event_meta": {}}, ensure_ascii=False, indent=2), encoding="utf-8")

def load_store():
    try:
        store = json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        store = {"participants": [], "completions": [], "messages": [], "sessions": [], "event_meta": {}}
    # Backfill new keys if missing
    store.setdefault("event_meta", {})
    return store

def save_store(store):
    STORE_PATH.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")

def upsert_session(name, role):
    if not name:
        return
    store = load_store()
    found = False
    now = datetime.now().isoformat()
    for s in store["sessions"]:
        if s["name"].lower() == name.lower():
            s["last_seen"] = now
            s["role"] = role
            found = True
            break
    if not found:
        store["sessions"].append({"name": name, "role": role, "last_seen": now})
    save_store(store)

def get_online(within_minutes=5):
    store = load_store()
    now = datetime.now()
    online = []
    for s in store["sessions"]:
        try:
            dt = datetime.fromisoformat(s["last_seen"])
            if (now - dt) <= timedelta(minutes=within_minutes):
                online.append(s)
        except Exception:
            continue
    online.sort(key=lambda x: (x.get("role",""), x.get("name","").lower()))
    return online

def fuzzy_match(q, text):
    q = q.lower()
    text = text.lower()
    return all(tok in text for tok in q.split())

def parse_datetime_fields(ev):
    date_str = ev.get("date") or ev.get("date_info_duty")
    time_str = ev.get("time", "")
    day = None
    if "26" in (date_str or "") and "2025" in (date_str or ""):
        day = "2025-09-26"
    elif "27" in (date_str or "") and "2025" in (date_str or ""):
        day = "2025-09-27"
    elif "Full Day" in (date_str or ""):
        if "26" in (date_str or ""):
            day = "2025-09-26"
        elif "27" in (date_str or ""):
            day = "2025-09-27"
    start_time = None
    end_time = None
    tline = (time_str or "").replace("A.M.", "a.m.").replace("P.M.", "p.m.").replace("Noon","noon").replace("NOON","noon")
    rng = re.split(r"\bto\b|-|–|—", tline)
    if len(rng) >= 1 and rng[0].strip():
        start_raw = rng[0].strip().replace("a.m.","AM").replace("p.m.","PM").replace("noon", "12:00 PM")
        for fmt in ["%I:%M %p","%I %p"]:
            try:
                start_time = datetime.strptime(start_raw, fmt).time()
                break
            except Exception:
                continue
    if len(rng) >= 2 and rng[1].strip():
        end_raw = rng[1].strip().replace("a.m.","AM").replace("p.m.","PM").replace("noon", "12:00 PM")
        for fmt in ["%I:%M %p","%I %p"]:
            try:
                end_time = datetime.strptime(end_raw, fmt).time()
                break
            except Exception:
                continue
    start_dt = None
    end_dt = None
    if day and start_time:
        start_dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=start_time.hour, minute=start_time.minute)
    elif day:
        start_dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=9, minute=0)
    if day and end_time:
        end_dt = datetime.strptime(day, "%Y-%m-%d").replace(hour=end_time.hour, minute=end_time.minute)
    return start_dt, end_dt

def time_badge(start_dt, end_dt):
    now = datetime.now()
    if not start_dt:
        return "⏱️ Time TBD"
    if now < start_dt:
        delta = start_dt - now
        hrs = int(delta.total_seconds() // 3600)
        mins = int((delta.total_seconds() % 3600) // 60)
        return f"🕒 Starts in {hrs}h {mins}m"
    elif end_dt and now > end_dt:
        return "✅ Completed"
    else:
        return "🔴 On-going"

def get_event_meta(ev_name):
    store = load_store()
    meta = store["event_meta"].get(ev_name, {})
    meta.setdefault("subcategories", [])
    return meta

def save_event_meta(ev_name, meta):
    store = load_store()
    store["event_meta"][ev_name] = meta
    save_store(store)

def participant_rows(ev_name, subcat_filter=None):
    store = load_store()
    rows = [p for p in store["participants"] if p["event"] == ev_name]
    if subcat_filter and subcat_filter != "All":
        rows = [p for p in rows if (p.get("subcat") or "General") == subcat_filter]
    return rows

def send_message(to_name, from_name, event_name, text, to_role="participant"):
    store = load_store()
    store["messages"].append({
        "to": to_name, "from": from_name, "event": event_name,
        "to_role": to_role,
        "text": text, "timestamp": datetime.now().isoformat()
    })
    save_store(store)

def my_messages(name, role):
    store = load_store()
    msgs = store["messages"]
    if role == "participant":
        # messages to the participant and messages from the participant
        return [m for m in msgs if m["to"].lower() == name.lower() or m["from"].lower() == name.lower()]
    else:
        return msgs

def event_card(ev, is_admin=False, current_user=None, admin_name=None):
    start_dt, end_dt = parse_datetime_fields(ev)
    st.markdown(f"### {ev['name']}")
    col1, col2, col3 = st.columns([1,1,1])
    with col1:
        st.write(f"**Category:** {ev.get('category','')}")
        st.write(f"**Age:** {ev.get('age_category','')}")
    with col2:
        st.write(f"**Date:** {ev.get('date') or ev.get('date_info_duty','')}")
        st.write(f"**Time:** {ev.get('time','')}")
        st.write(f"**Venue:** {ev.get('venue','')}")
    with col3:
        st.write(f"**Teacher:** {ev.get('teacher_in_charge','')}")
        st.write(time_badge(start_dt, end_dt))

    with st.expander("Open full brochure details (word-for-word)"):
        st.text(ev.get("brochure_block","Details not found in brochure."))

    st.divider()
    # ---- Subcategory management (admins) ----
    meta = get_event_meta(ev["name"])
    subcats = ["General"] + [sc for sc in meta.get("subcategories", [])]
    st.subheader("Participants")
    if ev.get("participants_line"):
        st.caption(f"From brochure: {ev['participants_line']}")
    sub_flt_col1, sub_flt_col2 = st.columns([1,1])
    with sub_flt_col1:
        sub_filter = st.selectbox("Show roster for category (within this event)", ["All"] + subcats, key=f"subflt_{ev['name']}")
    with sub_flt_col2:
        if is_admin:
            with st.expander("Manage event categories (for this event's roster)"):
                new_sc = st.text_input("Add a category (e.g., Junior, Senior, Group A)").strip()
                if st.button("Add category", key=f"addsc_{ev['name']}") and new_sc and new_sc not in meta["subcategories"] and new_sc != "General":
                    meta["subcategories"].append(new_sc)
                    save_event_meta(ev["name"], meta)
                    st.success("Category added.")
                if meta["subcategories"]:
                    rm_sc = st.selectbox("Remove category", ["--"] + meta["subcategories"], key=f"rmsc_{ev['name']}")
                    if rm_sc != "--":
                        meta["subcategories"] = [s for s in meta["subcategories"] if s != rm_sc]
                        save_event_meta(ev["name"], meta)
                        st.warning(f"Removed category {rm_sc}")

    store = load_store()
    ev_key = ev["name"]
    ev_participants = participant_rows(ev_key, sub_filter)

    # Participant editor ALWAYS under the card (admins can change; others read-only)
    if is_admin:
        with st.form(f"add_{ev_key}"):
            pname = st.text_input("Participant full name (case-insensitive)")
            phone = st.text_input("Phone number")
            grade = st.text_input("Grade / Std")
            subcat_pick = st.selectbox("Assign to category for this event", subcats)
            submitted = st.form_submit_button("Add / Update")
        if submitted and pname.strip():
            # Upsert by name + event + subcategory
            found = False
            for p in store["participants"]:
                if p["event"] == ev_key and p["name"].lower() == pname.strip().lower() and (p.get("subcat") or "General") == subcat_pick:
                    p["phone"] = phone.strip()
                    p["grade"] = grade.strip()
                    p["subcat"] = subcat_pick if subcat_pick != "General" else ""
                    found = True
                    break
            if not found:
                store["participants"].append({
                    "event": ev_key, "name": pname.strip(), "phone": phone.strip(),
                    "grade": grade.strip(), "subcat": (subcat_pick if subcat_pick != "General" else "")
                })
            save_store(store)
            st.success("Saved.")
        # Remove option
        # limit list to current sub-filter to avoid accidental cross-subcategory removal
        if ev_participants:
            rm = st.selectbox("Remove participant (current category view)", ["--"] + [f"{p['name']}" for p in ev_participants], key=f"rm_{ev_key}")
            if rm != "--":
                store["participants"] = [p for p in store["participants"] if not (p["event"] == ev_key and p["name"] == rm and ((p.get('subcat') or 'General') == (sub_filter if sub_filter != 'All' else (p.get('subcat') or 'General'))))]
                save_store(store)
                st.warning(f"Removed {rm}")
    else:
        st.info("Only admins can edit participants.")

    # Participants table with message buttons
    if ev_participants:
        for idx, p in enumerate(ev_participants, start=1):
            cc1, cc2, cc3, cc4 = st.columns([2,2,1,2])
            with cc1:
                sc = (p.get("subcat") or "General")
                st.write(f"{idx}. **{p['name']}**  — _{sc}_")
                st.caption(f"Grade: {p.get('grade','')}")
            with cc2:
                st.write(p.get("phone",""))
            with cc3:
                if is_admin and p.get("name"):
                    if st.button(f"Message {p['name']}", key=f"msgbtn_{ev_key}_{idx}"):
                        st.session_state[f"open_msg_{ev_key}_{idx}"] = True
            with cc4:
                # Show last message snippet if any
                store = load_store()
                msgs = [m for m in store["messages"] if ((m["to"].lower() == p["name"].lower() and m["to_role"]=="participant") or (m["from"].lower() == p["name"].lower())) and m["event"] == ev_key]
                if msgs:
                    last = sorted(msgs, key=lambda m: m["timestamp"])[-1]
                    st.caption("Last: " + last["text"][:50] + ("..." if len(last["text"])>50 else ""))

            if is_admin and st.session_state.get(f"open_msg_{ev_key}_{idx}"):
                with st.expander(f"Send message to {p['name']}"):
                    msg = st.text_area("Message")
                    if st.button("Send", key=f"send_{ev_key}_{idx}") and msg.strip():
                        send_message(p["name"], admin_name or "Admin", ev_key, msg.strip(), to_role="participant")
                        st.success("Message sent.")
                        st.session_state[f"open_msg_{ev_key}_{idx}"] = False

    else:
        st.caption("No participants added yet.")

    # Participant self-action: mark event completed (only during time window) + message back
    if current_user:
        my_entries = [p for p in load_store()["participants"] if p["event"] == ev_key and p["name"].lower() == current_user.lower()]
        if my_entries:
            st.subheader("Your Event Control")
            now = datetime.now()
            if start_dt and now >= start_dt and (not end_dt or now <= end_dt + timedelta(hours=1)):
                at_venue = st.checkbox("I am at the venue", key=f"venue_{ev_key}")
                if st.button("Mark event completed"):
                    store = load_store()
                    store["completions"].append({"event": ev_key, "name": current_user, "timestamp": datetime.now().isoformat(), "at_venue": bool(at_venue)})
                    save_store(store)
                    st.success("Marked completed.")
            else:
                if start_dt:
                    delta_min = (start_dt - now).total_seconds()/60
                    if 0 < delta_min <= 30:
                        st.warning("⏰ Your event starts in 30 minutes or less.")
                    if 0 < delta_min <= 10:
                        st.error("⏰ Your event starts in 10 minutes — are you at the venue?")

            # Participant reply box (messages to admins for this event)
            with st.expander("Send a message to Admins (for this event)"):
                reply = st.text_area("Your message")
                if st.button("Send message to Admin", key=f"p_send_{ev_key}") and reply.strip():
                    send_message("Admins", current_user, ev_key, reply.strip(), to_role="admin")
                    st.success("Message sent to Admins.")

def search_events(query, filters):
    results = []
    for ev in EVENTS:
        hay = " ".join([
            ev.get("name",""),
            ev.get("category",""),
            ev.get("age_category",""),
            ev.get("teacher_in_charge",""),
            ev.get("brochure_block",""),
        ])
        if not query or fuzzy_match(query, hay):
            ok = True
            if filters.get("category") and filters["category"] != "All":
                ok = ok and (ev.get("category") == filters["category"])
            if filters.get("day") and filters["day"] != "All":
                d = ev.get("date") or ev.get("date_info_duty","")
                if filters["day"] == "Day 1 (26 Sep)":
                    ok = ok and ("26" in d)
                elif filters["day"] == "Day 2 (27 Sep)":
                    ok = ok and ("27" in d)
            if ok:
                results.append(ev)
    return results

def search_participant(name_query):
    if not name_query:
        return []
    store = load_store()
    matches = [p for p in store["participants"] if fuzzy_match(name_query, p["name"])]
    ev_names = {m["event"] for m in matches}
    return [ev for ev in EVENTS if ev["name"] in ev_names]

# --- UI ---
st.set_page_config(page_title=APP_TITLE, layout="wide")
st.title(APP_TITLE)
st.caption("Please enter your **full name** (case is ignored). Admins must also enter their name after the password.")

# Login block
role = st.radio("Choose how to continue", ["Admin (password)", "Participant (name only)"], horizontal=True)
is_admin = False
current_user = None
admin_name = None

if role.startswith("Admin"):
    pwd = st.text_input("Enter admin password", type="password", help="Hint in brochure. Case sensitive.")
    if pwd == "vxxxk":
        is_admin = True
        admin_name = st.text_input("Admin full name (for messages)").strip() or None
        if admin_name:
            upsert_session(admin_name, "admin")
            st.success(f"Hello {admin_name}! Admin mode enabled.")
    else:
        if pwd:
            st.error("Incorrect password")
else:
    current_user = st.text_input("Enter your full name (case-insensitive):").strip() or None
    if current_user:
        upsert_session(current_user, "participant")
        # Greeting with timing
        store = load_store()
        my_ev_names = [p["event"] for p in store["participants"] if p["name"].lower() == current_user.lower()]
        next_msg = "You have no assigned events yet."
        soonest = None
        for ev in EVENTS:
            if ev["name"] in my_ev_names:
                start_dt, end_dt = parse_datetime_fields(ev)
                if start_dt:
                    if not soonest or start_dt < soonest[0]:
                        soonest = (start_dt, end_dt, ev)
        if soonest:
            start_dt, end_dt, ev = soonest
            now = datetime.now()
            if end_dt and now > end_dt:
                next_msg = f"Your event **{ev['name']}** is completed."
            elif start_dt and now < start_dt:
                delta = start_dt - now
                hrs = int(delta.total_seconds() // 3600)
                mins = int((delta.total_seconds() % 3600) // 60)
                next_msg = f"Your event **{ev['name']}** starts in {hrs}h {mins}m."
            else:
                next_msg = f"Your event **{ev['name']}** is on-going."
        st.success(f"Hello {current_user}! {next_msg}")

# Tabs
tab1, tab2, tab3, tab4, tab5 = st.tabs(["🔎 Search", "🗓️ Timeline", "🧑‍🎓 Your Events", "✉️ Messages", "🟢 Currently Online"])

with tab1:
    # Search type switch
    search_type = st.radio("Search for", ["Events", "Participants"], horizontal=True)
    if search_type == "Events":
        q = st.text_input("Search events/teachers/keywords:", placeholder="e.g., debate, Kamini, football, band, ‘policy’ ...")
        colf1, colf2 = st.columns([1,1])
        with colf1:
            categories = ["All"] + sorted({ev.get("category","") for ev in EVENTS})
            pick_cat = st.selectbox("Filter by category", categories)
        with colf2:
            pick_day = st.selectbox("Filter by day", ["All","Day 1 (26 Sep)","Day 2 (27 Sep)"])
        results = search_events(q, {"category": pick_cat, "day": pick_day})
        st.write(f"Found {len(results)} events.")
        for ev in results:
            with st.container(border=True):
                event_card(ev, is_admin=is_admin and bool(admin_name), current_user=current_user, admin_name=admin_name)
    else:
        pq = st.text_input("Search participant by name (case-insensitive)").strip()
        presults = search_participant(pq)
        if pq and not presults:
            st.warning("No events found for that participant.")
        else:
            st.write(f"Found {len(presults)} event(s) with matching participant.")
            for ev in presults:
                with st.container(border=True):
                    event_card(ev, is_admin=is_admin and bool(admin_name), current_user=current_user, admin_name=admin_name)

with tab2:
    st.subheader("Event Timeline")
    events_with_time = []
    for ev in EVENTS:
        start_dt, end_dt = parse_datetime_fields(ev)
        events_with_time.append((start_dt, end_dt, ev))
    events_with_time.sort(key=lambda x: (x[0] or datetime(9999,1,1)))
    for start_dt, end_dt, ev in events_with_time:
        left, right = st.columns([2,6])
        with left:
            st.markdown(f"**{ev['name']}**")
            st.caption(ev.get("category",""))
            st.write(ev.get("venue",""))
        with right:
            badge = time_badge(start_dt, end_dt)
            st.write(badge)
            if start_dt:
                st.write(f"Start: {start_dt.strftime('%d %b %Y, %I:%M %p')}")
            if end_dt:
                st.write(f"End: {end_dt.strftime('%d %b %Y, %I:%M %p')}")
            st.caption(ev.get("time","") or ev.get("date_info_duty",""))

with tab3:
    if not current_user:
        st.info("Enter your name above to see your events.")
    else:
        store = load_store()
        my_ev_names = {p["event"] for p in store["participants"] if p["name"].lower() == current_user.lower()}
        my_events = [ev for ev in EVENTS if ev["name"] in my_ev_names]
        if not my_events:
            st.warning("No events assigned to your name yet.")
        else:
            for ev in my_events:
                with st.container(border=True):
                    event_card(ev, is_admin=False, current_user=current_user)

with tab4:
    st.subheader("Messages")
    # Participant view: see thread + send to Admins
    if current_user and not (is_admin and admin_name):
        msgs = my_messages(current_user, "participant")
        if not msgs:
            st.caption("No messages yet.")
        else:
            for m in sorted(msgs, key=lambda x: x["timestamp"], reverse=True):
                direction = "From Admin" if m["to"].lower() == current_user.lower() else "You → Admins"
                st.markdown(f"**{m['timestamp']}** — {direction} — **{m['event']}**")
                st.write(m["text"])
                st.divider()
        # compose message not tied to a specific event (pick from user's events)
        store = load_store()
        my_ev_names = sorted({p["event"] for p in store["participants"] if p["name"].lower() == current_user.lower()})
        if my_ev_names:
            ev_pick = st.selectbox("Choose event for this message", my_ev_names)
            msg = st.text_area("Write a message to Admins")
            if st.button("Send to Admins"):
                send_message("Admins", current_user, ev_pick, msg.strip(), to_role="admin")
                st.success("Sent to Admins.")
    # Admin view: see all, reply inline
    else:
        if not (is_admin and admin_name):
            st.info("Admins: enter password and your name to view all messages.")
        else:
            store = load_store()
            msgs = store["messages"]
            # Filters
            colf1, colf2 = st.columns([1,1])
            with colf1:
                who = st.text_input("Filter by participant name (optional)").strip().lower()
            with colf2:
                evf = st.text_input("Filter by event name (optional)").strip().lower()
            filtered = []
            for m in msgs:
                # show only participant-directed or from participants
                if who and (who not in m["to"].lower() and who not in m["from"].lower()):
                    continue
                if evf and evf not in m["event"].lower():
                    continue
                filtered.append(m)
            for m in sorted(filtered, key=lambda x: x["timestamp"], reverse=True):
                st.markdown(f"**{m['timestamp']}** — To *{m['to']}* from **{m['from']}** — **{m['event']}**")
                st.write(m["text"])
                # Quick reply if from participant
                if m["to_role"] == "admin":
                    with st.expander(f"Reply to {m['from']}"):
                        reply = st.text_area("Message")
                        if st.button("Send reply", key=f"reply_{m['from']}_{m['timestamp']}") and reply.strip():
                            send_message(m["from"], admin_name or "Admin", m["event"], reply.strip(), to_role="participant")
                            st.success("Reply sent.")
                st.divider()

with tab5:
    st.subheader("Currently Online (last 5 minutes)")
    online = get_online()
    if not online:
        st.caption("No one online right now.")
    else:
        for s in online:
            st.markdown(f"- **{s['name']}** ({s['role']}) — *last seen {s['last_seen']}*")

st.divider()
st.caption("Data source: Duty list & Brochure. Times/venues parsed best-effort; details open verbatim from brochure block. Use one deployed app URL so edits, rosters & messages are shared.")
