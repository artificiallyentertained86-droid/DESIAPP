import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'app_state.dart';
import 'photo_source.dart';
import 'screens/home_screen.dart';
import 'screens/profile_setup_screen.dart';
import 'screens/welcome_screen.dart';
import 'strings.dart';

/// Gives every screen the app state and the photo source.
class AppScope extends InheritedNotifier<AppState> {
  const AppScope({
    super.key,
    required AppState state,
    required this.photos,
    required super.child,
  }) : super(notifier: state);

  final PhotoSource photos;

  /// The state; the calling widget rebuilds when it changes.
  static AppState stateOf(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<AppScope>()!.notifier!;

  /// The scope without listening (for use in callbacks).
  static AppScope read(BuildContext context) => context.getInheritedWidgetOfExactType<AppScope>()!;
}

class DesiPlateApp extends StatefulWidget {
  const DesiPlateApp({super.key, required this.state, required this.photos});

  final AppState state;
  final PhotoSource photos;

  @override
  State<DesiPlateApp> createState() => _DesiPlateAppState();
}

class _DesiPlateAppState extends State<DesiPlateApp> with WidgetsBindingObserver {
  AppState get state => widget.state;
  PhotoSource get photos => widget.photos;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Back in the foreground: send what waits in the offline queue straight away (D6.10).
  @override
  void didChangeAppLifecycleState(AppLifecycleState lifecycle) {
    if (lifecycle == AppLifecycleState.resumed) state.sync(force: true);
  }

  @override
  Widget build(BuildContext context) {
    return AppScope(
      state: state,
      photos: photos,
      // Rebuilt from the first screen when the language changes (DECISIONS D6.5).
      child: ListenableBuilder(
        listenable: state,
        builder: (context, _) => MaterialApp(
          key: ValueKey(state.language),
          title: S.appName,
          debugShowCheckedModeBanner: false,
          theme: _theme(urdu: state.language == 'ur'),
          // Urdu: Flutter's own Urdu localizations make the whole app right to left.
          locale: Locale(state.language == 'ur' ? 'ur' : 'en'),
          supportedLocales: const [Locale('en'), Locale('ur')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: const Root(),
        ),
      ),
    );
  }

  /// Large, high-contrast text: at least 16 sp (spec section 9). Urdu script needs more
  /// room between lines, so its line height is taller (D6.4).
  ThemeData _theme({required bool urdu}) {
    final base = ThemeData(colorSchemeSeed: const Color(0xFF1B7F4B), useMaterial3: true);
    final text = base.textTheme;
    final double? height = urdu ? 1.7 : null;
    return base.copyWith(
      textTheme: text.copyWith(
        bodySmall: text.bodySmall?.copyWith(fontSize: 14, height: height),
        bodyMedium: text.bodyMedium?.copyWith(fontSize: 16, height: height),
        bodyLarge: text.bodyLarge?.copyWith(fontSize: 18, height: height),
        labelLarge: text.labelLarge?.copyWith(fontSize: 16, height: height),
        titleMedium: text.titleMedium?.copyWith(height: height),
        titleLarge: text.titleLarge?.copyWith(height: height),
      ),
      inputDecorationTheme: const InputDecorationTheme(border: OutlineInputBorder()),
    );
  }
}

/// Picks the first screen from the sign-in and profile state (section 9, flow step 1).
class Root extends StatelessWidget {
  const Root({super.key});

  @override
  Widget build(BuildContext context) {
    final state = AppScope.stateOf(context);
    return switch (state.stage) {
      Stage.loading => const Scaffold(body: Center(child: CircularProgressIndicator())),
      Stage.signedOut => const WelcomeScreen(),
      Stage.needsProfile => ProfileSetupScreen(onDone: state.setMe),
      Stage.ready => const HomeScreen(),
      Stage.offline => _Offline(onRetry: state.refreshMe),
    };
  }
}

class _Offline extends StatelessWidget {
  const _Offline({required this.onRetry});

  final Future<void> Function() onRetry;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off, size: 48),
              const SizedBox(height: 16),
              Text(S.networkError, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton(onPressed: onRetry, child: Text(S.tryAgain)),
            ],
          ),
        ),
      ),
    );
  }
}
