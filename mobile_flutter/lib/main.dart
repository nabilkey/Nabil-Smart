import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

void main() {
  runApp(const NebaRemoteApp());
}

class NebaRemoteApp extends StatelessWidget {
  const NebaRemoteApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Neba Remote Control',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark(useMaterial3: true).copyWith(
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF38BDF8),
          brightness: Brightness.dark,
        ),
      ),
      home: const HomeGate(),
    );
  }
}

class HomeGate extends StatefulWidget {
  const HomeGate({super.key});

  @override
  State<HomeGate> createState() => _HomeGateState();
}

class _HomeGateState extends State<HomeGate> {
  static const String _defaultServerUrl = 'https://remote.smarttechcoop.com';
  String _serverUrl = _defaultServerUrl;
  String _token = '';
  String _email = '';
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadSavedAuth();
  }

  Future<void> _loadSavedAuth() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString('server_url') ?? '';
    final useSaved = saved.isNotEmpty &&
        !saved.contains('127.0.0.1') &&
        !saved.contains('localhost');
    setState(() {
      _serverUrl = useSaved ? saved : _defaultServerUrl;
      _token = prefs.getString('token') ?? '';
      _email = prefs.getString('email') ?? '';
      _loading = false;
    });
  }

  Future<void> _saveAuth(String serverUrl, String token, String email) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', serverUrl);
    await prefs.setString('token', token);
    await prefs.setString('email', email);
    setState(() {
      _serverUrl = serverUrl;
      _token = token;
      _email = email;
    });
  }

  Future<void> _logout() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('token');
    await prefs.remove('email');
    setState(() {
      _token = '';
      _email = '';
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    if (_token.isEmpty) {
      return LoginScreen(initialServerUrl: _serverUrl, onSuccess: _saveAuth);
    }
    return SessionsScreen(
      serverUrl: _serverUrl,
      token: _token,
      email: _email,
      onLogout: _logout,
    );
  }
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({
    super.key,
    required this.initialServerUrl,
    required this.onSuccess,
  });

  final String initialServerUrl;
  final Future<void> Function(String serverUrl, String token, String email)
      onSuccess;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  late final TextEditingController _serverCtrl;
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  String _error = '';
  bool _busy = false;
  bool _showServerField = false;

  @override
  void initState() {
    super.initState();
    _serverCtrl = TextEditingController(text: widget.initialServerUrl);
  }

  Future<void> _unlockServerUrl() async {
    final pinCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Admin Unlock'),
        content: TextField(
          controller: pinCtrl,
          obscureText: true,
          keyboardType: TextInputType.number,
          decoration: const InputDecoration(labelText: 'Admin PIN'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, pinCtrl.text.trim() == '2519'),
            child: const Text('Unlock'),
          ),
        ],
      ),
    );
    if (ok == true && mounted) {
      setState(() => _showServerField = true);
    }
  }

  Future<void> _submit(String mode) async {
    setState(() {
      _busy = true;
      _error = '';
    });
    var base = _serverCtrl.text.trim().replaceAll(RegExp(r'/$'), '');
    if (base.contains('127.0.0.1') || base.contains('localhost')) {
      setState(() {
        _error = 'Localhost (127.0.0.1) does not work on a phone. Tap the lock icon (PIN 2519) to enter your live HTTPS server URL.';
        _busy = false;
      });
      return;
    }
    try {
      final res = await http.post(
        Uri.parse('$base/api/$mode'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({
          'email': _emailCtrl.text.trim(),
          'password': _passwordCtrl.text,
        }),
      );
      if (res.body.trimLeft().startsWith('<')) {
        setState(() => _error = 'Server returned HTML instead of API JSON. Make sure your Render/Cloudflare Web Service URL is configured.');
        return;
      }
      final data = jsonDecode(res.body) as Map<String, dynamic>;
      if (res.statusCode >= 200 && res.statusCode < 300) {
        await widget.onSuccess(base, data['token'] as String, data['email'] as String);
      } else {
        setState(() => _error = (data['detail'] ?? 'Login failed').toString());
      }
    } catch (e) {
      setState(() => _error = 'Connection failed: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Neba Remote Control'),
        actions: [
          IconButton(
            onPressed: _unlockServerUrl,
            icon: Icon(_showServerField ? Icons.lock_open : Icons.lock_outline),
            tooltip: 'Admin server settings',
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            if (_showServerField) ...[
              TextField(
                controller: _serverCtrl,
                decoration: const InputDecoration(
                  labelText: 'Server URL (Admin)',
                  hintText: 'https://remote.smarttechcoop.com',
                ),
              ),
              const SizedBox(height: 12),
            ],
            TextField(
              controller: _emailCtrl,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(labelText: 'Email'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _passwordCtrl,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Password'),
            ),
            const SizedBox(height: 20),
            Row(
              children: [
                Expanded(
                  child: FilledButton(
                    onPressed: _busy ? null : () => _submit('login'),
                    child: const Text('Sign In'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton(
                    onPressed: _busy ? null : () => _submit('register'),
                    child: const Text('Register'),
                  ),
                ),
              ],
            ),
            if (_error.isNotEmpty) ...[
              const SizedBox(height: 12),
              Text(_error, style: const TextStyle(color: Colors.redAccent)),
            ],
          ],
        ),
      ),
    );
  }
}

class SessionsScreen extends StatefulWidget {
  const SessionsScreen({
    super.key,
    required this.serverUrl,
    required this.token,
    required this.email,
    required this.onLogout,
  });

  final String serverUrl;
  final String token;
  final String email;
  final Future<void> Function() onLogout;

  @override
  State<SessionsScreen> createState() => _SessionsScreenState();
}

class _SessionsScreenState extends State<SessionsScreen> {
  final _codeCtrl = TextEditingController();
  List<Map<String, dynamic>> _sessions = [];
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    try {
      final res = await http.get(
        Uri.parse(
          '${widget.serverUrl}/api/sessions?token=${Uri.encodeComponent(widget.token)}',
        ),
      );
      if (res.statusCode == 401) {
        await widget.onLogout();
        return;
      }
      final data = jsonDecode(res.body) as Map<String, dynamic>;
      final list = (data['sessions'] as List).cast<Map<String, dynamic>>();
      setState(() => _sessions = list);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _openSession(String sessionId, String title) {
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => RemoteViewerScreen(
          serverUrl: widget.serverUrl,
          token: widget.token,
          sessionId: sessionId,
          title: title,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.email),
        actions: [
          IconButton(onPressed: _refresh, icon: const Icon(Icons.refresh)),
          IconButton(onPressed: widget.onLogout, icon: const Icon(Icons.logout)),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _codeCtrl,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Enter 9-digit Address Number',
                      hintText: 'e.g. 412 839 501',
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                FilledButton(
                  onPressed: () {
                    final code = _codeCtrl.text.replaceAll(RegExp(r'\D'), '');
                    if (code.isNotEmpty) {
                      _openSession(code, 'Address $code');
                    }
                  },
                  child: const Text('Connect'),
                ),
              ],
            ),
            const SizedBox(height: 20),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _sessions.isEmpty
                      ? const Center(
                          child: Text('No customer PCs online yet.'),
                        )
                      : ListView.builder(
                          itemCount: _sessions.length,
                          itemBuilder: (_, i) {
                            final s = _sessions[i];
                            final sid = s['session_id'].toString();
                            final host = (s['hostname'] ?? 'Windows PC').toString();
                            return Card(
                              child: ListTile(
                                title: Text(host),
                                subtitle: Text(
                                  'Code: $sid (${s['width']}x${s['height']})',
                                ),
                                trailing: FilledButton(
                                  onPressed: () => _openSession(sid, host),
                                  child: const Text('Control'),
                                ),
                              ),
                            );
                          },
                        ),
            ),
          ],
        ),
      ),
    );
  }
}

