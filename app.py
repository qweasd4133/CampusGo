import math
from datetime import datetime, timedelta, timezone
from html import escape

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation

MAP_START = (24.2272, 120.58067)
CATEGORIES = {
    "讀書會": "📚",
    "運動揪團": "🏀",
    "美食聚餐": "🍔",
    "遊戲揪團": "🎮",
}
TAIPEI = timezone(timedelta(hours=8))

st.set_page_config(page_title="Campus Go 校園揪團平台", page_icon="🎓", layout="wide")
st.title("🎓 Campus Go 校園揪團平台")
st.caption("尋找校園附近的活動，找到一起學習、運動與生活的夥伴。")


def api(action, **fields):
    try:
        url = st.secrets["GAS_WEB_APP_URL"]
        token = st.secrets["GAS_API_TOKEN"]
    except (FileNotFoundError, KeyError):
        st.error("請確認 .streamlit/secrets.toml 已正確設定。")
        return None
    try:
        response = requests.post(url, json={"action": action, "token": token, **fields}, timeout=30)
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError):
        st.error("API 連線失敗，請確認 GAS 部署網址、公開存取權限與網路。")
        return None
    if not isinstance(result, dict):
        st.error("API 回傳格式錯誤。")
        return None
    if result.get("status") != "ok":
        st.error(str(result.get("message", "API 操作失敗")))
        return None
    return result


def haversine(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2)**2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2)**2
    return 6371 * 2 * math.asin(math.sqrt(min(1.0, max(0.0, a))))


page = st.sidebar.radio("功能選單", ["🔍 尋找活動", "➕ 建立活動"])

if page == "🔍 尋找活動":
    st.sidebar.header("📍 出發位置")
    mode = st.sidebar.radio("定位方式", ["手動輸入座標", "瀏覽器目前位置"])
    if mode == "瀏覽器目前位置":
        with st.sidebar:
            st.caption("點擊定位按鈕並允許瀏覽器取得位置。")
            geo = streamlit_geolocation() or {}
        if geo.get("latitude") is not None and geo.get("longitude") is not None:
            origin = (float(geo["latitude"]), float(geo["longitude"]))
            st.sidebar.success("已取得目前位置")
        else:
            origin = MAP_START
            st.sidebar.info("尚未取得定位，暫以靜宜大學為出發點。")
    else:
        lat = st.sidebar.number_input("緯度", -90.0, 90.0, MAP_START[0], format="%.6f")
        lng = st.sidebar.number_input("經度", -180.0, 180.0, MAP_START[1], format="%.6f")
        origin = (lat, lng)

    st.sidebar.header("活動篩選")
    keyword = st.sidebar.text_input("活動名稱 / 地點關鍵字")
    hide_full = st.sidebar.checkbox("隱藏已額滿活動")
    category = st.sidebar.selectbox("活動類別", ["全部", *CATEGORIES])
    radius = st.sidebar.slider("搜尋半徑（公里）", 1, 100, 10)
    if st.sidebar.checkbox("不限距離"):
        radius = None
    st.sidebar.button("重新整理活動")

    result = api("listEvents")
    if result is None:
        st.stop()
    events = []
    for e in result.get("events", []):
        try:
            e = dict(e)
            e["distance"] = haversine(*origin, float(e["lat"]), float(e["lng"]))
            e["remaining"] = int(e["remaining"])
        except (ValueError, TypeError, KeyError):
            continue
        if radius is not None and e["distance"] > radius:
            continue
        if category != "全部" and e["category"] != category:
            continue
        if keyword.casefold() not in (str(e["title"]) + " " + str(e["location"])).casefold():
            continue
        if hide_full and e["remaining"] <= 0:
            continue
        events.append(e)
    events.sort(key=lambda e: e["distance"])
    st.metric("符合條件的活動", len(events))
    left, right = st.columns([2, 3])
    with right:
        st.subheader("🗺️ 活動地圖")
        m = folium.Map(location=origin, zoom_start=14, tiles="OpenStreetMap")
        folium.Marker(origin, tooltip="出發位置", icon=folium.Icon(color="blue", icon="home")).add_to(m)
        if radius is not None:
            folium.Circle(origin, radius=radius * 1000, color="blue", fill=False).add_to(m)
        for e in events:
            folium.Marker([float(e["lat"]), float(e["lng"])], tooltip=escape(str(e["title"])), icon=folium.Icon(color="red" if e["remaining"] <= 0 else "green")).add_to(m)
        st_folium(m, height=480, use_container_width=True, returned_objects=[], key="browse_map")
        st.caption("藍色：出發位置｜綠色：可報名｜紅色：已額滿。距離為直線距離。")
    with left:
        st.subheader("📋 活動列表")
        if not events:
            st.info("目前沒有符合條件的活動，可調整篩選或建立新活動。")
        for e in events:
            eid = str(e["event_id"])
            with st.container(border=True):
                st.subheader(f"{CATEGORIES.get(e['category'], '📌')} {e['title']}")
                st.text(f"地點：{e['location']}\n時間：{e['event_time']}\n主辦人：{e['creator']}")
                st.caption(f"直線距離 {e['distance']:.2f} 公里｜已報名 {e['joined_count']}/{e['max_people']} 人")
                if e.get("description"):
                    st.text(str(e["description"]))
                st.link_button("Google Maps 導航", f"https://www.google.com/maps/dir/?api=1&destination={float(e['lat'])},{float(e['lng'])}")
                if e["remaining"] <= 0:
                    st.warning("活動已額滿")
                else:
                    with st.form(f"join_{eid}"):
                        nickname = st.text_input("報名暱稱", max_chars=40)
                        if st.form_submit_button("報名活動"):
                            if not nickname.strip():
                                st.warning("請輸入暱稱。")
                            elif api("joinEvent", event_id=eid, nickname=nickname.strip()):
                                st.session_state["notice"] = "報名成功！"
                                st.rerun()
                with st.expander("查看報名成員"):
                    if st.button("載入名單", key=f"members_{eid}"):
                        members = api("listJoins", event_id=eid)
                        if members is not None:
                            joins = members.get("joins", [])
                            if not joins:
                                st.info("目前尚無報名者。")
                            for j in joins:
                                st.text(f"{j['nickname']}｜{j['joined_at']}")
    if st.session_state.get("notice"):
        st.success(st.session_state.pop("notice"))

