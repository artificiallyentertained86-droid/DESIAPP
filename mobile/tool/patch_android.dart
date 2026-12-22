// Run once after `flutter create` (make mobile-init does this): dart run tool/patch_android.dart
//
// - INTERNET permission in the main manifest (release builds need it)
// - android:allowBackup="false" so sign-in tokens are never copied off the phone
// - plain HTTP allowed only in debug builds, for a backend on your computer
// - minimum Android 8.0 (API 26), spec section 10
import 'dart:io';

void main() {
  final mainManifest = File('android/app/src/main/AndroidManifest.xml');
  final debugManifest = File('android/app/src/debug/AndroidManifest.xml');
  if (!mainManifest.existsSync()) {
    stderr.writeln('android/ not found. Run: flutter create --platforms=android .');
    exit(1);
  }

  var main = mainManifest.readAsStringSync();
  if (!main.contains('android.permission.INTERNET')) {
    main = main.replaceFirstMapped(
      RegExp(r'<manifest[^>]*>'),
      (m) => '${m[0]}\n    <uses-permission android:name="android.permission.INTERNET"/>',
    );
  }
  if (!main.contains('android:allowBackup')) {
    main = main.replaceFirst('<application', '<application\n        android:allowBackup="false"');
  }
  mainManifest.writeAsStringSync(main);

  if (debugManifest.existsSync()) {
    var debug = debugManifest.readAsStringSync();
    if (!debug.contains('usesCleartextTraffic')) {
      debug = debug.replaceFirst(
        '</manifest>',
        '    <application android:usesCleartextTraffic="true"/>\n</manifest>',
      );
      debugManifest.writeAsStringSync(debug);
    }
  }

  for (final name in ['android/app/build.gradle.kts', 'android/app/build.gradle']) {
    final gradle = File(name);
    if (!gradle.existsSync()) continue;
    final text = gradle.readAsStringSync();
    final patched = text.replaceAll(
      RegExp(r'minSdk\s*=\s*flutter\.minSdkVersion|minSdkVersion\s+flutter\.minSdkVersion'),
      name.endsWith('.kts') ? 'minSdk = 26' : 'minSdkVersion 26',
    );
    gradle.writeAsStringSync(patched);
  }
  // flutter create adds a sample test for a MyApp class this app does not have (D8.17).
  final sample = File('test/widget_test.dart');
  if (sample.existsSync() && sample.readAsStringSync().contains('MyApp')) {
    sample.deleteSync();
  }
  stdout.writeln('Android project patched.');
}
