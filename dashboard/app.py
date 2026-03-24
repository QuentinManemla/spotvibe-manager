import streamlit as st
from pymongo import MongoClient
from bson import ObjectId
from scraper.config import (
    MONGODB_CONNECTION_STRING, MONGODB_DATABASE_NAME, GOOGLE_MAPS_API_KEY,
    HOWLER_BASE_URL, CATEGORIES,
)
from scraper.client import HowlerClient
from scraper.geocoder import Geocoder
from scraper.store import EventStore
from scraper.pipeline import run_pipeline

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
page = st.sidebar.radio("Navigation", ["Scrape", "Duplicate Review", "History"])


# === SCRAPE PAGE ===
if page == "Scrape":
    st.title("Howler Event Scraper")

    col1, col2, col3 = st.columns(3)

    dry_run = st.checkbox("Dry Run (no database writes)")

    with col1:
        scrape_festivals = st.button("Scrape Festivals")
    with col2:
        scrape_music = st.button("Scrape Music Events")
    with col3:
        scrape_all = st.button("Scrape All")

    categories_to_run = []
    if scrape_festivals:
        categories_to_run = [("festivals", CATEGORIES["festivals"])]
    elif scrape_music:
        categories_to_run = [("music", CATEGORIES["music"])]
    elif scrape_all:
        categories_to_run = list(CATEGORIES.items())

    if categories_to_run:
        client = HowlerClient()
        geocoder = get_geocoder()
        store = get_store()

        for cat_name, cat_id in categories_to_run:
            st.subheader(f"Scraping: {cat_name.title()}")
            progress_bar = st.progress(0)
            status_text = st.empty()

            def update_progress(current, total, message):
                progress_bar.progress(current / total if total > 0 else 0)
                status_text.text(message)

            category_url = f"{HOWLER_BASE_URL}/categories/{cat_id}"
            result = run_pipeline(
                client=client,
                geocoder=geocoder,
                store=store,
                category_url=category_url,
                category_name=cat_name,
                dry_run=dry_run,
                progress_callback=update_progress,
            )

            progress_bar.progress(1.0)
            status_text.text("Complete!")

            col_a, col_b, col_c, col_d = st.columns(4)
            col_a.metric("Found", result.events_found)
            col_b.metric("Inserted", result.inserted)
            col_c.metric("Duplicates", result.duplicates)
            col_d.metric("Failures", result.failures)

            if result.details:
                st.dataframe(result.details, use_container_width=True)


# === DUPLICATE REVIEW PAGE ===
elif page == "Duplicate Review":
    st.title("Duplicate Review Queue")

    store = get_store()
    reviews = store.get_pending_reviews()

    if not reviews:
        st.info("No pending duplicates to review.")
    else:
        st.write(f"**{len(reviews)} pending reviews**")

        for review in reviews:
            with st.expander(f"{review['howlerData'].get('name', 'Unknown')} — {review['reason']}"):
                col_left, col_right = st.columns(2)

                with col_left:
                    st.subheader("Howler Data (new)")
                    howler = review["howlerData"]
                    st.write(f"**Name:** {howler.get('name', '')}")
                    st.write(f"**Date:** {howler.get('date', '')}")
                    st.write(f"**Address:** {howler.get('address', '')}")
                    st.write(f"**Price:** R{howler.get('price', 0):.2f}")
                    st.write(f"**URL:** {howler.get('url', '')}")

                with col_right:
                    st.subheader("Existing Event")
                    existing_id = review.get("existingEventId")
                    if existing_id:
                        existing = get_db()["Events"].find_one({"_id": ObjectId(existing_id)})
                        if existing:
                            st.write(f"**Name:** {existing.get('name', '')}")
                            st.write(f"**Date:** {existing.get('date', '')}")
                            st.write(f"**Address:** {existing.get('address', '')}")
                            st.write(f"**Price:** R{existing.get('price', 0):.2f}")
                            st.write(f"**URL:** {existing.get('url', '')}")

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
                    if st.button("Update Existing", key=f"update_{review_id}"):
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
