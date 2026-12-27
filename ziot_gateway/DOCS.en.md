# Z-IOT Gateway — English installation and operations guide (1.0.2)

**Romuald HAMARD** — project initiator, requirements, hardware investigation and field validation. Development and documentation assisted by ChatGPT. MIT license, independent community project.

## 1. Overview and compatibility

The stock camera initiates a connection to a local signaling server. The gateway replies to signaling and STUN, relays RTP JPEG (payload 26) and PCMU audio (payload 0) to FFmpeg on loopback, and converts them to H.264 and AAC. MediaMTX hosts the authenticated RTSP output. The Home Assistant Ingress interface uses the host BlueZ D-Bus service for BLE provisioning on demand. No vendor firmware is modified or distributed.

The A9 TXW817_D_V1.0.1.37 was reported working on Raspberry Pi 5 / Home Assistant OS with version 0.6 by Romuald HAMARD. 1.0 through 1.0.2 have local unit checks; physical regression testing is pending. Other A9/X5 clones may use incompatible hardware or protocols. One active camera per instance; multiple BLE advertisements can be discovered. ARM64 and AMD64 are declared in the manifest, not both hardware-tested.

## 2. Install

Requirements: Home Assistant OS with Apps/Add-ons, a supported local network, camera Wi-Fi (typically 2.4 GHz), known HA LAN IPv4, Internet access for the container build, local BlueZ adapter if provisioning. Do not expose app ports externally.

1. In Home Assistant open Settings → Apps (Add-ons) → App store → ⋮ → Repositories.
2. Add `https://github.com/romolo49/Z-iot-gateway`; install Z-IOT Gateway.
3. Start the app and open its Web UI even before configuration. Confirm the suggested HA IP, enter/select the camera UID, and set your RTSP password (8+ characters). Leave the camera IP empty if not known yet.
4. Save via the UI and restart this app to apply. If the Supervisor save fails, use the app Configuration tab. Enable “Show in sidebar” if desired.
5. Provision only if necessary. Test the RTSP stream before configuring clients.

For local installation instead, extract and copy the app folder `ziot_gateway` under the Samba `local_apps` share (older installations may call it `addons`). Reload the store and install the local app.

### Migration from a local 0.5/0.6/1.0 installation

Repository installation may produce a separate app. Write down or back up your existing configuration; stop the old app and disable its watchdog and startup. Transfer its options to the new instance before starting. Never run two instances competing for the same ports. Preserve the existing RTSP endpoint and camera configuration. Do not uninstall the known-working instance until you have tested the replacement. For a local-only upgrade, stop the app and replace the files in the same folder, reload the store, update and verify options.

## 3. Bluetooth setup

1. Place the camera in its own BLE configuration mode, as documented for that camera. Close the Android app or nRF Connect.
2. Open the app Web UI, then **Rechercher** (Scan). Select a detected ZIOTA_ advertisement with the UID matching `camera_uid`.
3. If the UID is unknown, select the device to fill the setup form, save and restart. Only the matching configured UID can be provisioned; if needed, scan again after restart.
4. Enter the Wi-Fi SSID and password; the server IP and signaling port come from the app options. Set UTC offset (UTC+1 for France in winter, +2 in summer).
5. Confirm the change and click **Envoyer les paramètres** (Send settings). This overwrites the Wi-Fi and server saved in the selected camera. A disconnect at the final write may be normal but is not evidence that setup succeeded.
6. Check the router/DHCP lease and the returning video stream. Update `camera_ip` and restart the app if the IP has changed.

Wi-Fi credentials are passed in memory and not stored or logged by the UI. The host BlueZ service is accessed via D-Bus; a remote ESPHome Bluetooth proxy alone is not supported. The scanner runs only on demand. Do not provision a camera already working simply to test Bluetooth. Use the Android open-ziot setup app as a fallback if needed.

## 4. Configuration reference

| Option | Example/default | Purpose |
|---|---|---|
| server_ip | 192.168.10.10 | HA LAN IPv4 (change) |
| camera_ip | 192.168.10.50 | Camera LAN IPv4 (change) |
| camera_uid | empty | 12-digit real UID (change) |
| signaling_port | 18882 | TCP signaling |
| stun_port | 18883 | UDP STUN |
| rtp_port | 18884 | UDP RTP inbound |
| local_video_port | 15004 | Local UDP JPEG relay (+1 RTCP) |
| local_audio_port | 15006 | Local UDP PCMU relay (+1 RTCP) |
| rtsp_port | 8556 | RTSP over TCP |
| rtsp_user | ziot | RTSP reader |
| rtsp_password | empty | Required, 8+ characters |
| output_fps | 5 | 0 = native, 1–30 capped output |
| output_resolution | native | native, 640x480 or 320x240 |
| encoder_threads | 1 | H.264 encoding threads, 1–4 |
| audio | true | AAC mono 8 kHz |
| ack_status | false | Experimental optional acknowledgements |

