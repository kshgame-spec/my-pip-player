import streamlit as st
import streamlit.components.v1 as components
import yt_dlp
import cv2
import numpy as np
import os
import base64
import re
import glob

st.set_page_config(page_title="PIP 캐릭터 뷰어", layout="centered")
st.title("✨ 유튜브 & 캐릭터 PIP 플레이어")

source_type = st.radio(
    "영상 불러오기 방식 선택:",
    ["🔗 유튜브 링크로 불러오기", "📁 내 기기(크롬북/PC) 영상 파일 직접 올리기"]
)

youtube_url = ""
uploaded_file = None

if "유튜브" in source_type:
    youtube_url = st.text_input("유튜브 링크를 붙여넣으세요 (일반 영상, 숏츠 모두 가능):", placeholder="https://www.youtube.com/shorts/...")
else:
    uploaded_file = st.file_uploader("영상 파일을 선택하세요 (mp4, webm, mov)", type=["mp4", "webm", "mov"])

mode = st.radio(
    "원하는 기능을 선택하세요:",
    ["1. 일반 영상 순수 PIP (항상 위 고정 · UI 숨김)", "2. 초록 배경(크로마키) 캐릭터 누끼 PIP"]
)

def download_youtube(url, out_prefix):
    for f in glob.glob(f"{out_prefix}.*"):
        if os.path.exists(f):
            os.remove(f)

    # 클라우드 서버 차단 우회를 위해 android/ios 클라이언트 및 유연한 포맷 적용
    ydl_opts = {
        'format': 'best/bestvideo',
        'outtmpl': f'{out_prefix}.%(ext)s',
        'quiet': True,
        'no_warnings': True,
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'ios', 'web'],
            }
        }
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    files = glob.glob(f"{out_prefix}.*")
    return files[0] if files else None

def get_input_video(prefix):
    if "유튜브" in source_type:
        if not youtube_url:
            st.warning("유튜브 링크를 먼저 입력해주세요.")
            return None
        return download_youtube(youtube_url, prefix)
    else:
        if not uploaded_file:
            st.warning("영상 파일을 먼저 업로드해주세요.")
            return None
        ext = uploaded_file.name.split(".")[-1]
        temp_path = f"{prefix}.{ext}"
        with open(temp_path, "wb") as f:
            f.write(uploaded_file.read())
        return temp_path

if "1." in mode:
    if st.button("🚀 일반 영상 PIP 준비하기"):
        with st.spinner("순수 영상 스트림을 준비하는 중입니다..."):
            try:
                raw_file = get_input_video("clean_video")
                if raw_file:
                    with open(raw_file, "rb") as f:
                        st.session_state["clean_b64"] = base64.b64encode(f.read()).decode()
                        st.session_state["clean_mime"] = "video/webm" if raw_file.endswith(".webm") else "video/mp4"
            except Exception as e:
                st.error(f"영상을 가져오지 못했습니다: {e}\n\n💡 유튜브가 클라우드 IP를 차단한 경우 위에서 '📁 내 기기 영상 파일 직접 올리기'를 선택해 주세요!")

    if "clean_b64" in st.session_state:
        st.success("준비 완료! 아래 버튼을 누르면 유튜브 UI 없이 영상만 화면 최상단에 고정됩니다.")
        mime = st.session_state.get("clean_mime", "video/mp4")
        
        clean_pip_html = f"""
        <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
            <video id="cleanVideo" src="data:{mime};base64,{st.session_state['clean_b64']}" autoplay loop playsinline style="max-width:100%; max-height:320px; border-radius:8px; pointer-events:none;"></video>
            <br>
            <button id="cleanPipBtn" style="margin-top:12px; padding:12px 24px; font-size:16px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                📌 영상만 화면 최상단(PIP)에 고정하기
            </button>
        </div>
        <script>
            const v = document.getElementById('cleanVideo');
            v.loop = true;
            v.addEventListener('ended', () => {{
                v.currentTime = 0;
                v.play();
            }});

            document.getElementById('cleanPipBtn').addEventListener('click', async () => {{
                try {{
                    await v.play();
                    await v.requestPictureInPicture();
                }} catch (err) {{
                    alert("PIP 실행 오류: " + err.message);
                }}
            }});
        </script>
        """
        components.html(clean_pip_html, height=430)