else:
    st.header("➕ 建立校園活動")
    st.info("請先在地圖上點擊活動地點，再填寫活動資料。")
    m = folium.Map(location=MAP_START, zoom_start=16, tiles="OpenStreetMap")
    m.add_child(folium.LatLngPopup())
    clicked = st_folium(m, height=400, use_container_width=True, returned_objects=["last_clicked"], key="create_map") or {}
    if clicked.get("last_clicked"):
        p = clicked["last_clicked"]
        st.session_state["picked"] = (float(p["lat"]), float(p["lng"]))
    picked = st.session_state.get("picked")
    if picked is None:
        st.warning("尚未選擇地圖座標，無法建立活動。")
    else:
        st.success(f"已選擇座標：{picked[0]:.6f}, {picked[1]:.6f}")
    now = datetime.now(TAIPEI)
    with st.form("create_event"):
        title = st.text_input("活動名稱", max_chars=80)
        category = st.selectbox("活動類別", list(CATEGORIES), format_func=lambda x: f"{CATEGORIES[x]} {x}")
        location = st.text_input("地點名稱", max_chars=100)
        day = st.date_input("活動日期", value=now.date())
        clock = st.time_input("活動時間", value=now.time().replace(second=0, microsecond=0))
        max_people = st.number_input("人數上限", min_value=1, max_value=100, value=5, step=1)
        creator = st.text_input("主辦人暱稱", max_chars=40)
        description = st.text_area("活動說明", max_chars=500)
        submitted = st.form_submit_button("發布活動", disabled=picked is None)
        if submitted:
            if not title.strip() or not location.strip() or not creator.strip():
                st.warning("請填寫活動名稱、地點及主辦人暱稱。")
            elif picked is None:
                st.warning("請先在地圖選點。")
            elif api("createEvent", title=title.strip(), category=category, location=location.strip(), lat=picked[0], lng=picked[1], event_time=datetime.combine(day, clock).strftime("%Y-%m-%d %H:%M:%S"), max_people=int(max_people), creator=creator.strip(), description=description.strip()):
                st.success("活動建立成功！請切換到「尋找活動」查看。")
