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
    ["1. 일반 유튜브 순수 PIP (항상 위 고정 · UI 숨김)", "2. 초록 배경(크로마키) 캐릭터 누끼 PIP"]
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
        if st.button("🚀 일반 영상 PIP 준비하기"):
            with st.spinner("유튜브 UI 없는 순수 영상 스트림을 불러오는 중입니다..."):
                for f in glob.glob("clean_video.*"):
                    if os.path.exists(f):
                        os.remove(f)

                ydl_opts = {
                    'format': 'best[ext=mp4][height<=720]/best[height<=720]/best',
                    'outtmpl': 'clean_video.%(ext)s',
                    'quiet': True
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([youtube_url])

                downloaded = glob.glob("clean_video.*")
                if not downloaded:
                    st.error("영상을 불러오지 못했습니다. (클라우드 IP 제한일 수 있습니다)")
                    st.stop()

                with open(downloaded[0], "rb") as f:
                    st.session_state["clean_b64"] = base64.b64encode(f.read()).decode()

        if "clean_b64" in st.session_state:
            st.success("준비 완료! 아래 버튼을 누르면 유튜브 UI 없이 영상만 화면 최상단에 고정됩니다.")
            
            clean_pip_html = """
            <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
                <video id="cleanVideo" src="data:video/mp4;base64,VIDEO_DATA" autoplay loop playsinline style="max-width:100%; max-height:320px; border-radius:8px; pointer-events:none;"></video>
                <br>
                <button id="cleanPipBtn" style="margin-top:12px; padding:12px 24px; font-size:16px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                    📌 영상만 화면 최상단(PIP)에 고정하기
                </button>
            </div>
            <script>
                const v = document.getElementById('cleanVideo');
                v.loop = true;
                v.addEventListener('ended', () => {
                    v.currentTime = 0;
                    v.play();
                });

                document.getElementById('cleanPipBtn').addEventListener('click', async () => {
                    try {
                        await v.play();
                        await v.requestPictureInPicture();
                    } catch (err) {
                        alert("PIP 실행 오류: " + err.message);
                    }
                });
            </script>
            """.replace("VIDEO_DATA", st.session_state["clean_b64"])
            components.html(clean_pip_html, height=430)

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
