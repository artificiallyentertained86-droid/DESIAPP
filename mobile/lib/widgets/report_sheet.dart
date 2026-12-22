import 'package:flutter/material.dart';

import '../strings.dart';

/// Sends the report; given the reason code and the comment.
typedef SendReport = Future<void> Function(String reason, String? comment);

/// "Wrong result?": what looks wrong, an optional comment, and consent to share (D8.11).
Future<bool> showReportSheet(BuildContext context, SendReport send) async {
  final sent = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => _ReportSheet(send: send),
  );
  return sent ?? false;
}

class _ReportSheet extends StatefulWidget {
  const _ReportSheet({required this.send});

  final SendReport send;

  @override
  State<_ReportSheet> createState() => _ReportSheetState();
}

class _ReportSheetState extends State<_ReportSheet> {
  final _comment = TextEditingController();
  String? _reason;
  bool _consent = false;
  bool _busy = false;
  String? _error;

  static Map<String, String> get _reasons => {
        'wrong_food': S.reportWrongFood,
        'wrong_amount': S.reportWrongAmount,
        'wrong_verdict': S.reportWrongVerdict,
        'other': S.reportOther,
      };

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final text = _comment.text.trim();
    try {
      await widget.send(_reason!, text.isEmpty ? null : text);
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _busy = false;
          _error = S.somethingWrong;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: EdgeInsets.fromLTRB(
          20, 0, 20, 20 + MediaQuery.of(context).viewInsets.bottom), // above the keyboard
      child: SingleChildScrollView(
        child: Column(
          key: const Key('report-sheet'),
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(S.reportTitle, style: theme.textTheme.titleLarge),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final entry in _reasons.entries)
                  ChoiceChip(
                    key: Key('reason-${entry.key}'),
                    label: Text(entry.value),
                    selected: _reason == entry.key,
                    onSelected: (_) => setState(() => _reason = entry.key),
                  ),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              key: const Key('report-comment'),
              controller: _comment,
              maxLength: 500,
              maxLines: 3,
              decoration: InputDecoration(
                labelText: S.reportComment,
                border: const OutlineInputBorder(),
              ),
            ),
            CheckboxListTile(
              key: const Key('report-consent'),
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              value: _consent,
              title: Text(S.reportConsent),
              onChanged: (v) => setState(() => _consent = v ?? false),
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
              ),
            FilledButton(
              key: const Key('send-report'),
              onPressed: _reason != null && _consent && !_busy ? _send : null,
              child: Text(S.send),
            ),
          ],
        ),
      ),
    );
  }
}
