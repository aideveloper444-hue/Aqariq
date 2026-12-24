import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

/// Brand colour tokens from the Aqariq design brief.
abstract final class AqColors {
  static const navy = Color(0xFF101C2C);
  static const royal = Color(0xFF244B70);
  static const emerald = Color(0xFF16A36A);
  static const gold = Color(0xFFC79B43);
  static const red = Color(0xFFD94B4B);
  static const white = Color(0xFFFFFFFF);
  static const grey = Color(0xFFF4F6F8);

  // Derived neutrals
  static const ink = Color(0xFF14202E);
  static const muted = Color(0xFF5D6B7A);
  static const line = Color(0xFFE3E7EC);
  static const navySurface = Color(0xFF172638);
  static const navyRaised = Color(0xFF1E3046);
  static const navyLine = Color(0xFF2A3D55);
  static const royalLight = Color(0xFF6E9CC9);
}

/// 4-pt spacing scale.
abstract final class Sp {
  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 12.0;
  static const lg = 16.0;
  static const xl = 24.0;
  static const xxl = 32.0;
}

/// Semantic colours that vary by theme, available via `context.aq`.
@immutable
class AqTokens extends ThemeExtension<AqTokens> {
  const AqTokens({
    required this.surface,
    required this.surfaceAlt,
    required this.line,
    required this.text,
    required this.textMuted,
    required this.positive,
    required this.negative,
    required this.accent,
    required this.premium,
  });

  final Color surface, surfaceAlt, line, text, textMuted, positive, negative, accent, premium;

  static const light = AqTokens(
    surface: AqColors.white,
    surfaceAlt: AqColors.grey,
    line: AqColors.line,
    text: AqColors.ink,
    textMuted: AqColors.muted,
    positive: AqColors.emerald,
    negative: AqColors.red,
    accent: AqColors.royal,
    premium: AqColors.gold,
  );

  static const dark = AqTokens(
    surface: AqColors.navySurface,
    surfaceAlt: AqColors.navy,
    line: AqColors.navyLine,
    text: Color(0xFFEAF0F6),
    textMuted: Color(0xFF9AABBD),
    positive: Color(0xFF2CC184),
    negative: Color(0xFFEF6B6B),
    accent: AqColors.royalLight,
    premium: Color(0xFFD9B266),
  );

  @override
  AqTokens copyWith() => this;

  @override
  AqTokens lerp(ThemeExtension<AqTokens>? other, double t) => t < .5 ? this : (other as AqTokens? ?? this);
}

extension AqContext on BuildContext {
  AqTokens get aq => Theme.of(this).extension<AqTokens>()!;
  TextTheme get text => Theme.of(this).textTheme;
}

ThemeData buildTheme(Brightness brightness) {
  final dark = brightness == Brightness.dark;
  final t = dark ? AqTokens.dark : AqTokens.light;
  final scheme = ColorScheme.fromSeed(
    seedColor: AqColors.royal,
    brightness: brightness,
    primary: dark ? AqColors.royalLight : AqColors.royal,
    onPrimary: dark ? AqColors.navy : AqColors.white,
    secondary: t.premium,
    error: t.negative,
    surface: t.surface,
    onSurface: t.text,
  );

  final body = GoogleFonts.interTextTheme();
  final display = GoogleFonts.manropeTextTheme();
  final textTheme = TextTheme(
    displaySmall: display.displaySmall!.copyWith(fontWeight: FontWeight.w700, letterSpacing: -.5),
    headlineMedium: display.headlineMedium!.copyWith(fontSize: 26, fontWeight: FontWeight.w700, letterSpacing: -.4),
    headlineSmall: display.headlineSmall!.copyWith(fontSize: 22, fontWeight: FontWeight.w700, letterSpacing: -.3),
    titleLarge: display.titleLarge!.copyWith(fontSize: 18, fontWeight: FontWeight.w700),
    titleMedium: body.titleMedium!.copyWith(fontSize: 15, fontWeight: FontWeight.w600),
    titleSmall: body.titleSmall!.copyWith(fontSize: 13, fontWeight: FontWeight.w600),
    bodyLarge: body.bodyLarge!.copyWith(fontSize: 15, height: 1.45),
    bodyMedium: body.bodyMedium!.copyWith(fontSize: 14, height: 1.45),
    bodySmall: body.bodySmall!.copyWith(fontSize: 12, height: 1.4),
    labelLarge: body.labelLarge!.copyWith(fontSize: 14, fontWeight: FontWeight.w600),
    labelMedium: body.labelMedium!.copyWith(fontSize: 12, fontWeight: FontWeight.w600),
    labelSmall: body.labelSmall!.copyWith(fontSize: 11, fontWeight: FontWeight.w600, letterSpacing: .3),
  ).apply(bodyColor: t.text, displayColor: t.text);

  const radius = BorderRadius.all(Radius.circular(10));
  return ThemeData(
    useMaterial3: true,
    brightness: brightness,
    colorScheme: scheme,
    textTheme: textTheme,
    scaffoldBackgroundColor: t.surfaceAlt,
    extensions: [t],
    dividerTheme: DividerThemeData(color: t.line, thickness: 1, space: 1),
    appBarTheme: AppBarTheme(
      backgroundColor: t.surfaceAlt,
      foregroundColor: t.text,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: textTheme.titleLarge,
    ),
    cardTheme: CardThemeData(
      color: t.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: radius, side: BorderSide(color: t.line)),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(64, 48),
        shape: const RoundedRectangleBorder(borderRadius: radius),
        textStyle: textTheme.labelLarge,
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(64, 48),
        shape: const RoundedRectangleBorder(borderRadius: radius),
        side: BorderSide(color: t.line),
        foregroundColor: t.text,
        textStyle: textTheme.labelLarge,
      ),
    ),
    textButtonTheme: TextButtonThemeData(style: TextButton.styleFrom(textStyle: textTheme.labelLarge)),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: t.surface,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
      border: OutlineInputBorder(borderRadius: radius, borderSide: BorderSide(color: t.line)),
      enabledBorder: OutlineInputBorder(borderRadius: radius, borderSide: BorderSide(color: t.line)),
      focusedBorder: OutlineInputBorder(borderRadius: radius, borderSide: BorderSide(color: scheme.primary, width: 1.5)),
      errorBorder: OutlineInputBorder(borderRadius: radius, borderSide: BorderSide(color: t.negative)),
      labelStyle: textTheme.bodyMedium!.copyWith(color: t.textMuted),
      hintStyle: textTheme.bodyMedium!.copyWith(color: t.textMuted),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: t.surface,
      selectedColor: scheme.primary.withValues(alpha: .12),
      side: BorderSide(color: t.line),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(8))),
      labelStyle: textTheme.labelMedium,
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 64,
      backgroundColor: t.surface,
      indicatorColor: scheme.primary.withValues(alpha: .12),
      labelTextStyle: WidgetStatePropertyAll(textTheme.labelSmall),
      surfaceTintColor: Colors.transparent,
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: t.surface,
      showDragHandle: true,
      constraints: const BoxConstraints(maxWidth: 640),
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(16))),
    ),
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
  );
}
