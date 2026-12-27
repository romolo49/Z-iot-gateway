# Z-IOT Gateway 1.0.2 — Guide d’installation et d’exploitation

**Romuald HAMARD** — initiateur et porteur du projet. Édition du 27 décembre 2026.

**Romuald HAMARD** — initiateur et porteur du projet, expérimentation et validation sur installation réelle.

Développement et rédaction assistés par ChatGPT. Édition du 27 décembre 2026.

> **Projet indépendant** — Z-IOT Gateway n’est pas un logiciel officiel du fabricant ni de Home Assistant. La passerelle utilise le firmware d’origine, sans flash. Cette édition ne prétend pas activer le serveur RTSP embarqué en mode STA.

## Sommaire

| Section | Page |
| --- | --- |
| 01 · Présentation et architecture | 2 |
| 02 · Installation et mise à jour | 3 |
| 03 · Configuration Bluetooth | 4 |
| 04 · Référence des paramètres | 5 |
| 05 · RTSP, go2rtc et Frigate | 6 |
| 06 · Performance et sécurité | 7 |
| 07 · Dépannage | 8 |
| 08 · Validation, crédits et sources | 9 |


# 01. Présentation et architecture

Z-IOT Gateway permet d’exploiter en local le flux de certaines caméras Z-IOT CAM équipées d’un TXW817. La caméra initie une connexion vers le serveur du réseau local. Le module reçoit la signalisation et le RTP, puis FFmpeg transforme le flux JPEG/PCMU en H.264/AAC et MediaMTX le republie.

Architecture : caméra → signalisation/RTP → FFmpeg → MediaMTX → go2rtc/Frigate/VLC. Home Assistant → BLE → caméra.

## Ce que couvre la version 1.0

| Fonction | Périmètre |
| --- | --- |
| Réception vidéo | RTP/JPEG (type 26) vers H.264 ; RTSP sur TCP. |
| Audio | PCMU (type 0) converti en AAC mono 8 kHz, activé par défaut. |
| Configuration | Bluetooth LE à la demande depuis l’interface Ingress. |
| Caméras | Une seule caméra et un seul flux par instance. Plusieurs annonces BLE peuvent être détectées. |
| Compatibilité | A9 TXW817_D_V1.0.1.37 sur le matériel de Romuald HAMARD ; autres firmwares non garantis. |
| Plateforme | Home Assistant OS, architecture aarch64 ou amd64 déclarée ; Pi 5 validé avec V0.6. |

> **RTSP en mode STA** — Le flux est émis par la passerelle, pas par le serveur RTSP natif de la caméra. Le chemin embarqué /webcam/jpeg_dvp en mode point d’accès n’est pas utilisé en STA.


# 02. Installation et mise à jour

## Prérequis

Home Assistant OS avec la boutique d’applications, accès au dossier local_apps par Samba ou méthode équivalente, réseau Wi-Fi 2,4 GHz pour la caméra, adresse IP LAN de Home Assistant et connexion Internet pour construire l’image. Pour l’appairage BLE, un adaptateur local BlueZ actif est requis.

## Installation depuis le dépôt GitHub

Dans la boutique Home Assistant OS, ajouter le dépôt <link href="https://github.com/romolo49/Z-iot-gateway" color="#087F83">github.com/romolo49/Z-iot-gateway</link>, puis installer le module. Si une ancienne instance locale existe, arrêter celle-ci, désactiver son watchdog et son démarrage automatique, puis reporter ses options dans la nouvelle instance. Ne jamais démarrer les deux à la fois.

## Installation locale (alternative)

**01.** Décompresser l’archive. Copier le dossier **ziot_gateway** dans le partage local_apps (ou addons sur d’anciennes versions). Vérifier que config.yaml se trouve directement dans ce dossier.

**02.** Ouvrir **Paramètres → Applications / Modules complémentaires → Boutique**. Dans le menu, recharger la boutique. Choisir Z-IOT Gateway dans les applications locales et installer.

**03.** Démarrer et ouvrir l’interface Web. Vérifier l’IP proposée de Home Assistant, renseigner ou sélectionner l’UID en BLE, créer un mot de passe RTSP d’au moins huit caractères. Renseigner l’IP caméra si connue. Enregistrer puis redémarrer le module. L’interface reste accessible même si la passerelle ne peut pas démarrer.

**04.** Ouvrir les journaux puis **Ouvrir l’interface Web**. Activer l’affichage dans la barre latérale si souhaité. Configurer la caméra en BLE si nécessaire (page 4).

