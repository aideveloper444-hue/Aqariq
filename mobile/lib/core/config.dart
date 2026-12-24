/// Build-time configuration, supplied with --dart-define.
///
///   flutter run --dart-define=API_BASE_URL=https://api.aqariq.ai/api/v1
abstract final class AppConfig {
  static const apiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://10.0.2.2:8000/api/v1');

  /// Map tiles. The OpenStreetMap default is for development only; production must use a
  /// commercially licensed tile provider (set MAP_TILE_URL).
  static const mapTileUrl =
      String.fromEnvironment('MAP_TILE_URL', defaultValue: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png');
  static const mapAttribution = String.fromEnvironment('MAP_ATTRIBUTION', defaultValue: '© OpenStreetMap contributors');
}
