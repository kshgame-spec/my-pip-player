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
    "영상 불러오기 방식 선택:",
    ["📁 내 기기(크롬북/PC) 영상 파일 직접 올리기", "🔗 유튜브 링크로 불러오기 (로컬 PC용)"]
)

youtube_url = ""
uploaded_file = None

if "직접 올리기" in source_type:
    uploaded_file = st.file_uploader("영상 파일을 선택하세요 (mp4, webm, mov)", type=["mp4", "webm", "mov"])
else:
    youtube_url = st.text_input("유튜브 링크를 붙여넣으세요:", placeholder="https://www.youtube.com/shorts/...")

mode = st.radio(
    "원하는 기능을 선택하세요:",
    ["1. 일반 영상 순수 PIP (항상 위 고정 · UI 숨김)", "2. 초록 배경(크로마키) 캐릭터 누끼 PIP"]
)

def download_youtube(url, out_prefix):
    for f in glob.glob(f"{out_prefix}.*"):
        if os.path.exists(f):
            os.remove(f)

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
                st.
