FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:99 \
    QTWEBENGINE_DISABLE_SANDBOX=1 \
    QT_X11_NO_MITSHM=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    xvfb \
    x11vnc \
    novnc \
    websockify \
    openbox \
    libegl1 \
    libgl1 \
    libnss3 \
    libnspr4 \
    libasound2 \
    libxkbcommon0 \
    libxkbcommon-x11-0 \
    libxcb-cursor0 \
    libxcb-icccm4 \
    libxcb-image0 \
    libxcb-keysyms1 \
    libxcb-randr0 \
    libxcb-render-util0 \
    libxcb-shape0 \
    libxcb-xinerama0 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    libxtst6 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

COPY . .

EXPOSE 6080

CMD ["sh", "-c", "\
    Xvfb :99 -screen 0 1600x960x24 & \
    for i in $(seq 1 30); do [ -e /tmp/.X11-unix/X99 ] && break; sleep 0.2; done; \
    export DISPLAY=:99; \
    openbox & \
    x11vnc -display :99 -forever -shared -nopw -rfbport 5900 & \
    websockify --web=/usr/share/novnc/ 6080 localhost:5900 & \
    exec python3 /app/main.py \
"]
