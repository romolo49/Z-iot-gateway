# Historique

## 1.0.4 — Diagnostic des échecs Bluetooth
- Indique précisément la phase : connexion BLE, découverte GATT, ouverture, abonnement aux notifications ou écriture (bloc concerné). Motifs BlueZ connus affichés sans données sensibles.
- Une seule nouvelle tentative de connexion sur échec BlueZ, avant tout envoi de paramètres, en maintenant une session de découverte appartenant au module sur l’adaptateur concerné. N’interrompt pas la découverte des autres clients.
- Pas de réécriture automatique des paramètres après un échec d’écriture ou une réponse incertaine.
- 36 tests locaux réussis ; validation physique BLE encore nécessaire.

## 1.0.3 — Compatibilité Bluetooth
- Recherche GATT étendue (22 secondes), prise en charge des écritures avec ou sans réponse selon les flags BlueZ et des notifications/indications.
- Repli sur la hiérarchie des chemins d’objets en l’absence de propriété parent ; correspondances strictes des UUID, sans écriture sur un autre appareil.
- Diagnostic des services, UUID, flags et état de résolution GATT en cas d’échec ; aucun contenu des caractéristiques ni identifiant Wi-Fi/mot de passe dans le diagnostic.
- 31 tests locaux réussis ; validation physique BLE encore nécessaire.

## 1.0.2 — Configuration initiale
- Ingress démarre avant la validation des paramètres et reste accessible en cas de configuration incomplète ou d’échec du moteur.
- Assistant Web : IP de Home Assistant suggérée (à vérifier), sélection UID par scan Bluetooth, saisie du mot de passe RTSP et enregistrement via le Supervisor sans permission supplémentaire. Redémarrage manuel pour appliquer.
- IP caméra facultative avant l’appairage ; renseigner ensuite son adresse DHCP. Les nouveaux paramètres par défaut sont vides.
- Vérification de l’IP locale et du port Ingress réservé ; plus de boucle de redémarrage en cas de configuration incomplète.
- Protocole, codecs, paramètres audio/vidéo inchangés. Tests unitaires locaux ; validation HA OS et caméra encore requise.

## 1.0.1 — 27 décembre 2026
Première édition publique proposée sous MIT.
- Dépôt Home Assistant installable via la boutique, métadonnées et lien de documentation.
- Documentation bilingue et politique de sécurité.
- Guide PDF français mis à jour avec la procédure depuis le dépôt.
- Pas de changement du protocole, du traitement vidéo/audio ni des ports par rapport à 1.0.0.
- Validation physique 1.0.x encore à effectuer.

## 1.0.0 — 27 décembre 2026
Première édition de référence du projet indépendant de Romuald HAMARD.
- Crédits dans l'interface, le manifeste et les journaux.
- Logo, icône, documentation PDF et Markdown, tests unitaires reproductibles.
- Valeurs par défaut de démonstration sans identifiants spécifiques à l'installation de développement.
- SO_REUSEADDR sur la socket de signalisation TCP pour faciliter les redémarrages après fermeture de connexions ; ne permet pas de partager un port déjà occupé par un autre serveur.
- Désactivation de Media-over-QUIC (MoQ), non requis par le projet.
- Moteur de réception et transcodage conservés ; audio activé par défaut.
- Un seul flux actif par instance. Pas de publication cloud, de flash ou de serveur RTSP natif en mode STA.
- Validation locale des changements ; test physique de la V1.0 encore à effectuer.

## 0.6.0
- Interface Ingress, état du flux, recherche Bluetooth et configuration via BlueZ.
- Détection et envoi BLE à la demande ; pas de scan permanent.
- Version signalée fonctionnelle par Romuald HAMARD sur Raspberry Pi 5.

## 0.5.0
- Réglage cadence, résolution, nombre de threads H.264 et conservation audio AAC.

## 0.4.0
- Portage Home Assistant OS et serveur RTSP MediaMTX.

## 0.3.0
- Passerelle Python de signalisation, traitement STUN et relais RTP.
