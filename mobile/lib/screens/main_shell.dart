import 'package:flutter/material.dart';

import '../app.dart';
import '../strings.dart';
import '../theme.dart';
import 'camera_screen.dart';
import 'diary_screen.dart';
import 'home_screen.dart';
import 'profile_setup_screen.dart';
import 'progress_screen.dart';
import 'settings_screen.dart';

/// The bottom bar (M9): Home, Diary, Scan, Progress, Me. Scan opens the camera; the others are
/// tabs that keep their place. A tab is built the first time it is opened.
// Tab numbers, shared by the shell and its bottom bar.
const _home = 0, _diary = 1, _progress = 2, _me = 3;

class MainShell extends StatefulWidget {
  const MainShell({super.key});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _tab = _home;
  final Set<int> _opened = {_home};

  void _go(int tab) => setState(() {
        _tab = tab;
        _opened.add(tab);
      });

  void _scan() {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => const CameraScreen()));
  }

  void _editProfile() {
    final state = AppScope.read(context).notifier!;
    Navigator.of(context).push(MaterialPageRoute(
      builder: (context) => ProfileSetupScreen(
        initial: state.me?.profile,
        onDone: (value) {
          state.setMe(value);
          Navigator.of(context).pop();
        },
      ),
    ));
  }

  Widget _page(int tab) {
    if (!_opened.contains(tab)) return const SizedBox.shrink();
    return switch (tab) {
      _home => HomeScreen(onOpenProgress: () => _go(_progress)),
      _diary => const DiaryScreen(),
      _progress => const ProgressScreen(),
      _ => SettingsScreen(onEditProfile: _editProfile),
    };
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      // Back on another tab goes to Home first, then leaves the app.
      canPop: _tab == _home,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _go(_home);
      },
      child: Scaffold(
        body: IndexedStack(
          index: _tab,
          children: [for (var t = 0; t < 4; t++) _page(t)],
        ),
        bottomNavigationBar: _BottomBar(tab: _tab, onTab: _go, onScan: _scan),
      ),
    );
  }
}

class _BottomBar extends StatelessWidget {
  const _BottomBar({required this.tab, required this.onTab, required this.onScan});

  final int tab;
  final ValueChanged<int> onTab;
  final VoidCallback onScan;

  @override
  Widget build(BuildContext context) {
    Widget item(String key, IconData icon, String label, int index) {
      final selected = tab == index;
      final color = selected ? Palette.green : const Color(0xFF5B6B62);
      return Expanded(
        child: Semantics(
          selected: selected,
          button: true,
          child: InkWell(
            key: Key('nav-$key'),
            onTap: () => onTab(index),
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 64),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(icon, color: color),
                  const SizedBox(height: 4),
                  Text(label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color)),
                ],
              ),
            ),
          ),
        ),
      );
    }

    return Material(
      color: Colors.white,
      child: SafeArea(
        top: false,
        child: Container(
          decoration: const BoxDecoration(border: Border(top: BorderSide(color: Palette.line))),
          child: Row(
            children: [
              item('home', Icons.home_outlined, S.navHome, _home),
              item('diary', Icons.calendar_month_outlined, S.navDiary, _diary),
              Expanded(
                child: Semantics(
                  button: true,
                  label: S.navScan,
                  excludeSemantics: true,
                  child: InkWell(
                    key: const Key('nav-scan'),
                    onTap: onScan,
                    // Grows when the text is taller (Urdu script, large phone text).
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: 64),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          const SizedBox(height: 4),
                          Container(
                            width: 44,
                            height: 44,
                            decoration: const BoxDecoration(color: Palette.saffron, shape: BoxShape.circle),
                            child: const Icon(Icons.photo_camera_outlined, color: Colors.white),
                          ),
                          const SizedBox(height: 2),
                          Text(S.navScan,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                  fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF5B6B62))),
                          const SizedBox(height: 4),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              item('progress', Icons.bar_chart_rounded, S.navProgress, _progress),
              item('me', Icons.person_outline, S.navMe, _me),
            ],
          ),
        ),
      ),
    );
  }
}
