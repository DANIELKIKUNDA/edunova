import 'package:shared_preferences/shared_preferences.dart';

import '../application/invitation_ports.dart';

/// The code alone opens nothing: the server also checks who uses it.
class WaitingCodeStore implements WaitingCode {
  const WaitingCodeStore();
  static const _key = 'edunova.invitation.code';

  @override
  Future<String?> read() async =>
      (await SharedPreferences.getInstance()).getString(_key);
  @override
  Future<void> keep(String code) async =>
      (await SharedPreferences.getInstance()).setString(_key, code);
  @override
  Future<void> forget() async =>
      (await SharedPreferences.getInstance()).remove(_key);
}
