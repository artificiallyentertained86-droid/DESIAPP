import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api/api_client.dart';
import 'api/token_store.dart';
import 'app.dart';
import 'app_state.dart';
import 'config.dart';
import 'photo_source.dart';
import 'storage/local_files.dart';
import 'strings.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await S.load(rootBundle); // UI text in three languages, bundled with the app
  final api = ApiClient(baseUrl: AppConfig.apiBaseUrl, tokens: SecureTokenStore());
  final state = AppState(api, files: DiskFiles(), autoSync: true)..start();
  runApp(DesiPlateApp(state: state, photos: ImagePickerSource()));
}