class RemoteViewerScreen extends StatefulWidget {
  const RemoteViewerScreen({
    super.key,
    required this.serverUrl,
    required this.token,
    required this.sessionId,
    required this.title,
  });

  final String serverUrl;
  final String token;
  final String sessionId;
  final String title;

  @override
  State<RemoteViewerScreen> createState() => _RemoteViewerScreenState();
}

class _RemoteViewerScreenState extends State<RemoteViewerScreen> {
  WebSocketChannel? _channel;
  Uint8List? _frame;
  final _keyCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    final wsBase = widget.serverUrl
        .replaceFirst('https://', 'wss://')
        .replaceFirst('http://', 'ws://');
    final uri = Uri.parse(
      '$wsBase/ws/viewer/${widget.sessionId}?token=${Uri.encodeComponent(widget.token)}',
    );
    _channel = WebSocketChannel.connect(uri);
    _channel!.stream.listen((event) {
      if (event is List<int>) {
        if (mounted) {
          setState(() => _frame = Uint8List.fromList(event));
        }
      }
    });
  }

  void _send(Map<String, dynamic> payload) {
    _channel?.sink.add(jsonEncode(payload));
  }

  void _sendTap(Offset localPos, Size size, {int button = 0}) {
    final nx = (localPos.dx / size.width).clamp(0.0, 1.0);
    final ny = (localPos.dy / size.height).clamp(0.0, 1.0);
    _send({'type': 'mouse_move', 'x': nx, 'y': ny});
    _send({'type': 'mouse_down', 'button': button});
    _send({'type': 'mouse_up', 'button': button});
  }

  void _openKeyboardSheet() {
    showModalBottomSheet(
      context: context,
      builder: (_) => Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            Expanded(
              child: TextField(
                controller: _keyCtrl,
                autofocus: true,
                decoration: const InputDecoration(
                  hintText: 'Type text to send to PC',
                ),
                onSubmitted: (text) {
                  for (final ch in text.split('')) {
                    _send({'type': 'key_down', 'key': ch});
                    _send({'type': 'key_up', 'key': ch});
                  }
                  _send({'type': 'key_down', 'key': 'Enter'});
                  _send({'type': 'key_up', 'key': 'Enter'});
                  _keyCtrl.clear();
                },
              ),
            ),
            IconButton(
              icon: const Icon(Icons.send),
              onPressed: () {
                for (final ch in _keyCtrl.text.split('')) {
                  _send({'type': 'key_down', 'key': ch});
                  _send({'type': 'key_up', 'key': ch});
                }
                _keyCtrl.clear();
              },
            ),
          ],
        ),
      ),
    );
  }

  @override
  void dispose() {
    _channel?.sink.close();
    _keyCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.title),
        actions: [
          IconButton(
            onPressed: _openKeyboardSheet,
            icon: const Icon(Icons.keyboard),
            tooltip: 'Send keyboard input',
          ),
        ],
      ),
      body: Center(
        child: _frame == null
            ? const CircularProgressIndicator()
            : InteractiveViewer(
                minScale: 1.0,
                maxScale: 5.0,
                child: LayoutBuilder(
                  builder: (_, constraints) {
                    return GestureDetector(
                      onTapDown: (d) =>
                          _sendTap(d.localPosition, constraints.biggest),
                      onLongPressStart: (d) => _sendTap(
                        d.localPosition,
                        constraints.biggest,
                        button: 2,
                      ),
                      child: Image.memory(
                        _frame!,
                        gaplessPlayback: true,
                        fit: BoxFit.contain,
                      ),
                    );
                  },
                ),
              ),
      ),
    );
  }
}
