import streamlit as st
import streamlit.components.v1 as components
import yt_dlp
import cv2
import numpy as np
import os
import base64
import glob
import json
import uuid
import requests
from PIL import Image
from rembg import remove, new_session

st.set_page_config(page_title="멀티 PIP 캐릭터 뷰어", layout="centered")
st.title("✨ 멀티 이미지 & 영상 PIP 플레이어")

if "media_items" not in st.session_state:
    st.session_state["media_items"] = []

IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}

@st.cache_resource
def get_rembg_session():
    return new_session("u2netp")

def try_cobalt_fallback(url, out_prefix):
    cobalt_endpoints = [
        "https://api.cobalt.tools/",
        "https://cobalt-api.kwiatekmiki.com/",
        "https://cobalt.api.timelessnesses.me/"
    ]
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json"
    }
    payload = {
        "url": url,
        "videoQuality": "720",
        "filenameStyle": "basic"
    }
    for endpoint in cobalt_endpoints:
        try:
            res = requests.post(endpoint, json=payload, headers=headers, timeout=12)
            if res.status_code == 200:
                data = res.json()
                dl_url = data.get("url")
                if dl_url:
                    vid_res = requests.get(dl_url, timeout=30)
                    if vid_res.status_code == 200 and len(vid_res.content) > 10000:
                        out_path = f"{out_prefix}.mp4"
                        with open(out_path, "wb") as f:
                            f.write(vid_res.content)
                        return out_path
        except Exception:
            continue
    return None

def download_youtube(url, out_prefix, cookie_path=None):
    for f in glob.glob(f"{out_prefix}.*"):
        if os.path.exists(f):
            os.remove(f)

    client_orders = [
        ['tv', 'mweb'],
        ['android', 'ios'],
        ['web']
    ]
    
    last_error = None
    for clients in client_orders:
        ydl_opts = {
            'format': 'best[ext=mp4]/best/bestvideo+bestaudio/bestvideo',
            'outtmpl': f'{out_prefix}.%(ext)s',
            'quiet': True,
            'no_warnings': True,
            'nocheckcertificate': True,
            'geo_bypass': True,
            'extractor_args': {
                'youtube': {
                    'player_client': clients,
                    'skip': ['dash', 'hls'] if 'tv' in clients else []
                }
            }
        }
        if cookie_path and os.path.exists(cookie_path):
            ydl_opts['cookiefile'] = cookie_path

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            files = glob.glob(f"{out_prefix}.*")
            if files:
                return files[0], False
        except Exception as e:
            last_error = e
            continue

    fallback_file = try_cobalt_fallback(url, out_prefix)
    if fallback_file:
        return fallback_file, False

    raise Exception(
        f"유튜브 봇 차단됨 ({last_error}).\n"
        "💡 아래 '🍪 유튜브 쿠키(cookies.txt) 첨부'에 쿠키 파일을 올리거나 '📁 내 기기 파일 직접 올리기'를 이용해 주세요."
    )