## Mise à jour de la V0.5 ou V0.6

**01.** Conserver l’ancienne archive, sauvegarder le module et noter ses options (IP, UID, ports et mot de passe). Arrêter le module et désactiver son watchdog pendant la mise à jour.

**02.** Remplacer les fichiers dans le même dossier ziot_gateway. Ne pas désinstaller ni créer un deuxième module. Recharger la boutique et mettre à jour vers 1.0.2.

**03.** Vérifier que les paramètres existants sont conservés, puis démarrer. Les champs vides par défaut ne doivent pas remplacer la configuration actuelle.

> **Caméra déjà fonctionnelle ?** — Aucun nouvel appairage BLE, changement de port, modification de go2rtc ni de Frigate n’est requis. Tester d’abord le flux actuel, le son et les journaux.


# 03. Configuration Bluetooth

Depuis la 1.0.2, une caméra détectée peut remplir le champ UID de l’assistant. Enregistrer la configuration et redémarrer avant l’envoi BLE. Si l’IP caméra était inconnue, la relever dans le routeur après l’appairage, la renseigner, enregistrer et redémarrer. Les options sont enregistrées via l’API du Supervisor. En cas d’échec, utiliser l’onglet Configuration de Home Assistant. Le mot de passe RTSP existant est conservé si le champ reste vide.

Le serveur BlueZ du Raspberry Pi est utilisé via D-Bus. L’interface Web est accessible depuis Home Assistant et n’exécute la recherche Bluetooth que sur demande.

## Identifier et configurer la caméra

**01.** Mettre la caméra en mode de configuration selon sa notice. Rechercher une annonce nommée **ZIOTA_…**. Fermer Open ZIOT ou nRF Connect pour libérer une éventuelle connexion BLE.

**02.** Dans l’interface, cliquer sur **Rechercher**. L’identifiant révélé par l’annonce correspond à camera_uid (12 chiffres). Si vous ne le connaissez pas, sélectionner l’annonce dans l’interface Web, enregistrer l’UID dans l’assistant et redémarrer le module.

**03.** Sélectionner la caméra correspondant au camera_uid configuré dans le module. Saisir le SSID et le mot de passe Wi-Fi. Le serveur et le port sont repris des options du module. Choisir le fuseau (UTC+1 hiver ou UTC+2 été en France).

**04.** Cocher la confirmation et cliquer sur Envoyer les paramètres. Attendre la fin de l’envoi. Une déconnexion BLE au dernier bloc peut être normale mais ne prouve pas la réussite.

**05.** Contrôler la présence de la caméra sur le réseau et son IP dans le routeur. Si le DHCP a changé son IP, modifier camera_ip, enregistrer et redémarrer le module.

> **Attention** — L’envoi remplace les paramètres Wi-Fi et serveur mémorisés dans la caméra. Ne pas réappairer une caméra qui fonctionne simplement pour tester le Bluetooth. Aucun flash, commande de reset ni formatage de stockage n’est envoyé.

## Données et portée

Le mot de passe Wi-Fi est envoyé au module et à la caméra uniquement pendant l’opération ; il n’est pas mémorisé par l’interface. Les résultats Bluetooth sont des annonces détectées ou mises en cache par BlueZ. L’envoi vérifie l’UID et l’adresse sélectionnée. L’adaptateur doit être local ; un proxy Bluetooth ESPHome seul ne suffit pas.

Solution de secours : utiliser l’application Open ZIOT Android en renseignant les mêmes paramètres serveur et réseau, puis vérifier le retour du flux.


# 04. Référence des paramètres

Exemples pour les IP et l’UID, vides par défaut. Sur une installation existante, conserver ses propres paramètres. Les ports doivent être distincts et libres sur Home Assistant.

| Paramètre | Défaut | Description |
| --- | --- | --- |
| server_ip | 192.168.10.10 | Adresse IPv4 LAN de Home Assistant. |
| camera_ip | 192.168.10.50 | Adresse IPv4 de la caméra, idéalement réservée par DHCP. |
| camera_uid | vide | À remplacer par l’UID de 12 chiffres, visible en BLE. |
| signaling_port | 18882 | TCP : connexion initiée par la caméra. |
| stun_port | 18883 | UDP : échange STUN. |
| rtp_port | 18884 | UDP : réception RTP vidéo et audio. |
| local_video_port | 15004 | UDP : relais local JPEG (+1 pour RTCP). |
| local_audio_port | 15006 | UDP : relais local PCMU (+1 pour RTCP). |
| rtsp_port | 8556 | TCP : publication/lecture RTSP par MediaMTX. |
| rtsp_user | ziot | Utilisateur de lecture RTSP. |
| rtsp_password | (vide) | Obligatoire : minimum 8 caractères. |
| output_fps | 5 | Sortie H.264 : 0 = cadence native ; 1 à 30. |
| output_resolution | native | native, 640x480 ou 320x240 ; limite sans agrandir. |
| encoder_threads | 1 | 1 à 4 threads d’encodage vidéo. |
| audio | true | Conserver l’audio AAC dans le flux. |
| ack_status | false | Accusés de status expérimentaux : laisser désactivé sauf diagnostic. |

