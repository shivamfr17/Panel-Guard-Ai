import 'package:flutter_test/flutter_test.dart';
import 'package:panel_guard_ai_companion/main.dart';

void main() {
  test('only offers known scans advertised by the PC', () {
    expect(supportedScans({}), ['ocr']);
    expect(supportedScans({'scan_modes': []}), isEmpty);
    expect(supportedScans({'scan_modes': ['unknown', 'yolo', 'grounding', 'yolo']}),
        ['grounding', 'yolo']);
    expect(supportedScans({'scan_modes': ['ocr', 'defects']}), ['ocr', 'defects']);
  });

  test('ambiguous breakers are marked for review without a made-up score', () {
    expect(formatReading('Check breaker type', null), 'Check breaker type · Review');
    expect(formatReading('Contactor', 82.3), 'Contactor  (82%)');
  });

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
