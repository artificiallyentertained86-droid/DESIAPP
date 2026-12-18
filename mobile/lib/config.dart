/// Build-time settings. Pass values with --dart-define, never hard-code servers or keys.
///
/// The app holds no API keys: the vision model is called only by the backend (spec section 1).
class AppConfig {
  const AppConfig._();

  /// Backend address. 10.0.2.2 is the Android emulator's address for the host machine.
  /// Example: flutter run --dart-define=API_BASE_URL=http://192.168.1.20:8000
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
}