Port 18790/TCP is fixed for Ingress and restricted by source IP to the Supervisor. Do not expose it directly.

## 5. RTSP and Frigate

In VLC, open this network URL with your actual IP and password:

```
rtsp://ziot:MOT_DE_PASSE@192.168.10.10:8556/ziot
```

URL-encode any reserved characters in credentials. Example for the go2rtc instance bundled with Frigate, merge with existing configuration:

```yaml
go2rtc:
  streams:
    ziot_a9:
      - rtsp://ziot:MOT_DE_PASSE@192.168.10.10:8556/ziot

cameras:
  ziot_a9:
    ffmpeg:
      inputs:
        - path: rtsp://127.0.0.1:8554/ziot_a9
          input_args: preset-rtsp-restream
          roles:
            - detect
            - record
      output_args:
        record: preset-record-generic-audio-copy
    detect:
      enabled: true
      fps: 5
    record:
      enabled: true
```

127.0.0.1 refers to Frigate's own go2rtc, not an external app. If using a standalone go2rtc, use that host's actual address. Avoid a second H.264/AAC transcode unless a client requires one. MSE/WebRTC supports live audio; the jsmpeg detection stream does not.

## 6. Performance and safety

Recommended starting profile: 5 FPS, native resolution, 1 encoder thread, audio true. With high CPU, try 3 FPS, 320x240 and matching Frigate detection FPS. Raspberry Pi 5 has no dedicated H.264 encoder/decoder; software conversion costs CPU. Output frame-rate reduction reduces encoding/consumer work but still decodes arriving JPEG frames. No measured CPU reduction is promised.

Use a strong RTSP password; use a trusted or isolated LAN and avoid port forwarding. Camera signaling and RTP do not provide verified strong authentication or encryption; UID and IP checks are filters, not authentication. RTSP is not RTSPS. The app needs host_network for reception and host_dbus for BLE. Only Home Assistant Ingress, not direct LAN HTTP, is intended for setup. Do not disable HA protection mode to bypass an unidentified error.

## 7. Troubleshooting

| Symptom | Action |
|---|---|
| Address in use 18882 | Stop old instance and watchdog, wait 1–2 minutes, check listener. SO_REUSEADDR supports rebind after previous connections, not two active listeners. |
| Old version in log | Reload store, verify correct app and update/rebuild. |
| Camera offline | Verify SSID, Wi-Fi password, IP reservation, UID, server and signaling port. |
| No BLE result | Enable camera configuration mode; close other BLE clients; verify local Bluetooth. |
| Last write unconfirmed | Wait for Wi-Fi reconnect and stream; don't repeat blindly. |
| UI unavailable | Use Home Assistant Ingress; check logs and port 18790. |
| No video | Check logs for camera connection, RTP counts, RTSP active; test VLC. |
| No audio | Check audio: true and AAC track in VLC; check Frigate audio-copy recording preset. |
| High CPU | Reduce output FPS/resolution and avoid redundant transcode. |

Useful SSH diagnostic when available: `ss -tan | grep ':18882'`. LISTEN indicates an active listener; TIME-WAIT refers to a closed connection. Some SSH apps lack host network visibility or the command. Do not kill unknown processes.

Rollback: stop the new app, restore the previous local files/configuration if needed and start the known-working app. Never run both active at once. No reprovisioning needed if the camera settings have not changed.

## 8. Validation, credits and license

**Romuald HAMARD** — project initiative and real-world tests. ChatGPT helped develop the gateway and documentation. Twenty local tests (including first-run checks) cover BLE frame construction/validation, signaling parsing, STUN, MediaMTX config, FFmpeg output arguments and socket reuse. No physical 1.0.2 test represented as passed.

- [Open ZIOT by franciszekzak: protocol documentation](https://github.com/franciszekzak/open-ziot/blob/main/docs/protocol.md)
- [Home Assistant app repositories](https://contributors.home-assistant.io/apps/guides/repository/)
- [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/)
- [MediaMTX configuration](https://mediamtx.org/docs/references/configuration-file)
- [Frigate restream guide](https://docs.frigate.video/configuration/restream/)
- [FFmpeg presets](https://docs.frigate.video/configuration/ffmpeg_presets/)
- [BlueZ](https://bluez.readthedocs.io/)

MIT license for original project code/documentation. Third-party components retain their licenses; package contains only source and documentation, not third-party binaries or vendor firmware. See CREDITS.md and root LICENSE.
