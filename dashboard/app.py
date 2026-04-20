import copy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st
from pymongo import MongoClient
from bson import ObjectId
from scraper.config import (
    MONGODB_CONNECTION_STRING, MONGODB_DATABASE_NAME, GOOGLE_MAPS_API_KEY,
    HOWLER_BASE_URL, CATEGORIES, GCS_SERVICE_ACCOUNT_PATH, GCS_BUCKET_NAME,
    ENABLE_IMAGE_UPLOAD,
)
from scraper.client import HowlerClient
from scraper.geocoder import Geocoder
from scraper.store import EventStore
from scraper.pipeline import run_pipeline, discover_event_urls, process_single_event
from scraper.uploader import ImageUploader
from scraper.cleanup import ImageCleanup

st.set_page_config(page_title="Howler Scraper", page_icon="🎵", layout="wide")


@st.cache_resource
def get_db():
    client = MongoClient(MONGODB_CONNECTION_STRING)
    return client[MONGODB_DATABASE_NAME]


def get_store():
    return EventStore(db=get_db())


def get_geocoder():
    return Geocoder(db=get_db(), api_key=GOOGLE_MAPS_API_KEY)


# --- Sidebar Navigation ---
page = st.sidebar.radio("Navigation", ["Scrape", "Duplicate Review", "History", "Image Cleanup"])


