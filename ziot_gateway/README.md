# Z-IOT Gateway — édition 1.0.4

**Projet initié, expérimenté et validé par Romuald HAMARD.** Développement assisté par ChatGPT.
Préparation de version : 27 décembre 2026.

Passerelle indépendante pour les caméras compatibles Z-IOT CAM/TXW817 sous Home Assistant OS. Elle reçoit le flux émis par le firmware d'origine en Wi-Fi, puis le republie en RTSP H.264/AAC pour VLC, go2rtc et Frigate. Elle intègre la configuration Bluetooth via BlueZ dans Home Assistant.

**Ce projet n'est ni un produit du fabricant, ni une intégration officielle de Home Assistant.** Il ne flashe pas la caméra et ne débloque pas son serveur RTSP natif en mode STA. La compatibilité avec tous les modèles A9/X5 n'est pas garantie. Un seul flux caméra par instance.

## Installer depuis le dépôt

Dans la boutique Home Assistant OS, ajouter https://github.com/romolo49/Z-iot-gateway puis installer le module. Si une ancienne installation locale existe, arrêter l’ancienne instance et désactiver son démarrage automatique/watchdog, noter et reporter les paramètres dans la nouvelle instance. Les deux modules ne doivent pas écouter en même temps. Aucun réappairage de la caméra n’est nécessaire.

## Démarrage rapide (installation locale alternative)

1. Décompresser l'archive et copier le dossier `ziot_gateway` dans le partage Samba `local_apps` (ou `addons` sur anciennes versions). Le fichier `config.yaml` doit être directement dans ce dossier.
2. Dans Home Assistant : **Paramètres > Applications (ou Modules complémentaires) > Boutique**, puis recharger la boutique. Installer Z-IOT Gateway.
3. Démarrer et ouvrir l’interface Web. Vérifier l’IP de Home Assistant proposée, renseigner l’UID (ou sélectionner la caméra trouvée en BLE), saisir un mot de passe RTSP d’au moins 8 caractères, puis enregistrer et redémarrer le module. L’IP caméra peut rester vide avant l’appairage.
4. Si nécessaire, depuis l'interface web, rechercher la caméra en mode configuration Bluetooth, sélectionner l'identifiant correspondant, saisir le Wi-Fi et confirmer l'envoi. Le serveur et le port sont repris des réglages du module. Vérifier ensuite l’IP de la caméra dans le routeur, la renseigner, enregistrer et redémarrer.
5. Ouvrir le flux dans VLC : `rtsp://ziot:MOT_DE_PASSE@IP_HOME_ASSISTANT:8556/ziot`.

### Mise à jour V0.5/V0.6

Sauvegarder et noter la configuration existante, arrêter le module et désactiver son watchdog le temps de l'opération. Remplacer les fichiers du même dossier `ziot_gateway`, recharger la boutique et mettre à jour vers 1.0.4. Ne pas désinstaller. Vérifier que les IP, UID, mot de passe et ports d'origine sont conservés avant de démarrer. Les valeurs de démonstration de la nouvelle archive ne doivent pas remplacer la configuration existante. Ne pas reconfigurer une caméra qui fonctionne.

## Documentation

Licence MIT : voir LICENSE à la racine du dépôt. Guide technique en anglais : DOCS.en.md.

- **Guide_Z-IOT_Gateway_1.0.1.pdf** : archive 1.0.1 : guide illustré d'installation, d'appairage, de configuration, de dépannage et d'intégration Frigate/go2rtc.
- **DOCS.md** : documentation technique et instructions modifiables.
- **CHANGELOG.md** : historique de versions.
- **CREDITS.md** : références et contributions.
- **tests/test_gateway.py** : tests unitaires locaux (Python standard).

## État de validation

La version V0.6 a été signalée fonctionnelle par Romuald HAMARD sur Raspberry Pi 5 / Home Assistant OS avec une caméra A9 Z-IOT CAM TXW817, firmware TXW817_D_V1.0.1.37. La V1.0.2 rend l’interface accessible en cas de configuration incomplète ou d’échec de la passerelle. Les tests locaux ne remplacent pas la validation sur HA OS. La V1.0 conserve le traitement vidéo/audio et introduit des changements limités (branding, paramètres d'exemple anonymisés, réutilisation de la socket TCP, désactivation MoQ inutilisé). Le fonctionnement réel de ces derniers changements doit être confirmé après mise à jour. Pas de mesure comparative CPU certifiée.

Ne pas publier de redirection de ports vers Internet. Les dépendances et marques tierces restent la propriété de leurs auteurs respectifs.
