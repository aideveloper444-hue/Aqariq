import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'config.dart';

/// Error surfaced to the UI. [code] carries backend codes such as `upgrade_required`.
class ApiException implements Exception {
  ApiException(this.message, {this.status, this.code, this.data});
  final String message;
  final int? status;
  final String? code;
  final Object? data;

  bool get needsUpgrade => status == 402;
  bool get isUnauthorised => status == 401;
  bool get isOffline => status == null;

  @override
  String toString() => message;
}

class TokenStore {
  TokenStore([FlutterSecureStorage? storage]) : _s = storage ?? const FlutterSecureStorage();
  final FlutterSecureStorage _s;
  String? _access;

  Future<String?> get access async => _access ??= await _s.read(key: 'access');
  Future<String?> get refresh => _s.read(key: 'refresh');

  Future<void> save(String access, String refresh) async {
    _access = access;
    await _s.write(key: 'access', value: access);
    await _s.write(key: 'refresh', value: refresh);
  }

  Future<void> clear() async {
    _access = null;
    await _s.delete(key: 'access');
    await _s.delete(key: 'refresh');
  }
}

class ApiClient {
  ApiClient(this.tokens, {required this.onSessionExpired}) {
    dio = Dio(BaseOptions(
      baseUrl: AppConfig.apiBaseUrl,
      connectTimeout: const Duration(seconds: 15),
      receiveTimeout: const Duration(seconds: 120), // AI answers can take a while
      headers: {'Accept': 'application/json'},
    ));
    dio.interceptors.add(InterceptorsWrapper(
      onRequest: (o, h) async {
        final t = await tokens.access;
        if (t != null && o.extra['auth'] != false) o.headers['Authorization'] = 'Bearer $t';
        h.next(o);
      },
      onError: (e, h) async {
        final req = e.requestOptions;
        if (e.response?.statusCode == 401 && req.extra['retried'] != true && req.extra['auth'] != false) {
          if (await _refresh()) {
            req.extra['retried'] = true;
            req.headers['Authorization'] = 'Bearer ${await tokens.access}';
            try {
              return h.resolve(await dio.fetch(req));
            } on DioException catch (e2) {
              return h.next(e2);
            }
          }
          onSessionExpired();
        }
        h.next(e);
      },
    ));
  }

  final TokenStore tokens;
  final void Function() onSessionExpired;
  late final Dio dio;
  Future<bool>? _refreshing;

  Future<bool> _refresh() => _refreshing ??= _doRefresh().whenComplete(() => _refreshing = null);

  Future<bool> _doRefresh() async {
    final r = await tokens.refresh;
    if (r == null) return false;
    try {
      final res = await dio.post('/auth/refresh', data: {'refresh_token': r}, options: Options(extra: {'auth': false}));
      await tokens.save(res.data['access_token'], res.data['refresh_token']);
      return true;
    } on DioException {
      await tokens.clear();
      return false;
    }
  }

  Future<T> _wrap<T>(Future<Response> f) async {
    try {
      return (await f).data as T;
    } on DioException catch (e) {
      throw _toApiException(e);
    }
  }

  Future<T> get<T>(String path, {Map<String, dynamic>? query}) => _wrap(dio.get(path, queryParameters: query));
  Future<T> post<T>(String path, [Object? body, bool auth = true]) =>
      _wrap(dio.post(path, data: body, options: Options(extra: {'auth': auth})));
  Future<T> put<T>(String path, Object? body) => _wrap(dio.put(path, data: body));
  Future<T> patch<T>(String path, Object? body) => _wrap(dio.patch(path, data: body));
  Future<T> delete<T>(String path) => _wrap(dio.delete(path));
}

ApiException _toApiException(DioException e) {
  final res = e.response;
  if (res == null) {
    return ApiException('Can\'t reach Aqariq. Check your connection and try again.');
  }
  final data = res.data;
  String message = 'Something went wrong (${res.statusCode}).';
  String? code;
  if (data is Map) {
    final d = data['detail'];
    if (d is String) {
      message = d;
    } else if (d is Map) {
      message = (d['message'] ?? message).toString();
      code = d['code']?.toString();
    } else if (d is List && d.isNotEmpty) {
      final first = d.first;
      final field = first is Map && first['loc'] is List ? (first['loc'] as List).last.toString() : null;
      final msg = first is Map ? first['msg']?.toString() : null;
      message = [if (field != null) titleField(field), msg ?? 'Invalid input'].join(': ');
    }
  }
  if (res.statusCode == 429 && message.startsWith('Something')) message = 'Too many requests. Please wait a moment.';
  return ApiException(message, status: res.statusCode, code: code, data: data);
}

String titleField(String f) => f.replaceAll('_', ' ');

final tokenStoreProvider = Provider<TokenStore>((ref) => TokenStore());

/// Set by the auth controller so the API layer can trigger sign-out on refresh failure.
final sessionExpiredHandler = _Holder();

class _Holder {
  void Function() handler = () {};
}

final apiProvider = Provider<ApiClient>(
  (ref) => ApiClient(ref.watch(tokenStoreProvider), onSessionExpired: () => sessionExpiredHandler.handler()),
);