elif "2." in mode:
    if st.button("🚀 배경 제거(누끼) 시작하기"):
        with st.spinner("영상을 가져와서 초록 배경을 지우는 중입니다... (10~30초 정도 걸립니다)"):
            try:
                out_file = "character_transparent.webm"
                if os.path.exists(out_file):
                    os.remove(out_file)

                raw_file = get_input_video("temp_video")
                if raw_file:
                    cap = cv2.VideoCapture(raw_file)
                    fps = cap.get(cv2.CAP_PROP_FPS) or 30
                    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

                    fourcc = cv2.VideoWriter_fourcc(*'VP80')
                    out = cv2.VideoWriter(out_file, fourcc, fps, (w, h))

                    while True:
                        ret, frame = cap.read()
                        if not ret:
                            break
                        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                        lower_green = np.array([35, 80, 80])
                        upper_green = np.array([85, 255, 255])
                        mask = cv2.inRange(hsv, lower_green, upper_green)
                        frame[mask > 0] = [0, 0, 0]
                        out.write(frame)

                    cap.release()
                    out.release()

                    with open(out_file, "rb") as f:
                        st.session_state["b64_video"] = base64.b64encode(f.read()).decode()
            except Exception as e:
                st.error(f"변환 중 오류가 발생했습니다: {e}\n\n💡 유튜브가 클라우드 IP를 차단한 경우 위에서 '📁 내 기기 영상 파일 직접 올리기'를 이용해 주세요!")

    if "b64_video" in st.session_state:
        st.success("변환 완료! 아래 버튼을 누르면 화면 최상단 PIP 창으로 뜹니다.")
        
        scale_percent = st.slider("🔍 미리보기 크기 조절 (%)", min_value=50, max_value=200, value=100, step=10)
        scale_factor = scale_percent / 100.0

        html_template = """
        <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
            <video id="srcVideo" src="data:video/webm;base64,VIDEO_DATA" autoplay loop muted playsinline style="display:none;"></video>
            <canvas id="charCanvas" width="320" height="240" style="background: transparent; max-width: 100%;"></canvas>
            <video id="pipStreamVideo" autoplay muted playsinline style="display:none;"></video>
            <br>
            <button id="pipBtn" style="margin-top:10px; padding:12px 24px; font-size:16px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                📌 캐릭터 화면 최상단(PIP)에 고정하기
            </button>
        </div>
        <script>
            const video = document.getElementById('srcVideo');
            const canvas = document.getElementById('charCanvas');
            const ctx = canvas.getContext('2d', { willReadFrequently: true });
            const pipStreamVideo = document.getElementById('pipStreamVideo');
            const scale = SCALE_VALUE;

            video.loop = true;
            video.addEventListener('ended', () => {
                video.currentTime = 0;
                video.play();
            });

            function draw() {
                if (video.readyState >= 2) {
                    if (canvas.width !== video.videoWidth && video.videoWidth > 0) {
                        canvas.width = video.videoWidth;
                        canvas.height = video.videoHeight;
                        canvas.style.width = Math.round(video.videoWidth * scale) + "px";
                        canvas.style.height = Math.round(video.videoHeight * scale) + "px";
                    }
                    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
                    let frame = ctx.getImageData(0, 0, canvas.width, canvas.height);
                    let l = frame.data.length / 4;
                    for (let i = 0; i < l; i++) {
                        let r = frame.data[i * 4 + 0];
                        let g = frame.data[i * 4 + 1];
                        let b = frame.data[i * 4 + 2];
                        if (r < 15 && g < 15 && b < 15) {
                            frame.data[i * 4 + 3] = 0;
                        }
                    }
                    ctx.putImageData(frame, 0, 0);
                }
                requestAnimationFrame(draw);
            }

            video.play().then(() => {
                requestAnimationFrame(draw);
            }).catch(() => {
                requestAnimationFrame(draw);
            });

            document.getElementById('pipBtn').addEventListener('click', async () => {
                try {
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
        pip_html = html_template.replace("VIDEO_DATA", st.session_state["b64_video"]).replace("SCALE_VALUE", str(scale_factor))
        components.html(pip_html, height=550)
