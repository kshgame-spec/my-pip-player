import streamlit as st
import streamlit.components.v1 as components
import yt_dlp
import cv2
import numpy as np
import os
import base64
import glob

st.set_page_config(page_title="PIP 캐릭터 뷰어", layout="centered")
st.title("✨ 유튜브 & 캐릭터 PIP 플레이어")

source_type = st.radio(
    "불러오기 방식 선택:",
    ["📁 내 기기(크롬북/PC) 영상·이미지 파일 직접 올리기", "🔗 유튜브 링크로 불러오기"]
)

youtube_url = ""
uploaded_file = None

if "직접 올리기" in source_type:
    uploaded_file = st.file_uploader(
        "영상 또는 이미지 파일을 선택하세요 (mp4, webm, mov, png, jpg, gif, webp)",
        type=["mp4", "webm", "mov", "png", "jpg", "jpeg", "gif", "webp"]
    )
else:
    youtube_url = st.text_input("유튜브 링크를 붙여넣으세요 (일반 영상, 숏츠 모두 가능):", placeholder="https://www.youtube.com/shorts/...")

mode = st.radio(
    "원하는 기능을 선택하세요:",
    ["1. 원본 그대로 순수 PIP (누끼 X · 사운드 조절)", "2. 초록 배경(크로마키) 캐릭터 누끼 PIP (누끼 O · 업그레이드)"]
)

# 전역 사운드 컨트롤 (영상일 때 작동)
st.markdown("##### 🔊 사운드 설정 (영상 전용)")
sc1, sc2 = st.columns([1, 2])
with sc1:
    is_muted = st.checkbox("🔇 전체 사운드 음소거", value=False)
with sc2:
    volume_percent = st.slider("볼륨 조절 (%)", min_value=0, max_value=100, value=80, step=5, disabled=is_muted)

effective_volume = 0.0 if is_muted else (volume_percent / 100.0)

IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}

