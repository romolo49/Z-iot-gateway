FROM bluenviron/mediamtx:1.23.0 AS media
FROM alpine:3.24
RUN apk add --no-cache python3 ffmpeg ca-certificates py3-dbus py3-gobject3
COPY --from=media /mediamtx /usr/local/bin/mediamtx
WORKDIR /opt/ziot
COPY gateway.py run.py ble_setup.py web_ui.py dashboard.html ./
CMD ["python3", "-u", "/opt/ziot/run.py"]
