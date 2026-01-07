# -*- coding: utf-8 -*-
import re
import json
import csv
import time
import urllib.request
from datetime import datetime, timezone
import streamlit as st
import io
import pandas as pd

st.set_page_config(page_title="App Store Reviews Collector", layout="centered")
st.title("📥 Сбор отзывов App Store по RSS API")

# ========================= ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =========================

def extract_app_id(url):
    match = re.search(r"id(\d+)", url)
    if not match:
        raise ValueError("Не удалось определить ID приложения из ссылки.")
    return match.group(1)

def parse_apple_date(s):
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def request_url(url, retries=5, delay=2):
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                return resp.read().decode("utf-8")
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(delay)
    return None


# ========================= UI =========================

app_url = st.text_input(
    "Ссылка на приложение App Store",
    "https://apps.apple.com/ru/app/duolingo-%D1%83%D1%80%D0%BE%D0%BA%D0%B8-%D0%B8%D0%BD%D0%BE%D1%81%D1%82%D1%80%D0%B0%D0%BD%D0%BD%D0%BE%D0%B3%D0%BE/id570060128"
)

region = st.selectbox(
    "Регион App Store",
    ["us", "ru", "de", "fr", "gb", "jp", "cn", "es", "it"],
    index=1
)

date_input = st.date_input(
    "Дата, начиная с которой собирать отзывы",
    value=datetime.utcnow().date()
)

max_reviews = st.number_input(
    "Максимальное количество отзывов (до 499)",
    min_value=1,
    max_value=499,
    value=200
)

lang_filter = st.selectbox(
    "Фильтр по языку (можно оставить пустым)",
    ["", "ru", "en", "de", "fr", "es", "it", "jp", "cn"]
)

start_date = datetime(
    date_input.year, date_input.month, date_input.day, tzinfo=timezone.utc
)


# ========================= КНОПКА =========================

if st.button("🚀 Собрать отзывы"):
    try:
        app_id = extract_app_id(app_url)
    except Exception as e:
        st.error(str(e))
        st.stop()

    base_url = "https://itunes.apple.com/{region}/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"

    all_reviews = []
    page = 1
    fetched = 0

    progress = st.progress(0)
    status = st.empty()

    while True:
        url = base_url.format(region=region, page=page, app_id=app_id)
        status.write(f"Загружаю страницу {page}...")

        try:
            data = request_url(url)
        except Exception as e:
            st.error(f"Ошибка сети на странице {page}: {e}")
            break

        try:
            json_data = json.loads(data)
        except Exception:
            st.error("Ошибка разбора JSON. Остановка.")
            break

        feed = json_data.get("feed", {})
        entries = feed.get("entry", [])

        if page == 1 and len(entries) > 0:
            entries = entries[1:]

        if not entries:
            break

        for entry in entries:
            fetched += 1

            review_date = parse_apple_date(
                entry.get("updated", {}).get("label", "")
            )

            if review_date and review_date < start_date:
                continue

            review_lang = entry.get("content", {}).get("attributes", {}).get("lang", "").lower()

            if lang_filter and review_lang and review_lang != lang_filter:
                continue

            all_reviews.append([
                entry.get("id", {}).get("label", ""),
                review_date.isoformat() if review_date else "",
                entry.get("author", {}).get("name", {}).get("label", ""),
                entry.get("im:rating", {}).get("label", ""),
                entry.get("title", {}).get("label", ""),
                entry.get("content", {}).get("label", ""),
                region,
                entry.get("im:version", {}).get("label", ""),
                entry.get("im:voteCount", {}).get("label", ""),
                entry.get("developerResponse", {}).get("body", "")
            ])

            if len(all_reviews) >= max_reviews:
                break

        if len(all_reviews) >= max_reviews:
            break

        page += 1
        progress.progress(min(len(all_reviews) / max_reviews, 1.0))
        time.sleep(2)

    status.write("Готово ✅")

    if not all_reviews:
        st.warning("Отзывы не найдены")
        st.stop()

    df = pd.DataFrame(all_reviews, columns=[
        "review_id",
        "date",
        "user_name",
        "rating",
        "title",
        "text",
        "country",
        "version",
        "likes_count",
        "developer_response"
    ])

    st.write(f"Найдено отзывов: **{fetched}**")
    st.write(f"Сохранено отзывов: **{len(df)}**")

    st.dataframe(df)

    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False, encoding="utf-8-sig")
    csv_data = csv_buffer.getvalue()

    st.download_button(
        label="⬇️ Скачать CSV",
        data=csv_data,
        file_name=f"appstore_reviews_{app_id}_{region}.csv",
        mime="text/csv"
    )
