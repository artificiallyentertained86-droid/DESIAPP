import 'dart:io';
import 'dart:typed_data';

import 'package:path_provider/path_provider.dart';

/// Small files kept on the phone: the food table, the last profile, queued meals.
///
/// They live in the app's private storage, which other apps cannot read, and Android backup
/// is off (D5.11). Signing out deletes them all ([clear]).
abstract class LocalFiles {
  Future<String?> readText(String name);
  Future<void> writeText(String name, String text);
  Future<Uint8List?> readBytes(String name);
  Future<void> writeBytes(String name, Uint8List bytes);
  Future<void> delete(String name);

  /// Names that start with [prefix], e.g. "queue/".
  Future<List<String>> list(String prefix);

  Future<void> clear();
}

/// The real phone storage (the app support folder from path_provider).
class DiskFiles implements LocalFiles {
  DiskFiles([this._root]);

  Directory? _root;

  Future<Directory> _dir() async =>
      _root ??= Directory('${(await getApplicationSupportDirectory()).path}/desiplate');

  Future<File> _file(String name) async => File('${(await _dir()).path}/$name');

  @override
  Future<String?> readText(String name) async {
    final file = await _file(name);
    return await file.exists() ? file.readAsString() : null;
  }

  @override
  Future<Uint8List?> readBytes(String name) async {
    final file = await _file(name);
    return await file.exists() ? file.readAsBytes() : null;
  }

  // Written to a temporary file first, then renamed, so a crash never leaves half a file.
  Future<void> _write(String name, Future<void> Function(File) write) async {
    final file = await _file(name);
    await file.parent.create(recursive: true);
    final temp = File('${file.path}.tmp');
    await write(temp);
    await temp.rename(file.path);
  }

  @override
  Future<void> writeText(String name, String text) =>
      _write(name, (f) => f.writeAsString(text, flush: true));

  @override
  Future<void> writeBytes(String name, Uint8List bytes) =>
      _write(name, (f) => f.writeAsBytes(bytes, flush: true));

  @override
  Future<void> delete(String name) async {
    final file = await _file(name);
    if (await file.exists()) await file.delete();
  }

  @override
  Future<List<String>> list(String prefix) async {
    final root = await _dir();
    if (!await root.exists()) return [];
    final names = <String>[];
    await for (final entity in root.list(recursive: true)) {
      if (entity is! File || entity.path.endsWith('.tmp')) continue;
      final name = entity.path.substring(root.path.length + 1).replaceAll('\\', '/');
      if (name.startsWith(prefix)) names.add(name);
    }
    return names..sort();
  }

  @override
  Future<void> clear() async {
    final root = await _dir();
    if (await root.exists()) await root.delete(recursive: true);
  }
}

/// In memory, for tests and when the phone storage cannot be opened.
class MemoryFiles implements LocalFiles {
  final Map<String, Object> _files = {};

  @override
  Future<String?> readText(String name) async => _files[name] as String?;

  @override
  Future<void> writeText(String name, String text) async => _files[name] = text;

  @override
  Future<Uint8List?> readBytes(String name) async => _files[name] as Uint8List?;

  @override
  Future<void> writeBytes(String name, Uint8List bytes) async => _files[name] = bytes;

  @override
  Future<void> delete(String name) async => _files.remove(name);

  @override
  Future<List<String>> list(String prefix) async =>
      _files.keys.where((k) => k.startsWith(prefix)).toList()..sort();

  @override
  Future<void> clear() async => _files.clear();
}
