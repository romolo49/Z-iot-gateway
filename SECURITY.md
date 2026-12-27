# Security policy / Sécurité

Z-IOT Gateway is an independent community project. The current supported branch is 1.0.x, with best-effort maintenance. This is not a security-certified surveillance platform.

- Use only on a trusted or suitably isolated LAN.
- Do not forward the RTSP, signaling, STUN, RTP or Ingress ports to the Internet.
- RTSP requires a password but is not TLS-encrypted here; camera signaling and media are not cryptographically authenticated.
- Never include real Wi-Fi passwords, RTSP credentials, camera IDs, MAC addresses, screenshots of private video, or public IP addresses in issues.
- For a suspected security vulnerability, use GitHub's private vulnerability reporting if enabled or contact the maintainer privately via GitHub rather than posting exploit details publicly.

For general installation issues, use the issue tracker with sanitized logs.

FR : ne pas exposer les ports sur Internet, utiliser un réseau local de confiance et expurger les journaux avant tout partage. Pour une vulnérabilité, préférer un signalement privé.
