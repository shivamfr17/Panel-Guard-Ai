import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

void main() => runApp(const PanelGuardApp());

class PanelGuardApp extends StatelessWidget {
  const PanelGuardApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Panel Guard Companion',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF16839A)),
        useMaterial3: true,
      ),
      home: const CompanionPage(),
    );
  }
}

const scanLabels = <String, String>{
  'ocr': 'Read labels (OCR)',
  'grounding': 'Components · Grounding DINO',
  'yolo': 'Components · Panel YOLO',
  'defects': 'Cable damage · YOLO',
};

// Legacy PC builds have no scan_modes field and always run OCR.
List<String> supportedScans(Map<dynamic, dynamic> health) {
  final modes = health['scan_modes'];
  if (modes == null) return ['ocr'];
  if (modes is! List) return [];
  return scanLabels.keys.where((key) => modes.contains(key)).toList();
}

String formatReading(String text, double? score) =>
    score == null ? '$text · Review' : '$text  (${score.toStringAsFixed(0)}%)';

class CompanionPage extends StatefulWidget {
  const CompanionPage({super.key});

  @override
  State<CompanionPage> createState() => _CompanionPageState();
}

class _CompanionPageState extends State<CompanionPage> {
  final ImagePicker _picker = ImagePicker();
  final TextEditingController _addressController = TextEditingController();
  Uri? _baseUrl;
  String _token = '';
  String _status = 'Scan the QR code shown on the Windows PC.';
  bool _busy = false;
  final List<_ScanResult> _results = [];
  List<String> _modes = [];
  String? _mode;

  @override
  void dispose() {
    _addressController.dispose();
    super.dispose();
  }