Port interne Ingress : 18790/TCP (fixe). Le serveur HTTP refuse les clients dont l’adresse source n’est pas celle du Supervisor. Les flux locaux RTP utilisent également les ports RTCP adjacents 15005/15007 par défaut. Ne pas exposer ces ports sur Internet.


# 05. RTSP, go2rtc et Frigate

## Vérifier le flux avec VLC

Dans Média → Ouvrir un flux réseau, utiliser l’adresse suivante (exemple). Remplacer les valeurs par celles de votre installation. Encoder les caractères réservés du mot de passe dans une URL, ou saisir les identifiants dans la fenêtre VLC.


```text
rtsp://ziot:MOT_DE_PASSE@192.168.10.10:8556/ziot
```

L’interface du module fournit une URL de référence avec le mot de passe masqué. En cas d’échec, vérifier d’abord les journaux du module et la présence de la piste H.264/AAC dans VLC.

## go2rtc et Frigate

Exemple lorsque go2rtc est intégré à Frigate. Fusionner les blocs dans la configuration existante sans écraser d’autres caméras. L’adresse 127.0.0.1:8554 n’est correcte que si le go2rtc visé est local à Frigate ; sinon utiliser l’adresse réelle du serveur go2rtc.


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

Le preset de copie audio conserve l’AAC sans réencodage pour les enregistrements. La lecture en direct avec audio dépend du client (MSE/WebRTC plutôt que jsmpeg). Si go2rtc est indépendant, y ajouter la source RTSP puis utiliser son adresse de restream dans Frigate. Ne pas ajouter de conversion audio ou vidéo si le flux est déjà compatible.

> **Mise à jour uniquement** — Si Frigate et go2rtc utilisent déjà la V0.6, conserver leur configuration actuelle.


# 06. Performance et sécurité

## Optimisation sur Raspberry Pi 5

La conversion JPEG → H.264 est logicielle sur le Pi 5, qui ne dispose pas de bloc matériel H.264 d’encodage/décodage. La passerelle utilise libx264 en mode ultrafast/zerolatency. Réduire la cadence de sortie diminue le nombre d’images encodées et reçues par Frigate, mais pas le décodage de toutes les images JPEG entrantes.

| Profil | Cadence | Résolution | Audio |
| --- | --- | --- | --- |
| Équilibré | 5 FPS | native | true |
| Charge réduite | 3 FPS | 320x240 | true |
| Plus fluide | 10 FPS | native | true |

Commencer avec 5 FPS et 1 thread. Si la charge reste élevée, essayer 3 FPS/320x240 et adapter detect.fps à 3 pour la caméra Frigate. Si l’encodage manque de débit, essayer 2 threads. Mesurer le CPU et les images perdues avec les autres services inchangés. Aucun gain chiffré n’a été certifié.

## Sécurité et permissions

Le module utilise host_network pour la signalisation et le RTP et host_dbus pour le Bluetooth. L’interface Ingress exige l’accès Home Assistant et filtre la connexion source du Supervisor (172.30.32.2). Le port d’administration n’est pas destiné à une utilisation directe sur le LAN.

RTSP : authentification de lecture requise ; publication locale uniquement. Les échanges caméra ne disposent pas d’une authentification cryptographique forte ni d’un chiffrement garanti. RTSP TCP n’est pas RTSPS. Ne pas transférer les ports via la box ; isoler les objets connectés lorsque possible tout en autorisant les échanges nécessaires.

Choisir un mot de passe fort, ne pas divulguer les journaux contenant UID ou IP, protéger les sauvegardes. Une copie de la configuration du module peut contenir le mot de passe RTSP. Le mot de passe Wi-Fi saisi dans l’interface n’est pas sauvegardé par le code du projet.

