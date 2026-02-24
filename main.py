"""
Cam2 Streaming App — Lightweight standalone MJPEG server for Basler camera.
No inference, no recording, no database.
"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from camera import Cam2Handler

CAM2_IP = "192.161.0.25"
CAM2_CONFIG = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("--- Cam2 Streaming App Starting ---")
    if not CAM2_IP:
        print("⚠️ CAM2_IP not set in .env — camera will not start.")
        app.state.cam2 = None
    else:
        cam2 = Cam2Handler(ip=CAM2_IP, config_path=CAM2_CONFIG)
        cam2.start()
        app.state.cam2 = cam2
    yield
    print("--- Cam2 Streaming App Shutting Down ---")
    if app.state.cam2:
        app.state.cam2.stop()


app = FastAPI(
    lifespan=lifespan,
    title="Cam2 Stream",
    description="Lightweight MJPEG streaming server for Basler cam2.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def stream_generator(request: Request):
    cam2: Cam2Handler = request.app.state.cam2
    try:
        while True:
            if await request.is_disconnected():
                break
            frame_bytes = cam2.get_mjpeg_frame()
            if frame_bytes:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
                )
            await asyncio.sleep(1 / 15)  # ~15 FPS
    except asyncio.CancelledError:
        pass


@app.get("/stream", tags=["Streaming"])
async def stream_video(request: Request):
    """MJPEG stream endpoint. Open in browser or embed as <img src>."""
    cam2 = request.app.state.cam2
    if not cam2:
        return {"error": "Cam2 not initialized. Check CAM2_IP in .env"}
    return StreamingResponse(
        stream_generator(request),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/", tags=["Health"])
def health():
    cam2 = app.state.cam2
    return {
        "status": "ok",
        "camera_ip": CAM2_IP or "NOT SET",
        "connected": cam2._connected if cam2 else False,
        "fps": f"{cam2._fps:.2f}" if cam2 else "0.00",
    }
