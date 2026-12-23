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
    setState(() => _status = 'Checking the PC connection...');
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
        _status = 'Connected to the PC. Choose a photo.';
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _baseUrl = null;
        _token = '';
        _status = 'Could not reach the PC. Check the same Wi-Fi network and try again. ($error)';
      });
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
    if (uri != null) await _connect(uri);
  }

  Future<void> _pickAndSend(ImageSource source) async {
    if (_baseUrl == null) {
      await _openScanner();
      if (_baseUrl == null) return;
    }
    final file = await _picker.pickImage(
      source: source,
      imageQuality: 90,
      maxWidth: 4096,
      maxHeight: 4096,
    );
    if (file == null) return;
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
      setState(() => _status = 'Uploaded. Processing on the PC...');
      await _watch(job);
    } catch (error) {
      setState(() => _status = 'Error: $error');
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _watch(String job) async {
    for (var attempt = 0; attempt < 180; attempt++) {
      try {
        final response = await http.get(
          _baseUrl!.resolve('/result'),
          headers: {
            'X-Panel-Token': _token,
            'X-Panel-Job': job,
          },
        ).timeout(const Duration(seconds: 10));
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
                      (item['confidence'] as num?)?.toDouble() ?? 0,
                    ))
                .toList();
            final previewText = data['preview']?.toString() ?? '';
            final preview = previewText.isEmpty ? null : base64Decode(previewText);
            setState(() {
              _status = readings.isEmpty
                  ? 'Scan complete: no clear text was detected.'
                  : 'Scan complete: ${readings.length} readings received.';
              _results.insert(0, _ScanResult(readings, preview));
            });
            return;
          }
        }
      } catch (_) {}
      await Future<void>.delayed(const Duration(seconds: 1));
    }
    setState(() => _status = 'The PC did not return a result before timeout.');
  }

  @override
  Widget build(BuildContext context) {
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
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: _busy ? null : () => _pickAndSend(ImageSource.camera),
                  icon: const Icon(Icons.photo_camera),
                  label: const Text('Camera'),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _busy ? null : () => _pickAndSend(ImageSource.gallery),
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
                        const Text('No clear text detected.')
                      else
                        ...result.readings.map((reading) => Padding(
                              padding: const EdgeInsets.symmetric(vertical: 3),
                              child: Text(
                                '${reading.text}  (${reading.confidence.toStringAsFixed(0)}%)',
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
  final double confidence;
  const _Reading(this.text, this.confidence);
}

class _ScanResult {
  final List<_Reading> readings;
  final Uint8List? preview;
  const _ScanResult(this.readings, this.preview);
}
