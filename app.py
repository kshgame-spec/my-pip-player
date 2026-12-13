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

st.set_page_config(page_title="멀티 PIP 캐릭터 뷰어", layout="centered")
st.title("✨ 멀티 이미지 & 영상 PIP 플레이어")

if "media_items" not in st.session_state:
    st.session_state["media_items"] = []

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
    raise Exception(f"유튜브 포맷 차단됨 ({last_error}). 파일 직접 업로드를 이용해 주세요.")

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
    if "파일" in source_type:
        uploaded_files = st.file_uploader(
            "이미지 또는 영상 선택 (Ctrl/Shift로 여러 개 동시 선택 가능)",
            type=["mp4", "webm", "mov", "png", "jpg", "jpeg", "gif", "webp"],
            accept_multiple_files=True
        )
    else:
        youtube_url = st.text_input("유튜브 링크 입력:", placeholder="https://www.youtube.com/shorts/...")

    use_nutki = st.checkbox("🟢 초록 배경(크로마키) 누끼 따서 추가하기", value=False)
    
    chroma_sensitivity, edge_clean, feather_amount = 65, 25, 3
    if use_nutki:
        c1, c2, c3 = st.columns(3)
        with c1:
            chroma_sensitivity = st.slider("초록 민감도", 25, 130, 65, 5)
        with c2:
            edge_clean = st.slider("초록 잔상 억제", 0, 60, 25, 5)
        with c3:
            feather_amount = st.slider("경계 페더링", 0, 10, 3, 1)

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
                    uid = str(uuid.uuid4())[:8]
                    path, is_img = download_youtube(youtube_url, f"yt_{uid}")
                    ext = path.split(".")[-1].lower()
                    targets.append((f"유튜브_{uid}", path, is_img, ext))
                except Exception as e:
                    st.error(str(e))

        if targets:
            with st.spinner("미디어를 처리하여 목록에 추가하는 중입니다..."):
                kernel = np.ones((3, 3), np.uint8)
                for name, raw_path, is_img, ext in targets:
                    uid = str(uuid.uuid4())[:8]
                    idx = len(st.session_state["media_items"])
                    # 여러 개 추가 시 겹치지 않게 초기 위치 분산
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
                        if is_img and ext != "gif":
                            img = cv2.imread(raw_path)
                            processed = process_chroma_frame(img, chroma_sensitivity, edge_clean, feather_amount, kernel)
                            out_img = f"nutki_{uid}.png"
                            cv2.imwrite(out_img, processed)
                            with open(out_img, "rb") as f:
                                b64 = base64.b64encode(f.read()).decode()
                            st.session_state["media_items"].append({
                                "id": uid,
                                "name": f"[누끼] {name}",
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
                                out.write(process_chroma_frame(frame, chroma_sensitivity, edge_clean, feather_amount, kernel))
                            cap.release()
                            out.release()

                            with open(out_vid, "rb") as f:
                                b64 = base64.b64encode(f.read()).decode()
                            st.session_state["media_items"].append({
                                "id": uid,
                                "name": f"[누끼] {name}",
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
# 2. 등록된 이미지/영상 개별 위치·크기·소리 설정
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

    st.markdown("##### 🎛️ 등록된 미디어 개별 배치 및 사운드 조절")
    to_delete = None
    for i, item in enumerate(items):
        with st.expander(f"#{i+1} {item['name']}", expanded=(len(items) <= 3)):
            r1c1, r1c2, r1c3, r1c4 = st.columns([2, 2, 2, 1])
            with r1c1:
                item["x"] = st.slider("가로 위치 (%)", 0, 90, item["x"], 2, key=f"x_{item['id']}")
            with r1c2:
                item["y"] = st.slider("세로 위치 (%)", 0, 90, item["y"], 2, key=f"y_{item['id']}")
            with r1c3:
                item["size"] = st.slider("화면 크기 (%)", 15, 100, item["size"], 5, key=f"sz_{item['id']}")
            with r1c4:
                if st.button("삭제", key=f"del_{item['id']}"):
                    to_delete = i

            r2c1, r2c2, r2c3 = st.columns([2, 2, 1])
            with r2c1:
                item["zoom"] = st.slider("내부 확대 (Zoom)", 1.0, 3.0, item["zoom"], 0.1, key=f"zm_{item['id']}")
            with r2c2:
                if not item["is_image"]:
                    item["volume"] = st.slider("개별 볼륨 (%)", 0, 100, item["volume"], 5, key=f"vol_{item['id']}", disabled=global_mute)
            with r2c3:
                if not item["is_image"]:
                    item["muted"] = st.checkbox("음소거", value=item["muted"], key=f"mt_{item['id']}", disabled=global_mute)

    if to_delete is not None:
        st.session_state["media_items"].pop(to_delete)
        st.rerun()

    # ==========================================
    # 3. 멀티 캔버스 합성 PIP & 멀티 팝업 실행기
    # ==========================================
    st.markdown("##### 🖥️ 멀티 화면 미리보기 및 PIP 실행")
    bg_color = st.color_picker("합성 배경 색상 선택", "#111111")

    # JS로 넘길 가벼운 메타데이터 구성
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
            elif not item["nutki"]:
                # 비누끼 영상은 원본 비디오 태그 자체에서 소리 출력
                pass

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

    multi_pip_html = f"""
    <div style="text-align:center; background:#222; padding:15px; border-radius:10px;">
        {media_elements_html}
        <canvas id="stageCanvas" width="800" height="500" style="width:100%; max-height:360px; object-fit:contain; border-radius:8px; background:{bg_color};"></canvas>
        <video id="stagePipStream" autoplay muted playsinline style="display:none;"></video>
        <br>
        <div style="margin-top:12px; display:flex; justify-content:center; gap:10px; flex-wrap:wrap;">
            <button id="openMultiPipBtn" style="padding:12px 20px; font-size:15px; font-weight:bold; cursor:pointer; background:#ff4b4b; color:white; border:none; border-radius:8px;">
                📌 한 PIP 창에 모두 합쳐서 띄우기
            </button>
            <button id="openSeparateWindowsBtn" style="padding:12px 20px; font-size:15px; font-weight:bold; cursor:pointer; background:#2b7de9; color:white; border:none; border-radius:8px;">
                🪟 각각 별도 팝업 창으로 여러 개 띄우기
            </button>
            <button id="closeMultiPipBtn" style="padding:12px 20px; font-size:15px; font-weight:bold; cursor:pointer; background:#555; color:white; border:none; border-radius:8px;">
                ❌ 열려 있는 PIP 창 닫기
            </button>
        </div>
    </div>

    <script>
        const items = {meta_json};
        const stage = document.getElementById('stageCanvas');
        const ctx = stage.getContext('2d');
        const pipStream = document.getElementById('stagePipStream');
        const bgColor = "{bg_color}";

        // 오프스크린 캔버스(누끼 투명화 처리용)
        const offCanvas = document.createElement('canvas');
        const offCtx = offCanvas.getContext('2d', {{ willReadFrequently: true }});

        // 각 미디어 재생 및 사운드 초기화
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
            ctx.fillStyle = bgColor;
            ctx.fillRect(0, 0, stage.width, stage.height);

            items.forEach(item => {{
                const el = document.getElementById('media_' + item.id);
                if (!el) return;

                const ready = item.is_image ? (el.complete && el.naturalWidth > 0) : (el.readyState >= 2 && el.videoWidth > 0);
                if (!ready) return;

                const natW = item.is_image ? el.naturalWidth : el.videoWidth;
                const natH = item.is_image ? el.naturalHeight : el.videoHeight;

                // 줌(확대) 영역 계산
                const sw = natW / item.zoom;
                const sh = natH / item.zoom;
                const sx = (natW - sw) / 2;
                const sy = (natH - sh) / 2;

                // 스테이지 내 배치 크기 및 좌표 계산
                const drawW = stage.width * (item.size / 100.0);
                const drawH = drawW * (natH / natW);
                const dx = stage.width * (item.x / 100.0);
                const dy = stage.height * (item.y / 100.0);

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
            }});

            requestAnimationFrame(drawStage);
        }}

        requestAnimationFrame(drawStage);

        // 1) 한 PIP 창에 모두 합쳐서 띄우기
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
                const stream = stage.captureStream(30);
                pipStream.srcObject = stream;
                await pipStream.play();
                await pipStream.requestPictureInPicture();
            }} catch (err) {{
                alert("PIP 실행 오류: " + err.message);
            }}
        }});

        // 2) 각각 별도 팝업 창으로 여러 개 띄우기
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
                    <html><body style="margin:0;background:#111;display:flex;align-items:center;justify-content:center;overflow:hidden;">
                    ${{item.is_image 
                        ? `<img src="${{el.src}}" style="max-width:100vw;max-height:100vh;object-fit:contain;" />`
                        : `<video src="${{el.src}}" autoplay loop ${{item.muted ? 'muted' : ''}} playsinline style="max-width:100vw;max-height:100vh;object-fit:contain;"></video>`
                    }}
                    </body></html>
                `);
                win.document.close();
            }});
        }});

        // 3) 열려 있는 PIP 창 닫기
        document.getElementById('closeMultiPipBtn').addEventListener('click', async () => {{
            try {{
                if (document.pictureInPictureElement) {{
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
    components.html(multi_pip_html, height=480)