> **Bonne pratique** — Ne pas désactiver le mode de protection de Home Assistant pour contourner un dysfonctionnement non identifié. Consulter d’abord les journaux et la configuration Bluetooth.


# 07. Dépannage

| Symptôme | Vérification / solution |
| --- | --- |
| Address in use (TCP 18882) | Arrêter le module et le watchdog. Vérifier qu’aucune autre instance n’écoute. Attendre 1 à 2 minutes puis relancer. La 1.0 active SO_REUSEADDR ; un serveur concurrent reste incompatible. |
| Le journal affiche encore V0.6 | Vérifier le dossier de l’application, recharger la boutique puis mettre à jour/reconstruire selon le Supervisor. Ne pas désinstaller le module fonctionnel. |
| La caméra n’est pas connectée | Vérifier SSID 2,4 GHz, mot de passe, adresse serveur, UID et DHCP de la caméra. Vérifier le port de signalisation dans l’interface. |
| BLE : aucune annonce | Activer le mode configuration, approcher la caméra du Pi, vérifier Bluetooth local et fermer l’application Android. |
| BLE : dernière écriture non confirmée | Attendre la reconnexion Wi-Fi. Vérifier le DHCP et les journaux. Ne pas renvoyer en boucle. |
| Interface Web indisponible | Ouvrir via Home Assistant, pas via le port 18790 direct. Voir les journaux Ingress et vérifier que le port est libre. |
| Flux hors ligne / FFmpeg | Attendre la première vidéo. Chercher Camera connectee, RTP cumules et RTSP actif ; tester VLC avant Frigate. |
| Son absent | Vérifier audio: true et piste AAC dans VLC, puis go2rtc et le preset d’enregistrement audio-copy. |
| CPU élevé | Réduire cadence/résolution avant l’encodage et vérifier que go2rtc ne transcode pas de nouveau. |

## Commande de diagnostic (terminal SSH HA)


```text
ss -tan | grep ':18882'
```

LISTEN indique un serveur à l’écoute ; TIME-WAIT correspond à une connexion récemment fermée. Selon le module SSH, ss peut ne pas être fourni ou ne pas voir le réseau hôte. Ne pas tuer un processus non identifié.

## Revenir à la version précédente

Arrêter le module, restaurer le dossier et la sauvegarde V0.6, recharger la boutique puis reconstruire/restaurer selon les possibilités du Supervisor. Vérifier les réglages avant démarrage. Aucun réappairage si les paramètres de la caméra sont inchangés.


# 08. Validation, crédits et références

## État réel de validation

| Élément | Statut |
| --- | --- |
| V0.6 sur Pi 5 / A9 TXW817 | Signalée fonctionnelle par Romuald HAMARD (27/12/2026). |
| Réception / transcodage | Commandes vidéo/audio conservées de la V0.6 ; sources testées localement. |
| V1.0 | 7 tests unitaires locaux : trame BLE, validation, signalisation, STUN, config MediaMTX, FFmpeg et réutilisation socket. |
| Sur installation réelle | La V1.0.x n’a pas encore été exécutée sur le Pi 5 ; vérifier démarrage et audio après mise à jour. Pas de garantie pour autres variantes. |

## Contributions

**Romuald HAMARD** : initiative, définition des besoins, identification et tests du matériel, validation sur son installation. Développement et documentation assistés par ChatGPT. Remerciements à franciszekzak pour la documentation publique du protocole open-ziot.

Les composants tiers MediaMTX, FFmpeg/x264, Alpine Linux, BlueZ, D-Bus/PyGObject, Home Assistant, go2rtc et Frigate sont des projets indépendants et conservent leurs licences. Le code et la documentation originaux sont diffusés sous licence MIT (voir LICENSE). Les dépendances conservent leurs licences propres.

## Références techniques

- Protocole open-ziot : https://github.com/franciszekzak/open-ziot/blob/main/docs/protocol.md

- Applications et Ingress Home Assistant : https://contributors.home-assistant.io/apps/guides/ingress/

- BlueZ : https://bluez.readthedocs.io/

- MediaMTX : paramètres : https://mediamtx.org/docs/references/configuration-file

- Frigate : restream : https://docs.frigate.video/configuration/restream/

- Frigate : presets FFmpeg : https://docs.frigate.video/configuration/ffmpeg_presets/

- Raspberry Pi : H.264 sur Pi 5 : https://forums.raspberrypi.com/viewtopic.php?t=357999

Date d’édition : 27 décembre 2026. Cette documentation décrit le projet tel que livré, sans certification fabricant.
