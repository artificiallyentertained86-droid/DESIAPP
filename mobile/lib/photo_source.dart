import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';

/// Where meal photos come from. Tests use a fake.
abstract class PhotoSource {
  Future<Uint8List?> takePhoto();
  Future<Uint8List?> pickFromGallery();
}

/// The phone's camera and gallery. Photos are shrunk to 1024 px and saved as JPEG at
/// quality 80 on the phone, to save mobile data (spec section 8).
class ImagePickerSource implements PhotoSource {
  final ImagePicker _picker = ImagePicker();

  Future<Uint8List?> _get(ImageSource source) async {
    final file = await _picker.pickImage(
      source: source,
      maxWidth: 1024,
      maxHeight: 1024,
      imageQuality: 80,
    );
    return file == null ? null : await file.readAsBytes();
  }

  @override
  Future<Uint8List?> takePhoto() => _get(ImageSource.camera);

  @override
  Future<Uint8List?> pickFromGallery() => _get(ImageSource.gallery);
}
