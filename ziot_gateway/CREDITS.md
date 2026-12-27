# Crédits et indépendance

## Z-IOT Gateway
- **Romuald HAMARD** — initiateur et porteur du projet ; définition des besoins, identification et tests du matériel, validation sur son installation Home Assistant.
- **ChatGPT (OpenAI)** — assistance à la recherche, à la conception, au développement et à la rédaction de la documentation.

## Références techniques et composants

- **open-ziot** par franciszekzak : documentation du protocole observé, notamment configuration BLE, signalisation et transport RTP. https://github.com/franciszekzak/open-ziot/blob/main/docs/protocol.md
- **Home Assistant** : environnement d'exécution et ingress des applications. https://contributors.home-assistant.io/apps/
- **MediaMTX** : serveur RTSP, composant tiers (version utilisée : 1.23.0). https://mediamtx.org/
- **FFmpeg / x264** : décodage et conversion des flux JPEG/PCMU en H.264/AAC. https://ffmpeg.org/ ; https://www.videolan.org/developers/x264.html
- **BlueZ, D-Bus et PyGObject** : accès au Bluetooth Linux. https://bluez.readthedocs.io/
- **Alpine Linux** : image de base 3.24. https://alpinelinux.org/
- **go2rtc / Frigate** : logiciels indépendants utilisés côté client. https://github.com/AlexxIT/go2rtc ; https://docs.frigate.video/

Ce projet est indépendant de Z-IOT CAM, Taixin, Home Assistant, Frigate et des autres éditeurs cités. Les marques sont mentionnées pour identifier la compatibilité. Les dépendances sont obtenues au moment de la construction du conteneur et conservent leurs licences respectives. Le code et la documentation originaux du projet sont diffusés sous licence MIT (voir LICENSE à la racine du dépôt). Les composants tiers restent soumis à leurs propres licences.
