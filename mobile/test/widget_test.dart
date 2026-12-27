import 'package:flutter_test/flutter_test.dart';
import 'package:panel_guard_ai_companion/main.dart';

void main() {
  testWidgets('shows pairing and photo transfer controls', (tester) async {
    await tester.pumpWidget(const PanelGuardApp());

    expect(find.text('Panel Guard Companion'), findsOneWidget);
    expect(find.text('Scan Windows PC QR'), findsOneWidget);
    expect(find.text('Manual PC address'), findsOneWidget);
    expect(find.text('Connect manually'), findsOneWidget);
    expect(find.text('Camera'), findsOneWidget);
    expect(find.text('Gallery'), findsOneWidget);
  });
}
