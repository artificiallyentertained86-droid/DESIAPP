import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

/// Hands a file to the phone's share sheet (save to Files, Drive, email, WhatsApp...).
/// Tests replace [shareText] so no real share sheet opens.
typedef TextSharer = Future<void> Function(String fileName, String text);

TextSharer shareText = _shareWithSheet;

Future<void> _shareWithSheet(String fileName, String text) async {
  // A temporary file: the phone clears it, and the app keeps no copy of the export.
  final dir = await getTemporaryDirectory();
  final file = File('${dir.path}/$fileName');
  await file.writeAsString(text, flush: true);
  await SharePlus.instance.share(ShareParams(files: [XFile(file.path)], subject: fileName));
}
