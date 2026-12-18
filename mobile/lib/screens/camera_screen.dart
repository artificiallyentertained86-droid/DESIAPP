import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../api/api_client.dart';
import '../api/models.dart';
import '../app.dart';
import '../strings.dart';
import 'confirm_screen.dart';
import 'messages.dart';

/// Screen 4: plate guide, tips, meal type, then the phone camera or the gallery (D5.3).
class CameraScreen extends StatefulWidget {
  const CameraScreen({super.key});

  @override
  State<CameraScreen> createState() => _CameraScreenState();
}

class _CameraScreenState extends State<CameraScreen> {
  late String _mealType = mealTypeFor(DateTime.now(),
      ramadan: AppScope.read(context).notifier!.me?.settings.ramadanMode ?? false);
  String? _status; // shown while uploading and analysing
  String? _error;

  Future<void> _use(Future<Uint8List?> Function() getPhoto) async {
    final scope = AppScope.read(context);
    final state = scope.notifier!;
    final api = state.api;
    final navigator = Navigator.of(context);
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _error = null);

    final Uint8List? photo;
    try {
      photo = await getPhoto();
    } catch (_) {
      if (mounted) setState(() => _error = S.somethingWrong);
      return;
    }
    if (photo == null || !mounted) return; // the user closed the camera

    setState(() => _status = S.analysing);
    var uploaded = false;
    try {
      Scan scan = await api.uploadScan(photo, _mealType);
      uploaded = true;
      if (scan.isPending) {
        if (mounted) setState(() => _status = S.stillAnalysing);
        scan = await api.waitForScan(scan);
      }
      if (!mounted) return;
      navigator.pushReplacement(MaterialPageRoute(
        builder: (_) => ConfirmScreen(mealType: _mealType, scan: scan, photo: photo),
      ));
    } on ApiException catch (e) {
      if (e.isNetwork && !uploaded) {
        // No internet: keep the photo on the phone and send it later (D6.10).
        await state.queueScan(photo, _mealType);
        messenger.showSnackBar(SnackBar(content: Text(S.savedOffline)));
        navigator.pop();
        return;
      }
      _failed(e);
    } catch (e) {
      _failed(e);
    }
  }

  void _failed(Object e) {
    if (mounted) {
      setState(() {
        _status = null;
        _error = errorText(e);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final photos = AppScope.read(context).photos;
    final mealTypes = AppScope.stateOf(context).mealTypes;
    final theme = Theme.of(context);
    final busy = _status != null;
    return Scaffold(
      appBar: AppBar(title: Text(S.cameraTitle)),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final type in mealTypes)
                ChoiceChip(
                  key: Key('meal-$type'),
                  label: Text(S.mealType(type)),
                  selected: _mealType == type,
                  onSelected: busy ? null : (_) => setState(() => _mealType = type),
                ),
            ],
          ),
          const SizedBox(height: 24),
          // Plate guide: the whole plate should fit inside the circle.
          Center(
            child: Container(
              width: 220,
              height: 220,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                border: Border.all(color: theme.colorScheme.primary, width: 4),
              ),
              child: Icon(Icons.restaurant, size: 72, color: theme.colorScheme.primary),
            ),
          ),
          const SizedBox(height: 24),
          for (final tip in [S.tipWholePlate, S.tipLight, S.tipAbove])
            ListTile(
              leading: const Icon(Icons.check),
              title: Text(tip),
              dense: true,
              contentPadding: EdgeInsets.zero,
            ),
          const SizedBox(height: 16),
          if (busy) ...[
            const LinearProgressIndicator(),
            const SizedBox(height: 8),
            Text(_status!, key: const Key('scan-status'), textAlign: TextAlign.center),
          ] else ...[
            SizedBox(
              height: 64,
              child: FilledButton.icon(
                key: const Key('take-photo'),
                icon: const Icon(Icons.photo_camera, size: 28),
                label: Text(S.takePhoto, style: TextStyle(fontSize: 20)),
                onPressed: () => _use(photos.takePhoto),
              ),
            ),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              key: const Key('from-gallery'),
              icon: const Icon(Icons.photo_library),
              label: Text(S.fromGallery),
              onPressed: () => _use(photos.pickFromGallery),
            ),
            TextButton(
              onPressed: () => Navigator.of(context).pushReplacement(MaterialPageRoute(
                builder: (_) => ConfirmScreen(mealType: _mealType, scan: null),
              )),
              child: Text(S.addWithoutPhoto),
            ),
          ],
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(
                _error!,
                key: const Key('error'),
                style: TextStyle(color: theme.colorScheme.error),
              ),
            ),
        ],
      ),
    );
  }
}