def process_chroma_frame(frame, sensitivity, edge, feather, kernel):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    lower_green = np.array([30, sensitivity, sensitivity])
    upper_green = np.array([92, 255, 255])
    mask = cv2.inRange(hsv, lower_green, upper_green)

    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    if edge > 0:
        iterations = max(1, edge // 20)
        mask = cv2.dilate(mask, kernel, iterations=iterations)

    if feather > 0:
        ksize = feather * 2 + 1
        alpha = cv2.GaussianBlur(255 - mask, (ksize, ksize), 0).astype(np.float32) / 255.0
    else:
        alpha = (255 - mask).astype(np.float32) / 255.0

    b, g, r = cv2.split(frame)
    if edge > 0:
        max_rb = np.maximum(r, b)
        green_excess = g.astype(np.int16) - max_rb.astype(np.int16)
        spill_threshold = max(5, 65 - edge)
        spill_mask = green_excess > spill_threshold
        g[spill_mask] = max_rb[spill_mask]
        frame = cv2.merge([b, g, r])

    return (frame.astype(np.float32) * alpha[:, :, np.newaxis]).astype(np.uint8)

def process_ai_frame(frame_bgr, session):
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil_in = Image.fromarray(rgb)
    pil_out = remove(pil_in, session=session)
    rgba = np.array(pil_out)
    
    rgb_out = rgba[:, :, :3].astype(np.float32)
    alpha = (rgba[:, :, 3:4].astype(np.float32)) / 255.0
    blended_rgb = (rgb_out * alpha).astype(np.uint8)
    return cv2.cvtColor(blended_rgb, cv2.COLOR_RGB2BGR)

# ==========================================
# 1. 미디어(이미지/영상) 목록에 추가하기
# ==========================================
with st.expander("➕ 새 이미지 또는 영상 추가하기 (여러 개 등록 가능)", expanded=True):
    source_type = st.radio(
        "불러오기 방식:",
        ["📁 내 기기 파일 여러 개/하나씩 올리기", "🔗 유튜브 링크로 추가하기"],
        horizontal=True
    )

    uploaded_files = None
    youtube_url = ""
    cookie_file = None

    if "파일" in source_type:
        uploaded_files = st.file_uploader(
            "이미지 또는 영상 선택 (Ctrl/Shift로 여러 개 동시 선택 가능)",
            type=["mp4", "webm", "mov", "png", "jpg", "jpeg", "gif", "webp"],
            accept_multiple_files=True
        )
    else:
        youtube_url = st.text_input("유튜브 링크 입력:", placeholder="https://www.youtube.com/shorts/...")
        with st.expander("🍪 유튜브 봇 차단(Sign in to confirm) 해결용 쿠키 첨부 (선택사항)"):
            st.caption("크롬 확장프로그램 'Get cookies.txt LOCALLY'로 유튜브에서 추출한 cookies.txt 파일을 올리면 봇 차단이 100% 해제됩니다.")
            cookie_file = st.file_uploader("cookies.txt 파일 선택", type=["txt"], key="yt_cookie_uploader")

    nutki_mode = st.radio(
        "배경 제거(누끼) 방식 선택:",
        [
            "없음 (원본 그대로 사용 · 투명 PNG 포함)",
            "🟢 초록 배경(크로마키) 누끼 (빠르고 정밀함)",
            "🤖 일반 배경 자동 AI 누끼 (rembg · 이미지 및 짧은 영상용)"
        ]
    )
    
    chroma_sensitivity, edge_clean, feather_amount = 65, 25, 3
    if "크로마키" in nutki_mode:
        c1, c2, c3 = st.columns(3)
        with c1:
            chroma_sensitivity = st.slider("초록 민감도", 25, 130, 65, 5)
        with c2:
            edge_clean = st.slider("초록 잔상 억제", 0, 60, 25, 5)
        with c3:
            feather_amount = st.slider("경계 페더링", 0, 10, 3, 1)
    elif "AI 누끼" in nutki_mode:
        st.caption("💡 일반 사진/일러스트는 1~2초 만에 처리되며, 동영상은 프레임당 연산이 필요해 5초 이내 짧은 영상 사용을 권장합니다.")

    if st.button("📥 목록에 추가하기", type="primary"):
        targets = []
        if "파일" in source_type:
            if not uploaded_files:
                st.warning("파일을 먼저 선택해주세요.")
            else:
                for uf in uploaded_files:
                    uid = str(uuid.uuid4())[:8]
                    ext = uf.name.split(".")[-1].lower()
                    path = f"in_{uid}.{ext}"
                    with open(path, "wb") as f:
                        f.write(uf.read())
                    targets.append((uf.name, path, ext in IMAGE_EXTS, ext))
        else:
            if not youtube_url:
                st.warning("유튜브 링크를 입력해주세요.")
            else:
                try:
                    cookie_path = None
                    if cookie_file is not None:
                        cookie_path = "temp_yt_cookies.txt"
                        with open(cookie_path, "wb") as cf:
                            cf.write(cookie_file.getvalue())

                    uid = str(uuid.uuid4())[:8]
                    path, is_img = download_youtube(youtube_url, f"yt_{uid}", cookie_path=cookie_path)
                    ext = path.split(".")[-1].lower()
                    targets.append((f"유튜브_{uid}", path, is_img, ext))
                except Exception as e:
                    st.error(str(e))

        if targets:
            is_ai = "AI 누끼" in nutki_mode
            is_chroma = "크로마키" in nutki_mode
            use_nutki = is_ai or is_chroma

            spinner_msg = "AI가 배경을 분석하여 누끼를 따는 중입니다..." if is_ai else "미디어를 처리하여 목록에 추가하는 중입니다..."
            with st.spinner(spinner_msg):
                kernel = np.ones((3, 3), np.uint8)
                ai_session = get_rembg_session() if is_ai else None

                for name, raw_path, is_img, ext in targets:
                    uid = str(uuid.uuid4())[:8]
                    idx = len(st.session_state["media_items"])
                    default_x = min(75, 10 + (idx * 25) % 70)
                    default_y = min(75, 10 + (idx // 3) * 30)

                    if not use_nutki:
                        with open(raw_path, "rb") as f:
                            b64 = base64.b64encode(f.read()).decode()
                        mime_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
                        mime = mime_map.get(ext, "image/png") if is_img else ("video/webm" if ext == "webm" else "video/mp4")
                        st.session_state["media_items"].append({
                            "id": uid,
                            "name": name,
                            "is_image": is_img,
                            "nutki": False,
                            "mime": mime,
                            "b64": b64,
                            "audio_b64": "",
                            "audio_mime": "",
                            "x": default_x,
                            "y": default_y,
                            "size": 45,
                            "zoom": 1.0,
                            "volume": 80,
                            "muted": False
                        })
                    else:
                        tag_prefix = "[AI누끼]" if is_ai else "[초록누끼]"
                        if is_img and ext != "gif":
                            img = cv2.imread(raw_path)
                            if is_ai:
                                processed = process_ai_frame(img, ai_session)
                            else:
                                processed = process_chroma_frame(img, chroma_sensitivity, edge_clean, feather_amount, kernel)
                            
                            out_img = f"nutki_{uid}.png"
                            cv2.imwrite(out_img, processed)
                            with open(out_img, "rb") as f:
                                b64 = base64.b64encode(f.read()).decode()
                            st.session_state["media_items"].append({
                                "id": uid,
                                "name": f"{tag_prefix} {name}",
                                "is_image": True,
                                "nutki": True,
                                "mime": "image/png",
                                "b64": b64,
                                "audio_b64": "",
                                "audio_mime": "",
                                "x": default_x,
                                "y": default_y,
                                "size": 45,
                                "zoom": 1.0,
                                "volume": 80,
                                "muted": False
                            })
                        else:
                            out_vid = f"nutki_{uid}.webm"
                            audio_b64, audio_mime = "", ""
                            if not is_img:
                                with open(raw_path, "rb") as rf:
                                    audio_b64 = base64.b64encode(rf.read()).decode()
                                    audio_mime = "video/webm" if ext == "webm" else "video/mp4"

                            cap = cv2.VideoCapture(raw_path)
                            fps = cap.get(cv2.CAP_PROP_FPS) or 15
                            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                            out = cv2.VideoWriter(out_vid, cv2.VideoWriter_fourcc(*'VP80'), fps, (w, h))
                            
                            while True:
                                ret, frame = cap.read()
                                if not ret:
                                    break
                                if is_ai:
                                    processed = process_ai_frame(frame, ai_session)
                                else:
                                    processed = process_chroma_frame(frame, chroma_sensitivity, edge_clean, feather_amount, kernel)
                                out.write(processed)
                            cap.release()
                            out.release()

                            with open(out_vid, "rb") as f:
                                b64 = base64.b64encode(f.read()).decode()
                            st.session_state["media_items"].append({
                                "id": uid,
                                "name": f"{tag_prefix} {name}",
                                "is_image": False,
                                "nutki": True,
                                "mime": "video/webm",
                                "b64": b64,
                                "audio_b64": audio_b64,
                                "audio_mime": audio_mime,
                                "x": default_x,
                                "y": default_y,
                                "size": 45,
                                "zoom": 1.0,
                                "volume": 80,
                                "muted": False
                            })
            st.success(f"{len(targets)}개 항목이 추가되었습니다!")

# ==========================================
# 2. 등록된 이미지/영상 개별 위치·크기·레이어 순서·소리 설정
# ==========================================
items = st.session_state["media_items"]

if not items:
    st.info("👆 위에서 이미지나 영상을 1개 이상 추가하면 멀티 PIP 화면이 나타납니다.")
else:
    st.markdown("---")
    top_c1, top_c2 = st.columns([2, 1])
    with top_c1:
        global_mute = st.checkbox("🔇 전체 사운드 일괄 음소거", value=False)
    with top_c2:
        if st.button("🗑️ 목록 전체 비우기"):
            st.session_state["media_items"] = []
            st.rerun()

    st.markdown("##### 🎛️ 등록된 미디어 위치 · 크기 · 레이어 순서 조절")
    if len(items) == 1:
        st.caption("💡 항목이 1개일 때는 여백 없이 이미지/영상 비율에 딱 맞게 PIP 창이 열립니다.")
    else:
        st.caption("💡 아래 슬라이더로 조절하거나, 맨 아래 미리보기 창에서 이미지를 **마우스로 직접 드래그**해서 옮길 수도 있습니다.")
    
    action = None
    for i, item in enumerate(items):
        with st.expander(f"레이어 #{i+1} · {item['name']}", expanded=(len(items) <= 3)):
            if len(items) > 1:
                r1c1, r1c2, r1c3 = st.columns(3)
                with r1c1:
                    item["x"] = st.slider("가로 위치 (%)", -20, 95, item["x"], 1, key=f"x_{item['id']}")
                with r1c2:
                    item["y"] = st.slider("세로 위치 (%)", -20, 95, item["y"], 1, key=f"y_{item['id']}")
                with r1c3:
                    item["size"] = st.slider("화면 크기 (%)", 10, 100, item["size"], 2, key=f"sz_{item['id']}")

            r2c1, r2c2, r2c3, r2c4, r2c5 = st.columns([2, 2, 1, 1, 1])
            with r2c1:
                item["zoom"] = st.slider("내부 확대 (Zoom)", 1.0, 3.0, item["zoom"], 0.1, key=f"zm_{item['id']}")
            with r2c2:
                if not item["is_image"]:
                    item["volume"] = st.slider("볼륨 (%)", 0, 100, item["volume"], 5, key=f"vol_{item['id']}", disabled=global_mute)
                else:
                    item["muted"] = False
            with r2c3:
                if i > 0 and st.button("⬇️ 뒤로", key=f"down_{item['id']}", help="다른 이미지 뒤로 보내기"):
                    action = ("swap", i, i - 1)
            with r2c4:
                if i < len(items) - 1 and st.button("⬆️ 앞으로", key=f"up_{item['id']}", help="다른 이미지 앞으로 가져오기"):
                    action = ("swap", i, i + 1)
            with r2c5:
                if st.button("🗑️ 삭제", key=f"del_{item['id']}"):
                    action = ("delete", i, None)

            if not item["is_image"]:
                item["muted"] = st.checkbox("이 영상만 음소거", value=item["muted"], key=f"mt_{item['id']}", disabled=global_mute)

    if action is not None:
        kind, idx1, idx2 = action
        if kind == "delete":
            st.session_state["media_items"].pop(idx1)
        elif kind == "swap":
            items[idx1], items[idx2] = items[idx2], items[idx1]
        st.rerun()

    # ==========================================
    # 3. 멀티 캔버스 합성 PIP & 멀티 팝업 실행기
    # ==========================================
    st.markdown("##### 🖥️ 화면 미리보기 및 PIP 실행")
    bg_c1, bg_c2 = st.columns([1, 1])
    with bg_c1:
        transparent_bg = st.checkbox("🏁 배경 투명하게 (체크무늬 미리보기)", value=True)
    with bg_c2:
        bg_color = st.color_picker("배경 색상 선택", "#ffffff", disabled=transparent_bg)

    js_items_meta = []
    media_elements_html = ""
    for item in items:
        el_id = f"media_{item['id']}"
        aud_id = f"audio_{item['id']}"
        if item["is_image"]:
            media_elements_html += f'<img id="{el_id}" src="data:{item["mime"]};base64,{item["b64"]}" style="display:none;" />\n'
        else:
            media_elements_html += f'<video id="{el_id}" src="data:{item["mime"]};base64,{item["b64"]}" autoplay loop muted playsinline style="display:none;"></video>\n'
            if item["nutki"] and item["audio_b64"]:
                media_elements_html += f'<video id="{aud_id}" src="data:{item["audio_mime"]};base64,{item["audio_b64"]}" autoplay loop playsinline style="display:none;"></video>\n'

        eff_vol = 0.0 if (global_mute or item["muted"]) else (item["volume"] / 100.0)
        eff_mute = bool(global_mute or item["muted"])

        js_items_meta.append({
            "id": item["id"],
            "name": item["name"],
            "is_image": item["is_image"],
            "nutki": item["nutki"],
            "x": item["x"],
            "y": item["y"],
            "size": item["size"],
            "zoom": item["zoom"],
            "vol": eff_vol,
            "muted": eff_mute
        })

    meta_json = json.dumps(js_items_meta)
    canvas_css_bg = (
        "background-color: #2a2a2a; background-image: linear-gradient(45deg, #3a3a3a 25%, transparent 25%), linear-gradient(-45deg, #3a3a3a 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #3a3a3a 75%), linear-gradient(-45deg, transparent 75%, #3a3a3a 75%); background-size: 20px 20px; background-position: 0 0, 0 10px, 10px -10px, -10px 0px;"
        if transparent_bg else
        f"background: {bg_color};"
    )

    multi_pip_html = f"""
    <div id="stageContainer" style="text-align:center; background:#222; padding:15px; border-radius:10px;">
        <div style="color:#ccc; font-size:13px; margin-bottom:8px;">
            {"✨ 단일 항목 모드: 원본 이미지/영상 비율에 딱 맞춰 여백 없이 출력됩니다." if len(items) == 1 else "🖱️ 아래 화면에서 캐릭터/영상을 <b>마우스로 드래그</b>하면 실시간으로 위치가 바뀝니다!"}
        </div>
        {media_elements_html}
        <canvas id="stageCanvas" width="800" height="500" style="width:100%; max-height:360px; object-fit:contain; border-radius:8px; {canvas_css_bg} cursor:grab;"></canvas>
        <video id="stagePipStream" autoplay muted playsinline style="display:none;"></video>
        <br>
        <div style="margin-top:12px; display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
            <button id="openMultiPipBtn" style="padding:12px 20px; font-size:15px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                📌 최상단 PIP 창으로 띄우기 (여백 최소화)
            </button>
            <button id="openSeparateWindowsBtn" style="padding:12px 20px; font-size:15px; font-weight:bold; cursor:pointer; background:#2b7de9; color:white; border:none; border-radius:8px;">
                🪟 각각 별도 팝업 창으로 띄우기
            </button>
            <button id="closeMultiPipBtn" style="padding:12px 20px; font-size:15px; font-weight:bold; cursor:pointer; background:#555; color:white; border:none; border-radius:8px;">
                ❌ 열려 있는 PIP 창 닫기
            </button>
        </div>
    </div>

    <script>
        const items = {meta_json};
        const stageContainer = document.getElementById('stageContainer');
        const stage = document.getElementById('stageCanvas');
        const ctx = stage.getContext('2d');
        const pipStream = document.getElementById('stagePipStream');
        const isTransparentBg = {'true' if transparent_bg else 'false'};
        const bgColor = "{bg_color}";
        let docPipWin = null;

        const offCanvas = document.createElement('canvas');
        const offCtx = offCanvas.getContext('2d', {{ willReadFrequently: true }});

        let draggingItem = null;
        let dragOffsetX = 0;
        let dragOffsetY = 0;

        function getCanvasCoords(e) {{
            const rect = stage.getBoundingClientRect();
            const scaleX = stage.width / rect.width;
            const scaleY = stage.height / rect.height;
            const clientX = e.touches ? e.touches[0].clientX : e.clientX;
            const clientY = e.touches ? e.touches[0].clientY : e.clientY;
            return {{
                x: (clientX - rect.left) * scaleX,
                y: (clientY - rect.top) * scaleY
            }};
        }}

        function getItemBounds(item) {{
            if (items.length === 1) {{
                return {{ dx: 0, dy: 0, drawW: stage.width, drawH: stage.height }};
            }}
            const el = document.getElementById('media_' + item.id);
            if (!el) return null;
            const natW = item.is_image ? (el.naturalWidth || 300) : (el.videoWidth || 300);
            const natH = item.is_image ? (el.naturalHeight || 300) : (el.videoHeight || 300);
            const drawW = stage.width * (item.size / 100.0);
            const drawH = drawW * (natH / natW);
            const dx = stage.width * (item.x / 100.0);
            const dy = stage.height * (item.y / 100.0);
            return {{ dx, dy, drawW, drawH }};
        }}

        function onPointerDown(e) {{
            if (items.length <= 1) return;
            const pos = getCanvasCoords(e);
            for (let i = items.length - 1; i >= 0; i--) {{
                const b = getItemBounds(items[i]);
                if (b && pos.x >= b.dx && pos.x <= b.dx + b.drawW && pos.y >= b.dy && pos.y <= b.dy + b.drawH) {{
                    draggingItem = items[i];
                    dragOffsetX = pos.x - b.dx;
                    dragOffsetY = pos.y - b.dy;
                    stage.style.cursor = 'grabbing';
                    break;
                }}
            }}
        }}

        function onPointerMove(e) {{
            if (!draggingItem) return;
            e.preventDefault();
            const pos = getCanvasCoords(e);
            const newDx = pos.x - dragOffsetX;
            const newDy = pos.y - dragOffsetY;
            draggingItem.x = Math.max(-20, Math.min(95, (newDx / stage.width) * 100));
            draggingItem.y = Math.max(-20, Math.min(95, (newDy / stage.height) * 100));
        }}

        function onPointerUp() {{
            draggingItem = null;
            stage.style.cursor = items.length > 1 ? 'grab' : 'default';
        }}

        stage.addEventListener('mousedown', onPointerDown);
        window.addEventListener('mousemove', onPointerMove);
        window.addEventListener('mouseup', onPointerUp);
        stage.addEventListener('touchstart', onPointerDown, {{ passive: false }});
        window.addEventListener('touchmove', onPointerMove, {{ passive: false }});
        window.addEventListener('touchend', onPointerUp);

        items.forEach(item => {{
            if (!item.is_image) {{
                const v = document.getElementById('media_' + item.id);
                const aud = document.getElementById('audio_' + item.id);
                if (v) {{
                    v.loop = true;
                    if (!item.nutki) {{
                        v.muted = item.muted;
                        v.volume = item.vol;
                    }}
                    v.addEventListener('ended', () => {{
                        v.currentTime = 0;
                        v.play().catch(() => {{}});
                        if (aud) {{
                            aud.currentTime = 0;
                            aud.play().catch(() => {{}});
                        }}
                    }});
                    v.play().catch(() => {{
                        v.muted = true;
                        v.play().catch(() => {{}});
                    }});
                }}
                if (aud) {{
                    aud.loop = true;
                    aud.muted = item.muted;
                    aud.volume = item.vol;
                    aud.play().catch(() => {{}});
                }}
            }}
        }});

        function drawStage() {{
            if (items.length === 1) {{
                const single = items[0];
                const el = document.getElementById('media_' + single.id);
                const ready = single.is_image ? (el && el.complete && el.naturalWidth > 0) : (el && el.readyState >= 2 && el.videoWidth > 0);
                if (ready) {{
                    const natW = single.is_image ? el.naturalWidth : el.videoWidth;
                    const natH = single.is_image ? el.naturalHeight : el.videoHeight;
                    if (stage.width !== natW || stage.height !== natH) {{
                        stage.width = natW;
                        stage.height = natH;
                    }}
                }}
            }} else {{
                if (stage.width !== 800 || stage.height !== 500) {{
                    stage.width = 800;
                    stage.height = 500;
                }}
            }}

            if (isTransparentBg) {{
                ctx.clearRect(0, 0, stage.width, stage.height);
            }} else {{
                ctx.fillStyle = bgColor;
                ctx.fillRect(0, 0, stage.width, stage.height);
            }}

            items.forEach(item => {{
                const el = document.getElementById('media_' + item.id);
                if (!el) return;

                const ready = item.is_image ? (el.complete && el.naturalWidth > 0) : (el.readyState >= 2 && el.videoWidth > 0);
                if (!ready) return;

                const natW = item.is_image ? el.naturalWidth : el.videoWidth;
                const natH = item.is_image ? el.naturalHeight : el.videoHeight;

                const sw = natW / item.zoom;
                const sh = natH / item.zoom;
                const sx = (natW - sw) / 2;
                const sy = (natH - sh) / 2;

                let drawW, drawH, dx, dy;
                if (items.length === 1) {{
                    drawW = stage.width;
                    drawH = stage.height;
                    dx = 0;
                    dy = 0;
                }} else {{
                    drawW = stage.width * (item.size / 100.0);
                    drawH = drawW * (natH / natW);
                    dx = stage.width * (item.x / 100.0);
                    dy = stage.height * (item.y / 100.0);
                }}

                if (item.nutki) {{
                    offCanvas.width = Math.max(1, Math.round(drawW));
                    offCanvas.height = Math.max(1, Math.round(drawH));
                    offCtx.clearRect(0, 0, offCanvas.width, offCanvas.height);
                    offCtx.drawImage(el, sx, sy, sw, sh, 0, 0, offCanvas.width, offCanvas.height);

                    let frame = offCtx.getImageData(0, 0, offCanvas.width, offCanvas.height);
                    let d = frame.data;
                    for (let i = 0; i < d.length; i += 4) {{
                        let brightness = Math.max(d[i], d[i+1], d[i+2]);
                        if (brightness < 14) {{
                            d[i+3] = 0;
                        }} else if (brightness < 35) {{
                            d[i+3] = Math.round(((brightness - 14) / 21) * 255);
                        }}
                    }}
                    offCtx.putImageData(frame, 0, 0);
                    ctx.drawImage(offCanvas, dx, dy);
                }} else {{
                    ctx.drawImage(el, sx, sy, sw, sh, dx, dy, drawW, drawH);
                }}

                if (draggingItem === item && items.length > 1) {{
                    ctx.strokeStyle = '#ff4b4b';
                    ctx.lineWidth = 3;
                    ctx.strokeRect(dx, dy, drawW, drawH);
                }}
            }});

            requestAnimationFrame(drawStage);
        }}

        requestAnimationFrame(drawStage);

        document.getElementById('openMultiPipBtn').addEventListener('click', async () => {{
            try {{
                items.forEach(item => {{
                    if (!item.is_image) {{
                        const v = document.getElementById('media_' + item.id);
                        const aud = document.getElementById('audio_' + item.id);
                        if (v && !item.nutki) {{
                            v.muted = item.muted;
                            v.volume = item.vol;
                            v.play().catch(() => {{}});
                        }}
                        if (aud) {{
                            aud.muted = item.muted;
                            aud.volume = item.vol;
                            aud.play().catch(() => {{}});
                        }}
                    }}
                }});

                let openedDocPip = false;
                // 1순위: 최상위 window.top의 Document PiP 시도 (iframe 제약 우회)
                try {{
                    const topWin = window.top;
                    if (topWin && 'documentPictureInPicture' in topWin) {{
                        if (docPipWin && !docPipWin.closed) {{
                            docPipWin.close();
                        }}
                        const aspect = stage.width / stage.height;
                        const pipW = aspect >= 1 ? 340 : Math.max(180, Math.round(340 * aspect));
                        const pipH = aspect >= 1 ? Math.max(140, Math.round(340 / aspect)) : 340;

                        docPipWin = await topWin.documentPictureInPicture.requestWindow({{
                            width: pipW,
                            height: pipH
                        }});

                        docPipWin.document.body.style.margin = '0';
                        docPipWin.document.body.style.padding = '0';
                        docPipWin.document.body.style.overflow = 'hidden';
                        docPipWin.document.body.style.display = 'flex';
                        docPipWin.document.body.style.alignItems = 'center';
                        docPipWin.document.body.style.justifyContent = 'center';
                        docPipWin.document.body.style.background = isTransparentBg ? '#ffffff' : bgColor;

                        stage.style.width = '100vw';
                        stage.style.height = '100vh';
                        stage.style.maxHeight = '100vh';
                        stage.style.borderRadius = '0';
                        stage.style.background = 'transparent';
                        docPipWin.document.body.appendChild(stage);

                        docPipWin.addEventListener('pagehide', () => {{
                            stage.style.width = '100%';
                            stage.style.height = 'auto';
                            stage.style.maxHeight = '360px';
                            stage.style.borderRadius = '8px';
                            stageContainer.insertBefore(stage, pipStream);
                            docPipWin = null;
                        }});
                        openedDocPip = true;
                    }}
                }} catch (e) {{
                    // Cross-origin iframe 보안으로 topWin 접근이 막힌 경우 조용히 표준 PiP로 폴백
                    openedDocPip = false;
                }}

                // 2순위: 표준 Video PiP (iframe 내부에서도 항상 100% 작동 + 단일 항목 비율 자동 맞춤)
                if (!openedDocPip) {{
                    const stream = stage.captureStream(30);
                    pipStream.srcObject = stream;
                    await pipStream.play();
                    await pipStream.requestPictureInPicture();
                }}
            }} catch (err) {{
                alert("PIP 실행 오류: " + err.message);
            }}
        }});

        document.getElementById('openSeparateWindowsBtn').addEventListener('click', () => {{
            items.forEach((item, idx) => {{
                const el = document.getElementById('media_' + item.id);
                if (!el) return;
                const left = 50 + (idx * 60);
                const top = 50 + (idx * 60);
                const win = window.open("", "pip_item_" + item.id, `width=320,height=320,left=${{left}},top=${{top}},menubar=no,toolbar=no,location=no,status=no,resizable=yes`);
                if (!win) {{
                    alert("브라우저 주소창 오른쪽에서 '팝업 차단 해제(항상 허용)'를 눌러주세요!");
                    return;
                }}
                win.document.write(`
                    <html><head><title>${{item.name}}</title></head>
                    <body style="margin:0;background:transparent;display:flex;align-items:center;justify-content:center;overflow:hidden;">
                    ${{item.is_image 
                        ? `<img src="${{el.src}}" style="max-width:100vw;max-height:100vh;object-fit:contain;" />`
                        : `<video src="${{el.src}}" autoplay loop ${{item.muted ? 'muted' : ''}} playsinline style="max-width:100vw;max-height:100vh;object-fit:contain;"></video>`
                    }}
                    </body></html>
                `);
                win.document.close();
            }});
        }});

        document.getElementById('closeMultiPipBtn').addEventListener('click', async () => {{
            try {{
                if (docPipWin && !docPipWin.closed) {{
                    docPipWin.close();
                    docPipWin = null;
                }} else if (document.pictureInPictureElement) {{
                    await document.exitPictureInPicture();
                }} else {{
                    alert("현재 열려 있는 PIP 창이 없습니다.");
                }}
            }} catch (err) {{
                alert("PIP 닫기 오류: " + err.message);
            }}
        }});
    </script>
    """
    components.html(multi_pip_html, height=510)
