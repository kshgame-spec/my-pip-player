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

youtube_url = st.text_input("유튜브 링크를 붙여넣으세요 (일반 영상, 숏츠 모두 가능):", placeholder="https://www.youtube.com/shorts/...")

mode = st.radio(
    "원하는 기능을 선택하세요:",
    ["1. 일반 유튜브 바로 재생 (원클릭 PIP)", "2. 초록 배경(크로마키) 캐릭터 누끼 따서 띄우기"]
)

def get_video_id(url):
    pattern = r"(?:v=|\/shorts\/|\/live\/|youtu\.be\/)([0-9A-Za-z_-]{11})"
    match = re.search(pattern, url)
    return match.group(1) if match else ""

if youtube_url:
    video_id = get_video_id(youtube_url)

    if not video_id:
        st.error("올바른 유튜브 링크를 입력해주세요.")
    
    elif "1." in mode:
        st.info("💡 아래에서 PIP 창 크기를 조절한 뒤 빨간 버튼을 누르면 독립 PIP 창으로 뜹니다!")
        
        col1, col2 = st.columns(2)
        with col1:
            pip_width = st.slider("↔️ PIP 가로 크기 (px)", min_value=200, max_value=800, value=360, step=20)
        with col2:
            pip_height = st.slider("↕️ PIP 세로 크기 (px)", min_value=200, max_value=800, value=480, step=20)

        normal_pip_html = f"""
        <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
            <div id="ytContainer" style="width:100%; height:340px;">
                <iframe id="ytFrame" width="100%" height="100%" 
                    src="https://www.youtube.com/embed/{video_id}?autoplay=1&loop=1&playlist={video_id}&playsinline=1" 
                    frameborder="0" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen>
                </iframe>
            </div>
            <button id="normalPipBtn" style="margin-top:12px; padding:10px 20px; font-size:16px; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                🪟 유튜브 화면 위 PIP 창으로 띄우기
            </button>
        </div>
        <script>
            document.getElementById('normalPipBtn').addEventListener('click', async () => {{
                if ('documentPictureInPicture' in window) {{
                    const container = document.getElementById('ytContainer');
                    const pipWindow = await documentPictureInPicture.requestWindow({{
                        width: {pip_width},
                        height: {pip_height}
                    }});
                    pipWindow.document.body.style.margin = "0";
                    pipWindow.document.body.style.background = "#000";
                    pipWindow.document.body.style.overflow = "hidden";
                    container.style.width = "100vw";
                    container.style.height = "100vh";
                    pipWindow.document.body.append(container);
                }} else {{
                    alert("크롬 또는 엣지 최신 브라우저에서 지원되는 기능입니다.");
                }}
            }});
        </script>
        """
        components.html(normal_pip_html, height=430)

    elif "2." in mode:
        if st.button("🚀 배경 제거(누끼) 시작하기"):
            with st.spinner("영상을 가져와서 배경을 지우는 중입니다... (10~30초 정도 걸립니다)"):
                out_file = "character_transparent.webm"
                
                for f in glob.glob("temp_video.*") + [out_file]:
                    if os.path.exists(f):
                        os.remove(f)

                ydl_opts = {
                    'format': 'bestvideo[height<=720]/best',
                    'outtmpl': 'temp_video.%(ext)s',
                    'quiet': True
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([youtube_url])

                downloaded_files = glob.glob("temp_video.*")
                if not downloaded_files:
                    st.error("영상 다운로드에 실패했습니다.")
                    st.stop()
                raw_file = downloaded_files[0]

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

        if "b64_video" in st.session_state:
            st.success("변환 완료! 아래 슬라이더로 크기를 조절한 뒤 빨간 버튼을 누르세요.")
            
            scale_percent = st.slider("🔍 캐릭터 PIP 크기 조절 (%)", min_value=50, max_value=200, value=100, step=10)
            scale_factor = scale_percent / 100.0

            html_template = """
            <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
                <video id="srcVideo" src="data:video/webm;base64,VIDEO_DATA" autoplay loop muted playsinline style="display:none;"></video>
                <canvas id="charCanvas" width="320" height="240" style="background: transparent; max-width: 100%;"></canvas>
                <br>
                <button id="pipBtn" style="margin-top:10px; padding:10px 20px; font-size:16px; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                    🪟 화면 위 독립 PIP 창으로 띄우기
                </button>
            </div>
            <script>
                const video = document.getElementById('srcVideo');
                const canvas = document.getElementById('charCanvas');
                const ctx = canvas.getContext('2d', { willReadFrequently: true });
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
                    if ('documentPictureInPicture' in window) {
                        const targetWidth = Math.max(150, Math.round(canvas.width * scale));
                        const targetHeight = Math.max(150, Math.round(canvas.height * scale));

                        const pipWindow = await documentPictureInPicture.requestWindow({
                            width: targetWidth,
                            height: targetHeight
                        });
                        pipWindow.document.body.style.margin = "0";
                        pipWindow.document.body.style.background = "transparent";
                        pipWindow.document.body.style.overflow = "hidden";
                        
                        canvas.style.width = "100vw";
                        canvas.style.height = "100vh";
                        canvas.style.objectFit = "contain";

                        pipWindow.document.body.append(video);
                        pipWindow.document.body.append(canvas);
                        video.play();
                    } else {
                        alert("크롬 또는 엣지 최신 브라우저에서 지원되는 기능입니다.");
                    }
                });
            </script>
            """
            pip_html = html_template.replace("VIDEO_DATA", st.session_state["b64_video"]).replace("SCALE_VALUE", str(scale_factor))
            components.html(pip_html, height=550)
