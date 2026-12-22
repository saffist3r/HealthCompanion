const { withAndroidManifest } = require('@expo/config-plugins');

/**
 * expo-audio ships a media-playback foreground service for lock-screen
 * controls. We never use them, and the permission forces a Play Console
 * declaration with a video, so strip both from the merged manifest.
 */
const PERMISSION = 'android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK';
const SERVICE = 'expo.modules.audio.service.AudioControlsService';

function withoutMediaPlaybackService(config) {
  return withAndroidManifest(config, (cfg) => {
    const manifest = cfg.modResults.manifest;
    manifest.$ = manifest.$ || {};
    manifest.$['xmlns:tools'] = 'http://schemas.android.com/tools';

    const perms = (manifest['uses-permission'] = manifest['uses-permission'] || []);
    const perm = perms.find((p) => p.$['android:name'] === PERMISSION);
    if (perm) perm.$['tools:node'] = 'remove';
    else perms.push({ $: { 'android:name': PERMISSION, 'tools:node': 'remove' } });

    const app = manifest.application?.[0];
    if (app) {
      const services = (app.service = app.service || []);
      if (!services.some((s) => s.$['android:name'] === SERVICE)) {
        services.push({ $: { 'android:name': SERVICE, 'tools:node': 'remove' } });
      }
    }
    return cfg;
  });
}

module.exports = withoutMediaPlaybackService;