def download_youtube(url, out_prefix):
    for f in glob.glob(f"{out_prefix}.*"):
        if os.path.exists(f):
            os.remove(f)

    client_orders = [
        ['tv', 'mweb'],
        ['android', 'ios'],
        ['web_creator', 'web']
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
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            files = glob.glob(f"{out_prefix}.*")
            if files:
                return files[0], False
        except Exception as e:
            last_error = e
            continue

    raise Exception(f"유튜브 서버에서 포맷을 차단했습니다 ({last_error}). 상단에서 '📁 내 기기 파일 직접 올리기'를 이용해 주세요.")

def get_input_media(prefix):
    if "유튜브" in source_type:
        if not youtube_url:
            st.warning("유튜브 링크를 먼저 입력해주세요.")
            return None, False
        return download_youtube(youtube_url, prefix)
    else:
        if not uploaded_file:
            st.warning("파일을 먼저 업로드해주세요.")
            return None, False
        ext = uploaded_file.name.split(".")[-1].lower()
        temp_path = f"{prefix}.{ext}"
        with open(temp_path, "wb") as f:
            f.write(uploaded_file.read())
        is_image = ext in IMAGE_EXTS
        return temp_path, is_image

def render_zoom_controls(key_prefix):
    st.markdown("##### 🔎 화면 일부 확대 및 위치 조절")
    c1, c2, c3 = st.columns(3)
    with c1:
        zoom = st.slider("확대 배율", min_value=1.0, max_value=3.0, value=1.0, step=0.1, key=f"{key_prefix}_zoom")
    with c2:
        pan_x = st.slider("가로 위치 (%)", min_value=-50, max_value=50, value=0, step=5, key=f"{key_prefix}_panx")
    with c3:
        pan_y = st.slider("세로 위치 (%)", min_value=-50, max_value=50, value=0, step=5, key=f"{key_prefix}_pany")
    return zoom, pan_x, pan_y

# ==========================================
# 1. 원본 그대로 순수 PIP (누끼 X)
# ==========================================
if "1." in mode:
    if st.button("🚀 PIP 화면 준비하기"):
        with st.spinner("미디어를 불러오는 중입니다..."):
            try:
                raw_file, is_image = get_input_media("clean_media")
                if raw_file:
                    ext = raw_file.split(".")[-1].lower()
                    with open(raw_file, "rb") as f:
                        st.session_state["clean_b64"] = base64.b64encode(f.read()).decode()
                    st.session_state["clean_is_image"] = is_image
                    if is_image:
                        mime_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
                        st.session_state["clean_mime"] = mime_map.get(ext, "image/png")
                    else:
                        st.session_state["clean_mime"] = "video/webm" if ext == "webm" else "video/mp4"
            except Exception as e:
                st.error(f"파일을 가져오지 못했습니다: {e}")

    if "clean_b64" in st.session_state:
        st.success("준비 완료! 확대 위치를 맞춘 뒤 아래 빨간 버튼을 누르세요.")
        mime = st.session_state.get("clean_mime", "video/mp4")
        is_image = st.session_state.get("clean_is_image", False)
        zoom, pan_x, pan_y = render_zoom_controls("clean")
        
        media_tag = (
            f'<img id="cleanImg" src="data:{mime};base64,{st.session_state["clean_b64"]}" style="display:none;" />'
            if is_image else
            f'<video id="cleanVideo" src="data:{mime};base64,{st.session_state["clean_b64"]}" autoplay loop playsinline style="display:none;"></video>'
        )

        clean_pip_html = f"""
        <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
            {media_tag}
            <canvas id="cleanCanvas" style="max-width:100%; max-height:320px; border-radius:8px; background:transparent;"></canvas>
            <video id="cleanPipStream" autoplay muted playsinline style="display:none;"></video>
            <br>
            <button id="cleanPipBtn" style="margin-top:12px; padding:12px 24px; font-size:16px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                📌 화면 최상단(PIP)에 고정하기
            </button>
        </div>
        <script>
            const isImg = {'true' if is_image else 'false'};
            const v = document.getElementById('cleanVideo');
            const img = document.getElementById('cleanImg');
            const canvas = document.getElementById('cleanCanvas');
            const ctx = canvas.getContext('2d');
            const pipStream = document.getElementById('cleanPipStream');

            const zoom = {zoom};
            const panX = {pan_x} / 100.0;
            const panY = {pan_y} / 100.0;
            const targetVol = {effective_volume};
            const targetMute = {'true' if is_muted else 'false'};

            if (!isImg && v) {{
                v.muted = targetMute;
                v.volume = targetVol;
                v.loop = true;
                v.addEventListener('ended', () => {{
                    v.currentTime = 0;
                    v.play();
                }});
            }}

            function draw() {{
                const src = isImg ? img : v;
                const ready = isImg ? (img && img.complete && img.naturalWidth > 0) : (v && v.readyState >= 2 && v.videoWidth > 0);

                if (ready) {{
                    const natW = isImg ? img.naturalWidth : v.videoWidth;
                    const natH = isImg ? img.naturalHeight : v.videoHeight;

                    if (canvas.width !== natW) {{
                        canvas.width = natW;
                        canvas.height = natH;
                    }}
                    const sw = natW / zoom;
                    const sh = natH / zoom;
                    const maxShiftX = (natW - sw) / 2;
                    const maxShiftY = (natH - sh) / 2;
                    const sx = maxShiftX + (panX * 2 * maxShiftX);
                    const sy = maxShiftY + (panY * 2 * maxShiftY);

                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                    ctx.drawImage(src, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
                }}
                requestAnimationFrame(draw);
            }}

            if (isImg) {{
                requestAnimationFrame(draw);
            }} else if (v) {{
                v.play().then(() => requestAnimationFrame(draw)).catch(() => {{
                    v.muted = true;
                    v.play().then(() => requestAnimationFrame(draw));
                }});
            }}

            document.getElementById('cleanPipBtn').addEventListener('click', async () => {{
                try {{
                    if (!isImg && v) {{
                        v.muted = targetMute;
                        v.volume = targetVol;
                        await v.play();
                    }}
                    const stream = canvas.captureStream(30);
                    pipStream.srcObject = stream;
                    await pipStream.play();
                    await pipStream.requestPictureInPicture();
                }} catch (err) {{
                    alert("PIP 실행 오류: " + err.message);
                }}
            }});
        </script>
        """
        components.html(clean_pip_html, height=450)

# ==========================================
# 2. 초록 배경 캐릭터 누끼 PIP (누끼 O + 업그레이드 + 오디오 동기화)
# ==========================================
elif "2." in mode:
    st.markdown("##### 🎛️ 초록 배경 누끼 정밀 조절 (업그레이드)")
    col1, col2, col3 = st.columns(3)
    with col1:
        chroma_sensitivity = st.slider(
            "초록색 민감도 (낮을수록 넓게 제거)",
            min_value=25, max_value=130, value=65, step=5
        )
    with col2:
        edge_clean = st.slider(
            "초록 잔상(테두리) 억제",
            min_value=0, max_value=60, value=25, step=5
        )
    with col3:
        feather_amount = st.slider(
            "경계면 부드럽게 (페더링)",
            min_value=0, max_value=10, value=3, step=1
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

    if st.button("🚀 고품질 배경 제거(누끼) 시작하기"):
        with st.spinner("초록 배경 제거 및 경계면 보정 중입니다..."):
            try:
                raw_file, is_image = get_input_media("temp_media")
                if raw_file:
                    kernel = np.ones((3, 3), np.uint8)
                    ext = raw_file.split(".")[-1].lower()

                    if is_image and ext != "gif":
                        # 단일 정지 이미지 누끼 처리 (0.1초 완료)
                        img = cv2.imread(raw_file)
                        processed = process_chroma_frame(img, chroma_sensitivity, edge_clean, feather_amount, kernel)
                        out_img = "character_transparent.png"
                        cv2.imwrite(out_img, processed)
                        with open(out_img, "rb") as f:
                            st.session_state["b64_media"] = base64.b64encode(f.read()).decode()
                        st.session_state["nutki_is_image"] = True
                        st.session_state["orig_audio_b64"] = ""
                    else:
                        # 동영상 또는 움직이는 GIF 누끼 처리
                        out_file = "character_transparent.webm"
                        if os.path.exists(out_file):
                            os.remove(out_file)

                        if not is_image:
                            with open(raw_file, "rb") as rf:
                                st.session_state["orig_audio_b64"] = base64.b64encode(rf.read()).decode()
                                st.session_state["orig_audio_mime"] = "video/webm" if ext == "webm" else "video/mp4"
                        else:
                            st.session_state["orig_audio_b64"] = ""

                        cap = cv2.VideoCapture(raw_file)
                        fps = cap.get(cv2.CAP_PROP_FPS) or 15
                        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

                        fourcc = cv2.VideoWriter_fourcc(*'VP80')
                        out = cv2.VideoWriter(out_file, fourcc, fps, (w, h))

                        while True:
                            ret, frame = cap.read()
                            if not ret:
                                break
                            processed = process_chroma_frame(frame, chroma_sensitivity, edge_clean, feather_amount, kernel)
                            out.write(processed)

                        cap.release()
                        out.release()

                        with open(out_file, "rb") as f:
                            st.session_state["b64_media"] = base64.b64encode(f.read()).decode()
                        st.session_state["nutki_is_image"] = False
            except Exception as e:
                st.error(f"변환 중 오류가 발생했습니다: {e}")

    if "b64_media" in st.session_state:
        st.success("변환 완료! 확대 설정을 맞춘 뒤 PIP 버튼을 누르세요.")
        
        zoom, pan_x, pan_y = render_zoom_controls("char")
        scale_percent = st.slider("🔍 미리보기 창 크기 조절 (%)", min_value=50, max_value=200, value=100, step=10)
        scale_factor = scale_percent / 100.0

        nutki_is_img = st.session_state.get("nutki_is_image", False)
        audio_b64 = st.session_state.get("orig_audio_b64", "")
        audio_mime = st.session_state.get("orig_audio_mime", "video/mp4")

        src_tag = (
            f'<img id="srcImg" src="data:image/png;base64,{st.session_state["b64_media"]}" style="display:none;" />'
            if nutki_is_img else
            f'<video id="srcVideo" src="data:video/webm;base64,{st.session_state["b64_media"]}" autoplay loop muted playsinline style="display:none;"></video>'
        )

        audio_tag = (
            f'<video id="audioSyncVideo" src="data:{audio_mime};base64,{audio_b64}" autoplay loop playsinline style="display:none;"></video>'
            if (not nutki_is_img and audio_b64) else ""
        )

        html_template = """
        <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
            SRC_TAG
            AUDIO_TAG
            <canvas id="charCanvas" width="320" height="240" style="background: transparent; max-width: 100%;"></canvas>
            <video id="pipStreamVideo" autoplay muted playsinline style="display:none;"></video>
            <br>
            <button id="pipBtn" style="margin-top:10px; padding:12px 24px; font-size:16px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                📌 캐릭터 화면 최상단(PIP)에 고정하기
            </button>
        </div>
        <script>
            const isImg = IS_IMG_VALUE;
            const video = document.getElementById('srcVideo');
            const img = document.getElementById('srcImg');
            const audioVideo = document.getElementById('audioSyncVideo');
            const canvas = document.getElementById('charCanvas');
            const ctx = canvas.getContext('2d', { willReadFrequently: true });
            const pipStreamVideo = document.getElementById('pipStreamVideo');
            
            const scale = SCALE_VALUE;
            const zoom = ZOOM_VALUE;
            const panX = PAN_X_VALUE / 100.0;
            const panY = PAN_Y_VALUE / 100.0;
            const targetVol = VOL_VALUE;
            const targetMute = MUTE_VALUE;

            if (!isImg && video) {
                video.loop = true;
                video.addEventListener('ended', () => {
                    video.currentTime = 0;
                    video.play();
                    if (audioVideo) {
                        audioVideo.currentTime = 0;
                        audioVideo.play().catch(() => {});
                    }
                });
            }
            if (audioVideo) {
                audioVideo.loop = true;
                audioVideo.muted = targetMute;
                audioVideo.volume = targetVol;
            }

            function draw() {
                const src = isImg ? img : video;
                const ready = isImg ? (img && img.complete && img.naturalWidth > 0) : (video && video.readyState >= 2 && video.videoWidth > 0);

                if (ready) {
                    const natW = isImg ? img.naturalWidth : video.videoWidth;
                    const natH = isImg ? img.naturalHeight : video.videoHeight;

                    if (canvas.width !== natW) {
                        canvas.width = natW;
                        canvas.height = natH;
                        canvas.style.width = Math.round(natW * scale) + "px";
                        canvas.style.height = Math.round(natH * scale) + "px";
                    }

                    const sw = natW / zoom;
                    const sh = natH / zoom;
                    const maxShiftX = (natW - sw) / 2;
                    const maxShiftY = (natH - sh) / 2;
                    const sx = maxShiftX + (panX * 2 * maxShiftX);
                    const sy = maxShiftY + (panY * 2 * maxShiftY);

                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                    ctx.drawImage(src, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
                    
                    let frame = ctx.getImageData(0, 0, canvas.width, canvas.height);
                    let l = frame.data.length / 4;
                    for (let i = 0; i < l; i++) {
                        let r = frame.data[i * 4 + 0];
                        let g = frame.data[i * 4 + 1];
                        let b = frame.data[i * 4 + 2];
                        let brightness = Math.max(r, g, b);
                        if (brightness < 14) {
                            frame.data[i * 4 + 3] = 0;
                        } else if (brightness < 35) {
                            frame.data[i * 4 + 3] = Math.round(((brightness - 14) / 21) * 255);
                        }
                    }
                    ctx.putImageData(frame, 0, 0);
                }
                requestAnimationFrame(draw);
            }

            if (isImg) {
                requestAnimationFrame(draw);
            } else if (video) {
                video.play().then(() => {
                    if (audioVideo) {
                        audioVideo.currentTime = video.currentTime;
                        audioVideo.play().catch(() => {});
                    }
                    requestAnimationFrame(draw);
                }).catch(() => {
                    requestAnimationFrame(draw);
                });
            }

            document.getElementById('pipBtn').addEventListener('click', async () => {
                try {
                    if (audioVideo) {
                        audioVideo.muted = targetMute;
                        audioVideo.volume = targetVol;
                        if (video) audioVideo.currentTime = video.currentTime;
                        await audioVideo.play().catch(() => {});
                    }

                    const stream = canvas.captureStream(30);
                    pipStreamVideo.srcObject = stream;
                    await pipStreamVideo.play();
                    await pipStreamVideo.requestPictureInPicture();
                } catch (err) {
                    alert("PIP 실행 오류: " + err.message);
                }
            });
        </script>
        """
        pip_html = (
            html_template
            .replace("SRC_TAG", src_tag)
            .replace("AUDIO_TAG", audio_tag)
            .replace("IS_IMG_VALUE", "true" if nutki_is_img else "false")
            .replace("SCALE_VALUE", str(scale_factor))
            .replace("ZOOM_VALUE", str(zoom))
            .replace("PAN_X_VALUE", str(pan_x))
            .replace("PAN_Y_VALUE", str(pan_y))
            .replace("VOL_VALUE", str(effective_volume))
            .replace("MUTE_VALUE", "true" if is_muted else "false")
        )
        components.html(pip_html, height=560)