  Future<void> _connect(Uri uri) async {
    final token = uri.queryParameters['token'];
    if (token == null || token.isEmpty) {
      setState(() => _status = 'Invalid Panel Guard QR code.');
      return;
    }
    if (uri.scheme != 'http' && uri.scheme != 'https') {
      setState(() => _status = 'The PC link must use HTTP or HTTPS.');
      return;
    }

    final baseUrl = Uri(
      scheme: uri.scheme,
      host: uri.host,
      port: uri.hasPort ? uri.port : null,
    );
    setState(() {
      _busy = true;
      _status = 'Checking the PC connection...';
    });
    try {
      final response = await http.get(
        baseUrl.resolve('/v1/health'),
        headers: {'X-Panel-Token': token},
      ).timeout(const Duration(seconds: 8));
      final payload = jsonDecode(response.body);
      if (response.statusCode != 200 || payload is! Map || payload['ok'] != true) {
        throw Exception('The PC rejected this connection. Refresh its QR code and try again.');
      }
      if (!mounted) return;
      setState(() {
        _baseUrl = baseUrl;
        _token = token;
        _modes = supportedScans(payload);
        _mode = _modes.isEmpty ? null : _modes.first;
        _results.clear();
        _status = _mode == null
            ? 'No scan engines available. Check PC Settings and reconnect.'
            : 'Connected. Choose a scan and take or select a photo.';
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _baseUrl = null;
        _token = '';
        _modes = [];
        _mode = null;
        _status = 'Could not reach the PC. Check the same Wi-Fi network and try again. ($error)';
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _connectFromAddress() async {
    final raw = _addressController.text.trim();
    if (raw.isEmpty) {
      setState(() => _status = 'Enter the PC address shown in Panel Guard AI.');
      return;
    }
    final uri = Uri.tryParse(raw.startsWith('http') ? raw : 'http://$raw');
    if (uri == null || uri.host.isEmpty) {
      setState(() => _status = 'Invalid PC address.');
      return;
    }
    await _connect(uri);
  }

  Future<void> _openScanner() async {
    final uri = await Navigator.of(context).push<Uri>(
      MaterialPageRoute(builder: (_) => const _QrScannerPage()),
    );
    if (mounted && uri != null) await _connect(uri);
  }

  Future<void> _pickAndSend(ImageSource source) async {
    if (_baseUrl == null) {
      await _openScanner();
      return;
    }
    if (_mode == null) return;
    final file = await _picker.pickImage(
      source: source,
      imageQuality: 90,
      maxWidth: 4096,
      maxHeight: 4096,
    );
    if (!mounted || file == null) return;
    await _send(file);
  }

  Future<void> _send(XFile file) async {
    setState(() {
      _busy = true;
      _status = 'Sending ${file.name} to the PC...';
    });
    try {
      final bytes = await file.readAsBytes();
      if (bytes.isEmpty) throw Exception('The selected image is empty.');
      if (bytes.length > 40 * 1024 * 1024) {
        throw Exception('The selected image is larger than 40 MB.');
      }
      final response = await http.post(
        _baseUrl!.resolve('/upload'),
        headers: {
          'Content-Type': 'application/octet-stream',
          'X-Panel-Token': _token,
          'X-Panel-Scan': _mode!,
          'X-File-Name': Uri.encodeComponent(file.name),
        },
        body: bytes,
      ).timeout(const Duration(seconds: 45));
      final payload = jsonDecode(response.body) as Map<String, dynamic>;
      if (response.statusCode != 200) {
        throw Exception(payload['error'] ?? 'Upload failed');
      }
      final job = payload['job'] as String?;
      if (job == null) throw Exception('The PC did not return a scan job.');
      if (!mounted) return;
      setState(() => _status = 'Uploaded. Processing on the PC...');
      await _watch(job);
    } catch (error) {
      if (mounted) setState(() => _status = 'Error: $error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _watch(String job) async {
    // Some offline inference jobs can take up to ten minutes on a CPU.
    final deadline = DateTime.now().add(const Duration(minutes: 12));
    while (mounted && DateTime.now().isBefore(deadline)) {
      try {
        final response = await http.get(
          _baseUrl!.resolve('/result'),
          headers: {
            'X-Panel-Token': _token,
            'X-Panel-Job': job,
          },
        ).timeout(const Duration(seconds: 10));
        if (!mounted) return;
        if (response.statusCode == 403 || response.statusCode == 404) {
          setState(() => _status = 'Session expired. Check this scan on the PC.');
          return;
        }
        if (response.statusCode == 200) {
          final data = jsonDecode(response.body) as Map<String, dynamic>;
          final state = data['state'];
          if (state == 'failed') {
            setState(() => _status = data['message']?.toString() ?? 'PC scan failed.');
            return;
          }
          if (state == 'ready') {
            final readings = (data['readings'] as List<dynamic>? ?? [])
                .map((item) => item as Map<String, dynamic>)
                .map((item) => _Reading(
                      item['text']?.toString() ?? '',
                      (item['confidence'] as num?)?.toDouble(),
                    ))
                .toList();
            final previewText = data['preview']?.toString() ?? '';
            final preview = previewText.isEmpty ? null : base64Decode(previewText);
            final detector = data['detector']?.toString();
            if (_mode != 'ocr' && detector == null) {
              setState(() => _status = 'Unexpected scan type. Update the PC and reconnect.');
              return;
            }
            setState(() {
              _status = detector != null
                  ? '$detector complete. Review the marked photo.'
                  : readings.isEmpty
                      ? 'Scan complete: no clear text was detected.'
                      : 'Scan complete: ${readings.length} readings received.';
              _results.insert(0, _ScanResult(readings, preview, detector));
            });
            return;
          }
        }
      } catch (_) {}
      await Future<void>.delayed(const Duration(seconds: 1));
    }
    if (mounted) setState(() => _status = 'Scan timed out. Check the photo on the PC.');
  }

  @override
  Widget build(BuildContext context) {
    final canSend = !_busy && (_baseUrl == null || _mode != null);
    return Scaffold(
      appBar: AppBar(title: const Text('Panel Guard Companion')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          FilledButton.icon(
            onPressed: _busy ? null : _openScanner,
            icon: const Icon(Icons.qr_code_scanner),
            label: const Text('Scan Windows PC QR'),
          ),
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Text(_status),
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _addressController,
            enabled: !_busy,
            keyboardType: TextInputType.url,
            decoration: const InputDecoration(
              labelText: 'Manual PC address',
              hintText: '192.168.1.25:54321/?token=...',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: _busy ? null : _connectFromAddress,
            icon: const Icon(Icons.dns),
            label: const Text('Connect manually'),
          ),
          const SizedBox(height: 12),
          if (_mode != null) ...[
            InputDecorator(
              decoration: const InputDecoration(
                labelText: 'Scan on PC',
                border: OutlineInputBorder(),
              ),
              child: DropdownButtonHideUnderline(
                child: DropdownButton<String>(
                  value: _mode,
                  isExpanded: true,
                  isDense: true,
                  items: [
                    for (final mode in _modes)
                      DropdownMenuItem(value: mode, child: Text(scanLabels[mode]!)),
                  ],
                  onChanged: _busy ? null : (value) => setState(() => _mode = value),
                ),
              ),
            ),
            if (_mode == 'yolo')
              const Text('Uses the trained PC model. The bundled pilot covers fuses only.'),
            if (!_modes.contains('defects'))
              const Text('Cable scanning needs a separate model on the PC.'),
            const SizedBox(height: 12),
          ],
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: canSend ? () => _pickAndSend(ImageSource.camera) : null,
                  icon: const Icon(Icons.photo_camera),
                  label: const Text('Camera'),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: canSend ? () => _pickAndSend(ImageSource.gallery) : null,
                  icon: const Icon(Icons.photo_library),
                  label: const Text('Gallery'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          ..._results.map((result) => Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(result.detector ?? 'Label readings',
                          style: Theme.of(context).textTheme.titleMedium),
                      if (result.detector != null)
                        const Text('Review each suggestion. Percentages are model scores.'),
                      const SizedBox(height: 8),
                      if (result.preview != null) ...[
                        ClipRRect(
                          borderRadius: BorderRadius.circular(8),
                          child: Image.memory(
                            result.preview!,
                            height: 260,
                            width: double.infinity,
                            fit: BoxFit.contain,
                            errorBuilder: (_, __, ___) =>
                                const Text('Annotated preview could not be displayed.'),
                          ),
                        ),
                        const SizedBox(height: 12),
                      ],
                      if (result.readings.isEmpty)
                        Text(result.detector == null
                            ? 'No clear text detected.'
                            : 'No suggestions. Components or damage can be missed.')
                      else
                        ...result.readings.map((reading) => Padding(
                              padding: const EdgeInsets.symmetric(vertical: 3),
                              child: Text(
                                formatReading(reading.text, reading.confidence),
                              ),
                            )),
                    ],
                  ),
                ),
              )),
        ],
      ),
    );
  }
}

class _QrScannerPage extends StatelessWidget {
  const _QrScannerPage();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Scan PC QR code')),
      body: MobileScanner(
        onDetect: (capture) {
          for (final barcode in capture.barcodes) {
            final value = barcode.rawValue;
            if (value == null) continue;
            final uri = Uri.tryParse(value);
            if (uri != null && uri.queryParameters.containsKey('token')) {
              Navigator.of(context).pop(uri);
              return;
            }
          }
        },
      ),
    );
  }
}

class _Reading {
  final String text;
  final double? confidence;
  const _Reading(this.text, this.confidence);
}

class _ScanResult {
  final List<_Reading> readings;
  final Uint8List? preview;
  final String? detector;
  const _ScanResult(this.readings, this.preview, this.detector);
}
