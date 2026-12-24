{{flutter_js}}
{{flutter_build_config}}

// Cache-bust the app bundle per build so browsers never run a stale main.dart.js after a deploy.
for (const b of _flutter.buildConfig.builds) {
  if (b.mainJsPath) b.mainJsPath += "?v=" + {{flutter_service_worker_version}};
}

// Flutter's service worker is deprecated; load without registering one.
_flutter.loader.load({
  onEntrypointLoaded: async (engineInitializer) => {
    const appRunner = await engineInitializer.initializeEngine();
    await appRunner.runApp();
    // Fade out the HTML loading screen from index.html once the app has drawn its first frame.
    const loading = document.getElementById("aq-loading");
    if (loading) {
      loading.style.opacity = "0";
      setTimeout(() => loading.remove(), 300);
    }
  },
});
