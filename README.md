# Z-IOT Gateway for Home Assistant

[![MIT license](https://img.shields.io/badge/license-MIT-087f83.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.0.2-102e3a.svg)](ziot_gateway/CHANGELOG.md)

[![Add the Z-IOT Gateway repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fromolo49%2FZ-iot-gateway)

**Created and field-tested by Romuald HAMARD, with development assistance from ChatGPT.**

A community Home Assistant OS app that bridges compatible stock Z-IOT CAM/TXW817 cameras to local RTSP **H.264 + AAC**, including Bluetooth LE provisioning through Home Assistant. No firmware flashing.

[English guide](ziot_gateway/DOCS.en.md) · [Documentation française](ziot_gateway/DOCS.md) · [Guide PDF (FR, archive 1.0.1)](ziot_gateway/Guide_Z-IOT_Gateway_1.0.1.pdf) · [Credits and third-party references](ziot_gateway/CREDITS.md)

> Independent community project, not affiliated with the camera manufacturer, Home Assistant or Frigate. One camera per app instance. The gateway generates an RTSP stream; it does not enable the camera's native RTSP server in station mode.

## Install / Installation

1. Open **Settings → Apps (Add-ons) → App store → ⋮ → Repositories** in Home Assistant OS.
2. Add `https://github.com/romolo49/Z-iot-gateway`.
3. Install **Z-IOT Gateway** and start it. Open **Open Web UI** even if configuration is incomplete.
4. Confirm the suggested HA IP, enter/select the camera UID and set an RTSP password (8+ characters). Save and restart the app. If the camera IP is unknown, leave it empty until the camera joins Wi-Fi.
5. Provision via Bluetooth only if required. Enter the camera IP from the router, save and restart. Test RTSP using VLC or go2rtc.

**Migrating a local installation:** the repository install may appear as a separate app. Stop the old local instance and disable its watchdog/autostart before starting the repository instance. Copy its options manually; do not reset your camera or change the RTSP URL if it is already working. Avoid concurrent listeners.

## Français

Z-IOT Gateway permet de connecter certaines caméras A9 Z-IOT CAM à Home Assistant/Frigate en local, sans cloud constructeur ni flash du firmware. L'interface intégrée permet la configuration Bluetooth et le contrôle de l'état du flux. Pour installer, ajouter l'adresse du dépôt à la boutique Home Assistant OS (bouton ci-dessus), puis installer et démarrer le module. Depuis l’interface Web, vérifier l’IP proposée, renseigner l’UID et le mot de passe RTSP, enregistrer puis redémarrer. L’interface reste accessible si la passerelle ne peut pas démarrer.

**Migration :** une installation depuis ce dépôt peut apparaître comme un module distinct du module local précédent. Arrêter l'ancien, désactiver son démarrage et son watchdog, reporter les paramètres et démarrer le nouveau. Ne pas réappairer une caméra qui fonctionne.

## Compatibility / Compatibilité

| Device | Firmware | Validation |
|---|---|---|
| A9 Z-IOT CAM / TXW817 | TXW817_D_V1.0.1.37 | V0.6 reported working on Raspberry Pi 5 / HA OS by Romuald HAMARD. V1.0–1.0.2 changes checked locally; hardware retest pending. |
| Other A9/X5 variants | Other | Not established; reports welcome. |
| amd64 | Architecture declared | Physical validation pending. |

## Development

```bash
cd ziot_gateway
python -m unittest discover -s tests -v
```

Source-only distribution. Third-party binaries are downloaded during the container build and retain their own licenses. Do not expose the app or camera ports to the Internet: camera signaling and RTP are not strongly authenticated or encrypted. See the [security policy](SECURITY.md) for reporting issues.

**MIT licensed** — see [LICENSE](LICENSE). Protocol documentation: [open-ziot by franciszekzak](https://github.com/franciszekzak/open-ziot).