# === SCRAPE PAGE ===
if page == "Scrape":
    st.title("Howler Event Scraper")

    # --- Session state defaults ---
    _SCRAPE_DEFAULTS = {
        "scrape_status": "idle",        # idle | running | paused | reviewing | complete
        "scrape_log": [],
        "scrape_counts": {"found": 0, "inserted": 0, "duplicates": 0, "failures": 0},
        "scrape_progress": 0.0,
        "scrape_status_text": "",
        "scrape_event_urls": [],
        "scrape_current_index": 0,
        "scrape_category": None,
        "scrape_dry_run": False,
        "scrape_details": [],
        "scrape_staged_events": [],     # list of fully-processed event dicts pending review
        "scrape_staged_checked": {},    # url -> bool, checkbox state for each staged event
    }
    for key, default in _SCRAPE_DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = default

    _LEVEL_TAGS = {"info": "INFO", "success": " OK ", "warning": "WARN", "error": "FAIL"}
    _LEVEL_COLORS = {"info": "#b0b0b0", "success": "#4caf50", "warning": "#ff9800", "error": "#f44336"}

    def _render_log_html(log_lines, placeholder):
        lines_html = ""
        for entry in log_lines[-80:]:
            color = _LEVEL_COLORS.get(entry["level"], "#b0b0b0")
            tag = _LEVEL_TAGS.get(entry["level"], "INFO")
            escaped = entry["message"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            lines_html += f'<div style="color:{color}">[{tag}] {escaped}</div>'
        placeholder.html(f"""
        <div style="
            background:#1e1e1e; color:#d4d4d4;
            font-family:'Courier New',monospace; font-size:13px;
            padding:12px; border-radius:6px;
            height:250px; overflow-y:auto; line-height:1.5;
        " id="scraper-log">{lines_html}</div>
        <script>
            var el = document.getElementById('scraper-log');
            if (el) el.scrollTop = el.scrollHeight;
        </script>
        """)

    def _log(level, message):
        st.session_state.scrape_log.append({"level": level, "message": message})

    def _start_scrape(cat_name, cat_id, dry_run):
        for key, default in _SCRAPE_DEFAULTS.items():
            st.session_state[key] = copy.deepcopy(default)
        st.session_state.scrape_status = "running"
        st.session_state.scrape_category = (cat_name, cat_id)
        st.session_state.scrape_dry_run = dry_run

    def _request_pause():
        st.session_state.scrape_status = "paused"

    def _request_resume():
        st.session_state.scrape_status = "running"

    def _request_cancel():
        for key, default in _SCRAPE_DEFAULTS.items():
            st.session_state[key] = copy.deepcopy(default)

    status = st.session_state.scrape_status

    # --- Idle: show start buttons ---
    if status == "idle":
        dry_run = st.checkbox("Dry Run (no database writes)")
        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("Scrape Festivals"):
                _start_scrape("festivals", CATEGORIES["festivals"], dry_run)
                st.rerun()
        with col2:
            if st.button("Scrape Music Events"):
                _start_scrape("music", CATEGORIES["music"], dry_run)
                st.rerun()
        with col3:
            if st.button("Scrape All"):
                _start_scrape("all", None, dry_run)
                st.rerun()

    # --- Active states: unified layout for running / paused / complete ---
    if status in ("running", "paused", "complete", "reviewing"):
        cat_name = st.session_state.scrape_category[0]
        counts = st.session_state.scrape_counts
        total = counts["found"]
        current_idx = st.session_state.scrape_current_index

        # Header
        if status == "running":
            label = "Resuming" if current_idx > 0 else "Scraping"
            st.subheader(f"{label}: {cat_name.title()}")
        elif status == "paused":
            st.subheader(f"Paused: {cat_name.title()} — {current_idx}/{total} processed")
        elif status == "reviewing":
            st.subheader(f"Review: {cat_name.title()} — {len(st.session_state.scrape_staged_events)} events ready")
        else:
            st.subheader(f"Complete: {cat_name.title()}")

        # Progress bar
        progress_bar = st.progress(st.session_state.scrape_progress)

        # Status text + action buttons
        btn_cols = st.columns([6, 1, 1])
        status_text = btn_cols[0].empty()
        status_text.text(st.session_state.scrape_status_text)

        if status == "running":
            btn_cols[1].button("Pause", on_click=_request_pause, type="primary")
        elif status == "paused":
            btn_cols[1].button("Resume", on_click=_request_resume, type="primary")
            btn_cols[2].button("Cancel", on_click=_request_cancel)
        elif status in ("complete", "reviewing"):
            btn_cols[1].button("Clear", on_click=_request_cancel)

        # Counters
        counter_cols = st.columns(4)
        metric_found = counter_cols[0].empty()
        metric_inserted = counter_cols[1].empty()
        metric_duplicates = counter_cols[2].empty()
        metric_failures = counter_cols[3].empty()
        metric_found.metric("Found", counts["found"])
        metric_inserted.metric("Inserted", counts["inserted"])
        metric_duplicates.metric("Duplicates", counts["duplicates"])
        metric_failures.metric("Failures", counts["failures"])

        # Console log
        log_placeholder = st.empty()
        _render_log_html(st.session_state.scrape_log, log_placeholder)

        # Details table
        if st.session_state.scrape_details:
            st.dataframe(st.session_state.scrape_details, use_container_width=True)

        if status == "complete":
            st.success("Scrape complete!")

    # === VETTING SECTION ===
    if status == "reviewing":
        staged = st.session_state.scrape_staged_events
        st.divider()
        st.subheader(f"Review {len(staged)} events before inserting")
        st.caption("All events are selected by default. Uncheck any you don't want added to the database.")

        sel_col1, sel_col2, _ = st.columns([1, 1, 6])
        if sel_col1.button("Select All"):
            for e in staged:
                st.session_state.scrape_staged_checked[e["url"]] = True
            st.rerun()
        if sel_col2.button("Deselect All"):
            for e in staged:
                st.session_state.scrape_staged_checked[e["url"]] = False
            st.rerun()

        st.divider()

        for idx, event_doc in enumerate(staged):
            event_url = event_doc["url"]
            img_path = event_doc.get("imgPath", "")
            img_url = (
                f"https://storage.googleapis.com/{GCS_BUCKET_NAME}/images/{img_path}"
                if img_path else None
            )

            col_check, col_img, col_info = st.columns([0.5, 1.5, 6])

            with col_check:
                new_val = st.checkbox(
                    "",
                    value=st.session_state.scrape_staged_checked.get(event_url, True),
                    key=f"vet_{idx}",
                )
                st.session_state.scrape_staged_checked[event_url] = new_val

            with col_img:
                if img_url:
                    st.image(img_url, use_container_width=True)
                else:
                    st.markdown("*(no image)*")

            with col_info:
                date_val = event_doc.get("date")
                date_str = date_val.strftime("%d %b %Y") if date_val else "Unknown date"
                price = event_doc.get("price", 0)
                price_str = f"R{price:.0f}+" if price else "Free"
                st.markdown(f"**{event_doc.get('name', 'Unknown')}**")
                st.caption(f"🗓 {date_str} · 📍 {event_doc.get('address', '')} · 🎟 {price_str}")
                desc = event_doc.get("description", "")
                if desc:
                    st.caption(desc[:120] + ("..." if len(desc) > 120 else ""))

            st.divider()

        selected_count = sum(
            1 for v in st.session_state.scrape_staged_checked.values() if v
        )

        if st.button(
            f"Confirm & Insert {selected_count} of {len(staged)} events →",
            type="primary",
            disabled=selected_count == 0,
        ):
            _store = get_store()
            inserted = 0
            duplicates = 0
            for event_doc in staged:
                if not st.session_state.scrape_staged_checked.get(event_doc["url"], False):
                    continue
                existing = _store.find_existing_event(
                    event_doc["name"], event_doc["date"], event_doc["url"]
                )
                if existing:
                    _store.flag_for_review(
                        event_doc, str(existing["_id"]),
                        "duplicate: name + date or URL match"
                    )
                    duplicates += 1
                else:
                    _store.insert_event(event_doc)
                    inserted += 1

            counts = st.session_state.scrape_counts
            counts["inserted"] = inserted
            counts["duplicates"] += duplicates

            run_id = _store.create_run_record(st.session_state.scrape_category[0])
            _store.update_run_record(
                run_id, counts["found"], inserted, duplicates, counts["failures"]
            )

            st.session_state.scrape_staged_events = []
            st.session_state.scrape_staged_checked = {}
            st.session_state.scrape_status = "complete"
            st.rerun()

    # --- Execute: drive the event loop from session state ---
    if status == "running":
        cat_name, cat_id = st.session_state.scrape_category
        dry_run = st.session_state.scrape_dry_run

        client = HowlerClient()
        geocoder = get_geocoder()
        store = get_store()

        uploader_inst = None
        if not dry_run and ENABLE_IMAGE_UPLOAD:
            try:
                uploader_inst = ImageUploader(GCS_SERVICE_ACCOUNT_PATH, GCS_BUCKET_NAME)
            except Exception:
                pass

        # Phase 1: Discover URLs (only on first run, skip on resume)
        if not st.session_state.scrape_event_urls:
            status_text.text("Discovering event URLs...")
            _log("info", "Discovering event URLs...")
            _render_log_html(st.session_state.scrape_log, log_placeholder)

            def _on_page(page_num, urls_so_far):
                status_text.text(f"Fetching listing page {page_num}... ({urls_so_far} events found)")
                _log("info", f"Fetching listing page {page_num}... ({urls_so_far} found so far)")
                _render_log_html(st.session_state.scrape_log, log_placeholder)

            all_urls = []
            if cat_id is None:
                for c_name, c_id in CATEGORIES.items():
                    _log("info", f"Discovering {c_name} events...")
                    _render_log_html(st.session_state.scrape_log, log_placeholder)
                    urls = discover_event_urls(client, f"{HOWLER_BASE_URL}/categories/{c_id}", page_callback=_on_page)
                    all_urls.extend(urls)
                    _log("info", f"Found {len(urls)} {c_name} events")
                    _render_log_html(st.session_state.scrape_log, log_placeholder)
            else:
                all_urls = discover_event_urls(client, f"{HOWLER_BASE_URL}/categories/{cat_id}", page_callback=_on_page)

            st.session_state.scrape_event_urls = all_urls
            st.session_state.scrape_counts["found"] = len(all_urls)
            metric_found.metric("Found", len(all_urls))
            _log("success", f"Discovery complete — {len(all_urls)} events found")
            _render_log_html(st.session_state.scrape_log, log_placeholder)

        # Phase 2: Process events one by one from current_index
        event_urls = st.session_state.scrape_event_urls
        total = len(event_urls)
        i = st.session_state.scrape_current_index
        use_staging = not dry_run

        while i < total:
            # Check if pause was requested (on_click already set status to "paused")
            if st.session_state.scrape_status != "running":
                _log("warning", f"Paused at event {i}/{total}")
                st.session_state.scrape_status_text = f"Paused — {i}/{total} processed"
                st.rerun()

            idx = i + 1
            url = event_urls[i]

            # Update UI
            msg = f"[{idx}/{total}] Processing: {url}"
            prog = idx / total
            progress_bar.progress(prog)
            status_text.text(msg)
            st.session_state.scrape_progress = prog
            st.session_state.scrape_status_text = msg

            # Process this single event
            detail = process_single_event(url, client, geocoder, store, dry_run, uploader_inst, stage_only=use_staging)
            st.session_state.scrape_details.append({k: v for k, v in detail.items() if k != "event_doc"})

            # Update counters + log
            counts = st.session_state.scrape_counts
            if detail["status"] == "staged":
                st.session_state.scrape_staged_events.append(detail["event_doc"])
                st.session_state.scrape_staged_checked[url] = True
                counts["inserted"] += 1
                _log("info", f"[{idx}/{total}] Staged: {detail.get('name', url)}")
            elif detail["status"] == "inserted":
                counts["inserted"] += 1
                _log("success", f"[{idx}/{total}] Inserted: {detail.get('name', url)}")
            elif detail["status"] == "duplicate":
                counts["duplicates"] += 1
                _log("warning", f"[{idx}/{total}] Duplicate: {detail.get('name', url)}")
            elif detail["status"] in ("fetch_failed", "parse_failed"):
                counts["failures"] += 1
                _log("error", f"[{idx}/{total}] Failed: {url} — {detail.get('error', detail['status'])}")
            elif detail["status"] == "dry_run":
                _log("info", f"[{idx}/{total}] [DRY RUN] {detail.get('name', url)}")

            if detail.get("img"):
                _log("success", f"[{idx}/{total}] Image uploaded: {detail['img']}")

            # Update live UI
            metric_found.metric("Found", counts["found"])
            inserted_label = "Staged" if not st.session_state.scrape_dry_run else "Dry Run"
            metric_inserted.metric(inserted_label, counts["inserted"])
            metric_duplicates.metric("Duplicates", counts["duplicates"])
            metric_failures.metric("Failures", counts["failures"])
            _render_log_html(st.session_state.scrape_log, log_placeholder)

            # Advance index — saved to session state so resume picks up here
            i += 1
            st.session_state.scrape_current_index = i

        # All events processed — run record is created in the confirm handler after user reviews
        st.session_state.scrape_progress = 1.0
        st.session_state.scrape_status_text = "Complete!"
        if dry_run or not st.session_state.scrape_staged_events:
            st.session_state.scrape_status = "complete"
            _log("success", "Dry run complete!" if dry_run else "Scrape complete — no events to stage.")
        else:
            staged_count = len(st.session_state.scrape_staged_events)
            st.session_state.scrape_status = "reviewing"
            _log("success", f"Processing complete — review {staged_count} staged events before inserting")

        st.rerun()


# === DUPLICATE REVIEW PAGE ===
elif page == "Duplicate Review":
    st.title("Duplicate Review Queue")

    store = get_store()

    # Clean up stale reviews whose existing events have been deleted
    stale_count = store.cleanup_stale_reviews()
    if stale_count:
        st.info(f"Removed {stale_count} stale review(s) — existing events no longer in database.")

    reviews = store.get_pending_reviews()

    if not reviews:
        st.info("No pending duplicates to review.")
    else:
        st.write(f"**{len(reviews)} pending reviews**")

        for review in reviews:
            with st.expander(f"{review['howlerData'].get('name', 'Unknown')} — {review['reason']}"):
                # Look up existing event
                existing_id = review.get("existingEventId")
                existing = None
                if existing_id and existing_id != "None":
                    try:
                        existing = get_db()["Events"].find_one({"_id": ObjectId(existing_id)})
                    except Exception:
                        existing = None

                if existing:
                    col_left, col_right = st.columns(2)
                else:
                    col_left, col_right = st.columns([1, 1])

                with col_left:
                    st.subheader("Howler Data (new)")
                    howler = review["howlerData"]
                    st.write(f"**Name:** {howler.get('name', '')}")
                    st.write(f"**Date:** {howler.get('date', '')}")
                    st.write(f"**Address:** {howler.get('address', '')}")
                    st.write(f"**Price:** R{howler.get('price', 0):.2f}")
                    st.write(f"**URL:** {howler.get('url', '')}")

                with col_right:
                    if existing:
                        st.subheader("Existing Event")
                        st.write(f"**Name:** {existing.get('name', '')}")
                        st.write(f"**Date:** {existing.get('date', '')}")
                        st.write(f"**Address:** {existing.get('address', '')}")
                        st.write(f"**Price:** R{existing.get('price', 0):.2f}")
                        st.write(f"**URL:** {existing.get('url', '')}")
                    else:
                        st.subheader("Existing Event")
                        st.warning("Existing event not found — it may have been deleted.")

                review_id = review["_id"]
                btn_col1, btn_col2, btn_col3 = st.columns(3)
                with btn_col1:
                    if st.button("Approve (Insert)", key=f"approve_{review_id}"):
                        store.approve_review(review_id)
                        st.rerun()
                with btn_col2:
                    if st.button("Skip", key=f"skip_{review_id}"):
                        store.skip_review(review_id)
                        st.rerun()
                with btn_col3:
                    if st.button("Update Existing", key=f"update_{review_id}", disabled=not existing):
                        store.update_existing_from_review(review_id)
                        st.rerun()


# === HISTORY PAGE ===
elif page == "History":
    st.title("Scrape History")

    store = get_store()
    runs = store.get_run_history()

    if not runs:
        st.info("No scrape runs yet.")
    else:
        for run in runs:
            with st.expander(
                f"{run.get('category', '').title()} — {run.get('startedAt', 'N/A')}"
            ):
                col_a, col_b, col_c, col_d = st.columns(4)
                col_a.metric("Found", run.get("eventsFound", 0))
                col_b.metric("Inserted", run.get("inserted", 0))
                col_c.metric("Duplicates", run.get("duplicates", 0))
                col_d.metric("Failures", run.get("failures", 0))
                st.write(f"**Started:** {run.get('startedAt', 'N/A')}")
                st.write(f"**Completed:** {run.get('completedAt', 'N/A')}")


# === IMAGE CLEANUP PAGE ===
elif page == "Image Cleanup":
    st.title("Image Cleanup")
    st.write("Find and delete GCS images that are no longer referenced by any event in the database.")

    try:
        cleanup = ImageCleanup(GCS_SERVICE_ACCOUNT_PATH, GCS_BUCKET_NAME, get_db())
    except Exception as e:
        st.error(f"Failed to connect to GCS: {e}")
        st.stop()

    if st.button("Scan for Orphaned Images"):
        with st.spinner("Scanning GCS bucket and database..."):
            orphans = cleanup.find_orphans()
            st.session_state["orphans"] = orphans

    orphans = st.session_state.get("orphans")

    if orphans is None:
        st.info("Click **Scan** to find orphaned images.")
    elif len(orphans) == 0:
        st.success("No orphaned images found — bucket is clean.")
    else:
        st.warning(f"**{len(orphans)} orphaned image(s) found**")

        cols_per_row = 4
        for row_start in range(0, len(orphans), cols_per_row):
            row_orphans = orphans[row_start:row_start + cols_per_row]
            cols = st.columns(cols_per_row)
            for col, filename in zip(cols, row_orphans):
                url = f"https://storage.googleapis.com/{GCS_BUCKET_NAME}/images/{filename}"
                with col:
                    st.image(url, caption=filename, use_container_width=True)

        st.divider()

        if st.button("Delete All Orphaned Images", type="primary"):
            with st.spinner(f"Deleting {len(orphans)} image(s)..."):
                result = cleanup.delete_orphans(orphans)
            st.session_state["orphans"] = None

            col1, col2 = st.columns(2)
            col1.metric("Deleted", len(result.deleted))
            col2.metric("Errors", len(result.errors))

            if result.errors:
                st.error("Some deletions failed:")
                for err in result.errors:
                    st.write(f"- {err}")
            else:
                st.success("All orphaned images deleted successfully.")
